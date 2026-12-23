"""clear_leftovers.py: once a day, delete Moxley's own old temporary files from the business folder.

A step that saves a file writes a temporary one first and then gives it its real name. When a sync program such as
Dropbox holds that file on Windows, or the computer stops half way, the temporary one stays. home-start.sh runs this
beside the start of a chat. It prints nothing, and a failure changes nothing for the chat.

A file goes only when all of this is true:
  1. its name is one of the temporary names Moxley's own steps use (finished_name below). In the customer's own
     folders (the top of the business folder, of a client folder's job and of each project) it must also carry the
     random part Moxley's steps add (.tmp-1a2b3c4d, or a dot in front and .x1y2z3a4.tmp or .home-1-2.tmp), or belong
     to one of Moxley's own files (OWN_FILES, or the page of a project). So Quote.pdf.tmp-2 or Budget.xlsx.1234.tmp
     beside the customer's Quote.pdf or Budget.xlsx stays,
  2. it was made and last changed more than 24 hours ago,
  3. the finished file it belongs to is there.
A half-made project folder goes only when the finished project is there and holds every file of the half-made one, with
the same name and size. job.json and log/log.csv change later, so those two only need the same name.
Everything else stays.

It looks in Moxley's own folders (the HQ folder, _Daily Briefing, takeoff) and at the top of each project, never through
the whole business folder. In an older install the HQ folder is the business folder, where a folder such as Forms or
Construction can be the customer's own: there it looks only in state. It asks only for names, sizes and times and never opens a file, so a file a sync service
keeps online is not downloaded. After 1 second it stops, and the next day it goes on from there. When it ran is kept on
this computer only, in ~/.merlin/leftovers.json.
"""
import sys

sys.dont_write_bytecode = True

import json
import os
import re
import stat
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.join(os.path.dirname(HERE), "lib"))

OLD = 24 * 3600
SECONDS = 1.0
MOST_FILES = 5000                        # in one half-made folder: past that it is left alone
DEPTH = 4                                # folders below the HQ folder
ONE_STEP = {"job": "job.json", "settings": "settings.json"}      # .job-ab12cd34.tmp, from versions before this file
BARE = {"job.json", "alerts.json", "manifest.yaml", "settings.json", "Jobs.html"}
CHANGES = {"job.json", "log/log.csv"}
PROJECT_FILES = ("job.json", "brief.md", "CONTINUITY.md")
OWN_FILES = BARE | set(PROJECT_FILES) | {"TASKS.md", "calendar.json"}   # Moxley's own files in the customer's folders


class TimeUp(Exception):
    pass


def finished_name(name, folder=""):
    """The finished file a temporary file belongs to, by its name, or None when the name is not one of Moxley's."""
    m = re.fullmatch(r"\.?(.+)\.tmp-(?:[0-9a-f]{8}|\d{1,10})", name)            # .notes.md.tmp-1a2b3c4d
    if m:
        return m[1]
    m = re.fullmatch(r"\.(.+)\.home-\d{1,10}-\d{1,10}\.tmp", name)                # .words.txt.home-120-4411.tmp
    if m:
        return m[1]
    m = re.fullmatch(r"(.+\.[A-Za-z0-9]{1,5})\.\d{1,10}(?:\.\d{1,6})?\.tmp", name)      # run.json.10388.tmp
    if m:
        return m[1]
    m = re.fullmatch(r"(.+\.json)\.tmp\.\d{1,10}\.[0-9a-f]{12}", name)           # an answer file of an older takeoff
    if m:
        return m[1]
    m = re.fullmatch(r"\.([a-z]+)-[a-z0-9_]{8}\.tmp", name)
    if m:
        return ONE_STEP.get(m[1])
    m = re.fullmatch(r"\.(.+\.[A-Za-z0-9]{1,5})\.[a-z0-9_]{8}\.tmp", name)       # .manifest.yaml.x1y2z3a4.tmp
    if m:
        return m[1]
    m = re.fullmatch(r"(.+)\.(?:tmp|merlin-tmp|move-tmp)", name)
    if m and (m[1] in BARE or (folder and m[1] == os.path.basename(folder) + ".html")):
        return m[1]
    return None


def merlins_mark(name):
    """True when the name carries the random part only Moxley's own steps add."""
    return bool(re.fullmatch(r"\.?.+\.tmp-[0-9a-f]{8}", name)
                or re.fullmatch(r"\..+\.(?:[a-z0-9_]{8}|home-\d{1,10}-\d{1,10})\.tmp", name))


def finished_folder(name):
    """The project a half-made folder belongs to, by its name, or None."""
    m = re.fullmatch(r"\.(.+)\.tmp-[0-9a-f]{8}", name) or re.fullmatch(r"\.merlin-copy-(.+)\.partial", name)
    return m[1] if m else None


class Sweep:
    def __init__(self, seconds=SECONDS, now=None, clock=time.monotonic):
        self.clock, self.end = clock, clock() + seconds
        self.now = time.time() if now is None else now
        self.gone = []

    def tick(self):
        if self.clock() >= self.end:
            raise TimeUp

    def names(self, folder, unread=None):
        """[(name, its lstat)] of a folder, [] when it cannot be listed. A link is never followed. A name whose facts
        cannot be read is left out, and added to the list unread when there is one."""
        out = []
        try:
            listed = sorted(os.listdir(folder))
        except OSError:
            return out
        for n in listed:
            self.tick()
            try:
                out.append((n, os.lstat(os.path.join(folder, n))))
            except OSError:
                if unread is not None:
                    unread.append(n)
        return out

    def old(self, st):
        return self.now - max(st.st_mtime, st.st_ctime) > OLD

    def files(self, folder):
        """{"a/b.txt": lstat} of a folder, or None when it holds a link, is very big, or has anything that
        cannot be read."""
        out, todo, unread = {}, [""], []
        while todo:
            rel = todo.pop()
            try:
                os.listdir(os.path.join(folder, rel))
            except OSError:
                return None
            listed = self.names(os.path.join(folder, rel), unread)
            if unread:
                return None
            for n, st in listed:
                at = rel + "/" + n if rel else n
                if stat.S_ISDIR(st.st_mode):
                    todo.append(at)
                elif stat.S_ISREG(st.st_mode):
                    out[at] = st
                else:
                    return None
                if len(out) > MOST_FILES:
                    return None
        return out

    def delete(self, path):
        import safe_files
        if safe_files.remove_quietly(path):
            self.gone.append(path)

    def top(self, folder, own=False, page=True):
        """Temporary files directly in one folder. own=True: a folder only Moxley writes. page=False: the top of the
        business folder, where <folder>.html is the customer's. Returns what is in it."""
        listed = self.names(folder)
        regular = {n for n, st in listed if stat.S_ISREG(st.st_mode)}
        for n, st in listed:
            if n in regular and self.old(st):
                to = finished_name(n, folder)
                if to and not own and not merlins_mark(n) and to not in OWN_FILES \
                        and not (page and to == os.path.basename(folder) + ".html"):
                    continue                # the customer's folder: a name like Quote.pdf.tmp-2 may be theirs
                if to and to != n and to in regular:
                    self.delete(os.path.join(folder, n))
        return listed

    def half_projects(self, folder, listed):
        """Half-made project folders directly in the business folder or a client folder."""
        import safe_files
        folders = {n for n, st in listed if stat.S_ISDIR(st.st_mode)}
        for n, st in listed:
            to = finished_folder(n) if n in folders else None
            if not to or to not in folders or not self.old(st):
                continue
            half, whole = os.path.join(folder, n), os.path.join(folder, to)
            if os.path.lexists(os.path.join(whole, safe_files.UNFINISHED)):
                continue
            mine, real = self.files(half), self.files(whole)
            if mine is None or real is None or not all(self.old(s) for s in mine.values()):
                continue
            if all(f in real and (f in CHANGES or real[f].st_size == s.st_size) for f, s in mine.items()):
                self.delete(half)


def below(sweep, folder, depth):
    """A folder and the folders in it, at most depth levels down. Links and hidden folders are left out."""
    sweep.tick()
    yield folder
    if depth:
        try:
            listed = sorted(os.listdir(folder))
        except OSError:
            return
        for n in listed:
            p = os.path.join(folder, n)
            if not n.startswith(".") and os.path.isdir(p) and not os.path.islink(p):
                yield from below(sweep, p, depth - 1)


def places(sweep, business, hq):
    """The steps of one round: (a key that stays the same from day to day, what to do)."""
    listed = sweep.names(business)
    steps = [("", lambda: (sweep.top(business, page=False), sweep.half_projects(business, listed)))]
    for n, st in listed:
        p = os.path.join(business, n)
        if n.startswith(".") or not stat.S_ISDIR(st.st_mode) or p == hq:
            continue
        steps.append((n, lambda p=p, n=n: one(sweep, p, n)))
    if hq != business:
        steps.append((os.path.basename(hq) + "/", lambda: sweep.top(hq, own=True)))
    for x in ("state", "construction", "context", "live", "forms") if hq != business else ("state",):
        steps.append((x + "/", lambda p=os.path.join(hq, x): all_below(sweep, p)))
    return steps


def all_below(sweep, top):
    if os.path.isdir(top) and not os.path.islink(top):
        for p in below(sweep, top, DEPTH):
            sweep.top(p, own=True)


def one(sweep, p, n):
    if n == "_Daily Briefing":
        for d in below(sweep, p, 1):
            sweep.top(d, own=True)
    elif n == "takeoff":
        for d in below(sweep, os.path.join(p, "out"), 1):
            sweep.top(d, own=True)
        sweep.top(os.path.join(p, ".cache", "jobs", "done"), own=True)
    else:
        inside = sweep.names(p)
        files = {x for x, st in inside if stat.S_ISREG(st.st_mode)}
        if any(x in files for x in PROJECT_FILES):
            sweep.top(p)
            return
        if "CLAUDE.md" not in files:      # a client folder has one, and holds one folder for each job
            return
        sweep.half_projects(p, inside)
        for x, st in inside:
            if not x.startswith(".") and stat.S_ISDIR(st.st_mode):
                d = os.path.join(p, x)
                if any(os.path.isfile(os.path.join(d, f)) for f in PROJECT_FILES):
                    sweep.top(d)


def run(business, hq, record, today, seconds=SECONDS, now=None, clock=time.monotonic):
    """One round, at most once a day. Returns what was deleted, or None when today's round already ran."""
    try:
        with open(record, encoding="utf-8") as f:
            had = json.load(f)
    except (OSError, ValueError):
        had = {}
    had = had if isinstance(had, dict) else {}
    if had.get("day") == today:
        return None

    def keep(start):
        os.makedirs(os.path.dirname(record), exist_ok=True)
        with open(record, "w", encoding="utf-8") as f:
            json.dump({"day": today, "next": start}, f)

    start = had.get("next") if isinstance(had.get("next"), str) else ""
    keep(start)      # first, so two chats that start together do it once, and a failure is not tried all day
    sweep, at, steps = Sweep(seconds, now, clock), start, []
    try:
        steps = places(sweep, business, hq)
        first = next((i for i, (k, _) in enumerate(steps) if k == start), 0)
        for at, step in steps[first:] + steps[:first]:
            sweep.tick()
            step()
        at = ""
    except TimeUp:
        keys = [k for k, _ in steps]
        if at == start and at in keys:      # one place took the whole second: the next day starts behind it
            at = keys[(keys.index(at) + 1) % len(keys)]
    if at != start:
        keep(at)
    return sweep.gone


def main():
    import home_context as hc      # the same rules for which folder is the business folder, and when Moxley only reads
    info = hc.business_info(hc.configured_folder())
    if info.get("state") == "ready":
        run(info["business"], info["hq"], os.path.join(os.path.dirname(hc.pointer_file()), "leftovers.json"),
            time.strftime("%Y-%m-%d"))


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    try:
        main()
    except Exception:
        pass
