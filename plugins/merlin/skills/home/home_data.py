#!/usr/bin/env python3
"""home_data.py: everything the Merlin home page shows, read from one business folder.

    python3 -I -B home_data.py "<business folder>" [--addons FILE] [--pretty]

Prints one JSON document on stdout and exits 0. Exits 2 on a usage error. It never writes
anything, anywhere: no file, no cache, no bytecode (the task engine is loaded with bytecode
switched off). Python 3.8 or later, standard library only. PyYAML is used when it imports,
and a narrow line reader stands in when it does not.

As a module (the home server imports it):

    import home_data
    data = home_data.read_home("<business folder>", addons_file=None, now=None)

`read_home` returns the dict described below and never raises for anything it finds on disk:
a source that is missing, empty or unreadable gives a null field, an empty list or a zero
count. Nothing is made up and no field is pulled out of free text: saved text is passed
through as it was saved.

Every home path comes from os.path.expanduser("~") at call time, so a HOME override works
and the server can import this once.

Folder layouts, by the same rules as setup.py, the start-up hook and the task engine:
  - HQ layout: one child of the business folder carries `kind: merlin-hq` in its
    manifest.yaml. Merlin's files sit in that HQ: context/ABOUT-ME/, context/memory/,
    live/TASKS.md. The folder given may also be the HQ itself.
  - Older flat layout: manifest.yaml without the marker sits in the business folder, with
    ABOUT-ME/, memory/ and TASKS.md beside it.
  - none: no manifest at all (not set up). ambiguous: two HQ folders; nothing is read.

The business name is `name:` in the manifest. The starter value `My Business` counts as no
name, and the folder's own name is used instead (name_source "folder").

Tasks are found through the task engine's own registry reader (tasklists.py), handed the
HQ manifest directly so it never walks up to another folder's registry. In the single-list
mode (`pre-cut`) that is the one list in the HQ; with per-folder lists (`active`) it is each
folder row's own TASKS.md. A manifest with no `task_lists:` block (an older flat install),
or an engine that cannot be loaded, falls back to the layout's one TASKS.md. A registry that
is present and will not parse gives no lists and sets `error`. An open task belongs to a
project by its `[Tag]`: the project's name (any case), or a tag the registry routes to a
folder of that name. An untagged line in a folder's own list belongs to that folder. Every
other open task counts only in `untracked_open`.

CONTINUITY.md is read by its level-two headings, in any case: the first sentence of the
first line under a heading starting "Current state", the first paragraph under a heading
naming "next move" or "first move", and up to 5 list items (else `###` headings) under a
heading naming "decision". A missing heading gives null. Text keeps its markdown as saved.
The updated date is the newest `Last updated:` date in the file, else its saved time.

Files are counted under outputs/, knowledge/meetings/ and updates/, hidden ones skipped. Past
5,000 files `truncated` is true, `count` is a floor and `newest` covers only the files walked.

Construction projects are folders holding job.json, found by a file check: the business
folder's subfolders down to 3 levels (a job.json at <business>/a/b/c/job.json is the deepest
found), hidden folders, links and the HQ skipped, no search inside a folder already found,
at most 200, inside a time limit. A folder named starter-kits, starter-kit, starter kits or
starter kit (any case) is never searched: it holds copies of jobs, not live ones. A folder
whose name starts with an underscore (_Archive, _old) is never searched, the same as in the
construction add-on's own list. A folder that holds its own Merlin HQ is another business,
such as one shared into this folder, and is never searched either. Two found
folders are the same job when their job.json give the same job_name (else the folder name)
and the same address, compared without case and with runs of spaces made one. That job is
listed once: the folder that is a listed project, else the one fewest levels down, else the
first by path. The others go in its `copies`, as folders relative to the business folder. A
folder whose job.json will not read is never merged. They are reported apart from `projects`,
each flagged whether it is also a listed project.

The JSON document (dates are YYYY-MM-DD, times are local YYYY-MM-DDTHH:MM:SS):

{
  "schema": 1,
  "today": date, "generated_at": time,
  "business": {"folder", "name", "name_source": "manifest" | "folder",
               "layout": "hq" | "flat" | "none" | "ambiguous",
               "hq": path or null, "manifest": path or null, "ambiguous": [paths]},
  "projects": [{
      "id": page id (below), "name", "path", "exists": bool, "has_job_json": bool,
      "shown": the name to show a person, only different from "name" for a starter project
               ("Chief of Staff" for ChiefOfStaff). Links, paths and task tags keep "name",
      "starter": bool, one of the starter projects setup makes (starter_names.py). They do not
                 count as regular projects when the page chooses its opening page,
      "makes_projects": bool, the starter project new projects are made from (Chief of Staff),
      "label": "design" or null (the manifest entry's `label:` line; any other value is null),
      "home_tab": add-on id or null (the manifest entry's `home:` line, else the tab a starter
                  project has of its own: marketing for a project named Marketing, while that
                  add-on is activated; the page shows a button to that add-on's tab when the
                  add-on has one),
      "brief": null or {"file": "brief.md", "purpose", "does", "not_for", "rule"}: each the first
               line of that part of brief.md, or null when it is empty or "not decided yet",
      "continuity": null or {
          "file": "CONTINUITY.md", "saved": time,
          "status": first sentence of the current-state section, or null,
          "next_move": first paragraph of the best-next-move section, or null,
          "decisions": [up to 5 items of a section whose heading names decisions],
          "updated": {"date", "source": "date-line" | "saved-time"}},
      "tasks": {"open": n, "p1": n, "lines": [{"id", "priority", "status", "section",
                                               "date", "title", "list"}]},
      "files": {"outputs" | "meetings" | "updates":
                {"folder", "exists", "count", "truncated", "newest": [{"name", "path", "saved"}]}}
  }],
  "construction_projects": {"items": [{"id", "name", "path", "in_projects", "job": {"name",
                            "address", "stage"} or null, "copies": [relative folders],
                            "continuity", "tasks", "files"}],
                            "count", "truncated", "timed_out", "limit", "depth"},
      each item's "continuity", "tasks" and "files" have the same shape as a project's, so
      the page can show the folder as a plain project card; its tasks are the open lines
      tagged with the folder's name (they still count in "untracked_open")
  "tasks": {"source": "registry" | "single-list" | "none", "state", "lists": [paths],
            "open": n, "p1": n, "untracked_open": n, "error": text or null},
  "about_me": {"folder", "about_me", "voice", "email_signature", "email_template"},
      each a saved file: null, or {"file", "path", "text", "saved", "fill_in": count of
      "[FILL IN]"}; voice adds "samples" (dated headings), the template adds "is_starter"
  "businesses": {"folder", "count", "saved", "items": [{"name", "saved", "files":
                 [{"file", "text", "saved"}]}]},
  "plugins": {"installed": [{"name", "version", "numbers", "enabled", "scopes"}],
              "merlin": {"version", "numbers", "source": "plugin" | "installed"} or null},
  "addons": [{"id", "name", "label", "icon", "plugin", "marker", "product_page", "sample",
              "samples": [{"id", "label", "file"}], "sample_pages",
              "state": "activated" | "bought-not-installed" | "not-activated",
              "installed": bool, "enabled": bool, "in_catalog": bool, "version", "numbers"}],
  "addons_file": {"path", "found": bool},
  "home_pages": {<add-on id>: {"file": the page file's own name,
                               "project": the "id" of the project holding it, or null}},
  "own_pages": {<add-on id>: {"entry": the id of the `show: own` entry, "file": the page file's
                              own name, "project": the "id" of the project holding it, or null}},
  "linked": [{"id": 12 hex characters, "name", "via": text or null, "show": "shared",
              "modules": {<add-on id>: {"file": the page file's own name}},
              "field_app": [{"n": its number in the entry, "name"}]}],
  "install": {"business_folder", "merlin_files", "project_count",
              "construction_project_count"}
}

A page from the business folder: the HQ manifest may hold a top-level block

    home_pages:
      marketing: Social Media/dashboard/marketing-dashboard.html

Each key is an add-on id from the add-on list, each value the path of one .html file, relative
to the business folder (not to the HQ folder), with / or \\ between its parts. It is read with
PyYAML when it imports, else by a line reader that takes the block form shown (and `{}`), each
value up to a trailing `# comment`, quotes removed. A line counts only when the file passes
every check of home_page_file: a relative path (not absolute, no drive letter, no leading
separator); no part of it, as written or as its real path below the real business folder, a
dot file or dot folder, CLAUDE.md in any case, or a name ending in a dot or a space; inside the
real business folder once links are followed; a regular file; a name ending in .html in any
case, both as written and as its real name, with no ":" or "\\"; at most PAGE_LIMIT bytes. Anything else is no page for that add-on,
silently, as is a key that is not an add-on id. "home_pages" holds only the lines that count,
and never a path: the page names the file only by its add-on id, and the server finds the file
again on every request with home_page_path (the manifest read fresh, every check run again). Its
"project" is the project of the `projects:` list whose folder holds the file, the deepest one
when they nest.

Folders shared with this person: the only reading outside the business folder (and the
home folder's own Claude files above). The HQ manifest may hold a top-level block

    linked_folders:
      - name: Client
        show: shared
        via: Client shared folder
        folder: "~/Shared/Client/MARKETING"
        pages:
          marketing: client-marketing-dashboard.html
        field_app:
          - name: Main Street
            url: "https://fieldapp.praxisatwork.com/#/p/<project id>"

read with PyYAML when it imports, else by a small line reader for exactly this block form
(fallback_linked_folders). At most 20 entries and 20 field app links per entry. An entry counts
only when: `name` is one line of 1 to 40 characters; `show` is "shared" or "own" (any other
value is ignored); `folder` is an absolute path (a leading ~ is allowed) of a folder that exists now, both
as written and as its real path not a filesystem or drive root, not the home folder itself and
not a folder holding the home folder or the business folder. The named folder may sit below a
dot folder (Google Drive keeps a shared folder under .shortcut-targets-by-id and links it into
My Drive). A missing folder drops the whole entry, its field app links too: that is how an
unshared folder leaves the home. A link that leads nowhere counts as missing, including the link
with an empty target Google Drive leaves behind (measured 2026-12-02), which realpath alone would
read as the folder holding the link. `via` (optional, 1 to 40 characters) names what the folder is
shared through. A `pages` line counts when its key is an add-on id and its file passes every
check of a home_pages file, relative to the named folder instead of the business folder: no
dot part below the named folder, no link leading out of it, a regular .html file of at most
PAGE_LIMIT bytes. A `field_app` row counts when its name is 1 to 40 characters and its address
is an https://fieldapp.praxisatwork.com/ address with no user and no port. "linked" carries no
folder and no address: the server finds both again on every request (linked_checked).
An entry with `show: own` is this person's own folder, kept outside the business folder (or
inside it): its add-on pages are their own tabs, listed in "own_pages", and the entry never
appears in "linked" (Shared with you). For each add-on the first own entry naming a page wins,
and wins over a `home_pages` line for that add-on, which then leaves "home_pages". A home that
predates `show: own` skips such an entry whole, so writing one never breaks an older home.
On Windows read_page_file cannot open without following a link and skips the same-file check,
as it already does for a home_pages file: an accepted risk, since the page is still served
sandboxed to this computer only.

Add-on states: activated when the plugin's full installed name is in
~/.claude/plugins/installed_plugins.json and not switched off (`enabledPlugins` false) in
~/.claude/settings.json, or switched off there and switched on (`enabledPlugins` true) in the
.claude/settings.json of a listed project folder: an add-on kept to one project still counts as
activated. Bought but not installed when it is not installed and
~/.praxis/catalog.json names it. Everything else is not activated. Several entries for one
plugin, and versions with a suffix such as 1.3.1-<commit>, are read by their three leading
numbers and the highest wins. catalog.json is read only if it exists, never fetched. Shapes
read: a list of names, or an object whose "plugins" (or "names") is a list of names or of
objects with a "name"; a name matches with or without its "@marketplace" part.

The add-on list comes from a JSON file, default addons/addons.json beside this script: a
list, or {"addons": [...]}, of objects with id, name, label, icon, plugin, marker,
product_page, sample, samples and sample_pages (the page names a sample moves through by
itself, or null). "samples" is an add-on's list of sample businesses, each {"id", "label",
"file"}: kept only when the id is 1 to 32 letters, digits, "-" or "_" (it goes into the page's
address after a "/"), the label a non-empty string and the file a string; a repeated id is
dropped. An add-on with no such list gets []. A missing file means no add-ons are known.

Page ids: every project and construction item carries "id", the first 12 hex characters of
the SHA-1 of its real path as UTF-8 (page_id below). The page names a folder only by this id
(the open-folder action), and the server finds the path by reading the data again, so a page
never hands the server a path.
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import time
import unicodedata
from urllib.parse import urlsplit

SCHEMA = 1
JOB_SCAN_DEPTH = 3
JOB_SCAN_LIMIT = 200
JOB_SCAN_SECONDS = 2.0
STARTER_KIT_DIRS = frozenset(('starter-kits', 'starter-kit', 'starter kits', 'starter kit'))
WALK_LIMIT = 5000
NEWEST = 5
DECISIONS = 5
TASK_LINES = 200
STARTER_NAME = 'My Business'
ABOUT_ME_FILES = (('about_me', 'about-me.md'), ('voice', 'voice.md'),
                  ('email_signature', 'email-signature.md'), ('email_template', 'email-template.html'))
FILE_FOLDERS = (('outputs', ('outputs',)), ('meetings', ('knowledge', 'meetings')), ('updates', ('updates',)))
HQ_MARKER_RE = re.compile(br'^kind:\s*["\']?merlin-hq["\']?\s*(#.*)?$')
DATE_RE = re.compile(r'(\d{4}-\d{2}-\d{2})')
LAST_UPDATED_RE = re.compile(r'Last updated:?\**:?\s*\**\s*(\d{4}-\d{2}-\d{2})', re.I)
DATED_HEADING_RE = re.compile(r'^#{2,3}\s+.*\d{4}-\d{2}-\d{2}')


# ------------------------------------------------------------------ where things are

def _home(*parts):
    return os.path.join(os.path.expanduser('~'), *parts)


def _here_parts():
    return os.path.abspath(__file__).split(os.sep)


def plugin_root():
    """The plugin folder: this file sits at <plugin>/skills/home/home_data.py."""
    parts = _here_parts()
    return os.sep.join(parts[:-3]) or os.sep


_STARTERS = {}


def starters():
    """starter_names.py, the one list of starter project names, loaded by its path once. With the
    file missing no project is a starter and every name shows as written."""
    if 'mod' not in _STARTERS:
        path = os.path.join(plugin_root(), 'skills', 'project-setup', 'scripts', 'starter_names.py')
        try:
            spec = importlib.util.spec_from_file_location('merlin_starter_names', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except (OSError, ImportError):
            mod = None
        _STARTERS['mod'] = mod
    return _STARTERS['mod']


def is_starter(name):
    """True when NAME is exactly one of the starter projects' names."""
    mod = starters()
    return bool(mod) and name in mod.NAMES


def shown_name(name):
    """The name a person reads for project NAME: its own, but for a starter project with another."""
    mod = starters()
    return mod.SHOWN.get(name, name) if mod else name


def default_addons_file():
    return os.sep.join(_here_parts()[:-1] + ['addons', 'addons.json'])


def _real(p):
    try:
        return os.path.realpath(os.path.abspath(os.path.expanduser(p)))
    except (OSError, ValueError):
        return os.path.abspath(p)


def has_hq_marker(manifest):
    try:
        with open(manifest, 'rb') as f:
            data = f.read()
    except (OSError, ValueError):
        return False
    for line in data.split(b'\n'):
        if line.endswith(b'\r'):
            line = line[:-1]
        if HQ_MARKER_RE.match(line):
            return True
    return False


def find_layout(d):
    """(layout, business, hq, ambiguous) for folder D, by the rules in setup.py find_hq."""
    own = os.path.join(d, 'manifest.yaml')
    if os.path.isfile(own) and has_hq_marker(own):
        return 'hq', os.path.split(d)[0], d, []
    try:
        names = sorted(os.listdir(d))
    except OSError:
        names = []
    hqs = []
    for n in names:
        if n.startswith('.'):
            continue
        c = os.path.join(d, n)
        m = os.path.join(c, 'manifest.yaml')
        if os.path.isdir(c) and os.path.isfile(m) and has_hq_marker(m):
            hqs.append(c)
    if len(hqs) > 1:
        return 'ambiguous', d, None, hqs
    if hqs:
        return 'hq', d, hqs[0], []
    if os.path.isfile(own):
        return 'flat', d, d, []
    return 'none', d, None, []


def data_paths(layout, hq):
    if layout == 'hq':
        return {'manifest': os.path.join(hq, 'manifest.yaml'),
                'about_me': os.path.join(hq, 'context', 'ABOUT-ME'),
                'memory': os.path.join(hq, 'context', 'memory'),
                'task_list': os.path.join(hq, 'live', 'TASKS.md')}
    if layout == 'flat':
        return {'manifest': os.path.join(hq, 'manifest.yaml'),
                'about_me': os.path.join(hq, 'ABOUT-ME'),
                'memory': os.path.join(hq, 'memory'),
                'task_list': os.path.join(hq, 'TASKS.md')}
    return {'manifest': None, 'about_me': None, 'memory': None, 'task_list': None}


# ------------------------------------------------------------------ small readers

def _read_text(path, limit=4 * 1024 * 1024):
    try:
        with open(path, 'rb') as f:
            raw = f.read(limit)
    except (OSError, ValueError):
        return None
    return raw.decode('utf-8', errors='replace')


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except (OSError, ValueError):
        return None


def _iso_time(ts):
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%dT%H:%M:%S')


def _iso_date(ts):
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d')


def page_id(path):
    """The id the page uses for a project folder: 12 hex characters of the SHA-1 of its real path."""
    return hashlib.sha1(_real(path).encode('utf-8', 'surrogateescape')).hexdigest()[:12]


def _read_json(path, limit=None):
    """The parsed file, or None when it cannot be read or parsed. A file nested too deep to parse
    (RecursionError) or too big for memory counts as unreadable, never as a failure of the page.
    With LIMIT, a file of more than LIMIT bytes is not read at all."""
    try:
        if limit is not None and os.path.getsize(path) > limit:
            return None
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError, MemoryError):
        return None


CATALOG_LIMIT = 1024 * 1024   # bytes: the account's list of paid tools is a few hundred


def _unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in '"\'':
        return s[1:-1]
    return s


def _strip_comment(s):
    """S without a trailing `# comment`, leaving a `#` inside quotes alone."""
    quote = None
    for i, ch in enumerate(s):
        if quote:
            if ch == quote:
                quote = None
        elif ch in '"\'':
            quote = ch
        elif ch == '#' and (i == 0 or s[i - 1] in ' \t'):
            return s[:i].rstrip()
    return s.rstrip()


# ------------------------------------------------------------------ manifest

def _yaml_load(text):
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        import yaml  # noqa
    except ImportError:
        return None
    finally:
        sys.dont_write_bytecode = saved
    try:
        data = yaml.safe_load(text)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def fallback_name(text):
    """The top-level `name:` of a manifest, read line by line, or None."""
    for line in text.split('\n'):
        m = re.match(r'^name:[ \t]*(.*?)[ \t]*\r?$', line)
        if m:
            v = _unquote(_strip_comment(m.group(1)))
            return v or None
    return None


def fallback_projects(text):
    """[(name, path)] from a top-level `projects:` list, read line by line.

    Reads `projects: []`, and entries written as `- name: X` with their own keys on the
    following lines, or as a bare `- X`. Only the keys `name` and `path` at the entry's own
    indent are kept; nested lists and maps inside an entry are skipped.
    """
    lines = text.split('\n')
    start = None
    for i, raw in enumerate(lines):
        m = re.match(r'^projects:[ \t]*(.*?)[ \t]*\r?$', raw)
        if m:
            rest = _strip_comment(m.group(1))
            if rest.startswith('[') and rest.endswith(']'):
                inner = rest[1:-1].strip()
                return [(_unquote(x), None) for x in inner.split(',') if _unquote(x)] if inner else []
            start = i + 1
            break
    if start is None:
        return []
    out = []
    item_indent = None
    key_indent = None
    cur = None
    for raw in lines[start:]:
        line = raw.rstrip('\r')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        indent = len(line) - len(line.lstrip(' \t'))
        if indent == 0 and not line.startswith('-'):
            break
        body = line.strip()
        if body.startswith('- ') or body == '-':
            if item_indent is None:
                item_indent = indent
            if indent == item_indent:
                if cur is not None:
                    out.append(cur)
                cur = {}
                after = body[1:]
                rest = _strip_comment(after.strip())
                key_indent = indent + 1 + len(after) - len(after.lstrip(' \t'))
                if rest:
                    k, sep, v = rest.partition(':')
                    if sep and re.match(r'^[A-Za-z_][\w-]*$', k.strip()):
                        if k.strip() in ('name', 'path') and _unquote(_strip_comment(v)):
                            cur[k.strip()] = _unquote(_strip_comment(v))
                    else:
                        cur['name'] = _unquote(rest)
                continue
        if cur is None or item_indent is None or indent <= item_indent:
            if item_indent is not None and indent < item_indent:
                break
            continue
        if indent != key_indent:
            continue
        k, sep, v = _strip_comment(body).partition(':')
        if sep and k.strip() in ('name', 'path') and _unquote(v):
            cur[k.strip()] = _unquote(v)
    if cur is not None:
        out.append(cur)
    return [(c.get('name'), c.get('path')) for c in out if c.get('name')]


def read_manifest(path):
    """(name, [(project name, project path or None)], text) from a manifest file."""
    text = _read_text(path) if path else None
    if text is None:
        return None, [], None
    data = _yaml_load(text)
    if data is not None:
        name = data.get('name')
        name = str(name).strip() if name is not None and str(name).strip() else None
        projects = []
        for row in data.get('projects') or []:
            if isinstance(row, dict) and row.get('name') is not None and str(row.get('name')).strip():
                p = row.get('path')
                projects.append((str(row['name']).strip(), str(p).strip() if p is not None else None))
            elif isinstance(row, str) and row.strip():
                projects.append((row.strip(), None))
        return name, projects, text
    return fallback_name(text), fallback_projects(text), text


LABELS = ('design',)   # the only project labels the home shows


def project_fields(text, key):
    """{project name: value} from the manifest's `projects:` entries that carry a KEY line,
    the value stripped and lower-cased, empty values left out. Read with PyYAML when it is
    there, else line by line."""
    if not text:
        return {}
    out = {}
    data = _yaml_load(text)
    if data is not None:
        rows = data.get('projects')
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get('name') is not None:
                val = str(row.get(key) or '').strip().lower()
                if val:
                    out.setdefault(str(row['name']).strip(), val)
        return out
    lines = text.split('\n')
    start = next((i + 1 for i, raw in enumerate(lines) if re.match(r'^projects:[ \t]*(#.*)?\r?$', raw)), None)
    if start is None:
        return {}
    cur = None
    for raw in lines[start:]:
        line = raw.rstrip('\r')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if not line[:1].isspace() and not line.startswith('-'):
            break
        body = _strip_comment(line.strip())
        if body.startswith('- ') or body == '-':
            cur = {}
            body = body[1:].strip()
            if body and ':' not in body:
                cur['name'] = _unquote(body)
                continue
        if cur is None:
            continue
        k, sep, v = body.partition(':')
        if sep and k.strip() in ('name', key):
            cur[k.strip()] = _unquote(_strip_comment(v))
            val = cur.get(key, '').strip().lower()
            if cur.get('name') and val:
                out.setdefault(cur['name'], val)
    return out


def project_labels(text):
    """{project name: label} from the manifest's `projects:` entries that carry a `label:` line
    with a known value (LABELS)."""
    return dict((k, v) for k, v in project_fields(text, 'label').items() if v in LABELS)


def project_home_tabs(text):
    """{project name: add-on id} from the manifest's `projects:` entries that carry a `home:`
    line, for example `home: training`. Whether the id names a known add-on is the caller's
    check. The Merlin home opens on that add-on's tab for a chat in that project's folder."""
    return dict((k, v) for k, v in project_fields(text, 'home').items() if PAGE_KEY_RE.match(v))


def home_tabs_with_starters(text, names, states):
    """project_home_tabs, plus the tab a starter project has of its own: a listed project named
    exactly Marketing, with no `home:` line, has the marketing add-on's id while that add-on's
    state in STATES (addon_states) is activated. Any `home:` line of its own wins."""
    tabs = project_home_tabs(text)
    mod = starters()
    if not mod:
        return tabs
    said = project_fields(text, 'home')
    on = set(a.get('id') for a in states if a.get('state') == 'activated')
    for name, tab in mod.HOME_TABS.items():
        if name in names and name not in said and tab in on:
            tabs[name] = tab
    return tabs


# ------------------------------------------------------------------ a page from the business folder

PAGE_LIMIT = 1024 * 1024   # bytes: the most a page from the business folder may hold
PAGE_KEY_RE = re.compile(r'\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z')


def fallback_home_pages(text):
    """{key: value} from a top-level `home_pages:` block, read line by line."""
    lines = text.split('\n')
    start = None
    for i, raw in enumerate(lines):
        m = re.match(r'^home_pages:[ \t]*(.*?)[ \t]*\r?$', raw)
        if m:
            rest = _strip_comment(m.group(1))
            if rest:
                return {}  # `{}`, or a form this reader does not take
            start = i + 1
            break
    if start is None:
        return {}
    out = {}
    key_indent = None
    for raw in lines[start:]:
        line = raw.rstrip('\r')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        indent = len(line) - len(line.lstrip(' \t'))
        if indent == 0:
            break
        if key_indent is None:
            key_indent = indent
        if indent != key_indent:
            continue
        k, sep, v = line.strip().partition(':')
        k, v = _unquote(k), _unquote(_strip_comment(v))
        if sep and k and v and k not in out:
            out[k] = v
    return out


def read_home_pages(text):
    """{add-on id: path as written} from a manifest's text, strings only. When a key repeats, the
    line reader keeps the first line and PyYAML the last."""
    if text is None:
        return {}
    data = _yaml_load(text)
    if data is not None:
        block = data.get('home_pages')
        if not isinstance(block, dict):
            return {}
        return {k: v for k, v in block.items() if isinstance(k, str) and isinstance(v, str)}
    return fallback_home_pages(text)


def _part_ok(p):
    return bool(p) and not p.startswith('.') and not p.endswith('.') and not p.endswith(' ') \
        and p.lower() != 'claude.md'


def home_page_file(business, value):
    """The real path of the page file VALUE names, relative to the business folder, or None
    when it fails any check (see the top of this file)."""
    found = _page_file_stat(business, value)
    return found[0] if found else None


def _page_file_stat(business, value):
    """(real path, its stat) of the page file VALUE names, or None when it fails any check."""
    if not isinstance(value, str) or not value or '\x00' in value or not business:
        return None
    v = value.strip()
    if not v or v[0] in '/\\' or re.match(r'^[A-Za-z]:', v) or os.path.isabs(v):
        return None
    parts = v.replace('\\', '/').split('/')
    if not all(_part_ok(p) for p in parts) or not parts[-1].lower().endswith('.html'):
        return None
    try:
        root = os.path.realpath(os.path.abspath(business))
        target = os.path.realpath(os.path.join(root, *parts))
    except (OSError, ValueError):
        return None
    if not os.path.isdir(root) or not _inside(root, target) or os.path.normcase(root) == os.path.normcase(target):
        return None
    rel = os.path.relpath(target, root).replace('\\', '/').split('/')
    if not all(_part_ok(p) for p in rel):
        return None
    name = rel[-1]
    if not name.lower().endswith('.html') or ':' in name or '\\' in name:
        return None
    try:
        st = os.stat(target)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode) or st.st_size > PAGE_LIMIT:
        return None
    return target, st


def _page_files_stat(business, manifest, addon_ids):
    text = _read_text(manifest) if manifest else None
    out = {}
    for k, v in read_home_pages(text).items():
        if k in addon_ids and PAGE_KEY_RE.match(k):
            found = _page_file_stat(business, v)
            if found:
                out[k] = found
    return out


def home_page_files(business, manifest, addon_ids):
    """{add-on id: real path} for every `home_pages` line of MANIFEST that counts."""
    return dict((k, v[0]) for k, v in _page_files_stat(business, manifest, addon_ids).items())


def home_page_checked(folder, addon_id, addons_file=None):
    """(real path, its stat) of the page the business folder's own manifest names for ADDON_ID,
    or None. Reads the manifest and the add-on list fresh and runs every check again; reads
    nothing else."""
    folder = _real(folder)
    layout, business, hq, _clash = find_layout(folder)
    dp = data_paths(layout, hq)
    rows, _found = read_addon_list(addons_file or default_addons_file())
    ids = set(r.get('id') for r in rows if isinstance(r.get('id'), str))
    return _page_files_stat(business, dp['manifest'], ids).get(addon_id)


def home_page_path(folder, addon_id, addons_file=None):
    """The real path alone of home_page_checked's answer, or None."""
    found = home_page_checked(folder, addon_id, addons_file=addons_file)
    return found[0] if found else None


def read_page_file(path, checked):
    """The bytes of the page file at PATH, or None. CHECKED is the stat home_page_checked took
    when the path passed every check. Between that check and this read a folder on the way
    could be swapped for a link that leads out, so the file is opened without following a link
    in its last part and without waiting on a pipe, and it must still be a regular file of at
    most PAGE_LIMIT bytes. Where the system names files by number (not on Windows, where the
    two stat calls may count differently), it must also be the very file that was checked."""
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) \
        | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOCTTY', 0)
    try:
        fd = os.open(path, flags)
    except (OSError, ValueError):
        return None
    try:
        with os.fdopen(fd, 'rb') as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > PAGE_LIMIT:
                return None
            if os.name != 'nt' and (st.st_dev, st.st_ino) != (checked.st_dev, checked.st_ino):
                return None
            body = fh.read(PAGE_LIMIT + 1)
    except (OSError, ValueError):
        return None
    return body if len(body) <= PAGE_LIMIT else None


# ------------------------------------------------------------------ folders shared with this person

LINKED_MAX = 20            # entries read from one manifest
LINKED_LINKS_MAX = 20      # field app links read from one entry
LINKED_NAME_MAX = 40       # characters in a name or a "via" text
# Where an entry may show; anything else is ignored. "shared": under Shared with you. "own": the
# entry's add-on pages are this person's own tabs (Marketing), never a Shared with you row.
LINKED_SHOWS = ('shared', 'own')
# Page keys a linked entry may name besides add-on ids, with the label its tab shows. Empty since
# 2026-12-06: the asset library became the Marketing dashboard's Assets tab, so a
# `library:` line a manifest still holds is ignored, with no error.
LINKED_EXTRA_PAGES = {}
# Never a page key: the photo route sits at /linked/<entry id>/media/.
LINKED_RESERVED = ('media',)
# Photos a linked entry's `media:` block lets its pages show: these types only, at most this big.
MEDIA_TYPES = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp',
               '.mp4': 'video/mp4'}
MEDIA_LIMIT = 64 * 1024 * 1024        # a photo
MEDIA_VIDEO_LIMIT = 60 * 1024 * 1024  # a video (.mp4): the page holds it whole, as a blob
MEDIA_VIDEO_TYPES = ('.mp4',)


def media_limit(name):
    """The most bytes a media file named NAME may hold: MEDIA_VIDEO_LIMIT for a video, else
    MEDIA_LIMIT."""
    return MEDIA_VIDEO_LIMIT if os.path.splitext(name)[1].lower() in MEDIA_VIDEO_TYPES else MEDIA_LIMIT
MEDIA_RULES_MAX = 20
FIELD_APP = 'https://fieldapp.praxisatwork.com/'
# Stored links hold either address: the field app moves to https://fieldapp.moxleyai.com/ and the older one keeps
# answering. The older one is in two parts because the rename script changes it wherever it stands whole.
FIELD_APP_HOSTS = ('fieldapp.' + 'praxisatwork' + '.com', 'fieldapp.moxleyai.com')
_MINI_KEY_RE = re.compile(r'''^("[^"]*"|'[^']*'|[A-Za-z_][\w-]*)[ \t]*:(?:[ \t]+(.*))?$''')


def _mini_scalar(v):
    v = _strip_comment(v).strip()
    if v == '[]':
        return []
    if v == '{}':
        return {}
    return _unquote(v)


def _mini_block(rows, i, ind):
    """(value, next index) of the block of ROWS that starts at I with indent IND: a list when its
    first line starts with "- ", else a map. ROWS are (indent, text) pairs, comments and blank
    lines already gone."""
    if rows[i][1] == '-' or rows[i][1].startswith('- '):
        return _mini_list(rows, i, ind)
    return _mini_map(rows, i, ind)


def _mini_value(rows, i, ind, v):
    """The value of a key at indent IND whose text after the colon is V, and the next index."""
    if v:
        return _mini_scalar(v), i
    if i < len(rows) and rows[i][0] > ind:
        return _mini_block(rows, i, rows[i][0])
    if i < len(rows) and rows[i][0] == ind and (rows[i][1] == '-' or rows[i][1].startswith('- ')):
        return _mini_list(rows, i, ind)  # a list may sit at its key's own indent
    return None, i


def _mini_map(rows, i, ind):
    out = {}
    while i < len(rows) and rows[i][0] >= ind:
        if rows[i][0] > ind or rows[i][1] == '-' or rows[i][1].startswith('- '):
            if rows[i][0] == ind:
                break  # a list item at this indent ends the map
            i += 1     # a line deeper than this map's keys with no key above it: skipped
            continue
        m = _MINI_KEY_RE.match(rows[i][1])
        i += 1
        if not m:
            continue
        val, i = _mini_value(rows, i, ind, (m.group(2) or '').strip())
        key = _unquote(m.group(1))
        if key not in out:
            out[key] = val
    return out, i


def _mini_list(rows, i, ind):
    out = []
    while i < len(rows) and rows[i][0] == ind and (rows[i][1] == '-' or rows[i][1].startswith('- ')):
        rest = rows[i][1][1:]
        body = rest.strip()
        if not body or body.startswith('#'):
            i += 1
            if i < len(rows) and rows[i][0] > ind:
                val, i = _mini_block(rows, i, rows[i][0])
                out.append(val)
            else:
                out.append(None)
            continue
        inner = ind + 1 + len(rest) - len(rest.lstrip(' \t'))
        if _MINI_KEY_RE.match(body):
            # "- key: value" opens a map whose other keys sit at the indent of "key"
            rows[i] = (inner, body)
            val, i = _mini_map(rows, i, inner)
            out.append(val)
        else:
            out.append(_mini_scalar(body))
            i += 1
    return out, i


def fallback_linked_folders(text):
    """The top-level `linked_folders:` block, read line by line: a list of maps whose values are
    text, a map of text (`pages:`) or a list of maps of text (`field_app:`), in the block form
    YAML writes. Keys repeat first-wins. A form this reader does not take gives []."""
    lines = text.split('\n')
    start = None
    for i, raw in enumerate(lines):
        m = re.match(r'^linked_folders:[ \t]*(.*?)[ \t]*\r?$', raw)
        if m:
            if _strip_comment(m.group(1)):
                return []  # `[]`, or a flow form this reader does not take
            start = i + 1
            break
    if start is None:
        return []
    rows = []
    for raw in lines[start:start + 2000]:
        line = raw.rstrip('\r').replace('\t', '    ')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        indent = len(line) - len(line.lstrip(' '))
        if indent == 0 and not line.startswith('-'):
            break
        rows.append((indent, line.strip()))
    if not rows:
        return []
    val, _i = _mini_block(rows, 0, rows[0][0])
    return val if isinstance(val, list) else []


def read_linked_folders(text):
    """The `linked_folders:` list of a manifest's text, as written: a list of dicts."""
    if text is None:
        return []
    data = _yaml_load(text)
    if data is not None:
        block = data.get('linked_folders')
    else:
        block = fallback_linked_folders(text)
    return [e for e in block if isinstance(e, dict)][:LINKED_MAX] if isinstance(block, list) else []


def field_app_url_ok(url):
    """True only for an https address on one of FIELD_APP_HOSTS: no user info, no port."""
    if not isinstance(url, str) or not url.startswith(tuple('https://%s/' % h for h in FIELD_APP_HOSTS)) or len(url) > 2000:
        return False
    if any(ord(c) < 33 or ord(c) == 127 or c in '"<>\\`' for c in url):
        return False
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return False
    return (u.scheme == 'https' and u.netloc in FIELD_APP_HOSTS and u.hostname == u.netloc
            and port is None and u.username is None and u.password is None)


def _short_text(v):
    """V as a one-line name of at most LINKED_NAME_MAX characters, or None."""
    if not isinstance(v, str):
        return None
    v = re.sub(r'\s+', ' ', v).strip()
    if not v or len(v) > LINKED_NAME_MAX or any(ord(c) < 32 or ord(c) == 127 for c in v):
        return None
    return v


def linked_folder_refused(folder, business, home, pathmod=os.path):
    """True when FOLDER may never be a linked folder: not absolute, a root or drive root, the
    person's home folder itself, or a folder holding the home folder or the business folder.
    All three are compared as given (pass real paths). PATHMOD is os.path, or ntpath and
    posixpath in tests."""
    if not isinstance(folder, str) or not folder or '\x00' in folder or not pathmod.isabs(folder):
        return True
    f = pathmod.normcase(pathmod.normpath(folder))
    drive, tail = pathmod.splitdrive(f)
    if tail in ('', pathmod.sep, '/', '\\') or pathmod.dirname(f) == f:
        return True
    for other in (home, business):
        if not other:
            continue
        o = pathmod.normcase(pathmod.normpath(other))
        try:
            if pathmod.commonpath([f, o]) == f:
                return True
        except ValueError:  # different drives
            pass
    return False


def linked_entry_id(name, folder):
    """12 hex characters naming one entry: the SHA-1 of its name and its folder as written."""
    return hashlib.sha1(('%s\n%s' % (name, folder)).encode('utf-8', 'surrogateescape')).hexdigest()[:12]


def linked_entries(business, manifest, addon_ids):
    """Every `linked_folders:` entry of MANIFEST that counts, checked now, in order:
    [{"id", "name", "via", "show", "folder": real path, "pages": {add-on id: (real path, stat)},
    "field_app": [(name, address)]}]. An entry counts when it has a name, a `show` this home
    knows, and a folder that exists and passes linked_folder_refused; a module counts when its
    key is an add-on id and its file passes every check of a home_pages file, relative to the
    folder. An entry whose folder is missing is dropped whole, its field app links with it."""
    text = _read_text(manifest) if manifest else None
    out, seen = [], set()
    biz = _real(business) if business else None
    home = _real(os.path.expanduser('~'))
    for e in read_linked_folders(text):
        name = _short_text(e.get('name'))
        show = e.get('show')
        folder = e.get('folder')
        if not name or show not in LINKED_SHOWS or not isinstance(folder, str) or not folder.strip():
            continue
        written = folder.strip()
        given = os.path.expanduser(written)
        if not os.path.isabs(given) or linked_folder_refused(os.path.normpath(given), biz, home):
            continue
        real = _real(given)
        # The folder must exist as written, links followed, and be the very folder its real path
        # names. Google Drive can leave an unshared or removed folder's shortcut as a link with an
        # EMPTY target, which realpath reads as the folder holding the link (My Drive): the
        # entry must drop then, not stay pointed at My Drive.
        try:
            same = os.path.isdir(given) and os.path.isdir(real) and os.path.samefile(given, real)
        except (OSError, ValueError):
            same = False
        if not same or linked_folder_refused(real, biz, home):
            continue
        eid = linked_entry_id(name, written)
        if eid in seen:
            continue
        seen.add(eid)
        pages = {}
        block = e.get('pages')
        if isinstance(block, dict):
            for k, v in block.items():
                if (isinstance(k, str) and (k in addon_ids or k in LINKED_EXTRA_PAGES)
                        and k not in LINKED_RESERVED and PAGE_KEY_RE.match(k) and k not in pages):
                    found = _page_file_stat(real, v)
                    if found:
                        pages[k] = found
        links = []
        for row in (e.get('field_app') or [])[:LINKED_LINKS_MAX] if isinstance(e.get('field_app'), list) else []:
            if isinstance(row, dict):
                lname, url = _short_text(row.get('name')), row.get('url')
                if lname and isinstance(url, str) and field_app_url_ok(url.strip()):
                    links.append((lname, url.strip()))
        out.append({'id': eid, 'name': name, 'via': _short_text(e.get('via')), 'show': show,
                    'folder': real, 'pages': pages, 'field_app': links,
                    'media': _media_block(e.get('media'), real, biz, home),
                    # the project on the manifest's list whose chats open on this entry's page
                    # (draft-previewer 2026-12-08); only read, never trusted as a path
                    'project': _short_text(e.get('project'))})
    return out


def _public_module(key, found):
    """What the page may know of one page of a linked entry: its file name, and for a page that is
    not an add-on's (LINKED_EXTRA_PAGES) the label of its tab."""
    m = {'file': os.path.basename(found[0])}
    if key in LINKED_EXTRA_PAGES:
        m['label'] = LINKED_EXTRA_PAGES[key]
    return m


# ------------------------------------------------------------------ photos of a linked entry
#
# An entry may hold a `media:` block naming the folder its pages' photos come from and which of
# its subfolders they may come from:
#
#     media:
#       root: "~/Drive/My Drive/CLIENT"      # the entry's own folder must lie inside it
#       allow:
#         - "MARKETING/"
#         - "SITE PHOTOS /"                  # a folder name may end in a space (not on Windows)
#       deny:
#         - "PRIVATE/"
#
# The root gets every check of an entry's `folder`, and the entry's folder must be the root or
# below it. Each rule is a folder path relative to the root, ending in "/", with no dot part,
# no "..", no ":" and no backslash; one bad rule drops the whole block, and a block with no
# allow rule serves nothing. A photo counts only when it is a .jpg, .jpeg, .png or .webp file of
# at most MEDIA_LIMIT bytes, or a .mp4 video of at most MEDIA_VIDEO_LIMIT bytes, below an allowed folder and below no denied one (a denied folder's
# names matched at the root or at any depth below it), both as asked for
# and as its real path once links are followed (allow compared exactly, deny compared without
# case, and a denied folder also matched by its identity on disk), and a regular file. The
# entry's own `folder` is not widened by any of this: page files are still read only from it.

def _media_part_ok(p):
    """One part of a photo path or a rule: like a page path part, except that a folder name may
    end in a space (a shared folder can be named that way), which Windows would drop, so not there."""
    if not isinstance(p, str) or not p or not p.strip() or p in ('.', '..'):
        return False
    if p.startswith('.') or p.endswith('.') or p.lower() == 'claude.md':
        return False
    if p.endswith(' ') and os.name == 'nt':
        return False
    return not any(ord(c) < 32 or ord(c) == 127 or c in '/\\:' for c in p)


def _media_rule(v):
    """A rule as a tuple of folder names, or None."""
    if not isinstance(v, str) or not v.endswith('/') or len(v) > 400:
        return None
    parts = v[:-1].split('/')
    return tuple(parts) if parts and all(_media_part_ok(p) for p in parts) else None


def _media_rules(block):
    if not isinstance(block, list) or len(block) > MEDIA_RULES_MAX:
        return None
    rules = [_media_rule(v) for v in block]
    return None if any(r is None for r in rules) else rules


def _media_block(m, folder, biz, home):
    """The checked `media:` block of one entry, {"root": real path, "allow": [rule], "deny":
    [rule]}, or None. FOLDER is the entry's real folder."""
    if not isinstance(m, dict) or not isinstance(m.get('root'), str) or not m['root'].strip():
        return None
    given = os.path.expanduser(m['root'].strip())
    if '\x00' in given or not os.path.isabs(given) or linked_folder_refused(os.path.normpath(given), biz, home):
        return None
    real = _real(given)
    try:
        same = os.path.isdir(given) and os.path.isdir(real) and os.path.samefile(given, real)
    except (OSError, ValueError):
        same = False
    if not same or linked_folder_refused(real, biz, home) or not _inside(real, folder):
        return None
    allow = _media_rules(m.get('allow'))
    deny = _media_rules(m.get('deny') if m.get('deny') is not None else [])
    if not allow or deny is None:
        return None
    return {'root': real, 'allow': allow, 'deny': deny}


def _fold(name):
    """NAME compared without case and without Unicode form: macOS keeps a name as the request
    spelled it, so "Café" composed and decomposed must match the same deny rule."""
    return unicodedata.normalize('NFC', name).casefold()


def _media_allowed(media, parts):
    """True when PARTS (a file below the root) sits below an allowed folder and no denied one."""
    t = tuple(parts)
    low = tuple(_fold(p) for p in t[:-1])   # the folders only
    for d in media['deny']:
        dl = tuple(_fold(p) for p in d)
        # at the root or at any depth: a copy such as thumbs/PRIVATE/ holds PRIVATE's pictures too
        if any(low[i:i + len(dl)] == dl for i in range(len(low) - len(dl) + 1)):
            return False
    return any(len(t) > len(a) and t[:len(a)] == a for a in media['allow'])


def _under_denied(media, target):
    """True when a folder on TARGET's way down from the root is a denied folder, by identity on
    disk. Walked down from the root through TARGET's own parts, never up."""
    denied = set()
    for d in media['deny']:
        try:
            st = os.stat(os.path.join(media['root'], *d))
        except (OSError, ValueError):
            continue
        denied.add((st.st_dev, st.st_ino))
    if not denied:
        return False
    rel = os.path.relpath(target, media['root']).replace('\\', '/').split('/')
    for i in range(1, len(rel)):   # each folder below the root, the file itself left out
        try:
            st = os.stat(os.path.join(media['root'], *rel[:i]))
        except (OSError, ValueError):
            return True
        if (st.st_dev, st.st_ino) in denied:
            return True
    return False


def media_file(media, parts):
    """(real path, its stat, its content type) of the photo PARTS names below MEDIA's root, or
    None when it fails any check (see above)."""
    if not isinstance(media, dict) or not isinstance(parts, (list, tuple)) or not parts:
        return None
    if not all(_media_part_ok(p) for p in parts):
        return None
    if os.path.splitext(parts[-1])[1].lower() not in MEDIA_TYPES or not _media_allowed(media, parts):
        return None
    root = media['root']
    try:
        target = os.path.realpath(os.path.join(root, *parts))
    except (OSError, ValueError):
        return None
    if not _inside(root, target) or os.path.normcase(root) == os.path.normcase(target):
        return None
    rel = os.path.relpath(target, root).replace('\\', '/').split('/')
    ext = os.path.splitext(rel[-1])[1].lower()
    if not all(_media_part_ok(p) for p in rel) or ext not in MEDIA_TYPES or not _media_allowed(media, rel):
        return None
    if _under_denied(media, target):
        return None
    try:
        st = os.stat(target)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode) or st.st_size > media_limit(rel[-1]):
        return None
    return target, st, MEDIA_TYPES[ext]


def open_media_file(path, checked):
    """An open binary file for the photo at PATH and its stat, or None. Opened once, without
    following a link in its last part and without waiting on a pipe; it must still be a regular
    file of at most media_limit(PATH) bytes and, where the system names files by number, the very file
    media_file checked. The caller reads it in pieces and closes it."""
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) \
        | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOCTTY', 0)
    try:
        fd = os.open(path, flags)
    except (OSError, ValueError):
        return None
    try:
        fh = os.fdopen(fd, 'rb')
    except (OSError, ValueError):
        os.close(fd)
        return None
    try:
        st = os.fstat(fh.fileno())
        ok = stat.S_ISREG(st.st_mode) and st.st_size <= media_limit(path)
        if ok and os.name != 'nt':
            ok = (st.st_dev, st.st_ino) == (checked.st_dev, checked.st_ino)
    except (OSError, ValueError):
        ok = False
    if not ok:
        fh.close()
        return None
    return fh, st


def linked_checked(folder, entry_id, addons_file=None):
    """The one entry of the business folder's own manifest with id ENTRY_ID, checked now, or
    None. Reads the manifest, the add-on list and the folder fresh on every call."""
    folder = _real(folder)
    layout, business, hq, _clash = find_layout(folder)
    dp = data_paths(layout, hq)
    rows, _found = read_addon_list(addons_file or default_addons_file())
    ids = set(r.get('id') for r in rows if isinstance(r.get('id'), str))
    for e in linked_entries(business, dp['manifest'], ids):
        if e['id'] == entry_id:
            return e
    return None


def own_pages(entries):
    """{add-on id: {"entry": entry id, "file": the page file's own name, "path": its real path}}
    (read_home swaps "path" for "project") for the pages of the
    `show: own` entries of ENTRIES: this person's own tabs. Per add-on the first own entry in
    manifest order that names a page for it wins; a later one adds nothing for that add-on."""
    out = {}
    for e in entries:
        if e.get('show') != 'own':
            continue
        for k, found in sorted(e['pages'].items()):
            if k not in out:
                out[k] = {'entry': e['id'], 'file': os.path.basename(found[0]), 'path': found[0],
                          'named': e.get('project')}
    return out


def linked_public(entries):
    """What the page may know of ENTRIES: never a folder and never a field app address."""
    # 'project': the listed project the entry names, a name only (drafts-popover-linked 2026-12-09)
    return [{'id': e['id'], 'name': e['name'], 'via': e['via'], 'show': e['show'], 'project': e.get('project'),
             'modules': dict((k, _public_module(k, v)) for k, v in sorted(e['pages'].items())),
             'field_app': [{'n': i, 'name': n} for i, (n, _u) in enumerate(e['field_app'])]}
            for e in entries]


# ------------------------------------------------------------------ CONTINUITY.md

def _sections(text):
    """[(heading lower-cased, [body lines])] for each level-two heading."""
    out = []
    cur = None
    for line in text.split('\n'):
        line = line.rstrip('\r')
        m = re.match(r'^##\s+(.*?)\s*$', line)
        if m and not line.startswith('###'):
            cur = (re.sub(r'[^a-z ]+', ' ', m.group(1).lower()).strip(), [])
            cur = (re.sub(r'\s+', ' ', cur[0]), cur[1])
            out.append(cur)
        elif cur is not None:
            cur[1].append(line)
    return out


def _find_section(sections, test):
    for head, body in sections:
        if test(head):
            return body
    return None


LIST_MARK_RE = re.compile(r'^(?:[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)')


def _first_line(body):
    for line in body:
        s = line.strip()
        if not s or s.startswith('#') or s in ('---', '***') or s.startswith('<!--'):
            continue
        if re.match(r'^\**Last updated', s, re.I):
            continue
        return LIST_MARK_RE.sub('', s)
    return None


# A sentence ends at . ! or ? followed by any closing marks (bold, code, quotes, brackets)
# and then a space or the end of the line.
SENTENCE_RE = re.compile('^(.+?[.!?][*_`\'"\u201d)\\]]*)(?:\\s|$)')


def first_sentence(s):
    if not s:
        return None
    m = SENTENCE_RE.match(s)
    return (m.group(1) if m else s).strip() or None


def _first_paragraph(body):
    para = []
    for line in body:
        s = line.strip()
        if s.startswith('#'):
            if para:
                break
            continue
        if not s:
            if para:
                break
            continue
        para.append(s)
    return '\n'.join(para) or None


def _decision_items(body):
    items = [LIST_MARK_RE.sub('', l.strip()) for l in body if LIST_MARK_RE.match(l)]
    if not items:
        items = [re.sub(r'^#+\s*', '', l.strip()) for l in body if re.match(r'^###\s+\S', l)]
    return [i for i in items if i][:DECISIONS]


def read_continuity(project):
    path = os.path.join(project, 'CONTINUITY.md')
    text = _read_text(path)
    if text is None:
        return None
    saved = _mtime(path)
    secs = _sections(text)
    state = _find_section(secs, lambda h: h.startswith('current state'))
    nxt = _find_section(secs, lambda h: 'next move' in h or 'first move' in h)
    dec = _find_section(secs, lambda h: 'decision' in h)
    dates = [m.group(1) for m in LAST_UPDATED_RE.finditer(text)]
    if dates:
        updated = {'date': max(dates), 'source': 'date-line'}
    else:
        updated = {'date': _iso_date(saved), 'source': 'saved-time'} if saved else None
    return {'file': 'CONTINUITY.md', 'saved': _iso_time(saved),
            'status': first_sentence(_first_line(state)) if state is not None else None,
            'next_move': _first_paragraph(nxt) if nxt is not None else None,
            'decisions': _decision_items(dec) if dec is not None else [],
            'updated': updated}


# ------------------------------------------------------------------ brief.md

BRIEF_TEXT_MAX = 240   # characters: the most one overview line shows
# `**Purpose:** text`, `**Purpose**: text`, `Purpose: text` or the same as a list item. The colon is
# required, so a line such as "Purpose-built tools" is never read as the purpose.
PURPOSE_RE = re.compile(r'^(?:[-*+]\s+)?\**\s*Purpose\s*(?::\s*\**|\**\s*:)\s*(.*)$', re.I)
# A value that says nothing yet: the setup's "not decided yet", or a template placeholder.
EMPTY_VALUE_RE = re.compile(r'\A(?:not decided yet\.?|tbd\.?|n/?a\.?|none\.?|-+|<[^>]*>|\[[^\]]*\])\Z', re.I)


def _brief_value(s):
    if not s:
        return None
    s = re.sub(r'\*\*(.+?)\*\*', r'\1', s).strip()
    if not s or EMPTY_VALUE_RE.match(s):
        return None
    return s if len(s) <= BRIEF_TEXT_MAX else s[:BRIEF_TEXT_MAX - 1].rstrip() + '\u2026'


def read_brief(project):
    """The project page's overview, from the project's brief.md: what the project is for, and
    the first line of what it does, what it is not, and its rules. None without a brief.md, or
    when it holds none of these yet (2026-12-09)."""
    text = _read_text(os.path.join(project, 'brief.md'))
    if text is None:
        return None
    purpose = None
    for line in text.split('\n'):
        line = line.strip()
        if line.startswith('## '):
            break   # the Purpose line sits in the header, above the first section
        m = PURPOSE_RE.match(line)
        if m:
            purpose = _brief_value(m.group(1))
            break
    secs = _sections(text)
    if purpose is None:   # a brief written with a `## Purpose` section instead
        body = _find_section(secs, lambda h: h == 'purpose')
        purpose = _brief_value(_first_line(body)) if body is not None else None

    def first(test):
        body = _find_section(secs, test)
        return _brief_value(_first_line(body)) if body is not None else None
    out = {'file': 'brief.md', 'purpose': purpose,
           'does': first(lambda h: h.startswith('what it does')),
           'not_for': first(lambda h: h.startswith('what it is not')),
           'rule': first(lambda h: h.startswith('rules'))}
    return out if any(out[k] for k in ('purpose', 'does', 'not_for', 'rule')) else None


# ------------------------------------------------------------------ files

# Files the operating system writes into a folder on its own. A person never saved one, so a
# project page never lists or counts one (2026-12-09: desktop.ini showed as a project's
# latest file on Windows). Compared in lower case.
SYSTEM_FILES = frozenset(('desktop.ini', 'thumbs.db', 'ehthumbs.db', 'icon\r'))


def is_system_file(name):
    """True for a hidden file (a leading dot) or one the operating system writes by itself."""
    return name.startswith('.') or name.lower() in SYSTEM_FILES


def newest_files(folder, now_limit=None):
    """Count every file under FOLDER (hidden and system files skipped) and keep the newest few."""
    out = {'folder': folder, 'exists': os.path.isdir(folder), 'count': 0, 'truncated': False, 'newest': []}
    if not out['exists']:
        return out
    seen = []
    walked = 0
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(n for n in dirnames if not n.startswith('.'))
        for n in filenames:
            if is_system_file(n):
                continue
            walked += 1
            if walked > WALK_LIMIT:
                out['truncated'] = True
                break
            p = os.path.join(dirpath, n)
            t = _mtime(p)
            if t is not None:
                seen.append((t, p))
        if out['truncated']:
            break
    out['count'] = min(walked, WALK_LIMIT)
    seen.sort(key=lambda x: (-x[0], x[1]))
    out['newest'] = [{'name': os.path.basename(p), 'path': os.path.relpath(p, folder).replace(os.sep, '/'),
                      'saved': _iso_time(t)} for t, p in seen[:NEWEST]]
    return out


# ------------------------------------------------------------------ tasks

OPEN_RE = re.compile(r'^- \[ \]\s*(?:((?:T|[A-Z]{2,3})\d+)(?![\w-])\s*)?(?:\[([^\]]+)\]\s*)?'
                     r'(?:\((\d{4}-\d{2}-\d{2})\)\s*)?((?:\{[^}]*\}\s*)*)(.*)$')
SECTION_RE = re.compile(r'^##\s+(Active|Waiting On|Upcoming)\s*$')
TAG_RE = re.compile(r'\{(P1|P2|P3|blocked|waiting|wip|next)\}')


def parse_open_tasks(text):
    """Open task lines in the leading part, Active, Waiting On and Upcoming (never Private
    or Done), as the task engine reads them."""
    out = []
    section = 'unclassified'
    for line in text.split('\n'):
        line = line.rstrip('\r')
        if re.match(r'^##\s+', line):
            m = SECTION_RE.match(line)
            section = {'Active': 'active', 'Waiting On': 'waiting', 'Upcoming': 'upcoming'}[m.group(1)] if m else None
            continue
        if section is None or not line.startswith('- [ ]'):
            continue
        m = OPEN_RE.match(line)
        if not m:
            continue
        tags = TAG_RE.findall(m.group(4) or '')
        rest = (m.group(5) or '').strip()
        out.append({'id': m.group(1), 'tag': m.group(2), 'date': m.group(3),
                    'priority': next((t for t in tags if t.startswith('P')), None),
                    'status': next((t for t in tags if not t.startswith('P')), None),
                    'section': section, 'title': short_title(rest)})
    return out


TITLE_MAX = 90
SENTENCE_END = re.compile(r'(?<=[a-z0-9)\'"])[.?!](?=\s+[A-Z(`\'"])')
CLAUSE_END = re.compile(r'(?::\s|;\s| --\s| \u2014\s| \()')


def short_title(rest):
    """What the task is, in one short line. A task that starts with a **bold title** shows
    that title. Any other shows its first sentence; past TITLE_MAX characters it is cut at the
    first colon, semicolon or bracket after four words, else at a word, with an ellipsis."""
    rest = (rest or '').strip()
    b = re.match(r'^\*\*(.+?)\*\*', rest)
    text = b.group(1) if b else rest
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text).replace('`', '').strip()
    if not b:
        m = SENTENCE_END.search(text)
        if m:
            text = text[:m.start()]
    text = text.rstrip(' .:;,')
    if len(text) <= TITLE_MAX:
        return text or None
    for m in CLAUSE_END.finditer(text):
        head = text[:m.start()].rstrip(' ,')
        if len(head) > TITLE_MAX:
            break
        if len(head) >= 25 and len(head.split()) >= 4:
            return head
    cut = text[:TITLE_MAX + 1]
    sp = cut.rfind(' ')
    return (cut[:sp] if sp > 40 else text[:TITLE_MAX]).rstrip(' ,;:(') + '\u2026'


def _load_tasklists():
    path = os.path.join(plugin_root(), 'lib', 'engine', 'triage-tasks', 'tasklists.py')
    if not os.path.isfile(path):
        return None
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('merlin_home_tasklists', path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None
    finally:
        sys.dont_write_bytecode = saved


def task_lists(manifest, default_list):
    """(info, [(list path, folder name or None)]) through the task engine's registry."""
    info = {'source': 'none', 'state': None, 'lists': [], 'open': 0, 'p1': 0,
            'untracked_open': 0, 'error': None}
    lists = []
    tl = _load_tasklists() if manifest and os.path.isfile(manifest) else None
    reg = None
    fall_back = tl is None
    if tl is not None:
        try:
            reg = tl.load_registry(explicit=manifest, _cache=False)
        except Exception as e:
            code = getattr(e, 'code', None)
            # Only a manifest with no task_lists block means the one default list. A registry
            # that will not parse gives no lists: in `active` the default list is frozen history.
            fall_back = code == 'registry-missing-block'
            if not fall_back:
                info['error'] = code or e.__class__.__name__
            reg = None
    if reg is not None:
        info['source'] = 'registry'
        info['state'] = reg.state
        if reg.state == tl.ACTIVE:
            for f in reg.folders:
                if f.list_path and os.path.isfile(f.list_path):
                    lists.append((f.list_path, f.name))
        elif reg.frozen_ledger and os.path.isfile(reg.frozen_ledger):
            lists.append((reg.frozen_ledger, None))
    elif fall_back and default_list and os.path.isfile(default_list):
        info['source'] = 'single-list'
        lists.append((default_list, None))
    info['lists'] = [p for p, _ in lists]
    return info, lists, reg


def tasks_by_project(names, lists, reg):
    by = {n: [] for n in names}
    lower = {n.lower(): n for n in names}
    untracked = 0
    total = []
    for path, owner in lists:
        text = _read_text(path)
        if text is None:
            continue
        for t in parse_open_tasks(text):
            t['list'] = path
            total.append(t)
            proj = None
            tag = t.get('tag')
            if tag:
                proj = tag if tag in by else lower.get(tag.lower())
                if proj is None and reg is not None:
                    try:
                        f = reg.folder_by_tag(tag)
                    except Exception:
                        f = None
                    if f is not None and f.name in by:
                        proj = f.name
            elif owner in by:
                proj = owner
            if proj is None:
                untracked += 1
            else:
                by[proj].append(t)
    return by, total, untracked


# ------------------------------------------------------------------ about me and businesses

def saved_file(path, starter=None):
    text = _read_text(path)
    if text is None:
        return None
    out = {'file': os.path.basename(path), 'path': path, 'text': text,
           'saved': _iso_time(_mtime(path)), 'fill_in': text.count('[FILL IN]')}
    if starter is not None:
        st = _read_text(starter)
        out['is_starter'] = st is not None and st == text
    return out


def read_about_me(folder):
    out = {'folder': folder}
    starter = os.path.join(plugin_root(), 'skeleton', 'HQ', 'context', 'ABOUT-ME', 'email-template.html')
    for key, name in ABOUT_ME_FILES:
        f = saved_file(os.path.join(folder, name), starter if key == 'email_template' else None) if folder else None
        if f is not None and key == 'voice':
            f['samples'] = sum(1 for l in f['text'].split('\n') if DATED_HEADING_RE.match(l))
        out[key] = f
    return out


def read_businesses(memory):
    folder = os.path.join(memory, 'businesses') if memory else None
    out = {'folder': folder, 'count': 0, 'saved': None, 'items': []}
    if not folder:
        return out
    try:
        names = sorted(n for n in os.listdir(folder) if not n.startswith('.'))
    except OSError:
        return out
    newest = None
    for n in names:
        d = os.path.join(folder, n)
        if not os.path.isdir(d) or os.path.islink(d):
            continue
        files = []
        try:
            inner = sorted(x for x in os.listdir(d) if not x.startswith('.'))
        except OSError:
            inner = []
        for x in inner:
            p = os.path.join(d, x)
            if os.path.isfile(p) and x.lower().endswith(('.md', '.txt')):
                f = saved_file(p)
                if f is not None:
                    files.append({'file': x, 'text': f['text'], 'saved': f['saved']})
        saved = max((f['saved'] for f in files), default=None)
        if saved and (newest is None or saved > newest):
            newest = saved
        out['items'].append({'name': n, 'saved': saved, 'files': files})
    out['count'] = len(out['items'])
    out['saved'] = newest
    return out


# ------------------------------------------------------------------ plugins and add-ons

# The two names of the core while the product changes its name, and so of its add-ons: <core>-marketing. Written
# as a pair that the rename script leaves alone, because both cores have to know both.
CORES = ('merlin', 'moxley')


def twin_name(bare):
    """The other name of one of our plugins (merlin-marketing and moxley-marketing), or None."""
    for old, new in (CORES, CORES[::-1]):
        if bare == old or bare.startswith(old + '-'):
            return new + bare[len(old):]
    return None


def version_numbers(v):
    m = re.match(r'^\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?', str(v or ''))
    if not m:
        return None
    return [int(m.group(i) or 0) for i in (1, 2, 3)]


def _within(child, parent):
    c, p = _real(child), _real(parent)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def project_enabled(folders):
    """Plugin names a listed project folder's own .claude/settings.json switches on (true)."""
    out = set()
    for folder in folders:
        s = _read_json(os.path.join(folder, '.claude', 'settings.json'), limit=CATALOG_LIMIT)
        m = s.get('enabledPlugins') if isinstance(s, dict) else None
        out.update(k for k, v in (m.items() if isinstance(m, dict) else []) if v is True)
    return out


def read_plugins(business, project_folders=()):
    """Every plugin in installed_plugins.json that applies here: installed for the user,
    or for a project folder that is the business folder or holds it. A plugin switched off
    for the user but on in a listed project folder counts as enabled."""
    data = _read_json(_home('.claude', 'plugins', 'installed_plugins.json'))
    settings = _read_json(_home('.claude', 'settings.json'))
    enabled_map = settings.get('enabledPlugins') if isinstance(settings, dict) else None
    enabled_map = enabled_map if isinstance(enabled_map, dict) else {}
    scoped_on = project_enabled(project_folders)
    plugins = data.get('plugins') if isinstance(data, dict) else None
    out = []
    for name, entries in sorted((plugins or {}).items()) if isinstance(plugins, dict) else []:
        if isinstance(entries, dict):
            entries = [entries]
        if not isinstance(entries, list):
            continue
        best, scopes = None, []
        for e in entries:
            if not isinstance(e, dict):
                continue
            scope = e.get('scope') or 'user'
            pp = e.get('projectPath')
            if scope in ('project', 'local') and not (pp and business and _within(business, pp)):
                continue
            scopes.append(scope)
            nums = version_numbers(e.get('version'))
            if best is None or (nums or [-1, -1, -1]) > (best[0] or [-1, -1, -1]):
                best = (nums, e.get('version'))
        if best is None:
            continue
        out.append({'name': name, 'version': best[1], 'numbers': best[0],
                    'enabled': enabled_map.get(name) is not False or name in scoped_on,
                    'scopes': sorted(set(scopes))})
    return out


def merlin_version(installed):
    pj = _read_json(os.path.join(plugin_root(), '.claude-plugin', 'plugin.json'))
    if isinstance(pj, dict) and pj.get('version'):
        return {'version': str(pj['version']), 'numbers': version_numbers(pj['version']), 'source': 'plugin'}
    rows = [p for p in installed if p['name'].split('@', 1)[0] in CORES]
    # the new core first, then the highest version
    rows.sort(key=lambda p: (p['name'].split('@', 1)[0] == 'moxley', p['numbers'] or [-1, -1, -1]), reverse=True)
    if rows:
        return {'version': rows[0]['version'], 'numbers': rows[0]['numbers'], 'source': 'installed'}
    return None


def read_catalog():
    data = _read_json(_home('.praxis', 'catalog.json'), limit=CATALOG_LIMIT)
    rows = data
    if isinstance(data, dict):
        rows = data.get('plugins', data.get('names'))
    names = set()
    for r in rows if isinstance(rows, list) else []:
        n = r.get('name') if isinstance(r, dict) else r
        if isinstance(n, str) and n.strip():
            names.add(n.strip())
    return names


def read_addon_list(path):
    data = _read_json(path) if path else None
    rows = data.get('addons') if isinstance(data, dict) else data
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else [], data is not None


SAMPLE_ID_RE = re.compile(r'\A[A-Za-z0-9][A-Za-z0-9_-]{0,31}\Z')


def clean_samples(value):
    """An add-on's "samples" list, cleaned: [{"id", "label", "file"}], ids safe for an address."""
    out, seen = [], set()
    for s in value if isinstance(value, list) else []:
        if not isinstance(s, dict):
            continue
        sid, label, f = s.get('id'), s.get('label'), s.get('file')
        if not isinstance(sid, str) or not SAMPLE_ID_RE.match(sid) or sid in seen:
            continue
        if not isinstance(label, str) or not label.strip() or not isinstance(f, str) or not f:
            continue
        seen.add(sid)
        out.append({'id': sid, 'label': label.strip(), 'file': f})
    return out


def same_plugin_other_praxis_source(bare, installed):
    """The installed plugin named BARE from another of our marketplaces (praxis-* or moxley-*), switched-on
    copies first, or None. A Mac that installs a plugin from its local source
    (merlin-marketing@praxis-plugins-local) still lights the add-on the list names under its
    customer marketplace (merlin-marketing@praxis-construction). Marketplaces with another
    name never count, so another vendor's plugin of the same name cannot light an add-on."""
    if not bare:
        return None
    hits = [p for p in installed
            if p['name'].split('@', 1)[0] == bare and '@' in p['name']
            and p['name'].split('@', 1)[1].startswith(('praxis-', 'moxley-'))]
    hits.sort(key=lambda p: (not p['enabled'], p['name']))
    return hits[0] if hits else None


def addon_states(rows, installed, catalog):
    """The add-on list's rows with what this computer has of each. An add-on counts under either of its names:
    the one in the list first, the other one when the first is not here or switched off. "plugin" becomes the
    full name of the copy found, because its card and its page are looked up by that name."""
    by = {p['name']: p for p in installed}
    out = []
    for r in rows:
        plugin = r.get('plugin') or ''
        p = by.get(plugin)
        bare = plugin.split('@', 1)[0]
        if p is None:
            p = same_plugin_other_praxis_source(bare, installed)
        other = same_plugin_other_praxis_source(twin_name(bare), installed)
        if other is not None and (p is None or (other['enabled'] and not p['enabled'])):
            p = other
        in_cat = plugin in catalog or any(n and n in catalog for n in (bare, twin_name(bare)))
        if p is not None and p['enabled']:
            state = 'activated'
        elif p is None and in_cat:
            state = 'bought-not-installed'
        else:
            state = 'not-activated'
        row = {k: r.get(k) for k in ('id', 'name', 'label', 'icon', 'plugin', 'marker', 'product_page', 'sample',
                                     'sample_pages')}
        if p is not None:
            row['plugin'] = p['name']
        row['samples'] = clean_samples(r.get('samples'))
        row.update({'state': state, 'installed': p is not None, 'enabled': bool(p and p['enabled']),
                    'in_catalog': in_cat, 'version': p['version'] if p else None,
                    'numbers': p['numbers'] if p else None})
        out.append(row)
    return out


# ------------------------------------------------------------------ construction projects

def scan_jobs(business, skip=(), depth=JOB_SCAN_DEPTH, limit=JOB_SCAN_LIMIT, seconds=JOB_SCAN_SECONDS,
              marker='job.json'):
    """Folders holding MARKER, at most DEPTH levels below BUSINESS, at most LIMIT of them."""
    out = {'items': [], 'truncated': False, 'timed_out': False, 'limit': limit, 'depth': depth}
    skip = set(_real(s) for s in skip if s)
    deadline = time.monotonic() + seconds
    level = [business]
    for _ in range(depth):
        nxt = []
        for d in level:
            if time.monotonic() > deadline:
                out['timed_out'] = True
                return out
            try:
                names = sorted(os.listdir(d))
            except OSError:
                continue
            if d != business and holds_other_business(d, names):
                continue
            for n in names:
                if n.startswith('.') or is_set_aside_dir(n) or is_starter_kit_dir(n):
                    continue
                c = os.path.join(d, n)
                if os.path.islink(c) or not os.path.isdir(c) or _real(c) in skip:
                    continue
                if os.path.isfile(os.path.join(c, marker)):
                    if len(out['items']) >= limit:
                        out['truncated'] = True
                        return out
                    out['items'].append(c)
                    continue
                nxt.append(c)
        level = nxt
    return out


def is_set_aside_dir(name):
    """True for a folder set aside by its name: one that starts with an underscore, such as
    _Archive or _old. The construction add-on's own project list skips these too, so a job
    inside one shows on neither page."""
    return name.startswith('_')


def holds_other_business(folder, names):
    """True when FOLDER, one below the business folder, is another Merlin business: one of its
    own folders (NAMES, its listing) is a Merlin HQ. Its jobs belong to that business, for
    example a folder another person shares into this one, and are never listed here."""
    for n in names:
        if n.startswith('.'):
            continue
        m = os.path.join(folder, n, 'manifest.yaml')
        if os.path.isfile(m) and has_hq_marker(m):
            return True
    return False


def is_starter_kit_dir(name):
    """True for a folder of starter kits: copies of jobs the scan never searches."""
    return ' '.join(name.split()).casefold() in STARTER_KIT_DIRS


def _job_identity(item, pathmod=os.path):
    """(name, address) a job is known by, normalised, or None when its job.json did not read."""
    job = item.get('job')
    if not isinstance(job, dict):
        return None
    name = job.get('name') or pathmod.basename(item['path'].rstrip('\\/'))
    return tuple(' '.join((v or '').split()).casefold() for v in (name, job.get('address')))


def dedupe_jobs(items, business, pathmod=os.path):
    """ITEMS with one entry per job. Each item carries 'path', 'in_projects' and 'job' (job_facts
    or None). Of the items that are the same job, the kept one is the listed project, else the one
    fewest levels below BUSINESS, else the first by path; the rest go in its 'copies', as folders
    relative to BUSINESS. Order follows ITEMS. Reads nothing from the disk."""
    def depth(it):
        return pathmod.normpath(pathmod.relpath(it['path'], business)).count(pathmod.sep)

    groups = {}
    for it in items:
        key = _job_identity(it, pathmod)
        groups.setdefault(key if key is not None else ('', id(it)), []).append(it)
    keep = {}
    for group in groups.values():
        best = min(group, key=lambda it: (not it.get('in_projects'), depth(it), it['path']))
        keep[id(best)] = sorted(pathmod.relpath(it['path'], business) for it in group if it is not best)
    out = []
    for it in items:
        if id(it) in keep:
            it['copies'] = keep[id(it)]
            out.append(it)
    return out


def job_facts(folder):
    data = _read_json(os.path.join(folder, 'job.json'))
    if not isinstance(data, dict):
        return None
    facts = data.get('facts') if isinstance(data.get('facts'), dict) else {}
    addr = facts.get('address', data.get('address'))
    if isinstance(addr, dict):
        addr = addr.get('full')
    name = data.get('job_name', data.get('name'))
    stage = data.get('stage')
    return {'name': name if isinstance(name, str) else None,
            'address': addr if isinstance(addr, str) else None,
            'stage': stage if isinstance(stage, str) else None}


# ------------------------------------------------------------------ the whole page

def _fill_record(p, ts):
    """Add continuity, tasks and files to a project or construction item P, in place."""
    p['continuity'] = read_continuity(p['path']) if p['exists'] else None
    p['brief'] = read_brief(p['path']) if p['exists'] else None
    p['tasks'] = {'open': len(ts), 'p1': sum(1 for t in ts if t['priority'] == 'P1'),
                  'lines': [{k: t[k] for k in ('id', 'priority', 'status', 'section', 'date', 'title', 'list')}
                            for t in ts[:TASK_LINES]]}
    p['files'] = {key: newest_files(os.path.join(p['path'], *rel)) for key, rel in FILE_FOLDERS}


def _inside(parent, child):
    """True when CHILD is PARENT or below it. Both are real paths."""
    try:
        return os.path.commonpath([parent, child]) == parent
    except ValueError:  # different drives on Windows
        return False


def read_home(folder, addons_file=None, now=None, job_seconds=JOB_SCAN_SECONDS):
    now = now or datetime.datetime.now()
    folder = _real(folder)
    layout, business, hq, clash = find_layout(folder)
    dp = data_paths(layout, hq)
    name, projects_raw, _text = read_manifest(dp['manifest'])
    labels = project_labels(_text)
    name_source = 'manifest'
    if not name or name == STARTER_NAME:
        name, name_source = os.path.basename(business.rstrip(os.sep)) or business, 'folder'
    base = os.path.split(dp['manifest'])[0] if dp['manifest'] else business

    projects = []
    seen_names = []
    biz_real = _real(business)
    for pname, ppath in projects_raw:
        if pname in seen_names:
            continue
        seen_names.append(pname)
        path = _real(os.path.join(base, ppath)) if ppath else os.path.join(business, pname)
        # The home shows the business folder and nothing else on the computer: a row whose
        # real folder is the business folder itself, or lies outside it (a path that climbs
        # out, a link that leads out), is left off the page, as the hook leaves it out.
        if _real(path) == biz_real or not _inside(biz_real, _real(path)):
            continue
        projects.append({'id': page_id(path), 'name': pname, 'path': path, 'exists': os.path.isdir(path),
                         'has_job_json': os.path.isfile(os.path.join(path, 'job.json')),
                         'shown': shown_name(pname), 'starter': is_starter(pname),
                         'makes_projects': bool(starters()) and pname == starters().CHIEF,
                         'label': labels.get(pname), 'home_tab': None})

    info, lists, reg = task_lists(dp['manifest'], dp['task_list'])
    by, total, untracked = tasks_by_project([p['name'] for p in projects], lists, reg)
    info['open'] = len(total)
    info['p1'] = sum(1 for t in total if t['priority'] == 'P1')
    info['untracked_open'] = untracked

    for p in projects:
        _fill_record(p, by.get(p['name'], []))

    jobs = {'items': [], 'truncated': False, 'timed_out': False, 'limit': JOB_SCAN_LIMIT, 'depth': JOB_SCAN_DEPTH}
    if layout != 'ambiguous' and os.path.isdir(business):
        jobs = scan_jobs(business, skip=[hq] + clash, seconds=job_seconds)
    listed = set(_real(p['path']) for p in projects)
    jobs['items'] = [{'id': page_id(j), 'name': os.path.basename(j), 'path': j, 'in_projects': _real(j) in listed,
                      'job': job_facts(j), 'exists': True} for j in jobs['items']]
    jobs['items'] = dedupe_jobs(jobs['items'], business)
    jobs['count'] = len(jobs['items'])
    job_tasks, _t, _u = tasks_by_project([j['name'] for j in jobs['items']], lists, reg)
    for j in jobs['items']:
        _fill_record(j, job_tasks.get(j['name'], []))
        del j['exists']

    installed = read_plugins(business, [p['path'] for p in projects if p['exists']])
    addons_path = addons_file or default_addons_file()
    rows, found = read_addon_list(addons_path)
    states = addon_states(rows, installed, read_catalog())
    home_tabs = home_tabs_with_starters(_text, set(p['name'] for p in projects), states)
    for p in projects:
        p['home_tab'] = home_tabs.get(p['name'])

    addon_ids = set(r.get('id') for r in rows if isinstance(r.get('id'), str))
    def holder_of(path):
        holder = None
        for p in projects:
            pr = _real(p['path'])
            if _inside(pr, path) and (holder is None or len(pr) > len(holder[0])):
                holder = (pr, p['id'])
        return holder[1] if holder else None

    pages = {}
    for aid, path in sorted(home_page_files(business, dp['manifest'], addon_ids).items()):
        pages[aid] = {'file': os.path.basename(path), 'project': holder_of(path)}
    entries = linked_entries(business, dp['manifest'], addon_ids) if layout != 'ambiguous' else []
    own = own_pages(entries)
    for aid, o in own.items():
        pages.pop(aid, None)   # a `show: own` entry's page wins over a `home_pages` line
        o['project'] = holder_of(o.pop('path'))   # a project of this folder holding it, or None
        named = o.pop('named', None)   # drafts-popover 2026-12-09: else the project its entry names
        if o['project'] is None and named:
            o['project'] = next((p['id'] for p in projects if p.get('name') == named), None)
    linked = linked_public([e for e in entries if e['show'] == 'shared'])

    return {
        'schema': SCHEMA,
        'today': now.strftime('%Y-%m-%d'),
        'generated_at': now.strftime('%Y-%m-%dT%H:%M:%S'),
        'business': {'folder': business, 'name': name, 'name_source': name_source, 'layout': layout,
                     'hq': hq, 'manifest': dp['manifest'] if dp['manifest'] and os.path.isfile(dp['manifest']) else None,
                     'ambiguous': clash},
        'projects': projects,
        'construction_projects': jobs,
        'tasks': info,
        'about_me': read_about_me(dp['about_me']),
        'businesses': read_businesses(dp['memory']),
        'plugins': {'installed': installed, 'merlin': merlin_version(installed)},
        'addons': states,
        'addons_file': {'path': addons_path, 'found': found},
        'home_pages': pages,
        'own_pages': own,
        'linked': linked,
        'install': {'business_folder': business, 'merlin_files': hq, 'project_count': len(projects),
                    'construction_project_count': jobs['count']},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description='Print the Merlin home page data for one business folder, as JSON.')
    ap.add_argument('folder')
    ap.add_argument('--addons', default=None, help='the add-on list (default: addons/addons.json beside this script)')
    ap.add_argument('--pretty', action='store_true')
    a = ap.parse_args(argv)
    if not os.path.isdir(a.folder):
        sys.stderr.write('home_data: not a folder: %s\n' % a.folder)
        return 2
    data = read_home(a.folder, addons_file=a.addons)
    for stream in (sys.stdout,):
        if hasattr(stream, 'reconfigure'):
            try:
                stream.reconfigure(encoding='utf-8')
            except (ValueError, OSError):
                pass
    json.dump(data, sys.stdout, indent=2 if a.pretty else None, ensure_ascii=False)
    sys.stdout.write('\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
