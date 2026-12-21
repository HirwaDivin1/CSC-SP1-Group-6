#!/usr/bin/env python3
"""Local simulation: three real nodes on loopback addresses, fail2ban replaced by a stand-in.

    python3 lab/sim/run_sim.py            (no root, no Docker; about 30 seconds)

Nodes A, B and C listen on 127.0.0.11-13:8470 (Linux routes all of 127.0.0.0/8 to loopback).
Local bans are made by calling the real hook.py, as fail2ban would. There is no SSH server and
no firewall, so this checks the node's decisions, saved state and replies, not real blocking;
the container lab (lab/run_t1.sh, lab/run_t3.sh) checks those. Exit status 0 = all checks passed.
"""
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NODE_DIR = os.path.join(HERE, "..", "..", "node")
FAKE = os.path.join(HERE, "fake_fail2ban_client.py")
MEMBERS = {"A": "127.0.0.11", "B": "127.0.0.12", "C": "127.0.0.13"}
PORT = 8470
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"   [{detail}]" if detail and not ok else ""))


def wait_for(fn, timeout=10.0, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return fn()


class Campus:
    def __init__(self, name, root):
        self.name, self.ip = name, MEMBERS[name]
        self.dir = os.path.join(root, name)
        os.makedirs(self.dir)
        self.f2b = os.path.join(self.dir, "f2b")
        os.makedirs(self.f2b)
        cfg = {"own_campus": name, "k": 2, "expiry_seconds": 86400, "port": PORT,
               "bind": self.ip, "members": MEMBERS,
               "send_attempts": 4, "send_wait": 0.5, "send_gap": 0.5}
        self.cfg = os.path.join(self.dir, "members.json")
        json.dump(cfg, open(self.cfg, "w"))
        self.db = os.path.join(self.dir, "blocklist.db")
        self.log = os.path.join(self.dir, "events.jsonl")
        self.proc = None

    def env(self):
        return dict(os.environ, FAKE_F2B_DIR=self.f2b, BLOCKLIST_NODE=f"{self.ip}:{PORT}")

    def start(self):
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(NODE_DIR, "blocklist_node.py"), "--config", self.cfg,
             "--db", self.db, "--log", self.log, "--fail2ban-client", FAKE],
            env=self.env(), stderr=subprocess.DEVNULL)
        wait_for(lambda: any(e["event"] == "start" for e in self.events()))

    def stop(self):
        if self.proc:
            self.proc.send_signal(signal.SIGTERM)
            self.proc.wait(5)
            self.proc = None

    def local_ban(self, address):            # what fail2ban's sshd jail does
        subprocess.run([sys.executable, os.path.join(NODE_DIR, "hook.py"), "ban", address, "sshd"],
                       env=self.env(), check=True)

    def events(self):
        if not os.path.exists(self.log):
            return []
        return [json.loads(l) for l in open(self.log) if l.strip()]

    def jail(self):
        p = os.path.join(self.f2b, "banned.json")
        return json.load(open(p)) if os.path.exists(p) else []

    def state(self, address):
        db = sqlite3.connect(self.db)
        r = db.execute("SELECT state FROM shared_ban WHERE address=?", (address,)).fetchone()
        reps = [x[0] for x in db.execute("SELECT campus FROM report WHERE address=? ORDER BY campus",
                                         (address,))]
        db.close()
        return (r[0] if r else None), reps

    def fail2ban_down(self, down):
        p = os.path.join(self.f2b, "down")
        if down:
            open(p, "w").close()
        elif os.path.exists(p):
            os.remove(p)


def post(to_ip, path, body, source):
    """Send a request from a chosen loopback source address; returns (status, outcome)."""
    import http.client
    conn = http.client.HTTPConnection(to_ip, PORT, timeout=10, source_address=(source, 0))
    data = body if isinstance(body, (bytes, str)) else json.dumps(body)
    conn.request("POST", path, data, {"Content-Type": "application/json"})
    r = conn.getresponse()
    out = json.loads(r.read() or b"{}").get("outcome")
    conn.close()
    return r.status, out


def now_iso(offset=0.0):
    t = time.time() + offset
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(t % 1 * 1000):03d}Z"


def main():
    root = tempfile.mkdtemp(prefix="blocklist-sim-")
    camp = {n: Campus(n, root) for n in MEMBERS}
    A, B, C = camp["A"], camp["B"], camp["C"]
    try:
        for c in camp.values():
            c.start()

        # --- T1 logic: local bans at A then B lead to a shared ban at C ---
        x = "203.0.113.7"
        A.local_ban(x)
        check("T1: B and C count A's report",
              wait_for(lambda: all(c.state(x)[1] == ["A"] for c in (B, C))))
        check("T1: no shared ban after one campus", C.jail() == [] and B.jail() == [])
        B.local_ban(x)
        check("T1: C applies the shared ban after B's report",
              wait_for(lambda: x in C.jail() and C.state(x)[0] == "applied"), str(C.state(x)))
        ev = [e for e in C.events() if e["address"] == x and e["event"] == "report"]
        check("T1: C replied counted then banned", [e["outcome"] for e in ev] == ["counted", "banned"],
              str([e["outcome"] for e in ev]))
        check("T1: A and B also reach k and ban (own report + peer's)",
              wait_for(lambda: x in A.jail() and x in B.jail()))
        check("T1: C sends no report for the address (it has no local ban)",
              not any(e["event"] == "send" and e["address"] == x for e in C.events()))
        out = subprocess.run([sys.executable, os.path.join(NODE_DIR, "blocklist_list.py"), "--db", C.db],
                             capture_output=True, text=True).stdout
        check("F3: C's list command shows the address with A and B", f"{x}" in out and "A,B" in out, out)

        # --- C1: the same report three times counts once ---
        y = "198.51.100.20"
        outs = [post(A.ip, "/report", {"campus": "C", "address": y, "banned_at": now_iso()}, C.ip)[1]
                for _ in range(3)]
        check("C1: repeated report -> counted, duplicate, duplicate",
              outs == ["counted", "duplicate", "duplicate"], str(outs))
        check("C1: no shared ban at A from one campus", y not in A.jail())

        # --- C1 under overlap: two reports at the same instant, 20 runs ---
        import threading
        bad = 0
        for i in range(20):
            z = f"203.0.113.{120 + i}"
            res = []
            th = [threading.Thread(target=lambda s, n: res.append(
                post(C.ip, "/report", {"campus": n, "address": z, "banned_at": now_iso()}, s)[1]),
                args=(camp[n].ip, n)) for n in ("A", "B")]
            [t.start() for t in th]
            [t.join() for t in th]
            bans = sum(1 for e in C.events() if e["event"] == "ban" and e["address"] == z)
            if sorted(res) != ["banned", "counted"] or bans != 1:
                bad += 1
        check("C1 overlap: 20 runs, always one counted + one banned and one ban", bad == 0, f"{bad} bad runs")

        # --- F4 / validation ---
        st, o = post(C.ip, "/report", {"campus": "A", "address": "203.0.113.99", "banned_at": now_iso()}, "127.0.0.99")
        check("F4: non-member sender -> 403 not_member", (st, o) == (403, "not_member"))
        st, o = post(C.ip, "/report", {"campus": "B", "address": "203.0.113.98", "banned_at": now_iso()}, A.ip)
        check("D2: A naming campus B -> 403 not_member", (st, o) == (403, "not_member"))
        st, o = post(C.ip, "/report", {"campus": "A", "address": "2001:db8::1", "banned_at": now_iso()}, A.ip)
        check("invalid: IPv6 address -> 400", (st, o) == (400, "invalid"))
        st, o = post(C.ip, "/report", {"campus": "A", "address": B.ip, "banned_at": now_iso()}, A.ip)
        check("D4: member address -> 400 invalid", (st, o) == (400, "invalid"))
        st, o = post(C.ip, "/report", {"campus": "A", "address": "203.0.113.97", "banned_at": now_iso(120)}, A.ip)
        check("D5: banned_at 120 s ahead -> 400 invalid", (st, o) == (400, "invalid"))
        st, o = post(C.ip, "/report", {"campus": "A", "address": "203.0.113.96",
                                        "banned_at": now_iso(-86401)}, A.ip)
        check("F5: banned_at older than lifetime -> expired", (st, o) == (200, "expired"))
        st, o = post(C.ip, "/report", b'{"campus":"A","pad":"' + b"x" * 1100 + b'"}', A.ip)
        check("invalid: body over 1 KB -> 400", (st, o) == (400, "invalid"))
        st, o = post(C.ip, "/local-ban", {"address": "203.0.113.95"}, A.ip)
        check("local-ban from another machine -> 403 not_member", (st, o) == (403, "not_member"))
        st, o = post(C.ip, "/local-ban", {"address": "203.0.113.94"}, "127.0.0.1")
        check("local-ban replies 202 accepted before recording", (st, o) == (202, "accepted"))
        check("local-ban: the report is recorded after the reply",
              wait_for(lambda: C.state("203.0.113.94")[1] == ["C"]))

        # --- T3 logic (S3): fail2ban down at C when B's report brings the count to k ---
        s = "203.0.113.60"
        C.fail2ban_down(True)
        r1 = post(C.ip, "/report", {"campus": "A", "address": s, "banned_at": now_iso()}, A.ip)
        r2 = post(C.ip, "/report", {"campus": "B", "address": s, "banned_at": now_iso()}, B.ip)
        check("S3: A's report counted, B's 503 unavailable", (r1, r2) == ((200, "counted"), (503, "unavailable")),
              f"{r1} {r2}")
        time.sleep(1.5)
        check("S3: state stays ban_pending while fail2ban is down",
              C.state(s) == ("ban_pending", ["A", "B"]) and s not in C.jail(), str(C.state(s)))
        t_up = time.time()
        C.fail2ban_down(False)
        ok = wait_for(lambda: C.state(s)[0] == "applied" and s in C.jail(), timeout=5, step=0.05)
        took = time.time() - t_up
        check(f"S3: applied within 2 s after fail2ban answers (took {took:.2f} s)", bool(ok) and took <= 2)

        # --- missing ban: fail2ban loses a ban (restart); the timer re-applies it ---
        lost = len(C.jail())
        json.dump([], open(os.path.join(C.f2b, "banned.json"), "w"))
        limit = -(-lost // 10) + 2          # 10 changes per 1-second pass, plus detection and call time
        t0 = time.time()
        ok = wait_for(lambda: len(C.jail()) == lost, timeout=limit + 2, step=0.05)
        took = time.time() - t0
        check(f"missing: {lost} lost bans re-applied in {took:.2f} s (10 per pass -> limit {limit} s)",
              bool(ok) and took <= limit)
        check("missing: event logged", any(e["event"] == "missing" for e in C.events()))

        # --- S1/C2: a peer down; A's sender gives up after 4 attempts ---
        B.stop()
        w = "203.0.113.90"
        t0 = time.time()
        A.local_ban(w)
        hook_s = time.time() - t0
        check(f"C2: hook returns within 2 s with B down (took {hook_s:.2f} s)", hook_s < 2)
        check("S1: A logs lost for B after 4 attempts",
              wait_for(lambda: any(e["event"] == "send" and e["address"] == w and e.get("to") == "B"
                                   and e["outcome"] == "lost" and e["attempt"] == 4 for e in A.events()),
                       timeout=8))
        B.start()

        # --- START: restart C with a ban missing from fail2ban and a stray ban in the jail ---
        C.stop()
        json.dump(["203.0.113.250"], open(os.path.join(C.f2b, "banned.json"), "w"))
        C.start()
        check("START: database bans re-applied, stray jail ban lifted",
              wait_for(lambda: x in C.jail() and s in C.jail() and "203.0.113.250" not in C.jail(), timeout=6),
              str(C.jail()))

        # --- expiry (F5) with a short lifetime on a fresh node set-up is covered in the container T4 ---
    finally:
        for c in camp.values():
            c.stop()
        keep = os.environ.get("SIM_KEEP")
        if keep:
            shutil.copytree(root, keep, dirs_exist_ok=True)
        shutil.rmtree(root, ignore_errors=True)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
