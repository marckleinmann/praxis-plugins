#!/bin/bash
# node_pkg.sh: on a Mac without Homebrew, download the official Node or Python installer and open
# it only when Apple says it is signed and notarized for the group that makes it.
#
#   bash node_pkg.sh                    Node: download, check, then open the installer for the user
#   bash node_pkg.sh --python           Python: the same, from python.org
#   ... [--python] --download-only      download and check, then stop; never opens anything
#   ... [--python] --check <pkg>        check a downloaded installer only; never opens it
#   ... [--python] --verdict            read `pkgutil --check-signature` output on stdin and judge it
#
# Why the signature and not only a checksum: a checksum comes from the same server as the
# installer, so a match proves the download arrived whole, not that the server was genuine.
# Apple's signature check names who signed the installer, and pkgutil also refuses a file that is
# damaged or cut short. The team ID is pinned, not the certificate, because a certificate is
# replaced when it expires and the team ID stays. Each program accepts its own team only.
#
# The versions: Node 24, which the paid plugins need, and Python 3.14, the version Merlin's tests
# run on. The newest release of each is looked up at the time of the download.
#
# Exit 0: opened (or, with --check, --verdict and --download-only, the installer is genuine).
# Exit 3: refused, the signature is missing, not notarized, or from another team. Nothing opened.
# Exit 4: the download failed. Nothing opened.
set -u

USAGE="usage: bash node_pkg.sh [--python] [--download-only | --check <installer.pkg> | --verdict]"

NAME="Node"
TEAM_ID="HX7739G8FX"
TEAM_NAME="the Node.js Foundation"
PAGE="https://nodejs.org/en/download"
WINGET="OpenJS.NodeJS.LTS"
if [ "${1:-}" = "--python" ]; then
  shift
  NAME="Python"
  TEAM_ID="BMM5U3QVKW"
  TEAM_NAME="the Python Software Foundation"
  PAGE="https://www.python.org/downloads/macos/"
  WINGET="Python.Python.3.13"
fi

verdict() { # stdin: pkgutil --check-signature output. Prints one line, returns 0 or 3.
  local out leaf
  out="$(cat)"
  if ! printf '%s\n' "$out" | grep -q 'Status: signed by a developer certificate issued by Apple for distribution'; then
    echo "REFUSED: the installer is not signed with an Apple Developer ID, or the file is damaged."
    return 3
  fi
  if ! printf '%s\n' "$out" | grep -q 'Notarization: trusted by the Apple notary service'; then
    echo "REFUSED: Apple has not notarized this installer."
    return 3
  fi
  leaf="$(printf '%s\n' "$out" | grep -m1 -E '^[[:space:]]*1\. ' | sed -E 's/^[[:space:]]*1\. //')"
  case "$leaf" in
    "Developer ID Installer: "*"($TEAM_ID)")
      echo "GENUINE: signed by $leaf, notarized by Apple."
      return 0 ;;
  esac
  echo "REFUSED: the installer is signed by \"$leaf\", not $TEAM_NAME ($TEAM_ID)."
  return 3
}

check_pkg() { # $1: the .pkg file
  local sig
  sig="$(pkgutil --check-signature "$1" 2>&1)"
  printf '%s\n' "$sig" | verdict
}

failed() { # $1: what went wrong
  echo "DOWNLOAD FAILED: $1. Nothing was opened. The official download page is $PAGE"
  exit 4
}

get() { curl -sSfL --proto '=https' -o "$2" "$1"; } # $1: the address, $2: the file to write

# Both set `pkg`, the installer's file name inside $dir.
get_node() {
  local base="https://nodejs.org/dist/latest-v24.x"
  get "$base/SHASUMS256.txt" "$dir/SHASUMS256.txt" || failed "could not read $base/SHASUMS256.txt"
  pkg="$(grep -oE 'node-v[0-9]+\.[0-9]+\.[0-9]+\.pkg' "$dir/SHASUMS256.txt" | head -1)"
  [ -n "$pkg" ] || failed "no Mac installer listed in $base/SHASUMS256.txt"
  get "$base/$pkg" "$dir/$pkg" || failed "could not download $base/$pkg"
  # The checksum proves the file arrived whole. The signature proves who made it.
  if ! (cd "$dir" && grep " $pkg\$" SHASUMS256.txt | shasum -a 256 -c - >/dev/null 2>&1); then
    echo "REFUSED: $pkg does not match its checksum; the download is damaged. Nothing was opened. Try again, or use the official download page: $PAGE"
    exit 3
  fi
}
get_python() {
  local v
  get "$PAGE" "$dir/downloads.html" || failed "could not read $PAGE"
  # Finished releases only: a test release has letters after the number (3.14.0rc1) and never matches.
  v="$(grep -oE 'https://www\.python\.org/ftp/python/3\.14\.[0-9]+/python-3\.14\.[0-9]+-macos11\.pkg' "$dir/downloads.html" \
    | sed -E 's/.*python-3\.14\.([0-9]+)-macos11\.pkg/\1/' | sort -n | tail -1)"
  [ -n "$v" ] || failed "no Python 3.14 installer for a Mac listed on $PAGE"
  pkg="python-3.14.$v-macos11.pkg"
  get "https://www.python.org/ftp/python/3.14.$v/$pkg" "$dir/$pkg" || failed "could not download $pkg from python.org"
}

only=0
case "${1:-}" in
  --verdict)
    verdict
    exit $? ;;
  --check)
    if [ -z "${2:-}" ] || [ ! -f "$2" ]; then echo "$USAGE" >&2; exit 2; fi
    check_pkg "$2"
    exit $? ;;
  --download-only) only=1 ;;
  "") ;;
  *) echo "$USAGE" >&2; exit 2 ;;
esac

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This step is for a Mac. On Windows use: winget install --id $WINGET -e --source winget"
  exit 2
fi

dir="$(mktemp -d)" || failed "could not make a temporary folder"
pkg=""
if [ "$NAME" = "Python" ]; then get_python; else get_node; fi
if ! check_pkg "$dir/$pkg"; then
  echo "Nothing was opened. The official download page is $PAGE"
  exit 3
fi
if [ "$only" = 1 ]; then
  echo "CHECKED: $dir/$pkg. Nothing was opened."
  exit 0
fi
if ! open "$dir/$pkg"; then
  echo "NOT OPENED: $dir/$pkg is genuine, but this Mac did not open it."
  exit 4
fi
echo "OPENED: $dir/$pkg. The user clicks through the $NAME installer window. The password it asks for is the one they use to log in to this Mac."
exit 0
