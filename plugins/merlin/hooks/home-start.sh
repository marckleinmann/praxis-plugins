#!/usr/bin/env bash
# Merlin home hooks (Claude Code): SessionStart, UserPromptSubmit with "home_prompt.py", and
# UserPromptSubmit and Stop with "child_preview.py prompt|stop" (a sub-session's dropped page).
#
# Finds a Python 3.8 or later and runs the script named in $1 (default home_context.py) beside
# this file with the event on stdin. home_context.py prints at most one JSON line, whose
# additionalContext tells Claude to open the Merlin home in the browser pane. home_prompt.py
# prints one only when a pane was dropped while the chat was off screen. No Python, or any
# failure: print nothing and exit 0, so a chat or a message always goes through.
#
# Uses bash builtins only, so it also behaves with an empty PATH. The one exception is a Mac whose
# python3 is Apple's: stand_in below asks where Apple's developer tools are.

set -u

HERE="${BASH_SOURCE[0]%/*}"
[ "$HERE" = "${BASH_SOURCE[0]}" ] && HERE="."

SCRIPT="home_context.py"
MODE=""
case "${1:-}" in
  home_prompt.py) SCRIPT="home_prompt.py" ;;
  child_preview.py)
    SCRIPT="child_preview.py"
    case "${2:-}" in stop) MODE="stop" ;; *) MODE="prompt" ;; esac
    ;;
esac

# Read the event JSON up to its end, so the caller never blocks on a full pipe, but for two
# seconds at most, so a caller that never closes the pipe never holds the hook up.
INPUT=""
if [ ! -t 0 ]; then IFS= read -r -d '' -t 2 INPUT 2>/dev/null || true; fi

# Which core speaks, before anything is started: session-start.sh holds the rule. Only the core that
# speaks runs these hooks. A core that cannot tell runs none of them either: they start the home and write.
if [ -f "$HERE/session-start.sh" ]; then
  . "$HERE/session-start.sh"
  which_core "$HERE/.." "$INPUT"
  [ "$SPEAKS" = "yes" ] || exit 0
fi

# On Windows (Git Bash reports msys or MINGW) python3 can be the Microsoft Store stub, so
# the Python launcher is tried first there.
WIN=0
case "${OSTYPE:-}" in msys*|cygwin*|win32*|mingw*) WIN=1 ;; esac
case "${MSYSTEM:-}" in MINGW*|MSYS*) WIN=1 ;; esac
if [ "$WIN" = 1 ]; then
  CANDIDATES="py:-3 python3: python:"
else
  CANDIDATES="python3: python:"
fi

# On a Mac, /usr/bin/python3 is there even when nothing is installed. It stands in for Apple's
# developer tools, and running it without those tools opens Apple's install window. So a program in
# /usr/bin is looked up in the tools folder first, and never run to find out. `xcode-select -p` only
# prints that folder and opens nothing. The same check as stand_in in skills/setup/scripts/setup.sh;
# this copy sits in both start-up hooks and a test holds the two the same. It starts no program
# unless the name leads to /usr/bin on a Mac.
stand_in() { # $1: a program name. True when the name leads only to Apple's stand-in.
  local p tools
  case "${OSTYPE:-}" in darwin*) ;; *) return 1 ;; esac
  p=$(command -v "$1" 2>/dev/null)
  case "$p" in /usr/bin/*) ;; *) return 1 ;; esac
  tools=$(xcode-select -p 2>/dev/null) || return 0
  [ -n "$tools" ] && [ -x "$tools/usr/bin/$1" ] && return 1
  return 0
}

PY=""
PYARG=""
for c in $CANDIDATES; do
  exe="${c%%:*}"
  arg="${c#*:}"
  command -v "$exe" >/dev/null 2>&1 || continue
  stand_in "$exe" && continue
  if [ -n "$arg" ]; then
    "$exe" "$arg" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1 || continue
  else
    "$exe" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1 || continue
  fi
  PY="$exe"
  PYARG="$arg"
  break
done
[ -n "$PY" ] || exit 0

if [ -n "$PYARG" ]; then
  printf '%s' "$INPUT" | "$PY" "$PYARG" -I -B "$HERE/$SCRIPT" $MODE 2>/dev/null
else
  printf '%s' "$INPUT" | "$PY" -I -B "$HERE/$SCRIPT" $MODE 2>/dev/null
fi

# At the start of a chat, beside it and never waited for: once a day, Merlin's own old temporary
# files go from the business folder (clear_leftovers.py says which, and when).
if [ "$SCRIPT" = "home_context.py" ]; then
  if [ -n "$PYARG" ]; then
    "$PY" "$PYARG" -I -B "$HERE/clear_leftovers.py" </dev/null >/dev/null 2>&1 &
  else
    "$PY" -I -B "$HERE/clear_leftovers.py" </dev/null >/dev/null 2>&1 &
  fi
fi
exit 0
