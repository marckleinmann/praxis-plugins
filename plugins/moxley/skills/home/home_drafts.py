"""Moxley home: drafts waiting for approval, for home_serve.py, and the command that registers one.

Python standard library only. Runs on Windows and Mac, Python 3.8 or later. home_serve.py loads
it by its path (importlib), as it loads home_data.py and home_posts.py. Run by itself, it is the
command a session uses to put something in front of the person in the drafts window in the home, over the
page it belongs to (drafts-popover 2026-12-09, drafts-modal 2026-12-09):

    python3 home_drafts.py add "<project folder>" --kind image|video|page --file <path>
                              [--file <path> ...] --title "<words>"
                              [--client "<linked entry name>"] [--draft-of <add-on id>]
                              [--group <id>] [--session "<session title>"]
    python3 home_drafts.py add "<project folder>" --kind email|text --file <draft .md>
                              --url http://127.0.0.1:<port>/ --title "<words>"
                              [--session "<session title>"]
    python3 home_drafts.py status "<project folder>" <draft id> draft|approved|not-approved|done|sent
    python3 home_drafts.py list "<any folder in the business folder>"

`add` writes one record and prints the part of the home address that opens it,
`#drafts/<project>/<draft id>`. The session puts that in place of everything from the `#` of the
address the moxley:home skill's address command prints, and opens it in the browser pane.

A draft is one JSON record per thing shown for approval, in
<project folder>/outputs/drafts/<draft id>.json:

    {"id": "<draft id, the file's own name>", "title": "<words>",
     "kind": "image"|"video"|"page"|"email"|"text",
     "files": ["<full path>", ...], "client": "<linked entry name>" (optional),
     "draft_of": "<add-on id>" (page drafts, optional), "made": "<ISO time>",
     "status": "draft"|"approved"|"not-approved"|"not-picked"|"done"|"sent", "note": "<words>" (optional),
     "group": "<group id>" (optional), "session": "<title of the session to answer in>" (optional),
     "url": "http://127.0.0.1:<port>/" (email and text drafts: the live preview that edits it)}

An email or text draft names one .md draft file and the address of the preview that edits it
(send-email's preview-server.mjs, draft-text's text-preview-server.mjs). The home shows that
preview in its drafts window; when the preview has stopped, the home shows the .md read-only
(drafts-modal 2026-12-09).

Options for one decision share a group (`add --group <id>`). When one of them is approved with
`status ... approved`, every other draft of that group in the same project that is still a draft
becomes "not-picked" in the same step, so it leaves the waiting list: once a draft is picked,
the remaining ones disappear (2026-12-08).

How a draft leaves the waiting list (drafts-done-button 2026-12-11). Only "draft" waits:
  approved, not-approved  the session records the person's answer with `status`
  not-picked              the other drafts of a group when one of them is approved
  done                    the person pressed Done in the drafts window (close(), through the
                          server's keyed __draft-done route), or a session ran `status ... done`
                          because the draft's task is finished. Done closes that one draft only;
                          the rest of its group keep waiting, because a group is sometimes a set
                          of separate items rather than rival options
  sent                    an email or text went out: send-email and draft-text run `status ... sent`
                          after a live send, and records() reports any email or text draft whose
                          .md frontmatter says `status: sent` as sent without writing anything, so
                          one sent outside those skills leaves the list too

Every file a record names must lie inside the business folder: a picture or video by its type
(home_posts.MEDIA_TYPES), at most MEDIA_LIMIT bytes; a page one .html file of at most
home_data.PAGE_LIMIT bytes, served under the same locked-down header as every home page. Nothing
in a record is trusted: every field is type checked and every path checked again on every
request, and no full path is ever sent to the page. The server writes one thing here: a waiting
draft's status, from "draft" to "done", through close(), and nothing else in the record. This
command writes only inside a project's own outputs/drafts/ folder. No record is ever deleted.
"""
import datetime
import importlib.util
import json
import os
import re
import sys
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "lib"))
import safe_files  # noqa: E402  (the plugin's lib folder: saving and deleting while a sync program holds a file)

HERE = os.path.dirname(os.path.abspath(__file__))

DRAFTS_DIR = ("outputs", "drafts")
DRAFT_ID = re.compile(r"\A[a-z0-9][a-z0-9-]{0,79}\Z")
ADDON_ID = re.compile(r"\A[a-z][a-z0-9-]{0,39}\Z")
KINDS = ("image", "video", "page", "email", "text")
LIVE_KINDS = ("email", "text")   # shown through a live preview on this computer
PREVIEW_URL = re.compile(r"\Ahttp://127\.0\.0\.1:([0-9]{2,5})/\Z")
SESSION_MAX = 80
MD_LIMIT = 1024 * 1024   # bytes: the most an email or text draft .md may hold
STATUSES = ("draft", "approved", "not-approved", "not-picked", "done", "sent")
SENT_LINE = re.compile(r"\Astatus[ \t]*:[ \t]*[\"']?sent[\"']?[ \t]*\Z", re.IGNORECASE)
GROUP_ID = re.compile(r"\A[a-z0-9][a-z0-9-]{0,59}\Z")
MAX_RECORDS = 400
MAX_FILES = 40
TITLE_MAX = 120
NOTE_MAX = 400
MEDIA_LIMIT = 200 * 1024 * 1024   # bytes: the most one picture or video may hold


def _load(name):
    spec = importlib.util.spec_from_file_location("merlin_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_cache = {}


def mods():
    """(home_data, home_posts), loaded once."""
    if not _cache:
        _cache["hd"] = _load("home_data")
        _cache["hp"] = _load("home_posts")
    return _cache["hd"], _cache["hp"]


def _text(v, limit):
    if not isinstance(v, str):
        return ""
    v = "".join(c for c in v if ord(c) >= 32 and ord(c) != 127).strip()
    return v[:limit]


# ---------------------------------------------------------------- projects

def project_rows(business, hd, hp):
    """(business real path, [(project name, real folder)]) of the manifest's own projects, in
    manifest order, by the same rules as home_posts.projects."""
    layout, biz, hq, _clash = hd.find_layout(hp._real(business))
    dp = hd.data_paths(layout, hq)
    _name, rows, _text_ = hd.read_manifest(dp["manifest"])
    base = os.path.split(dp["manifest"])[0] if dp["manifest"] else biz
    biz_real = hp._real(biz)
    out, seen, paths = [], set(), set()
    for pname, ppath in rows or []:
        if not isinstance(pname, str) or not pname or pname in seen:
            continue
        seen.add(pname)
        path = hp._real(os.path.join(base, ppath)) if ppath else hp._real(os.path.join(biz, pname))
        if path == biz_real or not hp._inside(biz_real, path) or not os.path.isdir(path):
            continue
        if path in paths:
            continue
        paths.add(path)
        out.append((pname, path))
        if len(out) >= hp.MAX_PROJECTS:
            break
    return biz_real, out


def project_for_folder(business, folder, hd, hp):
    """(project name, real folder) of the project FOLDER is or lies in, the deepest one, or None."""
    _biz, rows = project_rows(business, hd, hp)
    f = hp._real(folder)
    best = None
    for name, path in rows:
        if hp._inside(path, f) and (best is None or len(path) > len(best[1])):
            best = (name, path)
    return best


# ---------------------------------------------------------------- records

def clean(doc, stem):
    """The record's fields, type checked, or None when it is not a usable draft."""
    if not isinstance(doc, dict):
        return None
    did, kind = doc.get("id"), doc.get("kind")
    if not isinstance(did, str) or did != stem or not DRAFT_ID.match(did):
        return None
    if kind not in KINDS:
        return None
    files = doc.get("files")
    if not isinstance(files, list) or not files or len(files) > MAX_FILES \
            or any(not isinstance(f, str) for f in files):
        return None
    if kind in ("page",) + LIVE_KINDS and len(files) != 1:
        return None
    url = doc.get("url") if isinstance(doc.get("url"), str) and preview_port(doc["url"]) else None
    if kind in LIVE_KINDS and not url:
        return None
    title = _text(doc.get("title"), TITLE_MAX) or did
    status = doc.get("status") if doc.get("status") in STATUSES else "draft"
    client = _text(doc.get("client"), 40) or None
    draft_of = doc.get("draft_of") if isinstance(doc.get("draft_of"), str) and ADDON_ID.match(doc["draft_of"]) else None
    made = _text(doc.get("made"), 40)
    group = doc.get("group") if isinstance(doc.get("group"), str) and GROUP_ID.match(doc["group"]) else None
    return {"group": group, "id": did, "kind": kind, "files": list(files), "title": title, "status": status,
            "client": client, "draft_of": draft_of, "made": made, "note": _text(doc.get("note"), NOTE_MAX),
            "session": _text(doc.get("session"), SESSION_MAX) or None, "url": url if kind in LIVE_KINDS else None}


def preview_port(url):
    """The port of a live preview address http://127.0.0.1:<port>/, or None."""
    m = PREVIEW_URL.match(url or "")
    if not m:
        return None
    port = int(m.group(1))
    return port if 1024 <= port <= 65535 else None


def file_check(rec, n, biz, hd, hp):
    """(real path, stat, content type) of file N of a record, or None when it fails a check."""
    if not isinstance(n, int) or n < 0 or n >= len(rec["files"]):
        return None
    path = rec["files"][n]
    if rec["kind"] == "page":
        found = hp.checked_file(path, biz, (".html", ".htm"), hd.PAGE_LIMIT)
        return (found[0], found[1], "text/html") if found else None
    if rec["kind"] in LIVE_KINDS:
        found = hp.checked_file(path, biz, (".md",), MD_LIMIT)
        return (found[0], found[1], "text/markdown") if found else None
    exts = hp.IMAGE_TYPES if rec["kind"] == "image" else hp.VIDEO_TYPES
    found = hp.checked_file(path, biz, tuple(exts), MEDIA_LIMIT)
    if not found:
        return None
    return found[0], found[1], hp.MEDIA_TYPES[os.path.splitext(found[0])[1].lower()]


def md_sent(rec, biz, hd, hp):
    """True when an email or text draft's .md opens with a frontmatter block holding `status: sent`.
    The file goes through every check of the /view route; any failure reads as not sent."""
    if rec["kind"] not in LIVE_KINDS:
        return False
    found = file_check(rec, 0, biz, hd, hp)
    data = hp.read_checked(found[0], found[1], MD_LIMIT) if found else None
    if data is None:
        return False
    lines = data.decode("utf-8", "replace").lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:200]:
        if line.strip() == "---":
            return False
        if SENT_LINE.match(line.strip()):
            return True
    return False


def records(business, hd=None, hp=None):
    """(business real path, [record]) for every usable draft of the business folder's projects,
    newest first. Each record carries "project" (its name) and "folder" (its real folder)."""
    if hd is None or hp is None:
        hd, hp = mods()
    biz, rows = project_rows(business, hd, hp)
    out, files = [], 0
    for pname, project in rows:
        folder = hp.plain_dir(project, DRAFTS_DIR)
        if not folder:
            continue
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for n in names:
            if not n.endswith(".json") or not hp.part_ok(n):
                continue
            files += 1
            if files > MAX_RECORDS:
                break
            found = hp.checked_file(os.path.join(folder, n), project, (".json",), hp.RECORD_BYTES)
            data = hp.read_checked(found[0], found[1], hp.RECORD_BYTES) if found else None
            if data is None:
                continue
            try:
                rec = clean(json.loads(data.decode("utf-8")), n[:-5])
            except Exception:  # a record that does not read as one is skipped, never a failure
                continue
            if rec is None:
                continue
            rec["project"] = pname
            rec["folder"] = project
            if rec["status"] == "draft" and md_sent(rec, biz, hd, hp):
                rec["status"] = "sent"   # sent outside the skills: closed, nothing written
            out.append(rec)
    out.sort(key=lambda r: (r["made"], r["project"], r["id"]), reverse=True)
    return biz, out


def find(business, project, did, hd=None, hp=None):
    """(business real path, the record of PROJECT's draft DID) or (business, None)."""
    biz, recs = records(business, hd, hp)
    for r in recs:
        if r["project"] == project and r["id"] == did:
            return biz, r
    return biz, None


def close(business, project, did, hd=None, hp=None):
    """The home's Done button: PROJECT's waiting draft DID becomes "done". Only the status field
    changes; every other field is written back as it was read. Raises home_posts.Refused
    (404 no such draft on the project list, 409 not waiting). Returns {"ok", "id", "status"}."""
    if hd is None or hp is None:
        hd, hp = mods()
    if not isinstance(did, str) or not DRAFT_ID.match(did) or not isinstance(project, str) or not project:
        raise hp.Refused(404, "That draft is not there.")
    _biz, rec = find(business, project, did, hd, hp)
    if rec is None:
        raise hp.Refused(404, "That draft is not there.")
    found = hp.checked_file(os.path.join(rec["folder"], *DRAFTS_DIR, did + ".json"), rec["folder"],
                            (".json",), hp.RECORD_BYTES)
    data = hp.read_checked(found[0], found[1], hp.RECORD_BYTES) if found else None
    try:
        doc = json.loads(data.decode("utf-8")) if data is not None else None
    except ValueError:
        doc = None
    now = clean(doc, did)
    if now is None:
        raise hp.Refused(404, "That draft is not there.")
    if now["status"] != "draft" or rec["status"] != "draft":
        raise hp.Refused(409, "That draft is no longer waiting.", {"status": rec["status"]})
    doc["status"] = "done"
    write_record(found[0], doc)
    return {"ok": True, "id": did, "status": "done"}


def public(rec, biz, fid, quote, hd=None, hp=None):
    """What the page may know of one draft: no full path, only addresses on this server."""
    if hd is None or hp is None:
        hd, hp = mods()
    base = "/h/%s/draft/%s/%s" % (fid, quote(rec["project"], safe=""), quote(rec["id"], safe=""))
    items = []
    for n in range(len(rec["files"])):
        ok = file_check(rec, n, biz, hd, hp)
        items.append({"n": n, "name": os.path.basename(rec["files"][n])[:120], "ok": bool(ok),
                      "type": ok[2] if ok else None,
                      "url": (base + ("/page" if rec["kind"] == "page" else "/view" if rec["kind"] in LIVE_KINDS
                                      else "/media/%d" % n)) if ok else None})
    return {"project": rec["project"], "id": rec["id"], "kind": rec["kind"], "title": rec["title"],
            "status": rec["status"], "client": rec["client"], "draft_of": rec["draft_of"], "group": rec["group"],
            "made": rec["made"], "note": rec["note"], "files": items,
            "session": rec.get("session"), "preview": rec.get("url"),
            "alive": (base + "/alive") if rec["kind"] in LIVE_KINDS else None}


# ---------------------------------------------------------------- the command

def business_of(folder, hd):
    """The business folder FOLDER lies in: the nearest folder upward with a Moxley manifest (an HQ
    folder's parent, or a flat one), else the one ~/.merlin/instance.json names."""
    cur = os.path.realpath(os.path.abspath(folder))
    while True:
        layout, biz, hq, _clash = hd.find_layout(cur)
        if layout in ("hq", "flat"):
            return biz
        up = os.path.dirname(cur)
        if up == cur:
            break
        cur = up
    try:
        with open(os.path.join(os.path.expanduser("~"), ".merlin", "instance.json"), encoding="utf-8") as fh:
            root = json.load(fh).get("data_root")
        if isinstance(root, str) and os.path.isdir(os.path.expanduser(root)):
            return os.path.realpath(os.path.expanduser(root))
    except (OSError, ValueError):
        pass
    return None


def slug(words):
    s = re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")
    return s[:50].strip("-") or "draft"


def fragment(project, did):
    from urllib.parse import quote
    return "#drafts/%s/%s" % (quote(project, safe=""), quote(did, safe=""))


def write_record(path, rec):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    safe_files.replace_file(tmp, path)


def cmd_add(folder, opts, now=None):
    hd, hp = mods()
    biz = business_of(folder, hd)
    if not biz:
        raise SystemExit("Moxley drafts: no business folder found for %s." % folder)
    proj = project_for_folder(biz, folder, hd, hp)
    if not proj:
        raise SystemExit("Moxley drafts: %s is not inside a project on the project list." % folder)
    pname, pfolder = proj
    kind = opts.get("kind")
    if kind not in KINDS:
        raise SystemExit("Moxley drafts: --kind must be image, video, page, email or text.")
    title = _text(opts.get("title"), TITLE_MAX)
    if not title:
        raise SystemExit("Moxley drafts: --title is needed.")
    files = [os.path.realpath(os.path.abspath(os.path.expanduser(f))) for f in opts.get("files") or []]
    if not files:
        raise SystemExit("Moxley drafts: at least one --file is needed.")
    if kind == "page" and len(files) != 1:
        raise SystemExit("Moxley drafts: a page draft names exactly one .html file.")
    if kind in LIVE_KINDS:
        if len(files) != 1:
            raise SystemExit("Moxley drafts: an %s draft names exactly one .md draft file." % kind)
        if not preview_port(opts.get("url")):
            raise SystemExit("Moxley drafts: an %s draft needs --url, the preview's address, such as "
                             "http://127.0.0.1:5604/." % kind)
    elif opts.get("url"):
        raise SystemExit("Moxley drafts: --url is only for email and text drafts.")
    rec = {"id": "x", "kind": kind, "files": files}
    for n in range(len(files)):
        if not file_check(rec, n, hp._real(biz), hd, hp):
            raise SystemExit("Moxley drafts: %s cannot be shown: it must be a %s file inside the business "
                             "folder, not hidden, not a link, and not too large." % (files[n], {
                                 "image": "picture (.jpg, .jpeg, .png or .webp)",
                                 "video": "video (.mp4, .m4v, .mov or .webm)",
                                 "page": ".html", "email": ".md draft", "text": ".md draft"}[kind]))
    out_dir = os.path.join(pfolder, *DRAFTS_DIR)
    os.makedirs(out_dir, exist_ok=True)
    when = now or datetime.datetime.now().astimezone()
    base = when.strftime("%Y-%m-%d") + "-" + slug(title)
    did, i = base[:80].rstrip("-"), 2
    while os.path.exists(os.path.join(out_dir, did + ".json")):
        did = ("%s-%d" % (base[:76].rstrip("-"), i))
        i += 1
    doc = {"id": did, "title": title, "kind": kind, "files": files,
           "made": when.isoformat(timespec="seconds"), "status": "draft"}
    if opts.get("client"):
        doc["client"] = _text(opts["client"], 40)
    if opts.get("draft_of"):
        if not ADDON_ID.match(opts["draft_of"]):
            raise SystemExit("Moxley drafts: --draft-of must be an add-on id such as marketing.")
        doc["draft_of"] = opts["draft_of"]
    if opts.get("note"):
        doc["note"] = _text(opts["note"], NOTE_MAX)
    if opts.get("session"):
        doc["session"] = _text(opts["session"], SESSION_MAX)
    if kind in LIVE_KINDS:
        doc["url"] = opts["url"]
    if opts.get("group"):
        if not GROUP_ID.match(opts["group"]):
            raise SystemExit("Moxley drafts: --group must be short lower-case words joined by dashes, such as ad-01-options.")
        doc["group"] = opts["group"]
    path = os.path.join(out_dir, did + ".json")
    write_record(path, doc)
    return pname, did, path


def cmd_status(folder, did, status):
    hd, hp = mods()
    if status not in STATUSES:
        raise SystemExit("Moxley drafts: the status must be draft, approved, not-approved, done or sent.")
    if not DRAFT_ID.match(did or ""):
        raise SystemExit("Moxley drafts: %r is not a draft id." % did)
    biz = business_of(folder, hd)
    proj = project_for_folder(biz, folder, hd, hp) if biz else None
    if not proj:
        raise SystemExit("Moxley drafts: %s is not inside a project on the project list." % folder)
    path = os.path.join(proj[1], *DRAFTS_DIR, did + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        raise SystemExit("Moxley drafts: no draft %s in %s." % (did, proj[0]))
    rec = clean(doc, did)
    if rec is None:
        raise SystemExit("Moxley drafts: %s does not read as a draft record." % path)
    doc["status"] = status
    write_record(path, doc)
    others = []
    if status == "approved" and rec["group"]:
        folder = os.path.join(proj[1], *DRAFTS_DIR)
        for n in sorted(os.listdir(folder)):
            if not n.endswith(".json") or n == did + ".json" or not hp.part_ok(n):
                continue
            op = os.path.join(folder, n)
            try:
                with open(op, encoding="utf-8") as fh:
                    od = json.load(fh)
            except (OSError, ValueError):
                continue
            orec = clean(od, n[:-5])
            if orec and orec["group"] == rec["group"] and orec["status"] == "draft":
                od["status"] = "not-picked"
                write_record(op, od)
                others.append(orec["id"])
    return proj[0], did, others


def parse(argv):
    opts, files, pos, i = {}, [], [], 0
    flags = {"--group": "group", "--kind": "kind", "--title": "title", "--client": "client", "--draft-of": "draft_of", "--note": "note",
             "--session": "session", "--url": "url"}
    while i < len(argv):
        a = argv[i]
        if a == "--file" and i + 1 < len(argv):
            files.append(argv[i + 1])
            i += 2
        elif a in flags and i + 1 < len(argv):
            opts[flags[a]] = argv[i + 1]
            i += 2
        else:
            pos.append(a)
            i += 1
    opts["files"] = files
    return pos, opts


USAGE = ('usage: home_drafts.py add "<project folder>" --kind image|video|page --file <path> [--file <path>] '
         '--title "<words>" [--client "<name>"] [--draft-of <add-on id>] [--group <id>] [--note "<words>"] '
         '[--session "<session title>"]\n'
         '       home_drafts.py add "<project folder>" --kind email|text --file <draft .md> '
         '--url http://127.0.0.1:<port>/ --title "<words>" [--session "<session title>"]\n'
         '       home_drafts.py status "<project folder>" <draft id> draft|approved|not-approved|done|sent\n'
         '       home_drafts.py list "<folder>"')


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    if not argv or argv[0] not in ("add", "status", "list"):
        print(USAGE, file=sys.stderr)
        return 2
    pos, opts = parse(argv[1:])
    try:
        if argv[0] == "add":
            if len(pos) != 1:
                print(USAGE, file=sys.stderr)
                return 2
            pname, did, path = cmd_add(pos[0], opts)
            print("Draft saved: %s" % path)
            print("Open it in the Moxley home: %s" % fragment(pname, did))
            return 0
        if argv[0] == "status":
            if len(pos) != 3:
                print(USAGE, file=sys.stderr)
                return 2
            pname, did, others = cmd_status(pos[0], pos[1], pos[2])
            print("Draft %s in %s is now %s." % (did, pname, pos[2]))
            if others:
                print("Not picked, so off the waiting list: %s" % ", ".join(others))
            return 0
        if len(pos) != 1:
            print(USAGE, file=sys.stderr)
            return 2
        hd, hp = mods()
        biz = business_of(pos[0], hd)
        if not biz:
            raise SystemExit("Moxley drafts: no business folder found for %s." % pos[0])
        _b, recs = records(biz, hd, hp)
        for r in recs:
            print("%s  %-12s %-6s %s  %s" % (r["made"][:16], r["status"], r["kind"], fragment(r["project"], r["id"]), r["title"]))
        if not recs:
            print("No drafts.")
        return 0
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
