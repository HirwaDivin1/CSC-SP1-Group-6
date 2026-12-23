#!/usr/bin/env python3
"""Test command: send one report to a node and print the HTTP status and reply.

Usage: send_report.py --to 192.0.2.13 --campus A --address 203.0.113.60
                      [--banned-at 2026-12-06T09:00:00Z] [--port 8470] [--source 192.0.2.11]
Sends from this machine's address (or --source), so run it on the member it claims to be.
Used by the tests only; real reports come from the nodes' own report senders.
"""
import argparse
import http.client
import json
import time
from datetime import datetime, timezone

ap = argparse.ArgumentParser()
ap.add_argument("--to", required=True)
ap.add_argument("--campus", required=True)
ap.add_argument("--address", required=True)
ap.add_argument("--banned-at")
ap.add_argument("--port", type=int, default=8470)
ap.add_argument("--source")
a = ap.parse_args()
banned_at = a.banned_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
body = json.dumps({"campus": a.campus, "address": a.address, "banned_at": banned_at})
conn = http.client.HTTPConnection(a.to, a.port, timeout=10,
                                  source_address=(a.source, 0) if a.source else None)
t0 = time.time()
conn.request("POST", "/report", body, {"Content-Type": "application/json"})
resp = conn.getresponse()
print(f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3]}Z sent={body} "
      f"status={resp.status} reply={resp.read().decode()} seconds={time.time() - t0:.3f}")
