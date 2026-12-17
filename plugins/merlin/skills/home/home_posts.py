"""Merlin home: the post previewer's records, words and media, for home_serve.py.

Python standard library only. Runs on Windows and Mac, Python 3.8 or later. Loaded by
home_serve.py by its path (importlib), as it loads home_data.py; it never runs by itself.

A post record is the JSON file merlin-marketing's previewer.py writes, one per post, in
<project folder>/outputs/post-previewer/posts/<post id>.json. It names the post's words file
and its pictures or videos by full path, and since round 2 the calendar card it belongs to, as
"card": "<YYYY-MM-DD>-<channel code>-<n>". This file:

  - finds the records of the business folder's own projects, from the manifest's project list
    (at most MAX_PROJECTS projects, MAX_RECORDS record files of at most RECORD_BYTES each; a
    folder or file that is a link, hidden, or leaves its project is skipped, and so is a record
    that does not read as one);
  - reads a record's words with the same readers as previewer.py, from a .txt or .md file of at
    most WORDS_BYTES inside the business folder, never a hidden file, never CLAUDE.md. A UTF-8
    byte order mark at the start is skipped, as previewer.py's utf-8-sig reads skip it;
  - checks one picture or video a record names, for the media route;
  - saves new words into a record's words file (save_words) and starts a draft for an empty
    calendar slot (create_draft). Both are reached only through home_serve.py's two keyed POST
    routes, which check the request first. Every check below runs before anything is written.
    A record's kind is not trusted for a save: a "plain" record saves only into a .txt file, a
    "markdown" one only into a .md file that opens with a frontmatter block, and neither into a
    file sitting directly in the project's own folder (kind_problem).

Nothing in a record is trusted: every field is type checked, every path is checked again on
every request, and no absolute path is ever sent to the page.
"""
import hashlib
import json
import os
import re
import stat
import sys
import threading
import time

CARD_KEY = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z]{2,4}-[0-9]{1,2}\Z")
POST_ID = re.compile(r"\A[a-z0-9][a-z0-9-]{0,159}\Z")
PLATFORMS = {"instagram": ("reel", "feed45", "feed11"),
             "facebook": ("feed11", "feed45", "reel"),
             "linkedin": ("single", "square", "doc")}
PLAT_ORDER = ("instagram", "facebook", "linkedin")
IMAGE_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
MEDIA_TYPES = dict(IMAGE_TYPES, **VIDEO_TYPES)
WORDS_EXT = (".txt", ".md")
LOCKED_STATUS = ("pub", "published", "posted", "live")   # as home.js PV_PUB; matched on the first word
REFUSED_STATUS = ("empty", "ideas", "idea", "placeholder")
FIRST_COMMENT = re.compile(r"^[ \t]*(?:#+[ \t]*)?FIRST COMMENT\b[^\n]*$", re.M)   # as previewer.py
BOM = "\ufeff"
BOM_BYTES = b"\xef\xbb\xbf"

RECORDS_DIR = ("outputs", "post-previewer", "posts")
DRAFTS_DIR = ("outputs", "post-previewer", "drafts")
MAX_PROJECTS = 60
MAX_RECORDS = 400
RECORD_BYTES = 256 * 1024
WORDS_BYTES = 1024 * 1024
BODY_BYTES = 32 * 1024
MAX_MEDIA = 40
WHEN_MAX = 80


class Refused(Exception):
    """A request this file will not carry out: its HTTP status, a short reason for the person,
    and, for a 409, the words the file holds now."""

    def __init__(self, code, reason, extra=None):
        Exception.__init__(self, reason)
        self.code = code
        self.reason = reason
        self.extra = extra or {}


# ---------------------------------------------------------------- paths

def _real(p):
    return os.path.realpath(os.path.abspath(p))


def _inside(root, path):
    """True when PATH is ROOT or below it. Both are real paths."""
    try:
        return os.path.commonpath([root, path]) == root
    except ValueError:  # different drives on Windows
        return False


def part_ok(p):
    return bool(p) and not p.startswith(".") and not p.endswith(".") and not p.endswith(" ") \
        and p.lower() != "claude.md" and ":" not in p and "\\" not in p and "\x00" not in p


def rel_ok(root, target):
    """True when TARGET (a real path) is below ROOT (a real path), and no part of the way from
    one to the other is hidden, CLAUDE.md, or ends in a dot or a space."""
    if not _inside(root, target) or os.path.normcase(root) == os.path.normcase(target):
        return False
    return all(part_ok(p) for p in os.path.relpath(target, root).replace("\\", "/").split("/"))


def checked_file(path, root, exts, limit=None):
    """(real path, lstat) of the file at PATH, an absolute path from a record, or None. It must
    not be a link in its last part, its real path must lie below ROOT (a real path) by parts
    rel_ok allows, its extension one of EXTS, and it must be a regular file of at most LIMIT
    bytes."""
    if not isinstance(path, str) or not path or "\x00" in path or len(path) > 4096:
        return None
    if not os.path.isabs(path):
        return None
    if os.path.splitext(path)[1].lower() not in exts:
        return None
    try:
        if os.path.islink(path):
            return None
        target = _real(path)
        st = os.lstat(target)
    except (OSError, ValueError):
        return None
    if not rel_ok(root, target) or os.path.splitext(target)[1].lower() not in exts:
        return None
    if not stat.S_ISREG(st.st_mode) or (limit is not None and st.st_size > limit):
        return None
    return target, st


def open_checked(target, st):
    """An open binary file for TARGET, opened once without following a link in its last part
    and without waiting on a pipe, and, where the system names files by number, the very file
    ST describes. None when any of that fails. The caller closes it."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) \
        | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOCTTY", 0)
    try:
        fd = os.open(target, flags)
    except (OSError, ValueError):
        return None
    try:
        fh = os.fdopen(fd, "rb")
    except (OSError, ValueError):
        os.close(fd)
        return None
    try:
        now = os.fstat(fh.fileno())
        ok = stat.S_ISREG(now.st_mode)
        if ok and os.name != "nt":
            ok = (now.st_dev, now.st_ino) == (st.st_dev, st.st_ino)
    except (OSError, ValueError):
        ok = False
    if not ok:
        fh.close()
        return None
    return fh, now


def read_checked(target, st, limit):
    """The bytes of a checked file, or None."""
    opened = open_checked(target, st)
    if not opened:
        return None
    fh, now = opened
    with fh:
        if now.st_size > limit:
            return None
        data = fh.read(limit + 1)
    return data if len(data) <= limit else None


# ---------------------------------------------------------------- projects and records

def projects(business, hd):
    """[real project folder] of the business folder's own project list, in manifest order, each
    inside the business folder and not the business folder itself. The same list home_data's
    read_home makes, without its task, job and plugin reading, which the media route cannot
    wait for on every range request."""
    layout, biz, hq, _clash = hd.find_layout(_real(business))
    dp = hd.data_paths(layout, hq)
    _name, rows, _text = hd.read_manifest(dp["manifest"])
    base = os.path.split(dp["manifest"])[0] if dp["manifest"] else biz
    biz_real = _real(biz)
    out, seen = [], set()
    for pname, ppath in rows or []:
        if not isinstance(pname, str) or pname in seen:
            continue
        seen.add(pname)
        path = _real(os.path.join(base, ppath)) if ppath else _real(os.path.join(biz, pname))
        if path == biz_real or not _inside(biz_real, path) or not os.path.isdir(path):
            continue
        if path not in out:
            out.append(path)
        if len(out) >= MAX_PROJECTS:
            break
    return biz_real, out


def plain_dir(project, parts):
    """The real path of PARTS below PROJECT when every level is a real folder, not a link and
    not hidden, else None."""
    cur = project
    for p in parts:
        if not part_ok(p):
            return None
        cur = os.path.join(cur, p)
        try:
            st = os.lstat(cur)
        except OSError:
            return None
        if not stat.S_ISDIR(st.st_mode):
            return None
    return cur if same(_real(cur), cur) else None


def same(a, b):
    """True when two real paths name the same place (on Windows, in any case)."""
    return os.path.normcase(a) == os.path.normcase(b)


def clean_record(doc, stem):
    """The record's fields, type checked, or None when it is not a usable record."""
    if not isinstance(doc, dict):
        return None
    pid, plat = doc.get("id"), doc.get("plat")
    if not isinstance(pid, str) or pid != stem or not POST_ID.match(pid):
        return None
    if not isinstance(plat, str) or plat not in PLATFORMS:
        return None
    card = doc.get("card")
    if card is not None and (not isinstance(card, str) or not CARD_KEY.match(card)):
        card = None
    surf = doc.get("surf") if isinstance(doc.get("surf"), str) and doc["surf"] in PLATFORMS[plat] else PLATFORMS[plat][1 if plat != "linkedin" else 0]
    media = doc.get("media")
    if not isinstance(media, list) or len(media) > MAX_MEDIA or any(not isinstance(m, str) for m in media):
        return None
    text = doc.get("text")
    if not isinstance(text, dict) or not isinstance(text.get("kind"), str) \
            or text["kind"] not in ("plain", "markdown", "section") \
            or not isinstance(text.get("file"), str):
        return None
    if text["kind"] == "section" and not (isinstance(text.get("item"), str) and isinstance(text.get("channel"), str)):
        return None
    when = doc.get("when") if isinstance(doc.get("when"), str) else ""
    added = doc.get("added") if isinstance(doc.get("added"), str) else ""
    return {"id": pid, "plat": plat, "surf": surf, "card": card, "media": list(media),
            "text": {"kind": text["kind"], "file": text["file"], "item": text.get("item"),
                     "channel": text.get("channel")},
            "when": when[:WHEN_MAX], "added": added[:40], "first_comment": doc.get("first_comment") is True}


def records(business, hd):
    """(business real path, [record]) for every usable record of the business folder's
    projects. Each record carries "project", the real folder of the project holding it."""
    biz, folders = projects(business, hd)
    out, files, ids = [], 0, set()
    for project in folders:
        folder = plain_dir(project, RECORDS_DIR)
        if not folder:
            continue
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for n in names:
            if not n.endswith(".json") or not part_ok(n):
                continue
            files += 1
            if files > MAX_RECORDS:
                return biz, out
            found = checked_file(os.path.join(folder, n), project, (".json",), RECORD_BYTES)
            data = read_checked(found[0], found[1], RECORD_BYTES) if found else None
            if data is None:
                continue
            try:
                rec = clean_record(json.loads(data.decode("utf-8")), n[:-5])
            except Exception:  # a record that does not read as one is skipped, never a failure
                continue
            if rec is None or rec["id"] in ids:
                continue
            ids.add(rec["id"])
            rec["project"] = project
            out.append(rec)
    return biz, out


def for_card(recs, card):
    """The records of one card: per platform, the one added last. In platform order."""
    best = {}
    for r in recs:
        if r["card"] != card:
            continue
        cur = best.get(r["plat"])
        if cur is None or r["added"] > cur["added"]:
            best[r["plat"]] = r
    return [best[p] for p in PLAT_ORDER if p in best]


def find_record(recs, card, pid):
    for r in recs:
        if r["id"] == pid and r["card"] == card:
            return r
    return None


# ---------------------------------------------------------------- readers (as previewer.py)

def to_text(data):
    """Bytes as previewer.py reads them: UTF-8 with a byte order mark at the start skipped, every
    line end made a plain newline."""
    text = data.decode("utf-8")
    if text.startswith(BOM):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def has_frontmatter(text):
    """True when TEXT (as to_text gives it) opens with a frontmatter block frontmatter() reads,
    an empty one included."""
    return text.startswith("---") and re.search(r"^---[ \t]*$", text[3:], re.M) is not None


def status_word(status):
    """The first word of a frontmatter status, in lower case: "Posted 2026-12-01" is "posted"."""
    m = re.match(r"[a-z]+", (status or "").strip().lower())
    return m.group(0) if m else ""


def markdown_layout(text):
    """(has a frontmatter block, its fields, the FIRST COMMENT section) of a LinkedIn draft's text:
    everything a save must leave as it was."""
    meta, body = frontmatter(text)
    return has_frontmatter(text), meta, split_first_comment(body)[1]


def frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    end = re.search(r"^---[ \t]*$", text[3:], re.M)
    if not end:
        return {}, text
    head = text[3:3 + end.start()]
    body = text[3 + end.end():]
    meta = {}
    for line in head.splitlines():
        m = re.match(r"^([A-Za-z0-9_]+):[ \t]*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return meta, body


def split_first_comment(body):
    m = FIRST_COMMENT.search(body)
    if not m:
        return body.strip(), ""
    post = body[:m.start()].rstrip()
    post = re.sub(r"\n[ \t]*-{3,}[ \t]*$", "", post).rstrip()
    return post.strip(), body[m.end():].strip()


def script_section(text, item, channel):
    heads = list(re.finditer(r"^##[ \t]+(.+?)[ \t]*$", text, re.M))
    want_item, want_ch = item.strip().lower(), channel.strip().lower()
    for i, h in enumerate(heads):
        parts = [p.strip().lower() for p in re.split(r"[·|]", h.group(1))]
        if len(parts) >= 2 and parts[0] == want_item and parts[1] == want_ch:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            return text[h.end():end].strip()
    return None


def words_of(kind, text, item=None, channel=None):
    """(words, first comment, status) of a words file's text, by its kind."""
    if kind == "markdown":
        meta, body = frontmatter(text)
        words, comment = split_first_comment(body)
        return words, comment, status_word(meta.get("status"))
    if kind == "section":
        return script_section(text, item or "", channel or ""), "", ""
    return text.strip(), "", ""


def digest(words):
    return hashlib.sha256(words.encode("utf-8")).hexdigest()


def words_file(rec, biz):
    """(real path, lstat) of a record's words file, when it passes every read check."""
    return checked_file(rec["text"]["file"], biz, WORDS_EXT, WORDS_BYTES)


def kind_problem(rec, target, text=None):
    """None when a record's kind fits the words file at TARGET (a real path) for a save, else the
    reason. The kind comes from a record, so it is never trusted: "plain" saves only into a .txt
    file, "markdown" only into a .md file that opens with a frontmatter block (checked when TEXT,
    the file's text, is given), and neither into a file directly in the project's own folder,
    where CONTINUITY.md, TASKS.md and the project's other own files sit."""
    kind = rec["text"]["kind"]
    ext = os.path.splitext(target)[1].lower()
    if (kind == "plain" and ext != ".txt") or (kind == "markdown" and ext != ".md"):
        return "This is not a post's words file. Ask Claude to change them."
    if same(os.path.dirname(target), rec["project"]):
        return "This file sits in the project's own folder. Ask Claude to change them."
    if kind == "markdown" and text is not None and not has_frontmatter(text):
        return "This draft has no frontmatter. Ask Claude to change them."
    return None


def why_not_editable(rec, found, status, text=None):
    """None when the words may be saved from the home, else the reason, in plain words."""
    kind = rec["text"]["kind"]
    if kind == "section":
        return "These words live in the campaign plan. Ask Claude to change them."
    if not found:
        return "The words file was not found."
    if not rel_ok(rec["project"], found[0]):
        return "The words file is outside this post's project."
    if kind == "markdown" and status in LOCKED_STATUS:
        return "Posted. Its words can't change here."
    return kind_problem(rec, found[0], text)


def read_words(rec, biz):
    """{"text", "firstComment", "problem", "editable", "base", "file", "place"} for one record."""
    out = {"text": "", "firstComment": "", "problem": None, "editable": "The words file was not found.",
           "base": digest(""), "file": None, "place": None}
    found = words_file(rec, biz)
    t = rec["text"]
    if not found:
        out["problem"] = "words file not found"
        if t["kind"] == "section":
            out["editable"] = why_not_editable(rec, None, "")
        return out
    out["file"] = os.path.basename(found[0])
    out["place"] = "/".join(os.path.relpath(os.path.dirname(found[0]), biz).replace("\\", "/").split("/"))
    data = read_checked(found[0], found[1], WORDS_BYTES)
    try:
        text = to_text(data) if data is not None else None
    except UnicodeDecodeError:
        text = None
    if text is None:
        out["problem"] = "could not read the words file"
        return out
    words, comment, status = words_of(t["kind"], text, t.get("item"), t.get("channel"))
    if words is None:
        out["problem"] = "the section for this post is no longer in the campaign plan"
        words = ""
    elif not words.strip():
        out["problem"] = "words file is empty"
    elif t["kind"] == "markdown" and status in REFUSED_STATUS:
        out["problem"] = "draft status is " + status
    out.update(text=words, firstComment=comment if rec["first_comment"] else "", base=digest(words))
    reason = why_not_editable(rec, found, status, text)
    out["editable"] = True if reason is None else reason
    return out


def media_list(rec, biz):
    """[(n, real path, lstat, type)] of the record's pictures and videos that pass every check,
    and the names of those that do not."""
    ok, bad = [], []
    for n, m in enumerate(rec["media"]):
        found = checked_file(m, biz, tuple(MEDIA_TYPES))
        if found:
            ok.append((n, found[0], found[1], MEDIA_TYPES[os.path.splitext(found[0])[1].lower()]))
        else:
            bad.append(os.path.basename(m) if isinstance(m, str) else "?")
    return ok, bad


def card_posts(business, hd, card, fid):
    """The read route's answer for one card."""
    biz, recs = records(business, hd)
    posts = []
    for r in for_card(recs, card):
        w = read_words(r, biz)
        ok, bad = media_list(r, biz)
        problems = [w["problem"]] if w["problem"] else []
        problems += ["picture or video not found: " + b for b in bad]
        if not r["media"]:
            problems.append("no picture or video")
        posts.append({
            "id": r["id"], "plat": r["plat"], "surf": r["surf"], "when": r["when"],
            "text": w["text"], "firstComment": w["firstComment"],
            "problem": "; ".join(problems) or None,
            "media": [{"n": n, "url": "/h/%s/post/%s/media/%s/%d" % (fid, card, r["id"], n),
                       "video": ctype.startswith("video/"), "name": os.path.basename(path)}
                      for n, path, _st, ctype in ok],
            "wordsFile": w["file"], "wordsPlace": w["place"], "editable": w["editable"], "base": w["base"]})
    return {"card": card, "posts": posts, "loadedAt": time.strftime("%Y-%m-%d %H:%M:%S")}


def media_file(business, hd, card, pid, n):
    """(real path, lstat, type) of picture or video N of record PID on CARD, or None."""
    biz, recs = records(business, hd)
    rec = find_record(recs, card, pid)
    if not rec or not 0 <= n < len(rec["media"]):
        return None
    found = checked_file(rec["media"][n], biz, tuple(MEDIA_TYPES))
    if not found:
        return None
    return found[0], found[1], MEDIA_TYPES[os.path.splitext(found[0])[1].lower()]


def parse_range(header, size):
    """One byte range per RFC 7233, or None for the whole file. Raises ValueError if
    unsatisfiable. A copy of previewer.py's parse_range: the two plugins never import each other."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (header or "").strip())
    if not m or (not m.group(1) and not m.group(2)):
        return None
    if m.group(1):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
    else:
        n = int(m.group(2))
        if n == 0:
            raise ValueError
        start, end = max(0, size - n), size - 1
    end = min(end, size - 1)
    if start > end or start >= size:
        raise ValueError
    return start, end


# ---------------------------------------------------------------- writing

_LOCKS = {}
_LOCKS_LOCK = threading.Lock()


def file_lock(path):
    with _LOCKS_LOCK:
        lk = _LOCKS.get(path)
        if lk is None:
            lk = _LOCKS[path] = threading.Lock()
        return lk


def clean_body(data):
    """The words a request sent, as the readers would give them back: UTF-8, no NUL, plain
    newlines, no space at either end. Refused when empty."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Refused(400, "The words are not plain text.")
    if "\x00" in text:
        raise Refused(400, "The words are not plain text.")
    words = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not words:
        raise Refused(400, "Words can't be empty here.")
    return words


def safe_files():
    """lib/safe_files.py: saving and deleting while a sync program holds a file. Loaded when a file is written, not at
    the top: the start-up hook loads this file and has 5 seconds."""
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "lib")
    if lib not in sys.path:
        sys.path.insert(1, lib)
    import safe_files as module
    return module


def write_beside(path, data, mode, replace_retry):
    """Write DATA to PATH whole and at once: a new file in the same folder, made fresh (never
    one already there, never through a link), then a replace. The new file keeps MODE."""
    folder, name = os.path.split(path)
    # a new number each time: on Windows the one before can still be there, held by a sync program
    tmp = os.path.join(folder, ".%s.home-%d-%d.tmp" % (name, os.getpid(), int.from_bytes(os.urandom(4), "big")))
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(tmp, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.chmod(tmp, stat.S_IMODE(mode))
        except OSError:
            pass
        replace_retry(tmp, path)
    except BaseException:
        safe_files().remove_quietly(tmp)
        raise


def newline_of(text):
    """The line end a file uses: CR LF when it has one, else a bare CR when it has one, else LF."""
    return "\r\n" if "\r\n" in text else ("\r" if "\r" in text else "\n")


def normal_map(text):
    """(TEXT with every CR LF and bare CR made LF, a function from a position in that text to the
    same place in TEXT). The readers run on the first; the bytes are cut from TEXT itself."""
    if "\r" not in text:
        return text, lambda k: k
    norm, pos, i, n = [], [], 0, len(text)
    while i < n:
        pos.append(i)
        if text[i] == "\r":
            norm.append("\n")
            i += 2 if text[i + 1:i + 2] == "\n" else 1
        else:
            norm.append(text[i])
            i += 1
    pos.append(n)
    return "".join(norm), pos.__getitem__


def splice_markdown(raw, words):
    """The new bytes of a LinkedIn draft: every byte up to and including the frontmatter's
    closing line kept, then the words, then every byte from the rule line before the FIRST
    COMMENT heading (else the heading) kept. The places are found by the readers' own patterns
    on the text with its line ends made LF (so LF, CR LF, bare CR and a mix all count as line
    ends), and cut from the file's own text, so every byte outside the post body survives. A
    byte order mark at the start is kept as the first bytes."""
    text = raw.decode("utf-8")   # lossless both ways for a file that is valid UTF-8
    bom = ""
    if text.startswith(BOM):
        bom, text = BOM, text[1:]
    norm, at = normal_map(text)
    head_end = 0
    if norm.startswith("---"):
        m = re.search(r"^---[ \t]*$", norm[3:], re.M)
        if m:
            head_end = 3 + m.end()
            if norm[head_end:head_end + 1] == "\n":
                head_end += 1
    rest = norm[head_end:]
    tail = ""
    m = FIRST_COMMENT.search(rest)
    if m:
        start = m.start()
        rule = re.search(r"(?:^|\n)([ \t]*-{3,}[ \t]*\n[ \t\n]*)\Z", rest[:start])
        if rule:
            start = rule.start(1)
        tail = text[at(head_end + start):]
    nl = newline_of(text)
    body = words.replace("\n", nl)
    new = bom + text[:at(head_end)] + nl + body + ((nl + nl + tail) if tail else nl)
    return new.encode("utf-8")


def new_bytes(kind, raw, words):
    if kind == "plain":
        bom = BOM_BYTES if raw.startswith(BOM_BYTES) else b""
        nl = newline_of(raw.decode("utf-8", "replace"))
        return bom + (words.replace("\n", nl) + nl).encode("utf-8")
    return splice_markdown(raw, words)


def save_words(business, hd, card, pid, base, body, replace_retry):
    """Save BODY as the words of record PID on CARD. Every check runs before anything is
    written; any failure raises Refused and writes nothing. Returns the answer's fields."""
    if not CARD_KEY.match(card or "") or not POST_ID.match(pid or ""):
        raise Refused(404, "No such post.")
    if not isinstance(base, str) or not re.fullmatch(r"[0-9a-f]{64}", base):
        raise Refused(400, "The request is missing what it was based on.")
    words = clean_body(body)
    biz, recs = records(business, hd)
    rec = find_record(recs, card, pid)
    if not rec:
        raise Refused(404, "No such post.")
    kind = rec["text"]["kind"]
    if kind == "section":
        raise Refused(403, "These words live in the campaign plan. Ask Claude to change them.")
    found = words_file(rec, biz)
    if not found:
        raise Refused(403, "The words file was not found.")
    target, st = found
    if not rel_ok(rec["project"], target):
        raise Refused(403, "The words file is outside this post's project.")
    problem = kind_problem(rec, target)
    if problem:
        raise Refused(403, problem)
    with file_lock(target):
        raw = read_checked(target, st, WORDS_BYTES)
        if raw is None:
            raise Refused(409, "The words file changed while it was being saved. Try again.")
        try:
            text = to_text(raw)
        except UnicodeDecodeError:
            raise Refused(403, "The words file is not plain text.")
        now_words, _c, status = words_of(kind, text)
        if kind == "markdown" and status in LOCKED_STATUS:
            raise Refused(403, "Posted. Its words can't change here.")
        problem = kind_problem(rec, target, text)
        if problem:
            raise Refused(403, problem)
        if digest(now_words) != base:
            raise Refused(409, "Changed in the file since you opened it.",
                          {"current": now_words, "base": digest(now_words)})
        data = new_bytes(kind, raw, words)
        try:
            new_text = to_text(data)
            again, _c, _s = words_of(kind, new_text)
        except UnicodeDecodeError:
            new_text = again = None
        if again != words:
            raise Refused(400, "These words would change the file's layout. Ask Claude to change them.")
        # The new bytes, read again, must hold the very frontmatter and FIRST COMMENT the file
        # holds now, or nothing is written: a guard on the splice, whatever the file's line ends.
        if kind == "markdown" and markdown_layout(new_text) != markdown_layout(text):
            raise Refused(400, "These words would change the draft's settings or first comment. "
                               "Ask Claude to change them.")
        if data == raw:   # nothing to change: the file and its one .bak are left as they are
            return {"ok": True, "savedAt": time.strftime("%H:%M"), "chars": len(words),
                    "wordsFile": os.path.basename(target), "base": digest(words)}
        if len(data) > WORDS_BYTES:
            raise Refused(413, "The words are too long.")
        if not same(_real(target), target) or os.path.islink(target):
            raise Refused(409, "The words file changed while it was being saved. Try again.")
        write_beside(target + ".bak", raw, st.st_mode, replace_retry)
        write_beside(target, data, st.st_mode, replace_retry)
        try:
            with open(target, "rb") as fh:
                back = fh.read(WORDS_BYTES + 1)
            back_words = words_of(kind, to_text(back))[0]
        except (OSError, UnicodeDecodeError):
            back_words = None
        if back_words != words:
            write_beside(target, raw, st.st_mode, replace_retry)
            raise Refused(500, "Not saved.")
    return {"ok": True, "savedAt": time.strftime("%H:%M"), "chars": len(words),
            "wordsFile": os.path.basename(target), "base": digest(back_words)}


def marketing_project(business, hd, addons_file):
    """The real folder of the project holding the business folder's `home_pages: marketing`
    page (the manifest's own line, checked as the page route checks it), or None."""
    found = hd.home_page_checked(business, "marketing", addons_file=addons_file)
    if not found:
        return None
    _biz, folders = projects(business, hd)
    page = _real(found[0])
    holder = None
    for p in folders:
        if _inside(p, page) and (holder is None or len(p) > len(holder)):
            holder = p
    return holder


def ensure_plain_dir(project, parts, made):
    """PARTS below PROJECT, made where missing, every level a real folder and not a link. Each
    folder it makes is added to MADE, so a refusal can take it away again."""
    cur = project
    for p in parts:
        if not part_ok(p):
            return None
        cur = os.path.join(cur, p)
        try:
            os.mkdir(cur, 0o755)
            made.append(cur)
        except FileExistsError:
            pass
        except OSError:
            return None
        try:
            st = os.lstat(cur)
        except OSError:
            return None
        if not stat.S_ISDIR(st.st_mode):
            return None
    return cur if same(_real(cur), cur) else None


def create_new(path, data):
    """Make PATH with DATA; it must not exist yet, not even as a link. False when it does."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(path, flags, 0o644)
    except FileExistsError:
        return False
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    except BaseException:
        take_away(path)
        raise
    return True


def take_away(path):
    """Delete a file a step could not finish. Held, it is emptied: an empty file is never a post, and the next
    try for the same slot clears it."""
    try:
        safe_files().remove_or_empty(path, limit=3.0)
    except OSError:
        pass


def clear_empty(path):
    """Delete what take_away could only empty, so the slot is free again."""
    try:
        st = os.lstat(path)
    except OSError:
        return
    if stat.S_ISREG(st.st_mode) and st.st_size == 0:
        safe_files().remove_quietly(path)


_CREATE_LOCK = threading.Lock()


def create_draft(business, hd, addons_file, card, plat, when, body):
    """Start a post for an empty calendar slot: exactly two new files in the Marketing
    project's outputs/post-previewer/, its words and its record. Never overwrites a file."""
    if not CARD_KEY.match(card or ""):
        raise Refused(404, "No such slot.")
    if plat not in PLATFORMS:
        raise Refused(400, "Unknown platform.")
    when = when if isinstance(when, str) else ""
    if len(when) > WHEN_MAX or any(ord(c) < 32 or ord(c) == 127 for c in when):
        raise Refused(400, "The slot's time is not readable.")
    words = clean_body(body)
    project = marketing_project(business, hd, addons_file)
    if not project:
        raise Refused(404, "Ask Claude to start this post.")
    pid = "%s-%s" % (card, plat)
    with _CREATE_LOCK:
        _biz, recs = records(business, hd)
        if any(r["card"] == card and r["plat"] == plat for r in recs) or any(r["id"] == pid for r in recs):
            raise Refused(409, "This slot already has a post.")
        made = []
        drafts = ensure_plain_dir(project, DRAFTS_DIR, made)
        posts = ensure_plain_dir(project, RECORDS_DIR, made) if drafts else None
        if not drafts or not posts:
            for d in reversed(made):   # only the empty folders this request made
                safe_files().remove_empty(d)
            raise Refused(403, "The post folder is not a plain folder.")
        words_path = os.path.join(drafts, pid + ".txt")
        record_path = os.path.join(posts, pid + ".json")
        clear_empty(words_path)
        clear_empty(record_path)
        if os.path.lexists(words_path) or os.path.lexists(record_path):
            raise Refused(409, "This slot already has a post.")
        record = {"id": pid, "card": card, "plat": plat, "surf": PLATFORMS[plat][0 if plat == "linkedin" else 1],
                  "media": [], "text": {"kind": "plain", "file": words_path}, "when": when, "account": "",
                  "source": words_path, "first_comment": False, "added": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                  "from": "merlin-home"}
        if not create_new(words_path, (words + "\n").encode("utf-8")):
            raise Refused(409, "This slot already has a post.")
        try:
            made = create_new(record_path, json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8"))
        except BaseException:
            made = False
        if not made:
            take_away(words_path)
            raise Refused(409, "This slot already has a post.")
    return {"ok": True, "savedAt": time.strftime("%H:%M"), "chars": len(words),
            "wordsFile": os.path.basename(words_path), "base": digest(words), "post": pid}
