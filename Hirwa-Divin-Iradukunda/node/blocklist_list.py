#!/usr/bin/env python3
"""List command (F3): shared bans on this node and the campuses whose reports caused them.

Usage: blocklist_list.py --db blocklist.db [--reports]
  --reports also lists every saved report, including addresses below k.
"""
import argparse
import sqlite3

ap = argparse.ArgumentParser()
ap.add_argument("--db", required=True)
ap.add_argument("--reports", action="store_true")
a = ap.parse_args()
db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
bans = db.execute("SELECT address, state, changed_at FROM shared_ban ORDER BY address").fetchall()
print(f"{'address':<16} {'state':<13} {'changed_at':<25} campuses")
for address, state, changed in bans:
    campuses = [r[0] for r in db.execute(
        "SELECT campus FROM report WHERE address=? ORDER BY campus", (address,))]
    print(f"{address:<16} {state:<13} {changed:<25} {','.join(campuses) or '-'}")
if not bans:
    print("(no shared bans)")
if a.reports:
    print()
    print(f"{'address':<16} {'campus':<7} {'source':<6} {'banned_at':<25} received_at")
    for row in db.execute("SELECT address, campus, source, banned_at, received_at FROM report "
                          "ORDER BY address, campus"):
        print(f"{row[0]:<16} {row[1]:<7} {row[2]:<6} {row[3]:<25} {row[4]}")
