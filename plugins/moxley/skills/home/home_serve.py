#!/usr/bin/env python3
"""Moxley home server: serves the Moxley home page to the browser pane on this computer only.

Python standard library only. Runs on Windows and Mac, Python 3.8 or later.

    home_serve.py --port N [--idle SECONDS] [--addons FILE]

The home hook starts it, detached, when a chat opens on a business folder. One server per
computer, however many chats and folders.

What it answers, and nothing else:
  /__merlin                  its name. With ?c=<32 hex characters, fresh from the caller> also
                             its version, process number and port, and a proof made with this
                             account's home secret, so the hook can tell its own server from
                             another program or another account's
  /h/<id>/home.html          the home page for one registered business folder, with its
                             data-mode and data-layout values set to the saved settings
  /h/<id>/<shell file>       the page's own files: home.css, home.js, fonts.css, framed.js,
                             fonts-OFL.txt and the two logo files, and nothing else
  /h/<id>/data.json          the page's data, read from the business folder on every request
  /h/<id>/shell-version.json {"v": <16 hex>}: SHA-256 over this server's version and the bytes
                             of every shell file, read on each request. An open home checks it
                             every few minutes and offers a refresh when it changes.
  /h/<id>/samples/<add-on>/<path>
                             a file inside that add-on's folder under addons/samples/
  /h/<id>/page/<add-on>/<file name>
                             the one page file the business folder's HQ manifest names for
                             that add-on in its `home_pages:` block, and no other file. The
                             manifest is read again and every check of home_data.home_page_file
                             runs again on every request, so a changed or removed line counts at
                             once. Every answer of this route, 200 or not, carries PAGE_CSP: the
                             page runs sandboxed, with no origin of its own and no way to reach
                             the home or this server. Refused like data.json when the request
                             comes from another website. This is the fifth thing the server does
                             beyond serving its own pages: it is read only, runs no program and
                             needs no key
  /h/<id>/linked/<entry id>/<add-on id>/<file name>
                             the one page file a `linked_folders:` entry of the same manifest
                             names for that add-on, inside the folder the entry names, which may
                             lie outside the business folder (a folder shared with this person,
                             such as a Google Drive folder). The only file this server reads
                             outside the business folder. The entry, its folder and every check
                             of home_data.linked_entries are found again on every request, so a
                             folder that is unshared or removed is refused at once. Same
                             PAGE_CSP, same refusal from another website, read only. Besides
                             add-on ids, the entry may name a page under a key of
                             home_data.LINKED_EXTRA_PAGES, served the same way (empty since
                             2026-12-06: a `library:` line is ignored). The same route serves
                             the pages of a `show: own` entry, which are the person's own tabs
  /h/<id>/linked/<entry id>/media/<path>
                             one photo (.jpg, .jpeg, .png, .webp, at most 64 MB) or video
                             (.mp4, at most 60 MB) below a folder the entry's
                             `media:` block allows and below none it denies, checked by
                             home_data.media_file again on every request, opened once without
                             following a link and checked to be the file just checked, sent in
                             pieces. Its one caller is the home page itself, which fetches it for
                             a shared or own page that asked by message (home.js sections 9 and
                             10), to show or to save: the Claude
                             app's browser pane blocks every request a page with no origin makes.
                             Refused unless the browser says the request comes from this very
                             origin (a page on another local port included), and when it says it
                             is loading anything but a fetch or an image. Read only
  /h/<id>/post/<card key>.json
                             the post previewer's posts for one Marketing calendar card: the
                             records merlin-marketing's previewer.py wrote in
                             <project>/outputs/post-previewer/posts/ of the business folder's own
                             projects whose "card" is that key (home_posts.py). Per post its
                             words, read from a .txt or .md file inside the business folder, and
                             its pictures and videos by route address. Never an absolute path.
                             No key. Refused like the media route below when the browser says the
                             request comes from another origin or is anything but a fetch. Read
                             only
  /h/<id>/post/<card key>/media/<post id>/<n>
                             one picture or video (.jpg .jpeg .png .webp .mp4 .m4v .mov .webm) a
                             matching record names, inside the business folder, never a hidden
                             file, never a link in its last part, opened once without following
                             a link and checked to be the file just checked. Answers one byte
                             range (206, or 416 when it cannot be met), so a video can jump to any
                             time. Refused unless the request comes from this very origin and is
                             a fetch, an image, a video or a sound. Read only
  /h/<id>/drafts.json
                             every draft waiting for approval: the records home_drafts.py wrote
                             in <project>/outputs/drafts/ of the business folder's own projects,
                             newest first, with route addresses and file names only. Refused like
                             the post read route. Read only
  /h/<id>/draft/<project>/<draft id>/media/<n>
                             one picture or video a draft names, by the same checks and byte
                             ranges as the post media route
  /h/<id>/draft/<project>/<draft id>/page
                             the one .html file a page draft names, at most PAGE_LIMIT bytes,
                             under PAGE_CSP like the page route; every answer, refusals included,
                             carries that header
  /h/<id>/draft/<project>/<draft id>/view
                             an email or text draft's .md, read only, as a page under PAGE_CSP:
                             what the drafts window shows when the draft's live preview has
                             stopped (drafts-modal 2026-12-09). For an email, the body is the one
                             that sends (2026-12-12): the .html the email renderer wrote beside
                             the .md, its signature and footer included, when that file carries
                             the renderer's mark, holds no script and is not older than the .md
                             (a sent email's .html is its record, whatever its age). Its icons
                             come from email-icons/ beside this file and its pictures from beside
                             the draft, as data: addresses, because PAGE_CSP loads nothing else.
                             Without such a file, the .md itself is shown, formatted
  /h/<id>/draft/<project>/<draft id>/alive
                             {"alive": true|false, "url": <address>|null}: where on 127.0.0.1 the
                             live preview OF THIS DRAFT answers: the recorded port first, then the
                             other preview ports, because a restarted preview may land on another
                             one and another draft may hold the old one (2026-12-12). Asked from
                             here because the home page may only fetch its own address. Refused
                             like drafts.json. Read only

  /h/<id>/__settings?k=<key>&menu=top|side&look=dark|light
                             saves the two settings in ~/.merlin/home/settings.json
  /h/<id>/__open-url?k=<key>&url=<address>
                             opens an https://www.moxleyai.com/ address in the computer's
                             own browser, and no other address
  /h/<id>/__open-folder?k=<key>&id=<page id>
                             opens one project folder in Finder or File Explorer. The folder is
                             found by reading the business folder's own data again; a path is
                             never taken from the request
  /h/<id>/__open-field-app?k=<key>&e=<entry id>&n=<link number>
                             opens one field app address of a `linked_folders:` entry in the
                             computer's own browser. The address is looked up in the manifest
                             again and must be an https://fieldapp.moxleyai.com/ address; an
                             address is never taken from the request
  /h/<id>/__open-claude?k=<key>&id=<page id>
                             starts a new Claude Code chat on one project folder, by handing
                             claude://code/new?folder=<that folder> to the computer. The browser
                             pane drops claude:// links a page opens itself, so the page asks the
                             server. The folder is found the same way as for __open-folder

Three more actions write, and they take POST only (GET and HEAD answer 405):

  /h/<id>/__post-words?k=<key>&card=<card key>&post=<post id>&base=<sha256>
                             saves new words, a plain-text body of at most 32 KB, into the words
                             file a post record names. Only a file inside that record's own
                             project folder and below it, never directly in it, never a hidden
                             file, never CLAUDE.md, never a link, at most 1 MB. The record's kind
                             is not trusted: a plain record saves only into a .txt file, a
                             LinkedIn draft record only into a .md file that opens with a
                             frontmatter block. A plain save normalizes the words: no space or
                             blank line at either end, one kind of line end throughout (the
                             file's CR LF, else bare CR, else LF), one line end at the close. A
                             LinkedIn draft keeps its frontmatter and its FIRST COMMENT section
                             byte for byte, whatever its line ends, and a byte order mark at the
                             start stays; read again before writing, the new bytes must give the
                             same frontmatter and first comment, or nothing is written (400). A
                             campaign plan's section is refused. The server's Pub lock covers
                             LinkedIn draft files only: one whose frontmatter status starts with
                             the word pub, published, posted or live (any case, so "Posted
                             2026-12-01" counts) is refused. A caption .txt has no status of its
                             own; the home page (home.js) locks it when its calendar card's stage
                             on the board is one of those words, and the server does not check
                             the board. When the words in the file no longer hash to base,
                             nothing is written and the answer is 409 with the words the file
                             holds now. When the new bytes equal the file's, nothing is written
                             and the .bak is left as it is. Otherwise the last version is kept
                             beside the file as <file>.bak (only one, replaced on each save), and
                             the new one goes in whole: a new file in the same folder, then a
                             replace. A replace makes a new file, so extended attributes such as
                             Finder tags and colour labels on the old file are not carried over;
                             the file's permission bits are kept
  /h/<id>/__post-create?k=<key>&card=<card key>&plat=instagram|facebook|linkedin&when=<text>
                             starts a post for an empty calendar slot: exactly two new files in
                             outputs/post-previewer/ of the project holding the manifest's
                             `home_pages: marketing` page, drafts/<card key>-<plat>.txt with the
                             words and posts/<card key>-<plat>.json, a record in previewer.py's
                             shape. Each is made fresh; a file or a post already there is 409,
                             and nothing is ever overwritten
  /h/<id>/__draft-done?k=<key>&project=<project name>&draft=<draft id>
                             the drafts window's Done button (drafts-done-button 2026-12-11):
                             takes one waiting draft off the list. home_drafts.close finds the
                             record again among the drafts of the manifest's own projects, reads
                             <project>/outputs/drafts/<draft id>.json again through every file
                             check, and changes only its "status", from "draft" to "done". A
                             draft not on that list is 404, one no longer waiting is 409. The body
                             is empty. Never deletes a record, never touches its group

All three answer only a request the browser marks same-origin, from the Origin
http://127.0.0.1:<this port>, with the right key and a Content-Type of text/plain;charset=utf-8,
all checked before the body is read.

Each action answers 204 when it worked; the three writes answer 200 with JSON. Each carries a key of its own: HMAC-SHA256 of the
action's label and the folder id with this computer's home secret. The proof /__merlin
hands out is a different HMAC, over a first line no key and no folder id can start with, and
the secret itself is never sent. A page on another website
can make the browser ask for these addresses, but it cannot know the key, and a request the
browser marks as coming from another website is refused before the key is read. data.json is
refused the same way.

data.json carries, per add-on, addon_pages[<id>]: its state, the address to frame or null, its
card or null, "sample" (the address of its first sample page, or null), "samples", one
{"id", "label", "url"} per sample business the add-on list names whose file exists inside
addons/samples/<add-on id>/ (the same checks as for "sample"; [] when it names none), and
"page": the /h/<id>/page/<add-on id>/<file name> address of the page file the manifest names
for that add-on, or null. "state" stays the plugin's own state whether or not a page is named.
When a `show: own` entry names a page for the add-on (home_data own_pages), "page" is that
page's /h/<id>/linked/<entry id>/<add-on id>/<file name> address instead, and "entry" carries
the entry id, so the home can fetch that entry's photos for it. Without one, "entry" is absent.

data.json also carries "linked": one {"id", "name", "via", "modules": [{"id": <add-on id>, "url":
<its /h/<id>/linked/ address>}], "field_app": [{"n", "name"}]} per `linked_folders:` entry that
counts with show "shared", in manifest order (never a `show: own` entry). It never holds a
folder or a field app address.

One more thing runs while data.json is built, for an add-on that is activated and names a marker
file (the file its project folders hold, such as job.json), and only one command per add-on. An
add-on with no marker file never runs a card, whatever its installed plugin ships, and runs no
bridge either, unless its own entry in the add-on list (Moxley's file, never the plugin's) says
"one_page": true and names a bridge, as Training does: its page is one dashboard for the whole
company, not one per project folder. Otherwise the page shows its samples instead.

  - The card. When the installed add-on ships home/card.json, {"schema": 1, "command":
    {"script": <path inside the installed plugin's own folder>, "args": [...]}}, the server runs
    that one script. It prints one JSON document, the add-on's projects (see clean_card). Every
    project is checked again here: a folder holding job.json inside the registered business
    folder, and page addresses that are http://127.0.0.1:<port>/ addresses only. The checked
    card goes to the page as addon_pages[<id>].card.
  - The bridge, for an add-on that ships no card file (every construction release before the
    card), or whose card file is broken or whose command gave no card: the definition in the
    add-on list carries a "bridge" entry of the same shape, and the first line its script prints
    is the add-on's page address, taken only when it is an http://127.0.0.1:<port>/ address.

Either script runs with the server's own Python (-I -B), no shell, no window, a 4 second limit,
in the plugin's own folder, the argument "{business_folder}" replaced by the registered folder. Any other output, an error or a timeout gives nothing. Each answer, card,
address or none, is kept for 30 seconds per folder and add-on.

Its own files live in ~/.merlin/home/ only: the secret (secret), the registered folders
(folders.json), the running server (server.json), the two settings (settings.json) and a log
(home.log) holding fixed codes, numbers and versions, never a path, a folder name or an id.
In a business folder it writes only through the three keyed POST routes above: a post's words
file and its .bak beside it, the two new files of a started draft, and the status of one draft
record. Nothing else, ever.

It listens on 127.0.0.1, refuses any Host other than the literal 127.0.0.1 (localhost
included), answers GET and HEAD only (POST only on the three write routes), never lists a folder
to the caller, never follows a path or a link out of where it may serve from, and never serves
or writes a dot file or CLAUDE.md. It stops by itself after
8 hours without a request. The hook's /__merlin probe is not counted as a request.

For tests: MERLIN_HOME_PORTS ("lo-hi") replaces the port list, MERLIN_HOME_IDLE the idle
time, MERLIN_HOME_VERSION the version. MERLIN_HOME_OPEN_RECORD names a file: with it set,
nothing is ever opened, and each open is added to that file as one JSON line instead.

The helpers the hook uses (state_dir, ensure_secret, read_secret, folder_id, read_registry,
register, port_range, probe, home_address, recorded_port, server_argv) import with no side
effect. Run with -I, Python leaves this file's folder off the import path, so a caller loads
this file by its path (importlib), as this file loads home_data.py.
"""
import time
_T0 = time.monotonic()  # process start, so the log's start time counts Python's own start
import argparse
import base64
import email.utils
import errno
import hashlib
import hmac
import http.client
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

NAME = "merlin-home"
IDLE_DEFAULT = 8 * 60 * 60
PORTS_DEFAULT = (47620, 47629)
HOST = "127.0.0.1"

SHELL_FILES = ("home.html", "home.css", "home.js", "fonts.css", "fonts-OFL.txt", "framed.js",
               "moxley-logo-small-dark.svg", "moxley-logo-small-light.svg", "moxley-logo-icon.svg")

# The five actions, by the last part of their address, and the label each key is made from.
ACT_SETTINGS = "__settings"
ACT_OPEN_URL = "__open-url"
ACT_OPEN_FOLDER = "__open-folder"
ACT_OPEN_CLAUDE = "__open-claude"
ACT_OPEN_FIELD_APP = "__open-field-app"
ACTIONS = {ACT_SETTINGS: "action:settings", ACT_OPEN_URL: "action:open-url",
           ACT_OPEN_FOLDER: "action:open-folder", ACT_OPEN_CLAUDE: "action:open-claude",
           ACT_OPEN_FIELD_APP: "action:open-field-app"}
ACTION_NAMES = {ACT_SETTINGS: "settings", ACT_OPEN_URL: "open_url", ACT_OPEN_FOLDER: "open_folder",
                ACT_OPEN_CLAUDE: "open_claude", ACT_OPEN_FIELD_APP: "open_field_app"}
# The three writes, POST only, kept apart from ACTIONS so the GET action route never takes them.
ACT_POST_WORDS = "__post-words"
ACT_POST_CREATE = "__post-create"
ACT_DRAFT_DONE = "__draft-done"
POST_ACTIONS = {ACT_POST_WORDS: "action:post-words", ACT_POST_CREATE: "action:post-create",
                ACT_DRAFT_DONE: "action:draft-done"}
POST_ACTION_NAMES = {ACT_POST_WORDS: "post_words", ACT_POST_CREATE: "post_create",
                     ACT_DRAFT_DONE: "draft_done"}
CARD_KEY = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z]{2,4}-[0-9]{1,2}\Z")
POST_ID = re.compile(r"\A[a-z0-9][a-z0-9-]{0,159}\Z")
POST_BODY_MAX = 32 * 1024
ENTRY_ID = re.compile(r"\A[0-9a-f]{12}\Z")

# The site under both of its addresses: the older one forwards to the newer one. The older one is in two parts
# because the rename script changes it wherever it stands whole.
SITE_HOSTS = ("www.praxisatwork" + ".com", "www.moxleyai.com")

DEFAULT_SETTINGS = {"menu": "top", "look": "light"}  # light until the person picks dark (2026-12-11)
MENUS = ("top", "side")
LOOKS = ("dark", "light")

BRIDGE_WAIT = 4.0     # seconds an add-on's command may run
BRIDGE_KEEP = 30.0    # seconds its answer is kept
BRIDGE_LINE = re.compile(r"^http://127\.0\.0\.1:(\d{1,5})/[^\s\"'<>\\`]*$")
BUSINESS_ARG = "{business_folder}"
CARD_FILE = ("home", "card.json")   # an add-on's card file, inside its own install folder
CARD_BYTES = 1024 * 1024           # the most a card command may print
CARD_MAX = 200                     # projects taken from one card
NO_WINDOW = 0x08000000                     # Windows: start with no console window

TYPES = {
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".txt": "text/plain; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".gif": "image/gif", ".webp": "image/webp", ".ico": "image/x-icon",
    ".woff2": "font/woff2", ".woff": "font/woff",
}

# The home page: its own files only, fonts as data:, frames of pages on this computer and of the
# Moxley guides (the Guides window, 2026-12-11), and never framed by a page of another origin.
HOME_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; media-src 'self'; font-src 'self' data:; connect-src 'self'; "
            "frame-src 'self' http://127.0.0.1:* " + " ".join("https://" + h for h in SITE_HOSTS) + "; frame-ancestors 'self'; "
            "base-uri 'none'; form-action 'none'")
# A sample page runs its own scripts, inline ones included, and loads only its own files. It is
# not sandboxed: a sandboxed page has no origin of its own, so the home's look message, aimed
# at this server's origin, would never reach it. It may not call this server (connect-src
# 'none'), frame anything, or be framed by a page of another origin. A sample is a file this
# plugin ships. A page from the business folder is not, so it gets PAGE_CSP below instead, and
# the home sends it the look message with target "*".
SAMPLE_CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
              "img-src 'self' data:; font-src 'self' data:; media-src 'self'; connect-src 'none'; "
              "frame-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
# A page from the business folder (the fifth thing this server does: read only, no program run,
# no key needed). It runs its own inline scripts and styles and loads nothing but data:
# images, fonts and media. `sandbox` gives it no origin of its own: it cannot reach the home page
# around it, cannot call this server, and has no browser storage, in the frame and when opened
# by itself. Only scripts and new windows (a link to a post) are allowed back. Sent on every
# answer of the /h/<id>/page/ route, 200 or not. One way in is carried for it: a page of a
# shared folder whose entry has a `media:` block may ask the home, by message, for a photo the
# block allows, and the home fetches it and hands the bytes over (home.js section 9). So whoever
# can edit such a page can read, and send out through a new window, any photo the allowlist
# covers, and nothing else of this server. The same holds for a page of a `show: own` entry.
# media-src also takes blob: (2026-12-06): a video arrives as bytes the page already
# holds, and a blob address of those bytes plays it without an 80 MB data: string. A blob the
# page makes holds only bytes it already has, so this adds no reach.
PAGE_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
            "font-src data:; media-src data: blob:; connect-src 'none'; frame-src 'none'; frame-ancestors 'self'; "
            "base-uri 'none'; form-action 'none'; sandbox allow-scripts allow-popups "
            "allow-popups-to-escape-sandbox")
PAGE_TYPE = "text/html; charset=utf-8"
# A photo, if it is ever opened as a page by itself: nothing in it may run or load.
MEDIA_CSP = "default-src 'none'; sandbox"
MEDIA_CHUNK = 256 * 1024
# /linked/<entry id>/media/<path>, read from the request path before it is decoded.
MEDIA_PATH = re.compile(r"\Alinked/([0-9a-f]{12})/media/(.+)\Z")



# ---------------------------------------------------------------- places (read at call time)

def home_root():
    return os.path.expanduser("~")


def state_dir():
    """~/.merlin/home: every file this server and the hook keep, and nothing else."""
    return os.path.join(home_root(), ".merlin", "home")


def state_file(name):
    return os.path.join(state_dir(), name)


def ensure_state_dir():
    d = state_dir()
    if not os.path.isdir(d):
        try:
            os.makedirs(d, 0o700)
        except OSError as exc:
            if exc.errno != errno.EEXIST:
                raise
    return d


def here_parts():
    return os.path.abspath(__file__).split(os.sep)


def skill_dir():
    """The folder this file sits in, skills/home inside the plugin."""
    return os.sep.join(here_parts()[:-1])


def shell_dir():
    return os.path.join(skill_dir(), "shell")


def default_addons_file():
    return os.path.join(skill_dir(), "addons", "addons.json")


def port_range():
    raw = os.environ.get("MERLIN_HOME_PORTS") or ""
    try:
        lo, hi = (int(x) for x in raw.split("-", 1))
        if 1024 <= lo <= hi <= 65535 and hi - lo < 50:
            return list(range(lo, hi + 1))
    except ValueError:
        pass
    return list(range(PORTS_DEFAULT[0], PORTS_DEFAULT[1] + 1))


def own_version():
    """The first 16 hex characters of the code's SHA-256, unless MERLIN_HOME_VERSION is set.
    The hook computes the same value from the script it would start, so a server running
    older code reports a different version and is replaced."""
    return script_version(os.path.abspath(__file__))


# Files beside the server script whose code the running server holds once loaded, so a change
# to any of them must replace a running server too. A missing one counts as empty.
VERSION_BESIDE = ("home_posts.py", "home_drafts.py")


def script_version(path):
    """The version of the server script at PATH: SHA-256 over its own bytes, then each file of
    VERSION_BESIDE in its folder (name and bytes), first 16 hex characters."""
    v = os.environ.get("MERLIN_HOME_VERSION")
    if v:
        return v
    with open(path, "rb") as fh:
        h = hashlib.sha256(fh.read())
    folder = os.path.dirname(os.path.abspath(path))
    for name in VERSION_BESIDE:
        h.update(b"\x00" + name.encode("ascii") + b"\x00")
        try:
            with open(os.path.join(folder, name), "rb") as fh:
                h.update(fh.read())
        except OSError:
            pass
    return h.hexdigest()[:16]


def server_argv(port, python=None):
    """The command the hook starts the server with."""
    return [python or sys.executable, "-I", "-B", os.path.abspath(__file__), "--port", str(port)]


def home_address(port, fid):
    """The home page address for one registered folder. Always the literal 127.0.0.1."""
    return "http://%s:%d/h/%s/home.html" % (HOST, port, fid)


# ---------------------------------------------------------------- small files

def safe_files():
    """lib/safe_files.py: saving and deleting while a sync program holds a file. Loaded when a file is written, not at
    the top: the start-up hook loads this file and has 5 seconds."""
    lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "lib")
    if lib not in sys.path:
        sys.path.insert(1, lib)
    import safe_files as module
    return module


def replace_retry(src, dst):
    """Put src in place of dst, tried again while Windows says another program has one of them open, then
    written in place."""
    safe_files().replace_file(src, dst)


def write_whole(path, data):
    """Write bytes to path whole and at once: a new file beside it, then a replace."""
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident() % 100000)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        replace_retry(tmp, path)
    except BaseException:
        safe_files().remove_quietly(tmp)
        raise


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, RecursionError, MemoryError):
        return None


class FileLock:
    """A lock file made with O_EXCL; one left by a run that died over 10 seconds ago is stale."""

    def __init__(self, path):
        self.path = path
        self.held = False

    def __enter__(self):
        for _ in range(40):
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
                self.held = True
                return self
            except OSError as exc:
                if exc.errno != errno.EEXIST:
                    raise
                try:
                    if time.time() - os.path.getmtime(self.path) > 10:
                        os.remove(self.path)  # safe: on this computer only, outside the business folder: no sync program holds it
                        continue
                except OSError:
                    pass
            time.sleep(0.05)
        raise OSError("busy")

    def __exit__(self, *exc):
        if self.held:
            try:
                os.remove(self.path)  # safe: on this computer only, outside the business folder: no sync program holds it
            except OSError:
                pass
        return False


# ---------------------------------------------------------------- secret, ids, registry

def read_secret():
    """This account's 32-byte home secret, or None while there is none. Never sent."""
    try:
        with open(state_file("secret"), "rb") as fh:
            s = fh.read()
    except OSError:
        return None
    return s if len(s) == 32 else None


def ensure_secret():
    """The secret, made once if there is none. Raises OSError when it cannot be made."""
    s = read_secret()
    if s is not None:
        return s
    ensure_state_dir()
    with FileLock(state_file("secret.lock")):
        s = read_secret()
        if s is None:
            write_whole(state_file("secret"), os.urandom(32))
            s = read_secret()
    if s is None:
        raise OSError("no secret")
    return s


PROBE_FIRST_LINE = b"merlin-home probe 1\n"   # no folder path and no action label starts so
PROBE_VALUE = re.compile(r"[0-9a-f]{32}")
PROBE_VERSION = re.compile(r"[0-9A-Za-z._+-]{1,64}")


def probe_proof(secret, value, port, pid, version):
    """What a home server answers to a probe, and what the caller works out to check it:
    HMAC-SHA256 with this account's home secret over a fixed first line, the caller's fresh
    value, and the server's own port, process number and version. Only a program that can read
    the secret can make it, the fresh value means an old answer cannot be sent again, and the
    port means an answer cannot be passed on from a server on another port. "" when a part
    is not in its fixed form. Never a key to anything."""
    if not secret or not isinstance(value, str) or not PROBE_VALUE.fullmatch(value):
        return ""
    if not isinstance(version, str) or not PROBE_VERSION.fullmatch(version):
        return ""
    for n in (port, pid):
        if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
            return ""
    msg = PROBE_FIRST_LINE + ("%s\n%d\n%d\n%s" % (value, port, pid, version)).encode("ascii")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def real_path(path):
    return os.path.realpath(os.path.abspath(path))


def folder_id(secret, path):
    """The folder's address part: 20 hex characters of HMAC-SHA256 over its real path."""
    return hmac.new(secret, real_path(path).encode("utf-8", "surrogateescape"),
                    hashlib.sha256).hexdigest()[:20]


def action_key(secret, action, fid):
    """The key one action carries for one folder: 32 hex characters of HMAC-SHA256 over the
    action's label and the folder id. A probe's proof is made over a different first line, so
    it is never a key."""
    label = ACTIONS.get(action) or POST_ACTIONS.get(action)
    if not label or not secret or not fid:
        return ""
    return hmac.new(secret, ("%s:%s" % (label, fid)).encode("ascii"), hashlib.sha256).hexdigest()[:32]


def read_registry():
    """{id: {"kind": "business", "path": real path}} from ~/.merlin/home/folders.json."""
    data = read_json(state_file("folders.json"))
    folders = data.get("folders") if isinstance(data, dict) else None
    return folders if isinstance(folders, dict) else {}


def register(path, secret=None):
    """Record a business folder and return its id. Writes only when it is new."""
    secret = secret or ensure_secret()
    real = real_path(path)
    fid = folder_id(secret, real)
    entry = {"kind": "business", "path": real}
    if read_registry().get(fid) == entry:
        return fid
    ensure_state_dir()
    with FileLock(state_file("folders.lock")):
        folders = read_registry()
        if folders.get(fid) != entry:
            folders[fid] = entry
            body = json.dumps({"schema": 1, "folders": folders}, indent=1, sort_keys=True)
            write_whole(state_file("folders.json"), body.encode("utf-8"))
    return fid


def recorded_port():
    """The port the last server that started wrote in server.json, or None."""
    data = read_json(state_file("server.json"))
    p = data.get("port") if isinstance(data, dict) else None
    return p if isinstance(p, int) else None


def probe(port, secret, timeout=0.25):
    """('ours', info) when a home server that holds this account's secret answers on the port,
    info being its name, version, process number and port; ('closed', None) when nothing
    listens; ('other', None) when anything else holds it. "Ours" is proved, never claimed: the
    answer must carry probe_proof() over a value made fresh for this one call and over the
    port this call dialled. So the process number in info is one a holder of the secret gave."""
    conn = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        conn.connect()
    except OSError:
        conn.close()
        return "closed", None
    try:
        value = os.urandom(16).hex()
        conn.request("GET", "/__merlin?c=" + value, headers={"Host": "%s:%d" % (HOST, port)})
        r = conn.getresponse()
        body = r.read(4096)
        if r.status == 200 and secret:
            info = json.loads(body.decode("utf-8"))
            if isinstance(info, dict) and info.get("name") == NAME:
                pid, version, proof = info.get("pid"), info.get("version"), info.get("proof")
                want = probe_proof(secret, value, port, pid, version)
                if (want and isinstance(proof, str)
                        and hmac.compare_digest(proof.encode("utf-8", "replace"), want.encode("ascii"))):
                    ours = {"name": NAME, "version": version, "pid": pid, "port": port}
                    ours.update((k, info[k]) for k in ("core", "core_version") if isinstance(info.get(k), str))
                    return "ours", ours
        return "other", None
    except (OSError, ValueError, http.client.HTTPException):
        return "other", None
    finally:
        conn.close()


# ---------------------------------------------------------------- settings

def clean_settings(data):
    """Both values, each one of its two allowed words, else its default."""
    out = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        if data.get("menu") in MENUS:
            out["menu"] = data["menu"]
        if data.get("look") in LOOKS:
            out["look"] = data["look"]
    return out


def read_settings():
    return clean_settings(read_json(state_file("settings.json")))


def write_settings(menu, look):
    if menu not in MENUS or look not in LOOKS:
        raise ValueError("bad settings")
    ensure_state_dir()
    body = json.dumps({"schema": 1, "menu": menu, "look": look}, sort_keys=True)
    write_whole(state_file("settings.json"), body.encode("utf-8"))


# ---------------------------------------------------------------- paths

def inside(root, path):
    """True when path is root or below it. Both are real paths."""
    try:
        return os.path.commonpath([root, path]) == root
    except ValueError:  # different drives on Windows
        return False


def same_path(a, b):
    return os.path.normcase(a) == os.path.normcase(b)


def parts_ok(parts):
    for p in parts:
        if not p or p.startswith(".") or p.endswith(".") or p.endswith(" "):
            return False
        if p.lower() == "claude.md":
            return False
    return True


def clean_parts(raw):
    """Split a request path into safe parts, or None to refuse. Refused: a backslash, a colon,
    %5c, NUL, an empty part (a folder), '.', '..', any part starting with a dot, CLAUDE.md in
    any case, a part ending in a dot or a space."""
    if "\\" in raw or "%5c" in raw.lower() or "%00" in raw:
        return None
    path = unquote(raw)
    if "\\" in path or ":" in path or "\x00" in path:
        return None
    parts = path.split("/")
    return parts if parts_ok(parts) else None


def rel_parts(root, target):
    return os.path.relpath(target, root).replace("\\", "/").split("/")


def file_inside(root, parts):
    """The real path of the file parts name below root, or None when it is not a regular file
    inside root, or when where it really leads breaks the same rules."""
    try:
        root = real_path(root)
        target = os.path.realpath(os.path.join(root, *parts))
    except (OSError, ValueError):
        return None
    if not os.path.isdir(root) or not inside(root, target) or same_path(root, target):
        return None
    if not os.path.isfile(target) or not parts_ok(rel_parts(root, target)):
        return None
    return target


def etag(st):
    return '"%x-%x"' % (st.st_size, st.st_mtime_ns)


# ---------------------------------------------------------------- opening things

def open_record(kind, target):
    """With MERLIN_HOME_OPEN_RECORD set, record the open there instead. True when recorded."""
    rec = os.environ.get("MERLIN_HOME_OPEN_RECORD")
    if not rec:
        return None
    try:
        with open(rec, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": kind, "target": target}) + "\n")
        return True
    except OSError:
        return False


def child_kw():
    kw = {"stdin": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = NO_WINDOW
    return kw


def open_url(url):
    """Hand an address to this computer: an https:// address opens in the default browser, a
    claude:// address in the Claude app. True when it went."""
    recorded = open_record("url", url)
    if recorded is not None:
        return recorded
    try:
        if os.name == "nt":
            os.startfile(url)
            return True
        if sys.platform == "darwin":
            return subprocess.run(["/usr/bin/open", url], timeout=15, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, **child_kw()).returncode == 0
        return bool(webbrowser.open(url))
    except (OSError, subprocess.SubprocessError, webbrowser.Error):
        return False


def open_folder(path):
    """Show a folder in Finder or File Explorer. True when it went. On a Mac a folder whose
    name has an extension may be a bundle that open would start, so that one is shown
    selected in its parent instead; nothing is ever run."""
    recorded = open_record("folder", path)
    if recorded is not None:
        return recorded
    if not os.path.isabs(path) or not os.path.isdir(path):
        return False
    try:
        if os.name == "nt":
            os.startfile(path)
            return True
        if sys.platform == "darwin":
            argv = ["/usr/bin/open"]
            if os.path.splitext(os.path.basename(path.rstrip(os.sep)))[1]:
                argv.append("-R")
            return subprocess.run(argv + ["--", path], timeout=15, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, **child_kw()).returncode == 0
        opener = shutil.which("xdg-open")
        if not opener:
            return False
        return subprocess.run([opener, path], timeout=15, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, **child_kw()).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def site_url_ok(url):
    """True only for an https address on one of SITE_HOSTS: no user info, no port, nothing else."""
    if not isinstance(url, str) or not url.startswith(tuple("https://%s/" % h for h in SITE_HOSTS)) or len(url) > 2000:
        return False
    if any(ord(c) < 33 or ord(c) == 127 or c in '"<>\\`' for c in url):
        return False
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return False
    return (u.scheme == "https" and u.netloc in SITE_HOSTS and u.hostname == u.netloc
            and port is None and u.username is None and u.password is None)


# ---------------------------------------------------------------- the page's data

_HOME_DATA = []
_HOME_POSTS = []
_HOME_DRAFTS = []
_HOME_DATA_LOCK = threading.Lock()


def _load_beside(name, as_name, box):
    with _HOME_DATA_LOCK:
        if not box:
            path = os.path.join(skill_dir(), name)
            spec = importlib.util.spec_from_file_location(as_name, path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            box.append(mod)
        return box[0]


def home_data():
    """home_data.py beside this file, loaded by its path once (-I leaves this folder off the
    import path)."""
    return _load_beside("home_data.py", "merlin_home_data", _HOME_DATA)


def home_posts():
    """home_posts.py beside this file, loaded the same way: the post previewer's records."""
    return _load_beside("home_posts.py", "merlin_home_posts", _HOME_POSTS)


# The ports the two live previews use (send-email's preview-server.mjs, draft-text's
# text-preview-server.mjs), their fallback ports included.
PREVIEW_PORTS = {"email": range(5604, 5614), "text": range(5614, 5624)}


def preview_serves(port, path, timeout=0.5):
    """True when the preview on 127.0.0.1:PORT says, at /draft, that it holds the file PATH (a real
    path). Any other answer, another draft's preview included, is False."""
    conn = http.client.HTTPConnection(HOST_LOOPBACK, port, timeout=timeout)
    try:
        conn.request("GET", "/draft", headers={"Host": "127.0.0.1:%d" % port})
        res = conn.getresponse()
        if res.status != 200:
            return False
        doc = json.loads(res.read(8 * 1024 * 1024).decode("utf-8"))
        if not isinstance(doc, dict) or not isinstance(doc.get("dir"), str) or not isinstance(doc.get("file"), str):
            return False
        return os.path.realpath(os.path.join(doc["dir"], doc["file"])) == os.path.realpath(path)
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def preview_address(kind, port, path):
    """The address of the live preview that holds the draft PATH, or None."""
    for p in [port] + [x for x in PREVIEW_PORTS.get(kind, ()) if x != port]:
        if preview_serves(p, path, 2.0 if p == port else 0.5):  # a long draft answers slowly
            return "http://127.0.0.1:%d/" % p
    return None


HOST_LOOPBACK = "127.0.0.1"


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# The marks an email draft may carry, read as send-email's render-email.mjs reads them.
_MD_BOLD = re.compile(r"\*\*([^\s*][^*]*?[^\s*]|[^\s*])\*\*")
_MD_ITALIC = re.compile(r"\*([^\s*][^*]*?[^\s*]|[^\s*])\*")
_MD_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_MD_CODE = re.compile(r"`([^`\n]+)`")
_MD_IMAGE = re.compile(r"\A!\[([^\]]*)\]\(([^)]+)\)\Z")
_MD_OL = re.compile(r"\A(\d{1,3})[.)]\s+(\S.*)\Z")
_MD_UL = re.compile(r"\A[-*•]\s+(\S.*)\Z")
_MD_ICON = re.compile(r"\A\[icon:([^\]\s]*)\]\s*(.*)\Z")
_MD_MARK = re.compile(r"\A\[(summary|/summary|card|/card|reference|/reference|label)\](?:\s+(.*))?\Z")
_MD_FENCE = re.compile(r"\A```[A-Za-z0-9_-]*\Z")
_VIEW_IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}
VIEW_IMAGE_LIMIT = 8 * 1024 * 1024    # bytes: one picture of an email draft
VIEW_IMAGES_TOTAL = 32 * 1024 * 1024  # bytes: all of them
RENDER_LIMIT = 4 * 1024 * 1024        # bytes: the sent form of an email, beside its .md
RENDER_MARK = "<!-- generated-by: draft-email -->"   # send-email's render-email.mjs writes it first
_RENDER_BODY = re.compile(r"<body\b[^>]*>(.*)</body>", re.DOTALL | re.IGNORECASE)
_RENDER_ACTIVE = re.compile(r"<\s*(?:script|iframe|object|embed|form|meta|base|link)\b|<[^>]*[\s/\"']on[a-z]+\s*=|=\s*[\"']?\s*javascript:", re.IGNORECASE)
_RENDER_IMG = re.compile(r'(<img\b[^>]*?\ssrc=")([^"]*)(")', re.IGNORECASE)
# Saved drafts hold either address: new ones https://www.moxleyai.com/. The older one is in two parts because the
# rename script changes it wherever it stands whole.
_ICON_URL = re.compile(r"\Ahttps://www\.(?:praxisatwork" + r"|moxleyai)\.com/email/icons/(v[0-9]{1,3})/([a-z0-9-]{1,40})\.png\Z")
ICON_VERSION = "v1"                   # the icon set an [icon:name] line in a draft means


def _md_inline(text):
    """Bold, italic, code and web or mail links as HTML. Everything is escaped before a tag is
    added, and an address of any other kind stays the text it was."""
    held = []

    def hold(html):
        held.append(html)
        return "\x00%d\x00" % (len(held) - 1)

    def emphasis(t):
        return _MD_ITALIC.sub(r"<em>\1</em>", _MD_BOLD.sub(r"<strong>\1</strong>", t))

    def link(m):
        if not re.match(r"(?:https?://|mailto:)", m.group(2), re.IGNORECASE):
            return m.group(0)
        return hold('<a href="%s" target="_blank" rel="noopener">%s</a>' % (_esc(m.group(2)), emphasis(_esc(m.group(1)))))

    t = _MD_CODE.sub(lambda m: hold("<code>%s</code>" % _esc(m.group(1))), text.replace("\x00", ""))
    t = emphasis(_esc(_MD_LINK.sub(link, t))).replace("\n", "<br>")
    for _ in range(2):  # a link's words may hold a code span
        t = re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], t)
    return t


def _md_blocks(body):
    """The body's paragraphs: split on blank lines; a fenced block or a layout mark stands alone."""
    out, buf, lines, i = [], [], body.split("\n"), 0

    def flush():
        out.extend(p.strip() for p in re.split(r"\n\s*\n", "\n".join(buf)) if p.strip())
        del buf[:]

    while i < len(lines):
        s = lines[i].strip()
        if _MD_FENCE.match(s):
            j = i + 1
            while j < len(lines) and lines[j].strip() != "```":
                j += 1
            if j < len(lines):
                flush()
                out.append("\n".join(lines[i:j + 1]))
                i = j + 1
                continue
        if _MD_MARK.match(s):
            flush()
            out.append(s)
        else:
            buf.append(lines[i])
        i += 1
    flush()
    return out


def email_icon(version, name):
    """A section icon of the sent email as a data: address, from email-icons/ beside this file, or None."""
    if not re.match(r"v[0-9]{1,3}\Z", version) or not re.match(r"[a-z0-9-]{1,40}\Z", name):
        return None
    try:
        with open(os.path.join(skill_dir(), "email-icons", version, name + ".png"), "rb") as fh:
            return "data:image/png;base64," + base64.b64encode(fh.read(64 * 1024)).decode("ascii")
    except OSError:
        return None


def _cid(src):
    """The content id the renderer gives a picture file: cidFor in render-email.mjs."""
    stem = os.path.splitext(os.path.basename(src))[0].lower()
    return "img-" + (re.sub(r"[^a-z0-9]+", "-", stem).strip("-")[:100] or "image")


def sent_body(md, md_stat, text, biz, hp, image):
    """The inside of the email as it sends, from the .html beside the draft MD, or None when there is
    no such file this may show (see /view at the top). IMAGE(src) gives a picture's data: address."""
    head, body = _draft_head(text)
    found = hp.checked_file(os.path.splitext(md)[0] + ".html", biz, (".html",), RENDER_LIMIT)
    if not found:
        return None
    if head.get("status", "").lower() != "sent" and found[1].st_mtime_ns < md_stat.st_mtime_ns:
        return None
    data = hp.read_checked(found[0], found[1], RENDER_LIMIT)
    doc = data.decode("utf-8", "replace") if data is not None else ""
    inside = _RENDER_BODY.search(doc)
    if RENDER_MARK not in doc[:600] or not inside:
        return None
    inside = re.sub(r"<!--.*?-->", "", inside.group(1), flags=re.DOTALL)
    if _RENDER_ACTIVE.search(inside):
        return None
    pictures = {}
    for p in _md_blocks(body):
        pic = _MD_IMAGE.match(p)
        if pic:
            pictures.setdefault(_cid(pic.group(2).strip()), pic.group(2).strip())

    def embed(m):
        src, icon = m.group(2), _ICON_URL.match(m.group(2))
        if icon:
            src = email_icon(icon.group(1), icon.group(2)) or src
        elif src.startswith("cid:") and src[4:] in pictures:
            src = image(pictures[src[4:]]) or src
        return m.group(1) + src + m.group(3)
    return _RENDER_IMG.sub(embed, inside)


def _draft_head(text):
    """(frontmatter {key: value}, body) of a draft's .md."""
    head, body = {}, text.lstrip("\ufeff").replace("\r\n", "\n")
    if body.startswith("---\n"):
        end = body.find("\n---", 4)
        if end != -1:
            last = ""
            for line in body[4:end].split("\n"):
                k, sep, v = line.partition(":")
                if last == "attachments" and line.strip().startswith("- "):   # one file per line
                    head[last] = ", ".join(x for x in (head.get(last), line.strip()[2:].strip()) if x)
                elif sep and k.strip():
                    last = k.strip().lower()
                    if v.strip():
                        head[last] = v.strip()
            body = body[end + 4:].lstrip("\n")
    return head, body


def _email_html(body, image):
    """An email draft's body as it reads when sent. IMAGE(src) gives a data: address or None."""
    out, boxes = [], []
    for p in _md_blocks(body)[:400]:
        lines = [x.strip() for x in p.split("\n") if x.strip()]
        mark, pic = _MD_MARK.match(p), _MD_IMAGE.match(p)
        icon = _MD_ICON.match(lines[0]) if lines else None
        if mark:
            kind, words = mark.group(1), _md_inline(mark.group(2) or "")
            if kind.startswith("/"):
                if boxes and boxes[-1] == kind[1:]:
                    boxes.pop()
                    out.append("</div>")
            elif kind == "label":
                out.append('<p class="label">%s</p>' % words)
            else:
                if kind == "reference":
                    out.append("</div>" * len(boxes) + '<p class="label ref">%s</p>' % words)
                    del boxes[:]
                boxes.append(kind)
                out.append('<div class="box %s">' % kind)
                if kind == "summary" and words:
                    out.append('<p class="para"><strong>%s</strong></p>' % words)
        elif _MD_FENCE.match(lines[0]) and len(lines) > 1 and lines[-1] == "```":
            out.append("<pre>%s</pre>" % _esc("\n".join(p.split("\n")[1:-1])))
        elif pic:
            src = image(pic.group(2).strip()) if image else None
            out.append('<p class="para"><img src="%s" alt="%s"></p>' % (src, _esc(pic.group(1))) if src else
                       '<p class="para nopic">Picture: %s</p>' % _esc(pic.group(1) or os.path.basename(pic.group(2))))
        elif icon:
            src = email_icon(ICON_VERSION, icon.group(1).lower())
            out.append('<p class="head">%s%s</p>' % (
                '<img src="%s" alt="" width="32" height="32">' % src if src else "", _md_inline(icon.group(2))))
            if len(lines) > 1:
                out.append('<p class="para">%s</p>' % _md_inline("\n".join(lines[1:])))
        elif all(_MD_OL.match(x) for x in lines) or all(_MD_UL.match(x) for x in lines):
            rows = []
            for x in lines:
                m = _MD_OL.match(x)
                sign, words = (m.group(1) + ".", m.group(2)) if m else ("•", _MD_UL.match(x).group(1))
                if words.startswith("[ ] "):
                    sign, words = "☐", words[4:]
                rows.append('<tr><td class="mk">%s</td><td>%s</td></tr>' % (sign, _md_inline(words)))
            out.append('<table class="list">%s</table>' % "".join(rows))
        else:
            out.append('<p class="para">%s</p>' % _md_inline(p))
    return "".join(out) + "</div>" * len(boxes)


def draft_view_page(rec, text, image=None, sent=None):
    """An email or text draft as a read-only page with no script: its header lines, then SENT (from
    sent_body: the email as it goes out), else the .md's own words, every character escaped: an
    email formatted, or a text as one bubble per message."""
    head, body = _draft_head(text)
    head = {k: v if k == "footer" else v.strip('"').strip("'") for k, v in head.items()}
    rows = "".join('<tr><th>%s</th><td>%s</td></tr>' % (k.capitalize(), _esc(head[k][:300]))
                   for k in ("from", "to", "cc", "subject", "phone", "via") if head.get(k))
    files = [os.path.basename(x.strip().strip('"').strip("'")) for x in head.get("attachments", "").split(",") if x.strip()]
    if files and rec["kind"] == "email":
        rows += '<tr><th>Attached</th><td>%s</td></tr>' % "<br>".join(_esc(x) for x in files[:20])
    if rec["kind"] == "text":
        items = "".join('<p class="bubble">%s</p>' % _esc(p.strip()).replace("\n", "<br>")
                        for p in [x for x in re.split(r"\n\s*\n", body) if x.strip()][:200])
    elif sent:
        items = '<div class="sent">%s</div>' % sent
    else:
        items = ('<p class="para">%s</p>' % _esc(head["greeting"]) if head.get("greeting") else "") + _email_html(body, image)
        items += '<p class="after">Your signature is added when it sends.</p>'
        if head.get("footer"):
            items += '<p class="after foot">%s</p>' % _md_inline(head["footer"])
    return ("<!doctype html><html><head><meta charset=\"utf-8\"><title>%s</title><style>"
            "body{font:14px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;margin:0;padding:20px 24px;color:#15233a;background:#fff}"
            ".mail{max-width:640px;margin:0 auto;overflow-wrap:anywhere}.mail.full{max-width:780px}"
            ".env{border-collapse:collapse;margin:0 0 14px;font-size:13px}.env th{text-align:left;color:#52627d;"
            "font-weight:500;padding:2px 14px 2px 0;vertical-align:top}.env td{padding:2px 0}.para{margin:0 0 15px}"
            ".head{margin:22px 0 12px;font-size:15px;font-weight:700}.list{border-collapse:collapse;margin:0 0 15px}"
            ".list td{vertical-align:top;padding:0 0 6px}.list .mk{text-align:right;white-space:nowrap;padding-right:8px}"
            "a{color:#15233a}img{max-width:100%%;height:auto;display:block}.nopic{color:#52627d;font-style:italic}"
            "code{background:#e9edf3;border-radius:3px;padding:1px 5px;font:12.5px Menlo,Consolas,monospace}"
            "pre{background:#f2f5fa;border:1px solid #dbe0ea;border-radius:6px;padding:12px 14px;margin:0 0 15px;font:13px/1.55 Menlo,Consolas,monospace;white-space:pre-wrap}"
            ".box{border:1px solid #dbe0ea;border-radius:10px;padding:16px 18px 2px;margin:0 0 16px}.summary{border-left:4px solid #a3ff12}"
            ".reference{background:#f2f5fa}.label{margin:18px 0 8px;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#52627d;font-weight:700}"
            ".ref{border-top:2px solid #15233a;padding-top:10px}.after{margin:20px 0 0;font-size:12px;color:#52627d}"
            ".foot{border-top:1px solid #ddd;padding-top:12px}.head img{display:inline-block;vertical-align:middle;margin-right:10px}"
            ".bubble{max-width:75%%;width:fit-content;margin:0 0 8px auto;background:#0a84ff;color:#fff;padding:8px 12px;"
            "border-radius:16px}hr{border:0;border-top:1px solid #dbe0ea;margin:0 0 16px}"
            "</style></head><body><div class=\"mail%s\">%s%s</div></body></html>"
            % (_esc(rec["title"]), " full" if sent else "", ('<table class="env">%s</table><hr>' % rows) if rows else "", items)).encode("utf-8")


def draft_images(md, biz, hp):
    """IMAGE(src) for draft_view_page: a picture named beside the draft MD, as a data: address. The
    file passes the same checks as every file this server shows, inside the business folder."""
    left = [VIEW_IMAGES_TOTAL]

    def image(src):
        if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", src) or "\x00" in src:
            return None
        path = os.path.normpath(os.path.join(os.path.dirname(md), src))
        found = hp.checked_file(path, biz, tuple(_VIEW_IMAGES), min(VIEW_IMAGE_LIMIT, left[0]))
        data = hp.read_checked(found[0], found[1], VIEW_IMAGE_LIMIT) if found else None
        if data is None:
            return None
        left[0] -= len(data)
        return "data:%s;base64,%s" % (_VIEW_IMAGES[os.path.splitext(found[0])[1].lower()], base64.b64encode(data).decode("ascii"))
    return image


def home_drafts():
    """home_drafts.py beside this file, loaded the same way: drafts waiting for approval."""
    return _load_beside("home_drafts.py", "merlin_home_drafts", _HOME_DRAFTS)


def addon_definitions(addons_file):
    """{add-on id: definition} from the add-on list, read again on every call."""
    data = read_json(addons_file) if addons_file else None
    rows = data.get("addons") if isinstance(data, dict) else data
    out = {}
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and isinstance(r.get("id"), str):
            out.setdefault(r["id"], r)
    return out


def version_key(v):
    m = re.match(r"^\s*v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(v or ""))
    return [int(m.group(i) or 0) for i in (1, 2, 3)] if m else [-1, -1, -1]


def within(child, parent):
    c, p = real_path(child), real_path(parent)
    return c == p or c.startswith(p.rstrip(os.sep) + os.sep)


def install_folder(plugin, business):
    """The install folder of the highest installed version of a plugin that applies to this
    business folder, by the same rules home_data uses for the add-on state. None if none."""
    data = read_json(os.path.join(home_root(), ".claude", "plugins", "installed_plugins.json"))
    plugins = data.get("plugins") if isinstance(data, dict) else None
    entries = plugins.get(plugin) if isinstance(plugins, dict) and isinstance(plugin, str) else None
    if isinstance(entries, dict):
        entries = [entries]
    best = None
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("installPath"), str):
            continue
        scope = e.get("scope") or "user"
        pp = e.get("projectPath")
        if scope in ("project", "local") and not (pp and business and within(business, pp)):
            continue
        k = version_key(e.get("version"))
        if best is None or k > best[0]:
            best = (k, e["installPath"])
    if best is None or not os.path.isdir(best[1]):
        return None
    return real_path(best[1])


def bridge_command(definition, plugin_dir, business):
    """The argument list for an add-on's one named command, or None when it is not allowed:
    a script that is not a regular file inside the plugin's install folder, or arguments
    that are not plain strings."""
    bridge = definition.get("bridge") if isinstance(definition, dict) else None
    if not isinstance(bridge, dict) or not plugin_dir:
        return None
    script, args = bridge.get("script"), bridge.get("args", [])
    if not isinstance(script, str) or not script or not isinstance(args, list):
        return None
    if any(not isinstance(a, str) for a in args):
        return None
    if os.path.isabs(script) or "\x00" in script:
        return None
    parts = script.replace("\\", "/").split("/")
    if not parts_ok(parts):
        return None
    target = file_inside(plugin_dir, parts)
    if not target:
        return None
    return [sys.executable, "-I", "-B", target] + [business if a == BUSINESS_ARG else a for a in args]


def child_env():
    """The add-on command's environment: this one, minus the test switch."""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.pop("MERLIN_HOME_OPEN_RECORD", None)
    return env


def run_command(argv, cwd):
    """What the command prints (bytes, at most CARD_BYTES), or None when it fails, prints more than
    CARD_BYTES or runs past BRIDGE_WAIT. Its output is read in pieces with a cap, never whole: past
    the cap, or past the time, reading stops and the command is ended."""
    try:
        proc = subprocess.Popen(argv, cwd=cwd, env=child_env(), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, **child_kw())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    box = {"parts": [], "size": 0, "over": False}

    def read():
        try:
            while True:
                chunk = proc.stdout.read1(65536) if hasattr(proc.stdout, "read1") else proc.stdout.read(65536)
                if not chunk:
                    return
                box["size"] += len(chunk)
                if box["size"] > CARD_BYTES:
                    box["over"] = True
                    return
                box["parts"].append(chunk)
        except (OSError, ValueError):
            box["over"] = True

    t = threading.Thread(target=read)
    t.daemon = True
    t.start()
    end = time.monotonic() + BRIDGE_WAIT
    t.join(BRIDGE_WAIT)
    done = not t.is_alive() and not box["over"]
    code = None
    if done:
        try:
            code = proc.wait(max(0.1, end - time.monotonic()))
        except subprocess.TimeoutExpired:
            done = False
    if not done:
        try:
            proc.kill()
        except OSError:
            pass
    # A process the command started may still hold the pipe open. Closing the pipe here would wait
    # for the reader's blocked read, and so for that process. The pipe is closed only once the
    # reader has ended; otherwise the reader, a daemon thread, keeps it and ends when the pipe does.
    if not t.is_alive():
        try:
            proc.stdout.close()
        except OSError:
            pass
    try:
        proc.wait(0.5)
    except (subprocess.TimeoutExpired, OSError):
        pass
    if not done or code != 0:
        return None
    return b"".join(box["parts"])


def local_address(line):
    """line, when it is a page address on this computer (http://127.0.0.1:<port>/...), else None."""
    if not isinstance(line, str) or len(line) > 2000:
        return None
    m = BRIDGE_LINE.match(line)
    if not m or not 1 <= int(m.group(1)) <= 65535:
        return None
    return line


def run_bridge(argv, cwd):
    """The first line the command prints, when it is a page address on this computer, else None."""
    out = run_command(argv, cwd)
    if out is None:
        return None
    return local_address(out.decode("utf-8", "replace").split("\n", 1)[0].strip())


def card_command(plugin_dir, business):
    """The argument list of the one command an installed add-on's home/card.json names, or None
    when the add-on ships no card file or the file is broken: not JSON, no command, a script that
    is not a regular file inside the plugin's own install folder, arguments that are not strings."""
    if not plugin_dir:
        return None
    path = file_inside(plugin_dir, CARD_FILE)
    if not path:
        return None
    try:
        if os.path.getsize(path) > 65536:
            return None
    except OSError:
        return None
    doc = read_json(path)
    if not isinstance(doc, dict) or doc.get("schema") != 1:
        return None
    return bridge_command({"bridge": doc.get("command")}, plugin_dir, business)


def run_card(argv, cwd):
    """The add-on's card, the JSON document its command prints, or None."""
    out = run_command(argv, cwd)
    if out is None:
        return None
    try:
        doc = json.loads(out.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


FIELD_APP_ACTION = "__open-field-app"
FIELD_APP_PATH = re.compile(r"^/[bj]/[^/?#]+/(?:[^?#]*/)?" + FIELD_APP_ACTION + "$")


def card_addresses(p, origin):
    """A card project's two addresses, checked against each other: the dashboard must be on the
    card's one origin, and the field app button must be that dashboard server's own field app
    action, the dashboard's folder address plus /__open-field-app on the same origin."""
    dash = local_address(p.get("dashboard"))
    if dash and urlsplit(dash).netloc != origin:
        dash = None
    fa = local_address(p.get("field_app"))
    if fa:
        u = urlsplit(fa)
        ok = bool(FIELD_APP_PATH.match(u.path)) and u.netloc == origin
        if ok and dash:
            ok = u.path == urlsplit(dash).path.rsplit("/", 1)[0] + "/" + FIELD_APP_ACTION
        if not ok:
            fa = None
    return {"dashboard": dash, "field_app": fa}


def clean_card(doc, business, home):
    """The checked construction card for the page, or None when the command gave no usable card.
    Nothing in the command's answer is trusted: each project must be a folder holding the marker
    file inside the business folder, every address must be a page address on this computer, and
    the counts are capped. The page id and status line come from the home's own reading."""
    if not isinstance(doc, dict) or doc.get("schema") != 1 or not isinstance(doc.get("projects"), list):
        return None
    biz = real_path(business)
    known = {}
    for r in list(home.get("projects") or []) + list((home.get("construction_projects") or {}).get("items") or []):
        if isinstance(r, dict) and isinstance(r.get("path"), str):
            known.setdefault(real_path(r["path"]), r)
    pd = home_data()
    out, seen = [], set()
    # Every address in one card comes from the add-on's one dashboard server: the first dashboard
    # address sets its origin (the first field app address when no dashboard is built), and an
    # address on another origin is dropped.
    origin = None
    for key in ("dashboard", "field_app"):
        for p in doc["projects"][:CARD_MAX]:
            d = local_address(p.get(key)) if isinstance(p, dict) else None
            if d:
                origin = urlsplit(d).netloc
                break
        if origin:
            break
    for p in doc["projects"][:CARD_MAX]:
        if not isinstance(p, dict) or not isinstance(p.get("folder"), str) or "\x00" in p["folder"]:
            continue
        folder = real_path(p["folder"])
        if same_path(folder, biz) or not inside(biz, folder) or not os.path.isdir(folder):
            continue
        if not os.path.isfile(os.path.join(folder, "job.json")):
            continue
        pid = pd.page_id(folder)
        if pid in seen:
            continue
        seen.add(pid)
        name = p.get("name")
        name = name.strip()[:200] if isinstance(name, str) and name.strip() else os.path.basename(folder)
        stage = p.get("stage")
        stage = stage.strip()[:80] if isinstance(stage, str) and stage.strip() else None
        needs = p.get("needs_you")
        needs = needs if isinstance(needs, int) and not isinstance(needs, bool) and 0 <= needs <= 100000 else None
        mine = known.get(folder) or {}
        status = (mine.get("continuity") or {}).get("status") if isinstance(mine.get("continuity"), dict) else None
        out.append({"id": pid, "name": name, "path": folder, "rel": "/".join(rel_parts(biz, folder)),
                    "stage": stage, "needs_you": needs, "status": status if isinstance(status, str) else None,
                    **card_addresses(p, origin)})
    return {"projects": out, "count": len(out), "truncated": doc.get("truncated") is True,
            "timed_out": doc.get("timed_out") is True}


class BridgeCache:
    """The answer of each add-on's command, per folder and add-on, kept BRIDGE_KEEP seconds."""

    def __init__(self):
        self.lock = threading.Lock()
        self.kept = {}

    def get(self, key, make):
        with self.lock:
            hit = self.kept.get(key)
            if hit and time.monotonic() - hit[0] < BRIDGE_KEEP:
                return hit[1]
            value = make()
            self.kept[key] = (time.monotonic(), value)
            return value


def sample_address(fid, addon_id, definition, samples_root):
    """The address of an add-on's sample page, when that file exists under
    samples/<add-on id>/, else None."""
    sample = definition.get("sample") if isinstance(definition, dict) else None
    return sample_file_address(fid, addon_id, sample, samples_root)


def sample_addresses(fid, addon_id, samples, samples_root):
    """[{"id", "label", "url"}]: one per sample business whose file exists under
    samples/<add-on id>/. SAMPLES is the cleaned list home_data gives."""
    out = []
    for s in samples if isinstance(samples, list) else []:
        if not isinstance(s, dict) or not isinstance(s.get("id"), str) or not isinstance(s.get("label"), str):
            continue
        url = sample_file_address(fid, addon_id, s.get("file"), samples_root)
        if url:
            out.append({"id": s["id"], "label": s["label"], "url": url})
    return out


def sample_file_address(fid, addon_id, sample, samples_root):
    """The address of one sample file, when it exists under samples/<add-on id>/, else None."""
    if not isinstance(sample, str) or not sample or not isinstance(addon_id, str):
        return None
    parts = sample.replace("\\", "/").split("/")
    if len(parts) > 2 and parts[0] == "samples" and parts[1] == addon_id:
        parts = parts[2:]
    if not parts_ok([addon_id]) or not parts_ok(parts):
        return None
    if not file_inside(os.path.join(samples_root, addon_id), parts):
        return None
    return "/h/%s/samples/%s/%s" % (fid, quote(addon_id, safe=""), "/".join(quote(p, safe="") for p in parts))


# ---------------------------------------------------------------- the server

class Handler(BaseHTTPRequestHandler):
    server_version = "MerlinHome"
    sys_version = ""
    protocol_version = "HTTP/1.0"
    # Every read and write on the connection's socket gives up after 60 seconds without
    # progress, so a client that opens a connection and stalls cannot hold a thread for good.
    # A video sent in MEDIA_CHUNK pieces to a client that keeps reading is not cut: the limit
    # is per piece, not for the whole answer.
    timeout = 60

    def log_message(self, *args):  # nothing is logged per request
        pass

    def version_string(self):
        return self.server_version

    def page_route(self):
        """True when the page route has taken the request, or when its address has the
        /h/<id>/page shape read as the route reads it: the part after the folder id decoded
        first, so %70age and page%2F count too. Every answer to such a request carries PAGE_CSP
        and is typed as HTML, refusals made before the route is reached included."""
        if getattr(self, "page_taken", False):
            return True
        raw = getattr(self, "path", None)
        if not isinstance(raw, str):
            # The request line was refused before its address was kept (a wrong version, say):
            # read the address from the line itself, so that refusal carries the header too.
            try:
                words = self.raw_requestline.decode("iso-8859-1").split()
            except Exception:
                words = []
            raw = words[1] if len(words) >= 2 else None
        if not isinstance(raw, str):
            return False
        segs = raw.split("?", 1)[0].split("#", 1)[0].split("/", 3)
        if len(segs) != 4 or segs[0] != "" or segs[1] != "h":
            return False
        rest = unquote(segs[3]).replace("\\", "/")
        if any(rest == r or rest.startswith(r + "/") for r in ("page", "linked")):
            return True
        # /h/<id>/draft/<project>/<draft id>/page: a page draft, under the same header
        dp = rest.split("/")
        return len(dp) == 4 and dp[0] == "draft" and dp[3] in ("page", "view")

    def answer(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
        extra = dict(extra or {})
        if self.page_route():
            ctype = PAGE_TYPE
            extra["Content-Security-Policy"] = PAGE_CSP
        self.send_response(code)
        if code != 204:
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command == "HEAD" or code == 204:
            return
        try:
            if body:
                self.wfile.write(body)
        except OSError:
            pass

    def refuse(self, code, text):
        self.answer(code, (text + "\n").encode("utf-8"))

    def send_error(self, code, message=None, explain=None):
        # A malformed request still gets the same headers and no server detail. The request
        # line was not read, so the answer is written as HTTP/1.0, with its headers.
        self.close_connection = True
        self.request_version = "HTTP/1.0"
        try:
            self.answer(code, b"bad request\n")
        except Exception:
            pass

    def host_ok(self):
        host = (self.headers.get("Host") or "").strip().lower()
        return host in (HOST, "%s:%d" % (HOST, self.server.server_address[1]))

    def cross_site(self):
        return (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site"

    def framed_from_elsewhere(self):
        """True for a load into a frame that the home itself did not start. A page from the
        business folder runs with no origin of its own, so when it moves its frame to one of the
        home's own pages or samples the browser marks that request cross-site. Refusing it keeps
        such a page from putting a page that does have the home's origin into the frame, at an
        address of its choosing. A load into the window itself is not touched."""
        dest = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
        return self.cross_site() and dest in ("iframe", "frame", "embed", "object", "fencedframe")

    def do_GET(self):
        # The hook's probe is not use: a server only probed still stops when idle.
        if self.path.split("?", 1)[0].split("#", 1)[0] != "/__merlin":
            self.server.touch()
        try:
            self.route()
        except Exception:  # never leak a trace to the caller
            try:
                self.refuse(500, "error")
            except Exception:
                pass

    do_HEAD = do_GET

    def not_allowed(self):
        self.server.touch()
        self.answer(405, b"method not allowed\n", extra={"Allow": "GET, HEAD"})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = not_allowed

    def do_POST(self):
        """Only the three keyed writes take a POST; every other address answers as before."""
        self.server.touch()
        try:
            self.post_write()
        except Exception:  # never leak a trace to the caller
            try:
                self.refuse(500, "error")
            except Exception:
                pass

    def query(self):
        q = self.path.split("#", 1)[0].partition("?")[2]
        try:
            got = parse_qs(q, keep_blank_values=True, strict_parsing=False, max_num_fields=8)
        except (TypeError, ValueError):
            return {}
        return {k: v[0] for k, v in got.items() if v}

    def route(self):
        if not self.host_ok():
            return self.refuse(403, "forbidden")
        raw = self.path.split("?", 1)[0].split("#", 1)[0]
        if raw == "/__merlin":
            info = {"name": NAME}
            value = self.query().get("c", "")
            port, pid = self.server.server_address[1], os.getpid()  # the socket's own port
            proof = probe_proof(read_secret(), value, port, pid, self.server.version)
            if proof:  # only to a caller that sent a fresh value in its fixed form
                info.update({"version": self.server.version, "pid": pid, "port": port, "proof": proof})
                # Which core's server this is, and its version: home_context.py decides by these which
                # server stays. One whose plugin folder is gone says neither, and so counts as old.
                if self.server.core and os.path.isfile(os.path.abspath(__file__)):
                    info.update(zip(("core", "core_version"), self.server.core))
            return self.answer(200, json.dumps(info).encode("utf-8"), "application/json; charset=utf-8")
        segs = raw.split("/", 3)
        if len(segs) < 4 or segs[0] != "" or segs[1] != "h":
            return self.refuse(404, "not found")
        fid = segs[2]
        entry = read_registry().get(fid)
        if not isinstance(entry, dict) or entry.get("kind") != "business" or not isinstance(entry.get("path"), str):
            return self.refuse(404, "not found")
        business = entry["path"]
        if not os.path.isdir(business):
            return self.refuse(404, "not found")
        media = MEDIA_PATH.match(segs[3])
        if media:
            return self.media(fid, media.group(1), media.group(2), business)
        parts = clean_parts(segs[3])
        if parts is None:
            return self.refuse(404, "not found")
        if len(parts) == 1 and parts[0] in ACTIONS:
            return self.action(parts[0], fid, business)
        if len(parts) == 1 and parts[0] in POST_ACTIONS:
            return self.answer(405, b"method not allowed\n", extra={"Allow": "POST"})
        if parts[0] == "post":
            return self.post_read(parts, fid, business)
        if parts == ["data.json"]:
            return self.data(fid, business)
        if parts == ["drafts.json"]:
            return self.drafts_list(fid, business)
        if parts == ["shell-version.json"]:
            return self.shell_version()
        if parts[0] == "draft":
            return self.draft_read(parts, business)
        if len(parts) >= 3 and parts[0] == "samples":
            return self.sample(parts[1], parts[2:])
        if parts[0] == "page":
            return self.page(parts, business)
        if parts[0] == "linked":
            return self.linked(parts, business)
        if len(parts) == 1 and parts[0] in SHELL_FILES:
            return self.shell_file(parts[0])
        return self.refuse(404, "not found")

    # ------------------------------------------------------------ files

    def send_file(self, path, extra_headers=None, rewrite=None):
        try:
            with open(path, "rb") as fh:
                st = os.fstat(fh.fileno())
                body = fh.read()
        except OSError:
            return self.refuse(404, "not found")
        extra = {"Last-Modified": email.utils.formatdate(st.st_mtime, usegmt=True)}
        if rewrite is None:
            extra["ETag"] = etag(st)
        else:
            body = rewrite(body)
        extra.update(extra_headers or {})
        ctype = TYPES.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
        self.answer(200, body, ctype, extra=extra)

    def shell_version(self):
        """/h/<id>/shell-version.json: one hash over the server's version and every shell file,
        so an open page can tell a new layout from the one it loaded."""
        if self.cross_site():
            return self.refuse(403, "forbidden")
        h = hashlib.sha256(str(self.server.version).encode("utf-8"))
        for name in SHELL_FILES:
            h.update(b"\0" + name.encode("utf-8") + b"\0")
            path = file_inside(shell_dir(), [name])
            try:
                with open(path, "rb") as fh:
                    h.update(fh.read())
            except (OSError, TypeError):
                h.update(b"missing")
        body = json.dumps({"v": h.hexdigest()[:16]}).encode("utf-8")
        return self.answer(200, body, "application/json; charset=utf-8")

    def shell_file(self, name):
        if self.framed_from_elsewhere():
            return self.refuse(403, "forbidden")
        path = file_inside(shell_dir(), [name])
        if not path:
            return self.refuse(404, "not found")
        if name != "home.html":
            return self.send_file(path)
        s = read_settings()

        def rewrite(body):
            text = body.decode("utf-8")
            text = text.replace('data-mode="light"', 'data-mode="%s"' % s["look"], 1)
            text = text.replace('data-layout="top"', 'data-layout="%s"' % s["menu"], 1)
            return text.encode("utf-8")

        self.send_file(path, {"Content-Security-Policy": HOME_CSP, "X-Frame-Options": "SAMEORIGIN"}, rewrite)

    def sample(self, addon_id, parts):
        if self.framed_from_elsewhere():
            return self.refuse(403, "forbidden")
        root = os.path.join(self.server.samples_root(), addon_id)
        path = file_inside(root, parts) if parts_ok([addon_id]) else None
        if not path:
            return self.refuse(404, "not found")
        extra = {}
        if os.path.splitext(path)[1].lower() in (".html", ".htm", ".svg"):
            extra["Content-Security-Policy"] = SAMPLE_CSP
        self.send_file(path, extra)

    def page(self, parts, business):
        """/h/<id>/page/<add-on id>/<file name>: only the exact file the business folder's own
        manifest names for that add-on, found again on every request. Read only."""
        self.page_taken = True
        if self.cross_site():
            return self.refuse(403, "forbidden")
        if len(parts) != 3:
            return self.refuse(404, "not found")
        aid, name = parts[1], parts[2]
        if aid not in addon_definitions(self.server.addons_file()):
            return self.refuse(404, "not found")
        found = home_data().home_page_checked(business, aid, addons_file=self.server.addons_file())
        if not found or os.path.basename(found[0]) != name:
            return self.refuse(404, "not found")
        body = home_data().read_page_file(found[0], found[1])
        if body is None:
            return self.refuse(404, "not found")
        self.answer(200, body, PAGE_TYPE)

    def linked(self, parts, business):
        """/h/<id>/linked/<entry id>/<add-on id>/<file name>: only the exact file the manifest's
        `linked_folders` entry names for that module, its folder and every check found again on
        every request. Read only, under PAGE_CSP like the page route."""
        self.page_taken = True
        if self.cross_site():
            return self.refuse(403, "forbidden")
        if len(parts) != 4 or not ENTRY_ID.match(parts[1]):
            return self.refuse(404, "not found")
        eid, aid, name = parts[1], parts[2], parts[3]
        hd = home_data()
        extra_page = aid in hd.LINKED_EXTRA_PAGES
        if aid in hd.LINKED_RESERVED or not (extra_page or aid in addon_definitions(self.server.addons_file())):
            return self.refuse(404, "not found")
        entry = hd.linked_checked(business, eid, addons_file=self.server.addons_file())
        found = entry["pages"].get(aid) if entry else None
        if not found or os.path.basename(found[0]) != name:
            return self.refuse(404, "not found")
        body = hd.read_page_file(found[0], found[1])
        if body is None:
            return self.refuse(404, "not found")
        self.answer(200, body, PAGE_TYPE)

    def media(self, fid, eid, raw, business):
        """/h/<id>/linked/<entry id>/media/<path>: one photo the entry's `media:` block allows,
        found and checked again on every request, sent in pieces. Read only."""
        self.page_taken = True  # a refusal carries the page header, like the rest of /linked/
        dest = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site not in ("", "same-origin") or dest not in ("", "empty", "image"):
            return self.refuse(403, "forbidden")
        low = raw.lower()
        if "\\" in raw or "%5c" in low or "%00" in low or "%2f" in low:
            return self.refuse(404, "not found")
        parts = [unquote(p) for p in raw.split("/")]
        hd = home_data()
        entry = hd.linked_checked(business, eid, addons_file=self.server.addons_file())
        media = entry.get("media") if entry else None
        found = hd.media_file(media, parts) if media else None
        opened = hd.open_media_file(found[0], found[1]) if found else None
        if not opened:
            return self.refuse(404, "not found")
        fh, st = opened
        with fh:
            self.send_response(200)
            for k, v in (("Content-Type", found[2]), ("Content-Length", str(st.st_size)),
                         ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                         ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", MEDIA_CSP),
                         ("Last-Modified", email.utils.formatdate(st.st_mtime, usegmt=True))):
                self.send_header(k, v)
            self.end_headers()
            self.close_connection = True
            if self.command == "HEAD":
                return
            left = st.st_size
            try:
                while left > 0:
                    chunk = fh.read(min(MEDIA_CHUNK, left))
                    if not chunk:
                        break  # shorter than it was: the connection closes, the length is wrong
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except OSError:
                pass
            self.close_connection = True

    # ------------------------------------------------------------ the post previewer

    def json_answer(self, code, doc):
        self.answer(code, json.dumps(doc, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def post_read(self, parts, fid, business):
        """/h/<id>/post/<card key>.json, the posts of one calendar card, and
        /h/<id>/post/<card key>/media/<post id>/<n>, one of their pictures or videos, with byte
        ranges. No key; refused to anything but the home's own fetch, image or video."""
        dest = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if len(parts) == 2 and parts[1].endswith(".json"):
            if site not in ("", "same-origin") or dest not in ("", "empty"):
                return self.refuse(403, "forbidden")
            card = parts[1][:-5]
            if not CARD_KEY.match(card):
                return self.refuse(404, "not found")
            return self.json_answer(200, home_posts().card_posts(business, home_data(), card, fid))
        if len(parts) == 5 and parts[2] == "media":
            if site not in ("", "same-origin") or dest not in ("", "empty", "image", "video", "audio"):
                return self.refuse(403, "forbidden")
            card, pid, n = parts[1], parts[3], parts[4]
            if not CARD_KEY.match(card) or not POST_ID.match(pid) or not re.fullmatch(r"[0-9]{1,3}", n):
                return self.refuse(404, "not found")
            return self.post_media(business, card, pid, int(n))
        return self.refuse(404, "not found")

    def post_media(self, business, card, pid, n):
        hp = home_posts()
        found = hp.media_file(business, home_data(), card, pid, n)
        return self.stream_media(found)

    def stream_media(self, found):
        """Send FOUND, (real path, stat, content type) of a checked file, or refuse when it is
        None or no longer the file checked. One byte range, as the post media route answers."""
        hp = home_posts()
        opened = hp.open_checked(found[0], found[1]) if found else None
        if not opened:
            return self.refuse(404, "not found")
        fh, st = opened
        with fh:
            size = st.st_size
            base = (("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                    ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", MEDIA_CSP),
                    ("Accept-Ranges", "bytes"))
            self.close_connection = True
            try:
                rng = hp.parse_range(self.headers.get("Range"), size)
            except ValueError:
                self.send_response(416)
                for k, v in base + (("Content-Range", "bytes */%d" % size), ("Content-Length", "0")):
                    self.send_header(k, v)
                self.end_headers()
                return
            start, end = rng if rng else (0, size - 1)
            length = max(0, end - start + 1)
            self.send_response(206 if rng else 200)
            for k, v in base + (("Content-Type", found[2]), ("Content-Length", str(length)),
                                ("Last-Modified", email.utils.formatdate(st.st_mtime, usegmt=True))):
                self.send_header(k, v)
            if rng:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                fh.seek(start)
                left = length
                while left > 0:
                    chunk = fh.read(min(MEDIA_CHUNK, left))
                    if not chunk:
                        break  # shorter than it was: the connection closes, the length is wrong
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except OSError:  # a video being scrubbed cancels its range requests
                pass

    def drafts_list(self, fid, business):
        """/h/<id>/drafts.json: every draft of the business folder's projects, newest first, with
        route addresses only (home_drafts.py). No key; only to the home's own fetch. Read only."""
        dest = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if site not in ("", "same-origin") or dest not in ("", "empty"):
            return self.refuse(403, "forbidden")
        hdr = home_drafts()
        hd, hp = home_data(), home_posts()
        biz, recs = hdr.records(business, hd, hp)
        out = [hdr.public(r, biz, fid, quote, hd, hp) for r in recs]
        return self.json_answer(200, {"drafts": out})

    def draft_read(self, parts, business):
        """/h/<id>/draft/<project>/<draft id>/media/<n>, one picture or video of a draft, with
        byte ranges, and /h/<id>/draft/<project>/<draft id>/page, a page draft under PAGE_CSP.
        The record and its file are found and checked again on every request. Read only."""
        dest = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        hdr = home_drafts()
        if len(parts) == 4 and parts[3] == "page":
            self.page_taken = True
            if self.cross_site():
                return self.refuse(403, "forbidden")
            project, did = parts[1], parts[2]
            if not hdr.DRAFT_ID.match(did):
                return self.refuse(404, "not found")
            hd, hp = home_data(), home_posts()
            biz, rec = hdr.find(business, project, did, hd, hp)
            found = hdr.file_check(rec, 0, biz, hd, hp) if rec and rec["kind"] == "page" else None
            body = hd.read_page_file(found[0], found[1]) if found else None
            if body is None:
                return self.refuse(404, "not found")
            return self.answer(200, body, PAGE_TYPE)
        if len(parts) == 4 and parts[3] == "view":
            self.page_taken = True
            if self.cross_site():
                return self.refuse(403, "forbidden")
            project, did = parts[1], parts[2]
            if not hdr.DRAFT_ID.match(did):
                return self.refuse(404, "not found")
            hd, hp = home_data(), home_posts()
            biz, rec = hdr.find(business, project, did, hd, hp)
            found = hdr.file_check(rec, 0, biz, hd, hp) if rec and rec["kind"] in hdr.LIVE_KINDS else None
            data = hp.read_checked(found[0], found[1], hdr.MD_LIMIT) if found else None
            if data is None:
                return self.refuse(404, "not found")
            text, image = data.decode("utf-8", "replace"), draft_images(found[0], biz, hp)
            sent = sent_body(found[0], found[1], text, biz, hp, image) if rec["kind"] == "email" else None
            return self.answer(200, draft_view_page(rec, text, image, sent), PAGE_TYPE)
        if len(parts) == 4 and parts[3] == "alive":
            if site not in ("", "same-origin") or dest not in ("", "empty"):
                return self.refuse(403, "forbidden")
            project, did = parts[1], parts[2]
            if not hdr.DRAFT_ID.match(did):
                return self.refuse(404, "not found")
            hd, hp = home_data(), home_posts()
            biz, rec = hdr.find(business, project, did, hd, hp)
            port = hdr.preview_port(rec["url"]) if rec and rec["kind"] in hdr.LIVE_KINDS else None
            if not port:
                return self.refuse(404, "not found")
            found = hdr.file_check(rec, 0, biz, hd, hp)
            url = preview_address(rec["kind"], port, found[0]) if found else None
            return self.json_answer(200, {"alive": bool(url), "url": url})
        if len(parts) == 5 and parts[3] == "media":
            if site not in ("", "same-origin") or dest not in ("", "empty", "image", "video", "audio"):
                return self.refuse(403, "forbidden")
            project, did, n = parts[1], parts[2], parts[4]
            if not hdr.DRAFT_ID.match(did) or not re.fullmatch(r"[0-9]{1,3}", n):
                return self.refuse(404, "not found")
            hd, hp = home_data(), home_posts()
            biz, rec = hdr.find(business, project, did, hd, hp)
            if not rec or rec["kind"] not in ("image", "video"):
                return self.refuse(404, "not found")
            return self.stream_media(hdr.file_check(rec, int(n), biz, hd, hp))
        return self.refuse(404, "not found")

    def post_write(self):
        """POST /h/<id>/__post-words?k=<key>&card=<card key>&post=<post id>&base=<sha256> and
        POST /h/<id>/__post-create?k=<key>&card=<card key>&plat=<platform>&when=<text> and
        POST /h/<id>/__draft-done?k=<key>&project=<project name>&draft=<draft id>. Every
        check of the request runs before its body is read, and home_posts runs every check of
        the files before it writes. Any other POST answers 405, as it always has."""
        if not self.host_ok():
            return self.refuse(403, "forbidden")
        raw = self.path.split("?", 1)[0].split("#", 1)[0]
        segs = raw.split("/")
        if len(segs) != 4 or segs[0] != "" or segs[1] != "h" or segs[3] not in POST_ACTIONS:
            return self.answer(405, b"method not allowed\n", extra={"Allow": "GET, HEAD"})
        fid, act = segs[2], segs[3]
        entry = read_registry().get(fid)
        if not isinstance(entry, dict) or entry.get("kind") != "business" or not isinstance(entry.get("path"), str):
            return self.refuse(404, "not found")
        business = entry["path"]
        if not os.path.isdir(business):
            return self.refuse(404, "not found")
        site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        origin = (self.headers.get("Origin") or "").strip()
        if site != "same-origin" or origin != "http://%s:%d" % (HOST, self.server.server_address[1]):
            return self.refuse(403, "forbidden")
        q = self.query()
        want = action_key(read_secret(), act, fid)
        if not want or not hmac.compare_digest(q.get("k", "").encode("utf-8", "replace"), want.encode("ascii")):
            return self.refuse(403, "forbidden")
        ctype = (self.headers.get("Content-Type") or "").replace(" ", "").lower()
        if ctype != "text/plain;charset=utf-8":
            return self.refuse(415, "plain text only")
        length = (self.headers.get("Content-Length") or "").strip()
        if not re.fullmatch(r"[0-9]{1,6}", length):
            return self.refuse(411, "length required")
        if int(length) > POST_BODY_MAX:
            return self.refuse(413, "too long")
        body = self.rfile.read(int(length)) if int(length) else b""
        if len(body) != int(length):
            return self.refuse(400, "bad request")
        hp = home_posts()
        try:
            if act == ACT_DRAFT_DONE:
                if body:
                    return self.refuse(400, "bad request")
                with self.server.posts_lock:
                    doc = home_drafts().close(business, q.get("project", ""), q.get("draft", ""), home_data(), hp)
            elif act == ACT_POST_WORDS:
                with self.server.posts_lock:
                    doc = hp.save_words(business, home_data(), q.get("card", ""), q.get("post", ""),
                                        q.get("base", ""), body, replace_retry)
            else:
                with self.server.posts_lock:
                    doc = hp.create_draft(business, home_data(), self.server.addons_file(), q.get("card", ""),
                                          q.get("plat", ""), q.get("when", ""), body)
        except hp.Refused as r:
            return self.json_answer(r.code, dict({"ok": False, "reason": r.reason}, **r.extra))
        return self.json_answer(200, doc)

    # ------------------------------------------------------------ data.json

    def data(self, fid, business):
        if self.cross_site():
            return self.refuse(403, "forbidden")
        addons_file = self.server.addons_file()
        home = home_data().read_home(business, addons_file=addons_file)
        defs = addon_definitions(addons_file)
        samples_root = self.server.samples_root()
        secret = read_secret()
        pages = {}
        for a in home.get("addons") or []:
            aid = a.get("id")
            if not isinstance(aid, str):
                continue
            d = defs.get(aid, {})
            url = card = None
            marker = a.get("marker")
            if a.get("state") == "activated" and isinstance(marker, str) and marker:
                card = self.server.bridge.get((fid, aid, "card"), lambda: self.card_of(a, business, home))
                if card is None:  # no card file, a broken one, or a command that gave no card
                    url = self.server.bridge.get((fid, aid), lambda: self.bridge_url(d, a, business))
            elif a.get("state") == "activated" and d.get("one_page") is True and isinstance(d.get("bridge"), dict):
                # no marker, one page for the whole company (Training): only the bridge the add-on
                # list itself names, never a card
                url = self.server.bridge.get((fid, aid), lambda: self.bridge_url(d, a, business))
            samples = sample_addresses(fid, aid, a.get("samples"), samples_root)
            own = (home.get("home_pages") or {}).get(aid)
            mine = (home.get("own_pages") or {}).get(aid)
            page = entry_id = None
            if (isinstance(mine, dict) and isinstance(mine.get("file"), str) and mine["file"]
                    and isinstance(mine.get("entry"), str) and ENTRY_ID.match(mine["entry"])):
                entry_id = mine["entry"]   # a `show: own` entry's page wins
                page = "/h/%s/linked/%s/%s/%s" % (fid, entry_id, quote(aid, safe=""), quote(mine["file"], safe=""))
            elif isinstance(own, dict) and isinstance(own.get("file"), str) and own["file"]:
                page = "/h/%s/page/%s/%s" % (fid, quote(aid, safe=""), quote(own["file"], safe=""))
            pages[aid] = {"state": a.get("state"), "url": url, "card": card,
                          "sample": samples[0]["url"] if samples else sample_address(fid, aid, d, samples_root),
                          "samples": samples, "page": page}
            if entry_id:
                pages[aid]["entry"] = entry_id
        actions = {}
        for act, key_name in list(ACTION_NAMES.items()) + list(POST_ACTION_NAMES.items()):
            k = action_key(secret, act, fid)
            if k:
                actions[key_name] = "/h/%s/%s?k=%s" % (fid, act, k)
        linked = []
        for e in home.get("linked") or []:
            if not isinstance(e, dict) or e.get("show") != "shared":
                continue
            mods = []
            extras = home_data().LINKED_EXTRA_PAGES
            # an add-on's own page first, then the pages beside it (the library)
            for aid, m in sorted((e.get("modules") or {}).items(), key=lambda kv: (kv[0] in extras, kv[0])):
                mod = {"id": aid, "url": "/h/%s/linked/%s/%s/%s" % (fid, e["id"], quote(aid, safe=""),
                                                                   quote(m["file"], safe=""))}
                if isinstance(m.get("label"), str):
                    mod["label"] = m["label"]
                mods.append(mod)
            # "project": the project name its manifest entry names (drafts-popover-linked 2026-12-09)
            linked.append({"id": e["id"], "name": e["name"], "via": e.get("via"), "project": e.get("project"), "modules": mods,
                           "field_app": e.get("field_app") or []})
        try:
            drafts_waiting = sum(1 for r in home_drafts().records(business, home_data(), home_posts())[1]
                                 if r["status"] == "draft")
        except Exception:  # the drafts count never stops the home from drawing
            drafts_waiting = 0
        doc = {"home": home, "settings": read_settings(), "actions": actions, "addon_pages": pages,
               "linked": linked, "drafts_waiting": drafts_waiting}
        body = json.dumps(doc, ensure_ascii=False).encode("utf-8")
        self.answer(200, body, "application/json; charset=utf-8")

    def card_of(self, addon, business, home):
        plugin_dir = install_folder(addon.get("plugin"), business)
        argv = card_command(plugin_dir, business)
        if not argv:
            return None
        return clean_card(self.server.run_card(argv, plugin_dir), business, home)

    def bridge_url(self, definition, addon, business):
        plugin_dir = install_folder(addon.get("plugin"), business)
        argv = bridge_command(definition, plugin_dir, business)
        if not argv:
            return None
        return self.server.run_bridge(argv, plugin_dir)

    # ------------------------------------------------------------ the five actions

    def action(self, name, fid, business):
        """Nothing runs on HEAD, from another website, or without the right key."""
        if self.command != "GET":
            return self.answer(405, b"method not allowed\n", extra={"Allow": "GET"})
        if self.cross_site():
            return self.refuse(403, "forbidden")
        q = self.query()
        given = q.get("k", "")
        want = action_key(read_secret(), name, fid)
        if not want or not hmac.compare_digest(given.encode("utf-8", "replace"), want.encode("ascii")):
            return self.refuse(403, "forbidden")
        if name == ACT_SETTINGS:
            menu, look = q.get("menu"), q.get("look")
            if menu not in MENUS or look not in LOOKS:
                return self.refuse(400, "bad settings")
            with self.server.settings_lock:
                try:
                    write_settings(menu, look)
                except OSError:
                    return self.refuse(500, "not saved")
            return self.answer(204)
        if name == ACT_OPEN_URL:
            url = q.get("url", "")
            if not site_url_ok(url):
                return self.refuse(400, "not an allowed address")
            return self.answer(204) if self.server.open_url(url) else self.refuse(500, "not opened")
        if name == ACT_OPEN_FOLDER:
            ident = q.get("id", "")
            if not re.fullmatch(r"[0-9a-f]{12}", ident or ""):
                return self.refuse(404, "not found")
            path = self.project_path(business, ident)
            if not path:
                return self.refuse(404, "not found")
            return self.answer(204) if self.server.open_folder(path) else self.refuse(500, "not opened")
        if name == ACT_OPEN_CLAUDE:
            ident = q.get("id", "")
            if not re.fullmatch(r"[0-9a-f]{12}", ident or ""):
                return self.refuse(404, "not found")
            path = self.project_path(business, ident)
            if not path:
                return self.refuse(404, "not found")
            url = "claude://code/new?folder=" + quote(path, safe="")
            return self.answer(204) if self.server.open_url(url) else self.refuse(500, "not opened")
        if name == ACT_OPEN_FIELD_APP:
            eid, n = q.get("e", ""), q.get("n", "")
            if not ENTRY_ID.match(eid or "") or not re.fullmatch(r"[0-9]{1,2}", n or ""):
                return self.refuse(404, "not found")
            entry = home_data().linked_checked(business, eid, addons_file=self.server.addons_file())
            links = entry["field_app"] if entry else []
            if int(n) >= len(links):
                return self.refuse(404, "not found")
            url = links[int(n)][1]
            if not home_data().field_app_url_ok(url):
                return self.refuse(400, "not an allowed address")
            return self.answer(204) if self.server.open_url(url) else self.refuse(500, "not opened")
        return self.refuse(404, "not found")

    def project_path(self, business, ident):
        """The folder of the project or construction project with this page id, found by
        reading the business folder's own data again."""
        home = home_data().read_home(business, addons_file=self.server.addons_file())
        rows = list(home.get("projects") or [])
        rows += list((home.get("construction_projects") or {}).get("items") or [])
        for r in rows:
            if isinstance(r, dict) and r.get("id") == ident and isinstance(r.get("path"), str):
                p = real_path(r["path"])
                return p if os.path.isdir(p) else None
        return None


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On a Mac the same port must be reusable at once after an older server stops. On
    # Windows the same option would let two servers listen on one port, so it is off there.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        ThreadingHTTPServer.server_bind(self)

    reqs = 0             # requests counted as use, for the stop line in the log
    idle_stop = False    # set when the idle watch stops it
    addons_path = None

    def setup_parts(self, addons_path=None):
        self.version = own_version()
        self.core = own_core()
        self.addons_path = addons_path
        self.bridge = BridgeCache()
        self.settings_lock = threading.Lock()
        self.posts_lock = threading.Lock()   # one post write at a time, so the last one holds
        self.open_url = open_url
        self.open_folder = open_folder
        self.run_bridge = run_bridge
        self.run_card = run_card
        self.last = time.time()

    def addons_file(self):
        return self.addons_path or default_addons_file()

    def samples_root(self):
        return os.path.join(os.path.split(self.addons_file())[0], "samples")

    def touch(self):
        self.last = time.time()
        self.reqs += 1


# ---------------------------------------------------------------- log

LOG_LINE = 200     # bytes per line, its end of line included
LOG_MAX = 256 * 1024


def plugin_version():
    """The plugin's version from its .claude-plugin/plugin.json, or "source"."""
    root = os.sep.join(here_parts()[:-3])
    try:
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            v = json.load(fh).get("version")
        return v if isinstance(v, str) and re.fullmatch(r"[0-9A-Za-z.+-]{1,40}", v) else "source"
    except (OSError, ValueError, AttributeError, TypeError):
        return "source"


def own_core():
    """(name, version) of the core this file sits in, from its manifest, or None in the source folder."""
    m = read_json(os.path.join(os.sep.join(here_parts()[:-3]), ".claude-plugin", "plugin.json"))
    m = m if isinstance(m, dict) else {}
    return (m["name"], m["version"]) if isinstance(m.get("name"), str) and isinstance(m.get("version"), str) else None


def home_log(step, out, port, **more):
    """One line in ~/.merlin/home/home.log: codes and numbers only, never a path or an id.
    Never creates the folder and never raises."""
    try:
        sdir = state_dir()
        if not os.path.isdir(sdir):
            return
        path = os.path.join(sdir, "home.log")
        try:
            if os.path.getsize(path) > LOG_MAX:
                os.replace(path, path + ".1")  # safe: on this computer only, outside the business folder: no sync program holds it
        except OSError:
            pass
        fields = [("pid", os.getpid()), ("v", plugin_version()),
                  ("os", "win" if os.name == "nt" else ("mac" if sys.platform == "darwin" else "other")),
                  ("step", step), ("out", out), ("port", port), ("ms", int((time.monotonic() - _T0) * 1000))]
        fields += sorted(more.items())
        parts = [datetime.now().astimezone().isoformat(timespec="seconds"), "serve"]
        parts += ["%s=%s" % (k, re.sub(r"[^0-9A-Za-z._+-]", "_", str(v))[:40]) for k, v in fields if v is not None]
        line = " ".join(parts).encode("ascii", "replace")[:LOG_LINE - 1] + b"\n"
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except BaseException:
        pass


def remove_state_if_mine(path):
    data = read_json(path)
    if isinstance(data, dict) and data.get("pid") == os.getpid():
        try:
            os.remove(path)  # safe: on this computer only, outside the business folder: no sync program holds it
        except OSError:
            pass


def main(argv):
    ap = argparse.ArgumentParser(description="Moxley home server")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--idle", type=float, default=None, help="seconds without a request before it stops")
    ap.add_argument("--addons", default=None, help="the add-on list (default: addons/addons.json beside this file)")
    a = ap.parse_args(argv)
    idle = a.idle if a.idle is not None else float(os.environ.get("MERLIN_HOME_IDLE") or IDLE_DEFAULT)
    if a.port not in port_range():
        home_log("bind", "range", a.port)
        return 2
    try:
        httpd = Server((HOST, a.port), Handler)
    except OSError as exc:
        home_log("bind", "fail", a.port, err=getattr(exc, "winerror", None) or exc.errno or 0)
        return 1  # the port is taken: another server already answers there
    httpd.setup_parts(os.path.abspath(a.addons) if a.addons else None)
    state = state_file("server.json")
    try:
        ensure_state_dir()
        write_whole(state, json.dumps({"name": NAME, "port": a.port, "pid": os.getpid(),
                                       "version": httpd.version}).encode("utf-8"))
    except OSError:
        pass
    home_log("listen", "ok", a.port, sv=httpd.version)
    began = time.time()

    def watch():
        step = max(0.2, min(30.0, idle / 4.0))
        while True:
            time.sleep(step)
            if time.time() - httpd.last > idle:
                httpd.idle_stop = True
                httpd.shutdown()
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:  # Ctrl-C is a plain stop
        pass
    finally:
        httpd.server_close()
        remove_state_if_mine(state)
        home_log("stop", "idle" if httpd.idle_stop else "other", a.port,
                 up_s=int(time.time() - began), reqs=httpd.reqs)
    return 0


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):  # Windows consoles are not UTF-8
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    sys.exit(main(sys.argv[1:]))
