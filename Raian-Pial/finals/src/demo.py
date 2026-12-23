"""Run with Python 3.10+ on the machine used for the demonstration."""
import argparse
import multiprocessing as mp
import sys
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
from coordinator import Coordinator, Handler, request, worker

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class DemoState(Coordinator):
    def __init__(self, policy):
        super().__init__(policy)
        self.paused = True

    def worker_call(self, path, body):
        if path == "/claim" and self.paused:
            return 200, {}
        return super().worker_call(path, body)

    def snapshot(self):
        return dict(paused=self.paused, policy=self.policy,
                    queues={s: list(q) for s, q in self.queues.items()},
                    workers=self.assignment.copy(), busy=self.busy.copy(),
                    events=self.events[-40:],
                    completed=sum(j["status"] == "completed" for j in self.jobs.values()))


class Console(Handler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        super().end_headers()

    def do_GET(self):
        if self.path in ASSETS:
            name, mime = ASSETS[self.path]
            data = (ROOT / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path == "/state":
            with self.server.state.lock:
                snapshot = self.server.state.snapshot()
            self.reply(200, snapshot)
        elif self.path.startswith("/lookup?id="):
            # A browser normalizes paths ending in a single or double dot.
            self.path = "/jobs/" + self.path.split("=", 1)[1]
            super().do_GET()
        else:
            super().do_GET()

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and origin != f"http://127.0.0.1:{self.server.server_port}":
            self.reply(403, {"error": "local-console-only"})
            return
        state = self.server.state
        if self.path in ("/pause", "/resume"):
            with state.lock:
                state.paused = self.path == "/pause"
                paused = state.paused
            self.reply(200, {"paused": paused})
        elif self.path == "/race":
            with state.lock:
                ready = state.paused and sum(map(len, state.queues.values())) == 15
                ids = fresh_pair(state.jobs)
            if not ready:
                self.reply(409, {"error": "pause-with-15-waiting"})
                return
            # Wait outside the coordinator lock. Each client opens its own HTTP connection.
            gate = threading.Barrier(2, timeout=5)

            def send(jid):
                gate.wait()
                return request(self.server.server_port, "/jobs",
                               {"job_id": jid, "values": [2, 4, 6]})

            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(send, ids))
            self.reply(200, {"replies": replies})
        else:
            super().do_POST()


def fresh_pair(jobs):
    i = 21
    while f"J{i}" in jobs or f"J{i+1}" in jobs:
        i += 2
    return [f"J{i}", f"J{i+1}"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0, help="Defaults to a free local port")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--policy", choices=["coordinated", "fixed"], default="coordinated")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Console)
    server.state = DemoState(args.policy)
    server.drop_enabled = True
    port = server.server_port
    url = f"http://127.0.0.1:{port}/"
    ctx = mp.get_context("spawn")
    stop = ctx.Event()
    workers = [ctx.Process(target=worker, args=(port, w, stop), name=w)
               for w in server.state.assignment]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for process in workers:
            process.start()
        print(f"Open {url}  |  {args.policy} routing  |  Ctrl+C to stop", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        while not stop.wait(.5):
            if any(not p.is_alive() for p in workers):
                print("A worker exited. Restart the demo for a fresh run.")
                break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        for p in workers:
            if p.pid:
                p.join(2)
                if p.is_alive():
                    p.terminate()
                    p.join()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
