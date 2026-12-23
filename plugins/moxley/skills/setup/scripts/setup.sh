#!/usr/bin/env bash
# Moxley setup entry point. Checks the three programs Moxley needs, then hands every
# other step to setup.py beside this file. The check installs nothing: for what is missing it
# prints one question for the chat and the install commands Claude runs after a yes.
#
#   bash setup.sh --prereqs                 check git, python3 and node only
#   bash setup.sh --python-certs            Mac: give a Python from python.org its list of trusted
#                                           websites, the last part of installing it
#   bash setup.sh --python3-copy [--yes]    Windows: preview, then add python3.exe beside python.exe
#   bash setup.sh --skeleton-only --data D  test mode: starter files plus the report
#   bash setup.sh <any setup.py mode> ...   see setup.py for the list
#
# Honours a HOME override. Never reads a plugin variable: it finds setup.py from its
# own location.

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"

is_windows() {
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) return 0 ;; esac
  [ "${OS:-}" = "Windows_NT" ]
}

is_mac() { [ "$(uname -s 2>/dev/null)" = "Darwin" ]; }

# On a Mac, /usr/bin/python3 and /usr/bin/git are there even when nothing is installed. They stand
# in for Apple's developer tools, and running one without those tools opens Apple's install window.
# So a program in /usr/bin is looked up in the tools folder first, and never run to find out.
# `xcode-select -p` only prints that folder. It opens nothing.
stand_in() { # $1: a program name. True when the name leads only to Apple's stand-in.
  local p tools
  is_mac || return 1
  p=$(command -v "$1" 2>/dev/null)
  case "$p" in /usr/bin/*) ;; *) return 1 ;; esac
  tools=$(xcode-select -p 2>/dev/null) || return 0
  [ -n "$tools" ] && [ -x "$tools/usr/bin/$1" ] && return 1
  return 0
}
have() { command -v "$1" >/dev/null 2>&1 && ! stand_in "$1"; }

# Apple's install window for its developer tools, already open or downloading. It is never opened twice.
apple_window_open() {
  is_mac && pgrep -f "/CoreServices/Install Command Line Developer Tools.app/" >/dev/null 2>&1
}

# A Python 3 that runs. On Windows, `python3` and `python` can be the Microsoft Store shortcut,
# which answers to the name but is not Python, so a name counts only when it runs a line of Python.
py_works() { "$@" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1; }
PY=()
find_python() { # sets PY to the command for a working Python 3, or leaves it empty
  PY=()
  if have python3 && py_works python3; then PY=(python3); return 0; fi
  if have python && py_works python; then PY=(python); return 0; fi
  if have py && py_works py -3; then PY=(py -3); return 0; fi
  return 0
}

# What the offer names, and the command for each, in the order Claude runs them.
WANT=(); RUN=()
want() { WANT+=("$1"); RUN+=("$2"); } # $1: what and what for, in plain words. $2: the command.

# python.org's Python has no list of trusted websites until its own "Install Certificates" step
# runs, so every https address fails in it. True when that step is still to do.
certs_missing() { # the command for a Python
  "$@" -I -c 'import ssl, sys; sys.exit(0 if sys.base_prefix.startswith("/Library/Frameworks/Python.framework/") and ssl.get_default_verify_paths().cafile is None else 1)' >/dev/null 2>&1
}

prereqs() {
  local missing=0
  WANT=(); RUN=()
  find_python
  if [ "${PY[0]:-}" = "python3" ]; then
    echo "[ok]       python3: $(python3 --version 2>&1)"
    if is_mac && certs_missing python3; then
      echo "[fix]      python3: this Python cannot open secure web addresses yet. Setup goes on without it. The fix is the last part of installing Python: bash setup.sh --python-certs"
    fi
  elif [ "${PY[0]:-}" = "python" ] && is_windows; then
    echo "[fix]      python3: Python is installed as \"python\", but Moxley's skills run \"python3\". Run bash setup.sh --python3-copy to see the one-file fix: a copy of python.exe named python3.exe, beside it. It runs only after the user's yes."
    missing=1
  else
    if [ ${#PY[@]} -gt 0 ] && is_windows; then
      echo "[missing]  python3: Python is installed, but Moxley's skills cannot find it. Installing it again fixes that."
    else
      echo "[missing]  python3: not found. Moxley's setup, notes and task list run on it."
    fi
    want "Python, which Moxley runs on" "$(route python)"
    missing=1
  fi
  node_line
  if have git; then
    echo "[ok]       git: $(git --version 2>/dev/null)"
  elif is_windows; then
    echo "[missing]  git: not found. Moxley runs its steps and gets its updates with it."
    want "Git, which Moxley gets its updates with" "$(route git)"
    missing=1
  elif apple_window_open; then
    echo "[window open] git: a window from Apple about its developer tools is open on this Mac. Setup does not wait for it."
  else
    # Moxley itself never runs git, so setup goes on without it. Claude Code fetches new versions of
    # Moxley with it. Python never comes from Apple's tools: their download is large and its window
    # can show many hours, so nothing in setup waits for them.
    echo "[needed for Moxley's updates] git: not found. Setup goes on without it."
    want "Apple's free developer tools, which Moxley gets its updates with" "$(route git)"
  fi
  offer
  return $missing
}

route() { # $1: python, node or git. Prints the install command for this computer.
  if is_windows; then
    case "$1" in
      python) echo "winget install --id Python.Python.3.13 -e --source winget" ;;
      node)   echo "winget install --id OpenJS.NodeJS.LTS -e --source winget" ;;
      git)    echo "winget install --id Git.Git -e --source winget" ;;
    esac
  elif command -v brew >/dev/null 2>&1; then
    echo "brew install $1"
  else
    case "$1" in
      python) echo "bash \"$HERE/node_pkg.sh\" --python" ;;
      node)   echo "bash \"$HERE/node_pkg.sh\"" ;;
      git)    echo "xcode-select --install" ;;
    esac
  fi
}

# One question for everything missing, then the commands. Claude asks it in the chat.
offer() {
  local n=${#WANT[@]} i list="" them="them"
  [ "$n" -gt 0 ] || return 0
  for ((i = 0; i < n; i++)); do
    if [ "$i" -gt 0 ]; then
      if [ "$n" -eq 2 ]; then list="$list, and "; elif [ "$i" -eq $((n - 1)) ]; then list="$list; and "; else list="$list; "; fi
    fi
    list="$list${WANT[$i]}"
  done
  [ "$n" -eq 1 ] && them="it"
  echo
  echo "Ask the user in the chat: \"This computer still needs $list. Want me to install $them for you now?\""
  echo "Only on a yes, Claude runs these, one at a time, in this order. The user types no command."
  for ((i = 0; i < n; i++)); do echo "  $((i + 1)). ${RUN[$i]}"; done
}

# Node is not needed by the core of Moxley, so it never sets `missing`. Moxley paid plugins need
# Node 24 or later (praxis-connect runs on it, takeoff's PDF tools need v24), so a missing or old
# Node gets its own mark and joins the offer.
node_line() {
  local v major
  if ! command -v node >/dev/null 2>&1; then
    echo "[needed for Moxley paid plugins] node: not found. The core of Moxley runs without it."
    want "Node, which Moxley paid plugins need" "$(route node)"
    return 0
  fi
  v=$(node --version 2>/dev/null); major=${v#v}; major=${major%%.*}
  case "$major" in ''|*[!0-9]*) major=0 ;; esac
  if [ "$major" -ge 24 ]; then
    echo "[ok]       node: $v"
  else
    echo "[needed for Moxley paid plugins] node: ${v:-a version that does not run} found, but Moxley paid plugins need Node 24 or later. The core of Moxley runs without it."
    want "a newer Node, which Moxley paid plugins need" "$(route node)"
  fi
}

# Mac only: runs python.org's own "Install Certificates" step for the Python its installer put
# there. It needs no password. The python.org copy is found by its folder, so this works right
# after the install, before the Claude app has been reopened.
python_certs() {
  local py="/Library/Frameworks/Python.framework/Versions/Current/bin/python3" v step
  if ! is_mac; then echo "This step is for a Mac only. Nothing was changed."; return 2; fi
  if [ ! -x "$py" ]; then echo "There is no Python from python.org on this Mac. Nothing to do."; return 0; fi
  if ! certs_missing "$py"; then echo "Python can already open secure web addresses. Nothing to do."; return 0; fi
  v=$("$py" -I -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)
  step="/Applications/Python $v/Install Certificates.command"
  if [ -f "$step" ] && /bin/sh "$step" >/dev/null 2>&1 && ! certs_missing "$py"; then
    echo "Done. Python can open secure web addresses."
  else
    echo "Python is installed, but its secure web step did not finish. Moxley's setup does not need it. Run bash setup.sh --python-certs again later."; return 2
  fi
}

# Windows only: Moxley's skills run `python3`, and the python.org and winget installs create only
# python.exe. The fix is a copy of python.exe named python3.exe in the same folder, which is
# already on the PATH. Without --yes it only says what it would do. It writes outside the business
# folder, so it runs only after the user's yes.
python3_copy() {
  local yes=$1 src dir dst
  find_python
  if [ "${PY[0]:-}" = "python3" ]; then echo "python3 already works: $(python3 --version 2>&1). Nothing to do."; return 0; fi
  if ! is_windows; then echo "This fix is for Windows only. Nothing was changed."; return 2; fi
  if [ "${PY[0]:-}" != "python" ]; then
    echo "No Python on the PATH to copy. Install Python first (see bash setup.sh --prereqs). Nothing was changed."; return 2
  fi
  src=$(python -c 'import sys; print(sys.executable)' 2>/dev/null)
  command -v cygpath >/dev/null 2>&1 && src=$(cygpath -u "$src")
  dir=$(dirname "$src"); dst="$dir/python3.exe"
  if [ -e "$dst" ]; then echo "$dst is already there, but python3 does not run. Reinstall Python from python.org with \"Add python.exe to PATH\" ticked. Nothing was changed."; return 2; fi
  echo "Would copy: $src"
  echo "        to: $dst"
  if [ "$yes" != 1 ]; then echo "Preview only. Nothing was changed. Run again with --yes after the user says yes."; return 0; fi
  if cp "$src" "$dst" && py_works python3; then
    echo "Done. python3 now runs: $(python3 --version 2>&1)."
  else
    echo "The copy did not make python3 run. Quit the Claude app fully (click the small up arrow at the right end of the taskbar, right-click the Claude icon, and choose Quit), reopen it, then run bash setup.sh --prereqs again."; return 2
  fi
}

case "${1:-}" in
  --prereqs)
    prereqs
    exit $?
    ;;
  --python3-copy)
    python3_copy "$([ "${2:-}" = "--yes" ] && echo 1 || echo 0)"
    exit $?
    ;;
  --python-certs)
    python_certs
    exit $?
    ;;
  --move-copies)   # runs at the start of a chat too: no look at git or node, which takes time
    find_python
    [ ${#PY[@]} -gt 0 ] || { echo "Settings copies: Python 3 is needed to move them. Nothing was written."; exit 2; }
    exec "${PY[@]}" "$HERE/setup.py" "$@"
    ;;
esac

PRE_OUT="$(prereqs)"
PRE_RC=$?
find_python
if [ $PRE_RC -ne 0 ]; then
  printf '%s\n' "$PRE_OUT"
  if [ ${#PY[@]} -eq 0 ]; then
    echo "Setup stopped: Python 3 is needed for the remaining steps. Nothing was written."
    exit 2
  fi
elif [ "${1:-}" = "--skeleton-only" ]; then
  printf '%s\n' "$PRE_OUT"
fi

exec "${PY[@]}" "$HERE/setup.py" "$@"
