#!/usr/bin/env python3
"""Second look at a k-of-n benchmark run (DESIGN.md Section 10).

For each attacker address, using only the saved files of one run's kofn/ folder:
  hook_at   B's report time (banned_at, set when B's node received the ban hook's request),
            read from C's list of reports
  b_logged  B's local_ban event time
  c_ban     C's ban event time
and the same hook-to-logged gap at A. All times come from one clock (containers share it).

Usage: python3 analyze_stall.py <run folder>/kofn
"""
import json
import statistics
import sys
from datetime import datetime

FMT = "%Y-%m-%dT%H:%M:%S.%fZ"
t = lambda s: datetime.strptime(s, FMT)
d = sys.argv[1]
ev = {c: [json.loads(l) for l in open(f"{d}/events-{c}.jsonl")] for c in "ABC"}
hook = {}                                   # (address, campus) -> banned_at, from C's report table
for line in open(f"{d}/list-C.txt"):
    p = line.split()
    if len(p) == 5 and p[2] == "peer":
        hook[(p[0], p[1])] = p[3]

def first(c, event, address):
    return next(e["time"] for e in ev[c] if e["event"] == event and e["address"] == address)

rows = []
print("address        B_hook->B_local_ban_logged  B_local_ban_logged->C_ban  B_hook->C_ban  A_hook->A_local_ban_logged")
for addr in sorted({a for a, _ in hook}):
    hb, ha = t(hook[(addr, "B")]), t(hook[(addr, "A")])
    bl, cb, al = t(first("B", "local_ban", addr)), t(first("C", "ban", addr)), t(first("A", "local_ban", addr))
    r = ((bl - hb).total_seconds(), (cb - bl).total_seconds(), (cb - hb).total_seconds(), (al - ha).total_seconds())
    rows.append(r)
    print(f"{addr:<15}{r[0]:>26.3f}{r[1]:>27.3f}{r[2]:>15.3f}{r[3]:>27.3f}")
names = ["B hook -> B local_ban logged", "B local_ban logged -> C ban", "B hook -> C ban", "A hook -> A local_ban logged"]
print(f"\nn = {len(rows)} addresses, seconds")
for i, n in enumerate(names):
    col = [r[i] for r in rows]
    print(f"{n:<30} median {statistics.median(col):.3f}  min {min(col):.3f}  max {max(col):.3f}")
