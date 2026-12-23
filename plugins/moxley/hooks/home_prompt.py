#!/usr/bin/env python3
"""Moxley UserPromptSubmit hook: show a browser pane the app dropped while the chat was off screen.

Python standard library only. Runs on Windows and Mac, Python 3.8 or later.

Why. The Claude desktop app shows a session's side pane only while that session is on the
user's screen. When a chat opens a page (the Moxley home, a drafts window) while the user is
looking at another chat, the show-pane call comes back with "This session isn't open in any
window right now" and the app forgets it. The user later opens the chat and finds the browser
closed. A chat is on screen when the user types in it, so this hook checks, on every message,
whether the chat's last pane request was dropped, and if so tells Claude to show it first.

How. Reads the event on stdin, takes its transcript_path, and reads the last part of that file.
It walks the tool calls in order:
  * a show-pane result saying the session is not open in any window marks that pane pending;
  * a browser navigate or preview_start result saying the user may not see the page marks
    the "preview" pane pending;
  * any other show-pane result clears the pane it named, and so does one saying the browser
    has no page open, since there is nothing left to show.
Anything still pending at the end produces one JSON line with additionalContext. Nothing
pending, no transcript, or any failure: print nothing and exit 0, so a message always goes
through.
"""

import json
import os
import sys

TAIL_BYTES = 4 * 1024 * 1024
DROPPED = "isn't open in any window"
UNSEEN = "may not see this page"
NO_PAGE = "has no page open"


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def tail_lines(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size > TAIL_BYTES:
            f.seek(size - TAIL_BYTES)
            f.readline()  # drop the partial first line
        data = f.read()
    for raw in data.splitlines():
        try:
            yield json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            continue


def tool_kind(name):
    if not isinstance(name, str):
        return None
    short = name.rsplit("__", 1)[-1]
    if short == "show_pane":
        return "show"
    if short in ("navigate", "preview_start") and "Browser" in name:
        return "open"
    return None


def pending_panes(path):
    calls = {}
    pending = {}
    order = 0
    for entry in tail_lines(path):
        msg = entry.get("message") if isinstance(entry, dict) else None
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                kind = tool_kind(b.get("name"))
                if kind:
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    calls[b.get("id")] = (kind, inp.get("pane") or "preview")
            elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                kind, pane = calls[b["tool_use_id"]]
                text = text_of(b.get("content"))
                order += 1
                if kind == "show":
                    if DROPPED in text:
                        pending[pane] = order
                    elif NO_PAGE in text or not b.get("is_error"):
                        pending.pop(pane, None)
                elif UNSEEN in text:
                    pending["preview"] = order
    return sorted(pending, key=pending.get)


def message(panes):
    names = ", ".join('"%s"' % p for p in panes)
    return ("Moxley: this chat has a side pane the user has not seen (%s). An earlier show-pane call ran "
            "while this chat was off screen, and the app dropped it. The user is in this chat now. "
            "Before anything else this turn, call the show-pane tool once for each of those panes. "
            "Load that tool first if it is only listed. Do not mention this unless the call fails."
            % names)


def main():
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        event = json.loads(raw) if raw.strip() else {}
        path = event.get("transcript_path")
        if not path or not os.path.isfile(path):
            return
        panes = pending_panes(path)
        if not panes:
            return
        out = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message(panes)}}
        sys.stdout.write(json.dumps(out) + "\n")
    except Exception:
        return


if __name__ == "__main__":
    main()
