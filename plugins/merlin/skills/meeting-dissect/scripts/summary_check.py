#!/usr/bin/env python3
"""The summary check (Step 3C): a third reading that may only add transcript quotes.

The recorder's AI summary is never a source. Step 3C reads it in scratch, and
for each summary point that no list item covers, looks for the point in the
transcript and writes a candidate: the transcript's own words and line number,
or no quote at all. This script decides each candidate from the transcript
alone. It never receives the summary.

  verify: each candidate is ACCEPTED when its quote is found word for word in
          the transcript (and, when a line is given, within two lines of it),
          else DROPPED. A candidate with no quote is DROPPED, counted as a point
          the summary made up.
  leak:   checks that no sentence of the scratch summary (8 or more words)
          appears in any of the given files. Run on everything a run wrote.

Candidates file (JSON list): [{"point": 1, "quote": "<transcript words>" or null,
                               "line": "<n> or <n>-<m>" or null}, ...]

Usage: summary_check.py verify <candidates.json> <transcript.md> [--json]
       summary_check.py leak <scratch-summary.txt> <file> [<file> ...]
Exit: verify 0; leak 0 clean, 1 summary text found; 2 unreadable input.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dissect_lib as dl  # noqa: E402
import diff_passes as dp  # noqa: E402


def verify(candidates, transcript):
    turns = dl.read_transcript(transcript)
    whole = dp.norm(" ".join(t["text"] for t in turns))
    by_line = {t["line"]: dp.norm(t["text"]) for t in turns}
    accepted, dropped = [], []
    for c in candidates:
        q = dp.norm(c.get("quote") or "")
        if len(q) < 6:
            dropped.append(dict(c, why="no quote in the transcript"))
            continue
        if q not in whole:
            dropped.append(dict(c, why="quote not found word for word"))
            continue
        line = str(c.get("line") or "")
        nums = [int(n) for n in re.findall(r"\d+", line)]
        if nums:
            lo, hi = min(nums) - 2, max(nums) + 2
            window = " ".join(v for k, v in by_line.items() if lo <= k <= hi)
            if q not in window:
                dropped.append(dict(c, why=f"quote is not at line {line}"))
                continue
        accepted.append(c)
    return {"candidates": len(candidates), "added": len(accepted), "dropped": len(dropped),
            "accepted": accepted, "dropped_items": dropped,
            "stamp": f"added {len(accepted)} · dropped {len(dropped)}"}


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [dp.norm(p) for p in parts if len(dp.norm(p).split()) >= 8]


def leak(summary_path, files):
    with open(summary_path, encoding="utf-8") as fh:
        sents = sentences(fh.read())
    hits = []
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            body = dp.norm(fh.read())
        for s in sents:
            if s in body:
                hits.append({"file": f, "sentence": s[:120]})
    return {"sentences_checked": len(sents), "files": len(files), "hits": hits}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify")
    v.add_argument("candidates")
    v.add_argument("transcript")
    v.add_argument("--json", action="store_true")
    lk = sub.add_parser("leak")
    lk.add_argument("summary")
    lk.add_argument("files", nargs="+")
    a = ap.parse_args()
    try:
        if a.cmd == "verify":
            with open(a.candidates, encoding="utf-8") as fh:
                cands = json.load(fh)
            r = verify(cands, a.transcript)
            if a.json:
                print(json.dumps(r, indent=2))
            else:
                print(f"Summary check · {r['stamp']}")
                for c in r["accepted"]:
                    print(f"  ADD point {c.get('point')}: L{c.get('line')} \"{c.get('quote')}\"")
                for c in r["dropped_items"]:
                    print(f"  DROP point {c.get('point')}: {c['why']}")
            return 0
        r = leak(a.summary, a.files)
        print(json.dumps(r, indent=2))
        return 1 if r["hits"] else 0
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"summary_check.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
