"""safe_files.py: save, replace and delete files that another program may hold open.

On Windows, a sync program such as Dropbox opens each new file for a second or two to send it. While it does, Windows
refuses to rename, move or delete that file, and any folder it is in. Writing into a file that is there is allowed, and
so is making a new file. A Mac allows all of it, so there a refusal is a real permission problem: nothing here waits or
tries another way on a Mac, and the error is raised as it came.

    replace_file     put a finished temporary file in place of the real one
    remove_quietly   delete something harmless: one try, and what stays, stays
    remove_empty     delete a folder only when nothing is in it: one try, never an error
    remove_or_stop   delete something that would be taken for real work if it stayed
    remove_or_empty  the same, and empty it in place when the delete stays refused: for a file no reader takes when empty
    drop             delete a paper that failed its check: tries as long, empties it if it must, never an error
    rename_retry     rename a file or folder, with no other way round
    move_folder      put a finished folder in its place; is_unfinished tells a half-copied one from a real one

Every plugin carries its own copy of this file, and the copies are the same byte for byte. Standard library only.
The arguments after the first ones are for tests: windows says which system to act as.
"""
import errno
import hashlib
import json
import os
import shutil
import time

REPLACE_SECONDS = 5.0      # then the real file is written in place, which a held file allows
REMOVE_SECONDS = 10.0      # a delete and a rename have no such way out, so they try for longer
KEEP_IN_MEMORY = 64 << 20
WAITS = (0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0)
HELD_WINERRORS = (5, 32, 33, 145)      # access denied, in use, locked, and a folder that is not empty yet
UNFINISHED = ".unfinished-project.json"


class FileHeld(PermissionError):
    """A file another program holds open, or a save that broke off, with a plain message naming it. It is a
    PermissionError, so a step that has its own words for a file that is open still says them."""


def on_windows():
    return os.name == "nt"


def held(exc):
    """True for the errors a file held open by another program gives."""
    return (isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in HELD_WINERRORS
            or getattr(exc, "errno", None) in (errno.EPERM, errno.EACCES, errno.EBUSY, errno.ENOTEMPTY))


def held_message(path):
    return ("Moxley could not save %s. Another program has it open, most likely Dropbox. Try again in a minute. If it "
            "happens again, quit Dropbox (right-click its icon by the clock, then Quit), run this again, then open "
            "Dropbox. Pausing Dropbox is not enough." % path)


def _try(action, limit, windows, sleep=None, clock=None):
    """Run action, again with short waits for up to limit seconds while a file is held. Raises the last error."""
    windows = on_windows() if windows is None else windows
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    start, tries = clock(), 0
    while True:
        try:
            return action()
        except OSError as exc:
            waited = clock() - start
            if isinstance(exc, FileExistsError) or not windows or not held(exc) or waited >= limit:
                raise
        sleep(min(WAITS[min(tries, len(WAITS) - 1)], limit - waited))
        tries += 1


class _BrokeOff(Exception):
    """The write into the real file stopped part way. whole: what was there before is back, or the half file is gone."""

    def __init__(self, why, whole):
        super().__init__(str(why))
        self.why, self.whole = why, whole


_KEEP = set()      # temporary files that are the only whole copy left: nothing here deletes them


def _write_in_place(tmp, path, new):
    with open(tmp, "rb") as src, open(path, "xb" if new else "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)


def _write_or_put_back(tmp, path, new):
    """Write tmp over path. Opening a file empties it, so what it held is kept in memory until the new words are in."""
    before, fresh = None, new or not os.path.lexists(path)
    if not fresh and os.path.isfile(path) and os.path.getsize(path) <= KEEP_IN_MEMORY:
        with open(path, "rb") as f:
            before = f.read()
    with open(tmp, "rb") as src:
        dst = open(path, "xb" if new else "wb")
        try:
            with dst:
                shutil.copyfileobj(src, dst, 1 << 20)
        except OSError as exc:
            whole = False
            try:
                if fresh:
                    whole = remove_quietly(path)
                    if not whole:
                        with open(path, "wb"):      # nothing in it, so nobody takes half a file for a whole one
                            whole = True
                elif before is not None:
                    with open(path, "wb") as f:
                        f.write(before)
                    whole = True
            except OSError:
                pass
            raise _BrokeOff(exc, whole) from exc


def replace_file(tmp, path, new=False, limit=REPLACE_SECONDS, windows=None, rename=None, write=None, **clock):
    """Put the finished temporary file tmp in place of path. While one of them is held, tries again for limit seconds,
    then writes path directly from tmp. new=True never writes over a file that is there: it raises FileExistsError.
    Raises FileHeld with a plain message when nothing worked: path is then as it was, and tmp is gone. Only when path
    could not be put back is the new version kept beside it, and the message names it. Returns "renamed" or "written"."""
    windows = on_windows() if windows is None else windows
    rename = rename or (os.rename if new and os.name == "nt" else os.replace)
    fresh = not os.path.lexists(path)

    def action():
        if new and os.path.lexists(path):
            raise FileExistsError(errno.EEXIST, "there is a file with this name already", path)
        rename(tmp, path)

    try:
        _try(action, limit, windows, **clock)
        return "renamed"
    except OSError as exc:
        if isinstance(exc, FileExistsError) or not windows or not held(exc):
            raise
    try:
        (write or _write_or_put_back)(tmp, path, new)
    except FileExistsError:
        raise
    except _BrokeOff as exc:
        why = getattr(exc.why, "strerror", None) or str(exc.why)
        if exc.whole:
            remove_quietly(tmp)
            raise FileHeld("Moxley could not save %s: %s. %s Try again when that is solved."
                           % (path, why, "Nothing was saved." if fresh else "The file is as it was before.")) from exc
        at = "%s (whole copy)%s" % os.path.splitext(path)      # a name the daily clean-up does not take for a leftover
        try:
            _write_in_place(tmp, at, True)
            remove_quietly(tmp)
        except OSError:
            at = tmp
            _KEEP.add(os.path.abspath(tmp))
        raise FileHeld("Moxley could not finish saving %s: %s. That file is not whole now. The whole new version is in %s: "
                       "keep that one, and put it in place of the first." % (path, why, at)) from exc
    except OSError as exc:
        remove_quietly(tmp)
        raise FileHeld(held_message(path)) from exc
    remove_quietly(tmp)
    return "written"


def remove_quietly(path):
    """Delete a file or folder that does no harm if it stays. One try, never an error. True when it is gone. Of a folder
    with one held file in it, everything else goes."""
    if os.path.abspath(path) in _KEEP:
        return False
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)
    except OSError:
        pass
    return not os.path.lexists(path)


def remove_empty(path, limit=0.0, windows=None, **clock):
    """Delete a folder only when it is empty. One try, or tries for limit seconds; never an error. True when it is gone."""
    try:
        _try(lambda: os.rmdir(path), limit, windows, **clock)
    except OSError:
        pass
    return not os.path.lexists(path)


def remove_or_stop(path, limit=REMOVE_SECONDS, windows=None, remove=None, **clock):
    """Delete a file or folder whose old contents must not be read again. True when there was something to delete.
    Raises FileHeld with a plain message when it is still held after limit seconds."""
    if not os.path.lexists(path):
        return False
    remove = remove or (shutil.rmtree if os.path.isdir(path) and not os.path.islink(path) else os.remove)
    windows = on_windows() if windows is None else windows
    try:
        _try(lambda: remove(path), limit, windows, **clock)
    except FileNotFoundError:
        pass
    except OSError as exc:
        if windows and held(exc):
            raise FileHeld(held_message(path)) from exc
        raise
    return True


def remove_or_empty(path, limit=REMOVE_SECONDS, windows=None, remove=None, **clock):
    """remove_or_stop for a file whose readers all skip it when nothing is in it: still held after limit seconds, it is
    emptied in place. Returns "removed", "emptied", or "" when there was no file. Raises FileHeld when neither worked."""
    try:
        return "removed" if remove_or_stop(path, limit, windows, remove, **clock) else ""
    except FileHeld:
        try:
            with open(path, "r+b") as f:
                f.truncate(0)
        except OSError as exc:
            raise FileHeld(held_message(path)) from exc
        return "emptied"


def drop(path, limit=REMOVE_SECONDS, windows=None, remove=None, **clock):
    """Take away a paper that failed its check. It was made a moment ago, so a sync program is most likely sending it."""
    try:
        remove_or_empty(path, limit, windows, remove, **clock)
    except OSError:
        pass


def rename_retry(src, dst, limit=REMOVE_SECONDS, windows=None, rename=None, **clock):
    """Rename a file or folder, trying again while it is held. There is no second way: the last error is raised."""
    _try(lambda: (rename or os.rename)(src, dst), limit, windows, **clock)


# ------------------------------------------------------------------ a finished folder, put in its place

def _read(path):
    """The JSON object in a file; {} when it is not one, as after a write that was cut off. A file that cannot be opened raises."""
    with open(path, encoding="utf-8-sig") as f:
        try:
            got = json.load(f)
        except ValueError:
            return {}
    return got if isinstance(got, dict) else {}


def unfinished_mark(folder, last="job.json"):
    """What the mark says of a folder move_folder began to fill and did not finish, {} when the mark itself was cut off,
    and None for every other folder. The folder is unfinished while its last file, a JSON file, is not there or not whole."""
    mark = os.path.join(folder, UNFINISHED)
    if not os.path.isfile(mark):
        return None
    try:
        said = _read(mark)
        last = said.get("last") or last
        if said.get("finished") or (os.path.isfile(os.path.join(folder, last)) and _read(os.path.join(folder, last))):
            return None
    except OSError:
        return None if os.path.isfile(os.path.join(folder, last)) else {}
    return said


def is_unfinished(folder, last="job.json"):
    """True for a folder move_folder began to fill and did not finish."""
    return unfinished_mark(folder, last) is not None


def _files(folder):
    out = []
    for at, _dirs, names in os.walk(folder):
        out += [os.path.relpath(os.path.join(at, n), folder).replace(os.sep, "/") for n in names]
    return sorted(out)


def _same(a, b):
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as x, open(b, "rb") as y:
        while True:
            p, q = x.read(1 << 20), y.read(1 << 20)
            if p != q:
                return False
            if not p:
                return True


def _print_of(path):
    """A file's size and the fingerprint of everything in it."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return [os.path.getsize(path), h.hexdigest()]


def _starts(path, whole):
    """True when path holds the beginning of the file whole, or all of it: a copy that was cut off."""
    with open(path, "rb") as a, open(whole, "rb") as b:
        while True:
            p = a.read(1 << 20)
            if p != b.read(len(p) or 1)[:len(p)]:
                return False
            if not p:
                return True


def _set_aside(path, limit, windows, **clock):
    """Move a file to a superseded folder beside it, under a name that is free there."""
    folder, name = os.path.join(os.path.dirname(path), "superseded"), os.path.basename(path)
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(name)
    to, n = os.path.join(folder, name), 2
    while os.path.lexists(to):
        to, n = os.path.join(folder, "%s (%d)%s" % (stem, n, ext)), n + 1
    try:
        _try(lambda: os.rename(path, to), limit, windows, **clock)
    except OSError as exc:
        if windows and held(exc):
            raise FileHeld(held_message(path)) from exc
        raise


def move_folder(tmp, dest, last="job.json", about="", same=None, keep=(), limit=REMOVE_SECONDS, windows=None, rename=None, **clock):
    """Give the finished folder tmp its real place, dest. dest is not there yet, or is_unfinished(dest).

    The rename is tried again while a file in tmp is held. When it stays refused, dest is made and filled by copying:
    first a mark that says it is unfinished and names every file to come, then the files, and the file named last at
    the end, so a copy that stops half way is never taken for a whole one. Calling this again finishes it.

    about says what the folder is of, such as its address, and same(a, b) whether two of them are the same: a folder
    begun about something else is not finished with these files. The person may have worked in the unfinished folder, so
    a file there is written over or deleted only when it is proven to be the first try's copy, whole or cut off. Any
    other file under one of those names is set aside in a superseded folder beside it, or stays when keep names it. A
    file the mark does not name is never touched. Returns "moved" or "copied"."""
    windows = on_windows() if windows is None else windows
    said = unfinished_mark(dest, last)
    began = said is not None
    if os.path.lexists(dest) and not began:
        raise FileExistsError(errno.EEXIST, "there is a folder with this name already", dest)
    if not began:
        try:
            _try(lambda: (rename or os.rename)(tmp, dest), limit, windows, **clock)
            return "moved"
        except OSError as exc:
            if isinstance(exc, FileExistsError) or not windows or not held(exc):
                raise
        os.mkdir(dest)
    said = said or {}
    # A mark cut off while it was first written has no file beside it. With files there, nobody can say whose they are.
    if began and (not (same or str.__eq__)(str(said.get("about", about)), about) or (not said and _files(dest) != [UNFINISHED])):
        raise FileExistsError(errno.EEXIST, "this unfinished folder cannot be finished with these files", dest)

    def at(root, name):
        return os.path.join(root, *name.split("/"))

    names, prints = _files(tmp), said.get("files")
    new = {n.lower(): n for n in names}      # a.PDF and A.pdf are one file to Windows and to a Mac
    first = {n: v for n, v in (prints if isinstance(prints, dict) else {}).items() if not os.path.isabs(n) and ".." not in n.split("/")}
    known = {n.lower() for n in first}
    for n in names:
        if n.lower() not in known and os.path.lexists(at(dest, n)) and not _same(at(tmp, n), at(dest, n)):
            raise FileExistsError(errno.EEXIST, "a file that is not Moxley's has this name already", at(dest, n))
    stays = set()
    for n, was in first.items():
        there, wanted = at(dest, n), new.get(n.lower())
        if not os.path.isfile(there) or wanted == last:
            continue
        copied = _print_of(there) == was or (wanted and _starts(there, at(tmp, wanted)))
        if copied and not wanted:
            remove_or_stop(there, limit, windows, **clock)
        elif not copied and wanted in keep:
            stays.add(wanted)
        elif not copied:
            _set_aside(there, limit, windows, **clock)
    mark = os.path.join(dest, UNFINISHED)
    with open(mark, "w", encoding="utf-8") as f:
        json.dump({"what": "Moxley was still making this project. Make the same project again and it is finished.",
                   "about": about, "files": {n: _print_of(at(tmp, n)) for n in names}}, f)
    for d, dirs, _names in os.walk(tmp):
        for x in dirs:
            os.makedirs(os.path.join(dest, os.path.relpath(os.path.join(d, x), tmp)), exist_ok=True)
    for n in [x for x in names if x != last and x not in stays] + [x for x in names if x == last]:
        a, b = at(tmp, n), at(dest, n)
        try:
            _write_in_place(a, b, False)
            whole = _same(a, b)
        except OSError as exc:
            if not held(exc):
                raise
            raise FileHeld(held_message(b)) from exc
        if not whole:
            raise FileHeld(held_message(b))
    try:
        remove_or_stop(mark, min(limit, 2.0), windows, **clock)
    except OSError:
        try:      # held, so it stays a while: it must not say the project is unfinished
            with open(mark, "w", encoding="utf-8") as f:
                json.dump({"what": "Moxley finished this project. This file is not needed any more.", "finished": True}, f)
        except OSError:
            pass      # job.json is whole, so no step of Moxley's takes the folder for an unfinished one
    remove_quietly(tmp)
    return "copied"
