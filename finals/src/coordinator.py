"""Local numerical job coordinator. Run demo.py for a complete example."""
import json
import signal
from collections import deque
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from time import monotonic


class Coordinator:
    def __init__(self, policy):
        self.policy = policy
        self.lock = Lock()
        self.jobs = {}
        self.queues = {"A": deque(), "B": deque()}
        self.assignment = {f"W{i}": s for i, s in enumerate("AABB", 1)}
        self.busy = dict.fromkeys(self.assignment)
        self.turn = "A"
        self.events = []
        self.started = monotonic()

    def record(self, event, **details):
        self.events.append(dict(seq=len(self.events) + 1, event=event,
                                ms=round(1000 * (monotonic() - self.started), 3), **details))

    def transfer(self):
        if self.policy == "fixed":
            return
        for donor, receiver in (("A", "B"), ("B", "A")):
            workers = [w for w in self.assignment if self.assignment[w] == donor]
            if self.queues[donor] or not self.queues[receiver] or len(workers) <= 1:
                continue
            for w in workers:
                if self.busy[w] is None:
                    self.assignment[w] = receiver
                    self.record("transfer", worker=w, service=receiver)
                    return

    def load(self, service):
        members = [w for w in self.assignment if self.assignment[w] == service]
        running = sum(self.busy[w] is not None for w in members)
        return (len(self.queues[service]) + running) / len(members)

    def submit(self, body):
        jid, values = body.get("job_id"), body.get("values")
        if (not isinstance(jid, str) or not jid.strip() or not isinstance(values, list)
                or not 1 <= len(values) <= 100000
                or any(type(n) is not int or abs(n) > 1000 for n in values)):
            self.record("invalid")
            return 400, {"error": "invalid-input"}
        if jid in self.jobs:
            self.record("duplicate", job_id=jid)
            return 409, {"job_id": jid, "error": "duplicate-identifier"}
        eligible = [s for s in self.queues if len(self.queues[s]) < 8]
        if not eligible:
            self.jobs[jid] = {"job_id": jid, "status": "rejected-capacity"}
            self.record("capacity", job_id=jid)
            return 429, self.jobs[jid].copy()
        if self.policy == "coordinated":
            lowest = min(self.load(s) for s in eligible)
            eligible = [s for s in eligible if self.load(s) == lowest]
        service = self.turn if self.turn in eligible else eligible[0]
        if self.policy == "fixed" or len(eligible) == 2:
            self.turn = "B" if service == "A" else "A"
        self.jobs[jid] = dict(job_id=jid, values=values, status="waiting", service=service)
        self.queues[service].append(jid)
        self.record("accepted", job_id=jid, service=service)
        self.transfer()
        return 202, dict(job_id=jid, service=service, status="accepted")

    def worker_call(self, path, body):
        w = body.get("worker")
        if not isinstance(w, str) or w not in self.assignment:
            return 400, {"error": "unknown-worker"}
        service = self.assignment[w]
        if path == "/claim":
            if self.busy[w] is not None or not self.queues[service]:
                return 200, {}
            jid = self.queues[service].popleft()
            job = self.jobs[jid]
            self.busy[w] = jid
            job.update(worker=w, status="running")
            self.record("start", job_id=jid, worker=w, service=service)
            return 200, {"job_id": jid, "values": job.pop("values")}
        jid = body.get("job_id")
        if self.busy[w] is None or self.busy[w] != jid:
            return 409, {"error": "assignment-mismatch"}
        result = body.get("result")
        if not isinstance(result, dict):
            return 400, {"error": "invalid-result"}
        self.jobs[jid].update(status="completed", result=result)
        self.busy[w] = None
        self.record("complete", job_id=jid, worker=w, service=service)
        self.transfer()
        return 200, {"status": "completed"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data):
        payload = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        from urllib.parse import unquote
        state = self.server.state
        with state.lock:
            job = state.jobs.get(unquote(self.path[6:])) if self.path.startswith("/jobs/") else None
            data = {k: v for k, v in job.items() if k != "values"} if job else {"error": "unknown-id"}
        self.reply(200 if job else 404, data)

    def do_POST(self):
        state = self.server.state
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2000000:
                raise ValueError()
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            with state.lock:
                state.record("invalid")
            self.reply(400, {"error": "invalid-input"})
            return
        with state.lock:
            if self.path == "/jobs":
                status, data = state.submit(body)
            elif self.path in ("/claim", "/complete"):
                status, data = state.worker_call(self.path, body)
            else:
                status, data = 404, {"error": "unknown-path"}
        if (self.server.drop_enabled and self.path == "/jobs" and status == 202
                and self.headers.get("X-Demo-Drop") == "yes"):
            self.close_connection = True
            return
        self.reply(status, data)


def request(port, path, data=None, drop=False):
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        headers = {"Content-Type": "application/json"}
        if drop:
            headers["X-Demo-Drop"] = "yes"
        connection.request("GET" if data is None else "POST", path,
                           None if data is None else json.dumps(data), headers)
        reply = connection.getresponse()
        return reply.status, json.loads(reply.read())
    finally:
        connection.close()


def worker(port, name, stop):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # The launcher stops all four workers.
    while not stop.is_set():
        code, task = request(port, "/claim", {"worker": name})
        if code != 200:
            raise RuntimeError(task)
        if not task:
            stop.wait(.08)
            continue
        values = task["values"]
        total = sum(values)
        result = dict(count=len(values), sum=total, mean=total / len(values))
        code, reply = request(port, "/complete", dict(worker=name, job_id=task["job_id"], result=result))
        if code != 200:
            raise RuntimeError(reply)
