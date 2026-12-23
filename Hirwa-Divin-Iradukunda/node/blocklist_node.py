#!/usr/bin/env python3
"""Blocklist node: one per campus (DESIGN.md Sections 5-7).

Standard library only. Usage:
    blocklist_node.py --config members.json --db blocklist.db --log events.jsonl

Endpoints (port from the config, 8470 in the prototype):
    POST /report     a report from another member's node   (RECEIVE_REPORT)
    POST /local-ban  a local fail2ban ban, from 127.0.0.1   (LOCAL_BAN)
Replies are JSON: {"outcome": ..., "current_reports": n, "k": k}  (Table 8).
"""
import argparse
import http.client
import ipaddress
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 1024          # bytes; larger messages are invalid
FUTURE_SKEW = 60         # seconds a banned_at may be ahead of this node's clock (D5)
F2B_TIMEOUT = 5          # seconds per fail2ban-client call
TICK_SECONDS = 1         # expiry timer period
TICK_CHANGES = 10        # fail2ban changes per expiry-timer pass
# Test-only switch for adverse scenario S2 (Section 8): stop the process right after a
# ban_pending decision is committed, before fail2ban is called or the caller gets a reply.
TEST_STOP_AFTER_PENDING = os.environ.get("BLOCKLIST_TEST_STOP_AFTER_PENDING") == "1"

SCHEMA = """
CREATE TABLE IF NOT EXISTS report (
    address     TEXT NOT NULL,
    campus      TEXT NOT NULL,
    banned_at   TEXT NOT NULL,
    received_at TEXT NOT NULL,
    source      TEXT NOT NULL CHECK (source IN ('own', 'peer')),
    PRIMARY KEY (address, campus)
);
CREATE INDEX IF NOT EXISTS report_by_campus ON report (campus, banned_at);
CREATE TABLE IF NOT EXISTS shared_ban (
    address    TEXT PRIMARY KEY,
    state      TEXT NOT NULL CHECK (state IN ('applied', 'ban_pending', 'lift_pending')),
    changed_at TEXT NOT NULL
);
"""

HTTP_STATUS = {"accepted": 202, "counted": 200, "banned": 200, "already_banned": 200, "duplicate": 200,
               "expired": 200, "not_member": 403, "invalid": 400, "unavailable": 503,
               "not_saved": 500, "over_limit": 429}

ISO_UTC = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d{1,6})?Z$")


# ---------- time: UTC text in one fixed format, so text order is time order (Table 9) ----------

def fmt(t):
    """Seconds since the epoch -> 'YYYY-MM-DDTHH:MM:SS.sssZ'."""
    d = datetime.fromtimestamp(t, timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


def parse_time(text):
    """ISO 8601 UTC text ending in Z -> seconds since the epoch, or None."""
    if not isinstance(text, str):
        return None
    m = ISO_UTC.match(text)
    if not m:
        return None
    try:
        d = datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    frac = float(m.group(2)) if m.group(2) else 0.0
    return d.timestamp() + frac


def is_ipv4(text):
    if not isinstance(text, str):
        return False
    try:
        return isinstance(ipaddress.ip_address(text), ipaddress.IPv4Address) and str(ipaddress.ip_address(text)) == text
    except ValueError:
        return False


class Node:
    def __init__(self, config_path, db_path, log_path, f2b_bin="fail2ban-client"):
        with open(config_path) as f:
            cfg = json.load(f)
        self.own = cfg["own_campus"]
        self.k = int(cfg["k"])
        self.expiry = float(cfg["expiry_seconds"])
        self.port = int(cfg["port"])
        self.members = dict(cfg["members"])                 # campus -> address
        self.own_ip = self.members[self.own]
        self.bind = cfg.get("bind", "0.0.0.0")
        self.campus_cap = int(cfg.get("campus_cap", 10000))
        # SEND: first attempt plus up to 3 repeats, 2 s for a reply, 2 s more between attempts
        self.send_attempts = int(cfg.get("send_attempts", 4))
        self.send_wait = float(cfg.get("send_wait", 2))
        self.send_gap = float(cfg.get("send_gap", 2))
        self.f2b_bin = f2b_bin
        self.lock = threading.Lock()                        # LOCK (Section 7)
        self.log_lock = threading.Lock()
        self.log_file = open(log_path, "a", buffering=1)
        self.db = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
        self.db.executescript(SCHEMA)

    # ---------- event log: one JSON object per line ----------
    def log(self, event, sender=None, campus=None, address=None, outcome=None, **extra):
        rec = {"time": fmt(time.time()), "event": event, "sender": sender, "campus": campus,
               "address": address, "outcome": outcome}
        rec.update(extra)
        with self.log_lock:
            self.log_file.write(json.dumps(rec) + "\n")

    # ---------- F2B: every fail2ban-client call, at most 5 s ----------
    def f2b(self, *args):
        """Returns stdout text on success, None on failure or timeout."""
        try:
            p = subprocess.run([self.f2b_bin, *args], capture_output=True, text=True,
                               timeout=F2B_TIMEOUT)
        except (subprocess.TimeoutExpired, OSError):
            return None
        return p.stdout if p.returncode == 0 else None

    def jailed(self):
        out = self.f2b("get", "shared", "banned")
        if out is None:
            return None
        return set(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", out))

    # ---------- helpers that run inside a transaction ----------
    def current_count(self, address, now):
        cutoff = fmt(now - self.expiry)
        return self.db.execute("SELECT COUNT(*) FROM report WHERE address=? AND banned_at>?",
                               (address, cutoff)).fetchone()[0]

    def set_ban(self, address, state, now):
        self.db.execute("INSERT INTO shared_ban(address,state,changed_at) VALUES(?,?,?) "
                        "ON CONFLICT(address) DO UPDATE SET state=excluded.state, "
                        "changed_at=excluded.changed_at", (address, state, fmt(now)))

    # ---------- RECEIVE_REPORT ----------
    def receive_report(self, sender_ip, raw):
        def reply(outcome, n=None):
            self.log("report", sender_ip, campus, address, outcome)
            return outcome, n
        campus = address = None
        member_ips = set(self.members.values())
        if sender_ip not in member_ips or sender_ip == self.own_ip:
            return reply("not_member")
        body = self.parse_body(raw)
        if body is not None:
            campus, address = body.get("campus"), body.get("address")
        t = parse_time(body.get("banned_at")) if body is not None else None
        if (body is None or not isinstance(campus, str) or campus not in self.members
                or not is_ipv4(address) or t is None):
            if body is not None and isinstance(campus, str) and campus not in self.members \
                    and is_ipv4(address) and t is not None:
                return reply("not_member")          # well formed, but names no member campus
            return reply("invalid")
        if self.members[campus] != sender_ip:
            return reply("not_member")              # cannot pass on another campus's report
        now = time.time()
        if address in member_ips or t > now + FUTURE_SKEW:
            return reply("invalid")
        if now - t >= self.expiry:
            return reply("expired")
        return self.record(campus, address, t, "peer", sender_ip)

    def parse_body(self, raw):
        if raw is None or len(raw) > MAX_BODY:
            return None
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    # ---------- LOCAL_BAN ----------
    def local_ban(self, caller_ip, raw):
        if caller_ip != "127.0.0.1":
            self.log("local_ban", caller_ip, None, None, "not_member")
            return "not_member", None
        body = self.parse_body(raw)
        address = body.get("address") if body is not None else None
        if not is_ipv4(address) or address in set(self.members.values()):
            self.log("local_ban", caller_ip, self.own, address if isinstance(address, str) else None, "invalid")
            return "invalid", None
        t = time.time()
        # Reply first, then work: RECORD may call fail2ban-client while the hook that sent this
        # request is still running inside fail2ban, which runs one action command at a time
        # (one global command lock). Waiting here held fail2ban until the hook's 2 s timeout
        # (Section 10, the 2-second wait).
        threading.Thread(target=self.local_ban_work, args=(address, t, caller_ip),
                         daemon=True).start()
        return "accepted", None

    def local_ban_work(self, address, t, caller_ip):
        outcome, n = self.record(self.own, address, t, "own", caller_ip)
        if outcome not in ("not_saved", "over_limit"):      # includes duplicate
            for campus, ip in self.members.items():
                if campus != self.own:
                    threading.Thread(target=self.send, args=(campus, ip, address, t),
                                     daemon=True).start()

    # ---------- RECORD ----------
    def record(self, campus, address, t, source, sender):
        event = "local_ban" if source == "own" else "report"
        banned_at = fmt(t)
        with self.lock:
            now = time.time()
            try:
                self.db.execute("BEGIN IMMEDIATE")
                old = self.db.execute("SELECT banned_at FROM report WHERE address=? AND campus=?",
                                      (address, campus)).fetchone()
                if old is not None and now - parse_time(old[0]) < self.expiry:
                    if banned_at > old[0]:
                        self.db.execute("UPDATE report SET banned_at=? WHERE address=? AND campus=?",
                                        (banned_at, address, campus))
                    n = self.current_count(address, now)
                    self.db.execute("COMMIT")
                    self.log(event, sender, campus, address, "duplicate")
                    return "duplicate", n
                cap_count = self.db.execute(
                    "SELECT COUNT(*) FROM report WHERE campus=? AND banned_at>?",
                    (campus, fmt(now - self.expiry))).fetchone()[0]
                if cap_count >= self.campus_cap:
                    self.db.execute("ROLLBACK")
                    self.log(event, sender, campus, address, "over_limit")
                    return "over_limit", None
                self.db.execute("INSERT OR REPLACE INTO report VALUES(?,?,?,?,?)",
                                (address, campus, banned_at, fmt(now), source))
                n = self.current_count(address, now)
                b = self.db.execute("SELECT state FROM shared_ban WHERE address=?",
                                    (address,)).fetchone()
                if n < self.k:
                    self.db.execute("COMMIT")
                    self.log(event, sender, campus, address, "counted", current_reports=n)
                    return "counted", n
                if b is not None and b[0] == "applied":
                    self.db.execute("COMMIT")
                    self.log(event, sender, campus, address, "already_banned", current_reports=n)
                    return "already_banned", n
                self.set_ban(address, "ban_pending", now)
                self.db.execute("COMMIT")          # decision saved before fail2ban is touched
            except sqlite3.Error as e:
                try:
                    self.db.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self.log(event, sender, campus, address, "not_saved", error=str(e))
                return "not_saved", None
            if TEST_STOP_AFTER_PENDING:
                self.log(event, sender, campus, address, "test_stop", current_reports=n)
                os._exit(3)
            if self.f2b("set", "shared", "banip", address) is None:
                self.log(event, sender, campus, address, "unavailable", current_reports=n)
                return "unavailable", n                # stays ban_pending; EXPIRY_TICK retries
            self.log("ban", None, None, address, None)
            try:
                self.set_ban(address, "applied", time.time())
            except sqlite3.Error as e:              # ban is in place; EXPIRY_TICK sets applied
                self.log(event, sender, campus, address, "unavailable", current_reports=n, error=str(e))
                return "unavailable", n
            self.log(event, sender, campus, address, "banned", current_reports=n)
            return "banned", n

    # ---------- EXPIRY_TICK ----------
    def expiry_tick(self):
        with self.lock:
            now = time.time()
            try:
                self.db.execute("DELETE FROM report WHERE banned_at<=?", (fmt(now - self.expiry),))
                jailed = self.jailed()
                if jailed is not None:
                    for (address,) in self.db.execute(
                            "SELECT address FROM shared_ban WHERE state='applied'").fetchall():
                        if address not in jailed:
                            self.set_ban(address, "ban_pending", now)
                            self.log("missing", None, None, address, None)
                calls = 0
                for address, state in self.db.execute(
                        "SELECT address, state FROM shared_ban ORDER BY changed_at").fetchall():
                    if calls >= TICK_CHANGES:
                        break                           # the rest wait one second
                    n = self.current_count(address, now)
                    if n >= self.k and state != "applied":
                        self.set_ban(address, "ban_pending", now)
                        calls += 1
                        if self.f2b("set", "shared", "banip", address) is not None:
                            self.log("ban", None, None, address, None)
                            self.set_ban(address, "applied", time.time())
                    elif n < self.k:
                        if state != "lift_pending":
                            self.set_ban(address, "lift_pending", now)
                        calls += 1
                        if self.f2b("set", "shared", "unbanip", address) is not None:
                            self.log("lift", None, None, address, None)
                            self.db.execute("DELETE FROM shared_ban WHERE address=?", (address,))
            except sqlite3.Error as e:
                self.log("tick_error", None, None, None, None, error=str(e))

    def timer(self):
        next_tick = time.monotonic()
        while True:                                     # one pass per second, on a fixed cadence;
            next_tick += TICK_SECONDS                   # a pass that runs long starts the next at once
            time.sleep(max(0.0, next_tick - time.monotonic()))
            self.expiry_tick()
            next_tick = max(next_tick, time.monotonic() - TICK_SECONDS)

    # ---------- START ----------
    def start(self):
        while True:
            jailed = self.jailed()                      # retry until fail2ban answers
            if jailed is not None:
                break
            time.sleep(1)
        with self.lock:
            now = time.time()
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("DELETE FROM report WHERE banned_at<=?", (fmt(now - self.expiry),))
            q = ",".join("?" * len(self.members))
            self.db.execute(f"DELETE FROM report WHERE campus NOT IN ({q})", list(self.members))
            counts = dict(self.db.execute("SELECT address, COUNT(*) FROM report GROUP BY address"))
            for address, n in counts.items():
                if n >= self.k and address not in jailed:
                    self.set_ban(address, "ban_pending", now)
            for address in jailed:
                if counts.get(address, 0) < self.k:
                    self.set_ban(address, "lift_pending", now)
            self.db.execute("COMMIT")
        self.expiry_tick()
        self.log("start", None, self.own, None, None, k=self.k, expiry_seconds=self.expiry)
        threading.Thread(target=self.timer, daemon=True).start()

    # ---------- SEND ----------
    def send(self, campus, ip, address, t):
        body = json.dumps({"campus": self.own, "address": address, "banned_at": fmt(t)})
        for attempt in range(1, self.send_attempts + 1):
            outcome = None
            try:
                conn = http.client.HTTPConnection(ip, self.port, timeout=self.send_wait,
                                                  source_address=(self.own_ip, 0))
                conn.request("POST", "/report", body, {"Content-Type": "application/json"})
                resp = conn.getresponse()
                try:
                    outcome = json.loads(resp.read()).get("outcome")
                except ValueError:
                    outcome = f"http_{resp.status}"
                conn.close()
            except (OSError, http.client.HTTPException):
                outcome = None
            if outcome is not None and outcome != "not_saved":
                self.log("send", self.own_ip, self.own, address, outcome, to=campus, attempt=attempt)
                return
            if attempt < self.send_attempts:
                time.sleep(self.send_gap)
        self.log("send", self.own_ip, self.own, address, "lost", to=campus, attempt=self.send_attempts)


def make_handler(node):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            raw = self.rfile.read(min(length, MAX_BODY + 1)) if length > 0 else b""
            if length > MAX_BODY:
                raw = b"x" * (MAX_BODY + 1)           # over 1 KB: invalid
            ip = self.client_address[0]
            if self.path == "/report":
                outcome, n = node.receive_report(ip, raw)
            elif self.path == "/local-ban":
                outcome, n = node.local_ban(ip, raw)
            else:
                self.send_error(404)
                return
            data = json.dumps({"outcome": outcome, "current_reports": n, "k": node.k}).encode()
            self.send_response(HTTP_STATUS[outcome])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass                                        # the event log records every request
    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--fail2ban-client", default=os.environ.get("F2B_CLIENT", "fail2ban-client"))
    a = ap.parse_args()
    node = Node(a.config, a.db, a.log, a.fail2ban_client)
    node.start()
    server = ThreadingHTTPServer((node.bind, node.port), make_handler(node))
    server.daemon_threads = True
    print(f"node {node.own} listening on {node.bind}:{node.port}", file=sys.stderr, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
