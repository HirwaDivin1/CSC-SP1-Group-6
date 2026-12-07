"""Run the Week 5 HTTP demonstration and initial matched benchmark."""
import argparse
import json
import multiprocessing as mp
import platform
import statistics
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import RemoteDisconnected
from threading import Barrier, Thread
from time import monotonic, sleep

from coordinator import Coordinator, Handler, ThreadingHTTPServer, request, worker


def emit(**fields):
    print(json.dumps(fields), flush=True)


@contextmanager
def run(policy, drop=False):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.state = Coordinator(policy)
    server.drop_enabled = drop
    port = server.server_port
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    ctx = mp.get_context("spawn")
    stop = ctx.Event()
    processes = []

    def start_workers():
        for name in server.state.assignment.copy():
            p = ctx.Process(target=worker, args=(port, name, stop))
            p.start()
            processes.append(p)
    try:
        yield port, server.state, start_workers
    finally:
        stop.set()
        for p in processes:
            p.join(12)
            if p.is_alive():
                p.terminate()
                p.join()
        server.shutdown()
        thread.join()
        server.server_close()
        if any(p.exitcode != 0 for p in processes):
            raise RuntimeError("worker exited abnormally")


def completed(port, jid):
    until = monotonic() + 15
    while monotonic() < until:
        status, job = request(port, "/jobs/" + jid)
        if status == 200 and job["status"] == "completed":
            return job
        sleep(.01)
    raise TimeoutError(jid)


def checks():
    for lost in [False, True]:
        with run("coordinated", drop=lost) as (port, state, start):
            jid = "J21" if lost else "J100"
            body = dict(job_id=jid, values=[2, 4, 6])
            try:
                reply = request(port, "/jobs", body, drop=lost)
                assert not lost and reply[0] == 202
                emit(submit=reply)
            except RemoteDisconnected as error:
                assert lost
                emit(job_id=jid, client_observed=str(error))
            lookup = request(port, "/jobs/" + jid)
            assert lookup[0] == 200 and lookup[1]["status"] == "waiting"
            emit(lookup=lookup)
            if lost:
                duplicate = request(port, "/jobs", body)
                assert duplicate[0] == 409
                emit(repeat=duplicate)
            start()
            job = completed(port, jid)
            assert job["result"] == {"count": 3, "sum": 12, "mean": 4}
            events = [e for e in state.events if e.get("job_id") == jid]
            for kind in ("accepted", "start", "complete"):
                assert sum(e["event"] == kind for e in events) == 1
            emit(final=job, events=events, passed="T3" if lost else "T1")

    with run("fixed") as (port, state, _):
        for i in range(15):
            assert request(port, "/jobs", dict(job_id=str(i), values=[1]))[0] == 202
        barrier = Barrier(2)
        def submit(jid):
            barrier.wait(timeout=5)
            return request(port, "/jobs", dict(job_id=jid, values=[1]))
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(submit, ["J21", "J22"]))
        sizes = {s: len(q) for s, q in state.queues.items()}
        assert sorted(r[0] for r in replies) == [202, 429] and sizes == {"A": 8, "B": 8}
        emit(passed="T2", replies=replies, final_queues=sizes)


def benchmark():
    emit(python=platform.python_version(), system=platform.platform(), cpu=platform.machine(),
         workers=4, jobs_per_run=40, interval_ms=100, sizes=[100, 100000])
    lists = [[i % 101 for i in range(n)] for n in (100, 100000)]
    for trial, policy in enumerate(["fixed", "coordinated", "coordinated", "fixed"], 1):
        with run(policy) as (port, state, start):
            start()
            rows = []
            epoch = monotonic()
            for i in range(40):
                sleep(max(0, epoch + i / 10 - monotonic()))
                jid = f"J{i}"
                before = monotonic()
                try:
                    status, _ = request(port, "/jobs", dict(job_id=jid, values=lists[i % 2]))
                except OSError:
                    status = 0
                rows.append(dict(id=jid, sent_ms=round((before-epoch)*1000, 3),
                                 code=status, ms=round((monotonic()-before)*1000, 3)))
            for row in rows:
                if row["code"] == 202:
                    completed(port, row["id"])
            events = state.events.copy()
            accepts = {e["job_id"]: e["ms"] for e in events if e["event"] == "accepted"}
            waits = [e["ms"]-accepts[e["job_id"]] for e in events if e["event"] == "start"]
            times = [r["ms"] for r in rows if r["code"] in (202, 429)]
            emit(trial=trial, policy=policy, requests=rows, events=events,
                 mean_response_ms=round(statistics.mean(times), 3),
                 mean_wait_ms=round(statistics.mean(waits), 3),
                 on_time=sum(t<=100 for t in times), accepted=len(accepts),
                 completed=sum(e["event"]=="complete" for e in events),
                 rejected=sum(r["code"]==429 for r in rows), missing=sum(r["code"]==0 for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["check", "benchmark"])
    args = parser.parse_args()
    if args.mode == "check":
        checks()
    else:
        benchmark()
