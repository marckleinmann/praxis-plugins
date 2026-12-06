#!/usr/bin/env python3
"""Confidence check for an automatic meeting-dissect run (Step 7, --auto).

Decides from the files, never from the model's opinion of its own list, whether
a dissect can be written onward without the user reading it. Prints PASS or
HOLD, every reason, and which item IDs are held.

A call PASSES when all of these hold:
  - provenance is VERBATIM (a word-for-word transcript, not a summary);
  - the second reading ran (second_pass: COMPLETE);
  - the readings mostly agree: items only one reading found are at most
    --max-one-sided (default 10%) of the larger list;
  - every quote of this meeting's items is found word for word in the transcript;
  - no turn by the other side of --long-words (default 80) or more went uncited;
  - the summary check added at most --max-summary-added (default 2) items;
  - the comparison with earlier meetings completed (carry_forward: COMPLETE);
  - the project match is certain and the contact matched (flags, set by the caller).

Item-level holds, whatever the call verdict:
  - an item with no quote, or a quote not found in the transcript;
  - an item only one reading found;
  - an ask, offer, promise, decision or open question that touches a price or an
    agreement (it always waits for the user).

A HOLD on the call still lets the caller write the items that are not held;
--whole-call blockers (no verbatim transcript, uncertain project) hold everything.

Usage: confidence.py <dissect.md> <transcript.md> [--pass-b <pass-b.md>]
       [--operator-label Me ...] [--route certain|uncertain]
       [--contact matched|unmatched|none] [--json]
Exit: 0 PASS, 1 HOLD, 2 unreadable input.
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dissect_lib as dl  # noqa: E402
import diff_passes as dp  # noqa: E402
import coverage as cov  # noqa: E402

# Items that always wait for the user, however confident the run: money and agreements.
ALWAYS_WAIT_RE = re.compile(
    r"(\$\s?\d|\b\d+\s?(?:dollars|bucks|k)\b|\bpric(?:e|es|ing|ed)\b|\bcost(?:s)?\b|\bfee(?:s)?\b|"
    r"\brate(?:s)?\b|\bdiscount|\brefund|\binvoice|\bcontract|\bagreement|\bretainer|\bdeposit|"
    r"\bper month\b|\bmonthly\b|\bpayment)",
    re.IGNORECASE)

# Tags whose items become writes (decisions, tasks, follow-ups). A price word in a
# background fact (SPEC) holds nothing, because a fact is never written onward.
WRITE_TAGS = {"ASK", "OFFER", "COMMITMENT", "DECISION", "OPEN"}

PASS_DIFF_RE = re.compile(r"a_only\s+(\d+)\s*·\s*b_only\s+(\d+)")
SUMMARY_RE = re.compile(r"added\s+(\d+)")


def stamp(fm, key):
    return dl.status_word(fm.get(key, "")).upper()


def this_meeting(parsed):
    return [it for it in parsed["items"] if it["section"] in (dl.SEC_THIS_MEETING, dl.SEC_OTHER)]


def check(dissect, transcript, pass_b=None, operator_labels=None, route="certain", contact="none",
          max_one_sided=0.10, max_summary_added=2, long_words=80):
    parsed = dl.parse_dissect(dissect, max_span=10)
    fm = parsed["frontmatter"]
    items = this_meeting(parsed)
    ttext = dp.norm(" ".join(t["text"] for t in dl.read_transcript(transcript)))

    call_reasons, whole_call = [], []
    held = {}

    def hold(item_id, why):
        held.setdefault(item_id, []).append(why)

    if stamp(fm, "provenance") != "VERBATIM":
        whole_call.append(f"provenance is {fm.get('provenance') or 'missing'}, not VERBATIM")
    if route != "certain":
        whole_call.append("the project match is not certain")
    if contact == "unmatched":
        call_reasons.append("the contact did not match the CRM by email")

    if stamp(fm, "second_pass") != "COMPLETE":
        call_reasons.append(f"second reading is {fm.get('second_pass') or 'missing'}")
    if stamp(fm, "carry_forward") not in ("COMPLETE",):
        call_reasons.append(f"comparison with earlier meetings is {fm.get('carry_forward') or 'missing'}")

    # Quotes, item by item.
    for it in items:
        if not it["quote"].strip():
            hold(it["id"], "no quote")
            continue
        missing = dp.unverified_segments(it["raw"], ttext)
        if missing:
            hold(it["id"], "quote not found word for word in the transcript")
        if it["tag"] in WRITE_TAGS and ALWAYS_WAIT_RE.search(it["statement"] + " " + it["quote"]):
            hold(it["id"], "touches a price or an agreement: always waits for you")

    # Agreement between the two readings.
    one_sided = None
    if pass_b:
        d = dp.diff(dissect, pass_b, transcript)
        a_only = [i["id"] for i in d["only_in_a"]]
        for iid in a_only:
            hold(iid, "only one reading found it")
        n_one = len(a_only) + len(d["only_in_b"])
        denom = max(d["a_items"], d["b_items"], 1)
        one_sided = n_one / denom
    else:
        m = PASS_DIFF_RE.search(fm.get("pass_diff", ""))
        if m:
            denom = max(len(items), 1)
            one_sided = (int(m.group(1)) + int(m.group(2))) / denom
        for it in items:
            if "second reading only" in it.get("status", ""):
                hold(it["id"], "only one reading found it")
    if one_sided is None:
        call_reasons.append("no second reading to compare against")
    elif one_sided > max_one_sided:
        call_reasons.append(f"the readings disagree on {one_sided:.0%} of items (limit {max_one_sided:.0%})")

    # Long passages nobody captured.
    r = cov.report(transcript, dissect, operator_labels=operator_labels)
    long_uncited = [t["line"] for t in r["uncited"] if t["words"] >= long_words]
    if long_uncited:
        call_reasons.append(f"{len(long_uncited)} long passage(s) by the other side have no item: "
                            + ", ".join(f"L{n}" for n in long_uncited[:10]))

    # Summary check.
    sc = fm.get("summary_check", "")
    m = SUMMARY_RE.search(sc)
    if not sc:
        call_reasons.append("summary check did not run (summary_check missing)")
    elif m and int(m.group(1)) > max_summary_added:
        call_reasons.append(f"the summary check added {m.group(1)} items the two readings missed "
                            f"(limit {max_summary_added})")

    verdict = "PASS" if not (call_reasons or whole_call or held) else "HOLD"
    ids = [it["id"] for it in items]
    return {
        "dissect": dissect, "verdict": verdict,
        "hold_whole_call": bool(whole_call),
        "whole_call_reasons": whole_call, "call_reasons": call_reasons,
        "held_items": [{"id": k, "reasons": v} for k, v in held.items()],
        "writable_items": [] if whole_call else [i for i in ids if i not in held],
        "items": len(items), "one_sided_share": None if one_sided is None else round(one_sided, 3),
        "long_uncited_lines": long_uncited,
    }


def render(r):
    out = [f"Confidence check · {os.path.basename(r['dissect'])} · {r['verdict']}",
           f"{r['items']} items · {len(r['writable_items'])} can be written · {len(r['held_items'])} held"]
    for why in r["whole_call_reasons"]:
        out.append(f"  HOLD WHOLE CALL: {why}")
    for why in r["call_reasons"]:
        out.append(f"  HOLD: {why}")
    for h in r["held_items"]:
        out.append(f"  held {h['id']}: {'; '.join(h['reasons'])}")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dissect")
    ap.add_argument("transcript")
    ap.add_argument("--pass-b")
    ap.add_argument("--operator-label", action="append")
    ap.add_argument("--route", choices=["certain", "uncertain"], default="certain")
    ap.add_argument("--contact", choices=["matched", "unmatched", "none"], default="none")
    ap.add_argument("--max-one-sided", type=float, default=0.10)
    ap.add_argument("--max-summary-added", type=int, default=2)
    ap.add_argument("--long-words", type=int, default=80)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    for p in [a.dissect, a.transcript] + ([a.pass_b] if a.pass_b else []):
        if not os.path.isfile(p):
            print(f"no such file: {p}", file=sys.stderr)
            return 2
    try:
        r = check(a.dissect, a.transcript, a.pass_b, a.operator_label, a.route, a.contact,
                  a.max_one_sided, a.max_summary_added, a.long_words)
    except (OSError, ValueError) as e:
        print(f"confidence.py: {e}", file=sys.stderr)
        return 2
    print(json.dumps(r, indent=2) if a.json else render(r))
    return 0 if r["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
