#!/usr/bin/env python3
"""Merlin hook: open a sub-session's dropped page in the parent chat's browser pane.

Python standard library only. Runs on Windows and Mac, Python 3.8 or later.

Why. A session started by another session (start_session) runs off screen: the user is still
looking at the parent. When the sub-session opens a page for the user (a draft, a preview, a
mock-up) and calls show-pane, the desktop app answers "This session isn't open in any window
right now" and drops it. When the user later opens the sub-session, its browser often has no
page at all. home_prompt.py re-shows a dropped pane only after the user types in that chat,
which is after the approval question was already read. Measured 2026-12-17 on the MKT11 to
MKT14 floor plan sessions. The parent is the chat on screen, so the parent opens the page.

How. The app reports each sub-session's turn to the parent in a note that carries "Its Claude
Code session is <uuid>". This hook takes those ids from the turn's prompt, finds each
sub-session's transcript beside the parent's, and walks its browser calls in order:
  * a browser navigate or preview_start with a local url (localhost, 127.0.0.1, [::1] or a
    .localhost name) remembers that url; any other url forgets it, since research browsing
    is not a page for the user;
  * a show-pane result saying the session is not open in any window marks the remembered
    url dropped. A navigate alone never counts: off screen, every navigate says the user may
    not see the page;
  * a later show-pane result that showed the pane clears it.
A url still dropped at the end goes into one message that tells the parent to open it.

Two events run it, both through home-start.sh:
  * UserPromptSubmit ("child_preview.py prompt"): additionalContext, before the parent answers.
    Covers the turn if the app runs prompt hooks for a sub-session's note.
  * Stop ("child_preview.py stop"): the backstop. If the parent ends that turn without
    navigating to a dropped url, the stop is blocked once with the same instruction.
    stop_hook_active means the parent is already answering a block: exit, never a loop.

Scheduled and headless runs exit at once. Nothing to do, no transcript, or any failure: print
nothing and exit 0, so a message or a stop always goes through.
"""

import glob
import json
import os
import re
import sys

TAIL_BYTES = 4 * 1024 * 1024
DROPPED = "isn't open in any window"
SHOWN_OK = "Showing the"
CHILD_RE = re.compile(r"Its Claude Code session is ([0-9a-fA-F-]{36})")
URL_RE = re.compile(r"^https?://[^\s\"'<>`]{1,2000}$")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]")
FEEDBACK = "Stop hook feedback:"
MAX_PAGES = 5


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def tail_entries(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size > TAIL_BYTES:
            f.seek(size - TAIL_BYTES)
            f.readline()  # drop the partial first line
        data = f.read()
    out = []
    for raw in data.splitlines():
        try:
            out.append(json.loads(raw.decode("utf-8", "replace")))
        except ValueError:
            continue
    return out


def blocks(entry):
    msg = entry.get("message") if isinstance(entry, dict) else None
    content = msg.get("content") if isinstance(msg, dict) else None
    return content if isinstance(content, list) else []


def kind_of(name):
    if not isinstance(name, str):
        return None
    short = name.rsplit("__", 1)[-1]
    if short == "show_pane":
        return "show"
    if short in ("navigate", "preview_start") and "Browser" in name:
        return "open"
    return None


def good_url(u):
    return isinstance(u, str) and bool(URL_RE.match(u.strip()))


def local_url(u):
    if not good_url(u):
        return False
    host = u.strip().split("://", 1)[1].split("/", 1)[0].split("#", 1)[0].split("?", 1)[0]
    host = host.rsplit("@", 1)[-1].lower()
    if not host.startswith("["):
        host = host.split(":", 1)[0]
    else:
        host = host.split("]", 1)[0] + "]"
    return host in LOCAL_HOSTS or host.endswith(".localhost")


def dropped_url(path):
    """The url a sub-session opened for the user and the app dropped, or None."""
    calls = {}
    last_url = None
    dropped = None
    for entry in tail_entries(path):
        for b in blocks(entry):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                kind = kind_of(b.get("name"))
                if not kind:
                    continue
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                url = inp.get("url")
                if kind == "open":
                    last_url = url.strip() if local_url(url) else None
                elif kind == "show" and (inp.get("pane") or "preview") == "preview":
                    calls[b.get("id")] = ("show", None)
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                text = text_of(b.get("content"))
                if DROPPED in text:
                    if last_url:
                        dropped = last_url
                elif text.startswith(SHOWN_OK) and not b.get("is_error"):
                    dropped = None
    return dropped


def child_transcript(parent_path, child_id):
    """The sub-session's transcript: beside the parent's, else in any folder under Claude's
    projects folder (CLAUDE_CONFIG_DIR, else ~/.claude)."""
    name = child_id + ".jsonl"
    hits = [os.path.join(os.path.dirname(os.path.abspath(parent_path)), name)]
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    hits += glob.glob(os.path.join(glob.escape(os.path.join(config, "projects")), "*", name))
    hits = [h for h in hits if os.path.isfile(h)]
    if not hits:
        return None
    return max(hits, key=os.path.getmtime)


def is_prompt(entry):
    """A user turn's own message, not a tool result."""
    if not isinstance(entry, dict) or entry.get("type") != "user":
        return False
    msg = entry.get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, str):
        return not content.lstrip().startswith(FEEDBACK)
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return False
        return not text_of(content).lstrip().startswith(FEEDBACK)
    return False


def last_turn(path):
    """The text of the turn's prompt, and every url the parent has navigated to."""
    entries = tail_entries(path)
    start = None
    for i in range(len(entries) - 1, -1, -1):
        if is_prompt(entries[i]):
            start = i
            break
    if start is None:
        return "", set()
    msg = entries[start].get("message") or {}
    prompt = text_of(msg.get("content"))
    opened = set()
    for entry in entries:
        for b in blocks(entry):
            if isinstance(b, dict) and b.get("type") == "tool_use" and kind_of(b.get("name")) == "open":
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                if good_url(inp.get("url")):
                    opened.add(inp["url"].strip())
    return prompt, opened


def pages_for(parent_path, prompt):
    pages = []
    seen = set()
    for child_id in CHILD_RE.findall(prompt or ""):
        if child_id in seen:
            continue
        seen.add(child_id)
        path = child_transcript(parent_path, child_id)
        if not path:
            continue
        url = dropped_url(path)
        if url and url not in pages:
            pages.append(url)
    return pages[:MAX_PAGES]


def message(pages):
    lines = "\n".join("- %s" % u for u in pages)
    return ("Merlin: a session you started opened a page for the user while it was off screen, and the "
            "app dropped it, so the user has not seen it. This chat is the one the user is looking at, "
            "so open it here before you answer: for each address below, open a new tab in this chat's "
            "browser pane (tabs_create) and navigate that tab to it, so the page already open stays. "
            "Then call the show-pane tool with pane \"preview\". Load those tools first if they are "
            "only listed. If show-pane showed the pane, say in one line that the page is open beside "
            "this chat; if it says this chat is not open in any window, give the address as a link "
            "instead. Addresses:\n"
            + lines)


def main():
    if os.environ.get("CLAUDE_CODE_HOST_SCHEDULED_RUN") == "1":
        return
    if os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0":
        return
    mode = sys.argv[1] if len(sys.argv) > 1 else "prompt"
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        event = json.loads(raw) if raw.strip() else {}
        path = event.get("transcript_path")
        if not path or not os.path.isfile(path):
            return
        if mode == "stop":
            if event.get("stop_hook_active"):
                return
            prompt, opened = last_turn(path)
            pages = [u for u in pages_for(path, prompt) if u not in opened]
            if pages:
                sys.stdout.write(json.dumps({"decision": "block", "reason": message(pages)}) + "\n")
            return
        prompt = event.get("prompt")
        if not isinstance(prompt, str) or not prompt:
            prompt, _ = last_turn(path)
        _, opened = last_turn(path)
        pages = [u for u in pages_for(path, prompt) if u not in opened]
        if pages:
            out = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                          "additionalContext": message(pages)}}
            sys.stdout.write(json.dumps(out) + "\n")
    except Exception:
        return


if __name__ == "__main__":
    main()
