"""Run the HTTP demonstration, integration checks and matched benchmark."""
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
        accepted = next(reply[1]["job_id"] for reply in replies if reply[0] == 202)
        rejected = next(reply[1]["job_id"] for reply in replies if reply[0] == 429)
        queued = [jid for queue in state.queues.values() for jid in queue]
        assert queued.count(accepted) == 1 and rejected not in queued
        emit(passed="T2", replies=replies, final_queues=sizes)

    with run("coordinated") as (port, state, _):
        assert request(port, "/jobs", dict(job_id="J1", values=[]))[0] == 400
        assert not any(state.queues.values())
        assert request(port, "/jobs/J1")[0] == 404
        assert request(port, "/jobs", dict(job_id="J1", values=[1]))[0] == 202
        assert state.assignment == {"W1": "A", "W2": "A", "W3": "A", "W4": "B"}
        assert state.busy["W4"] is None
        assert request(port, "/jobs", dict(job_id="J2", values=[2]))[0] == 202
        assert request(port, "/claim", dict(worker="W4"))[1]["job_id"] == "J2"
        malformed = request(port, "/complete", dict(worker="W4", job_id="J2"))
        assert malformed == (400, {"error": "invalid-result"})
        assert state.busy["W4"] == "J2" and state.jobs["J2"]["status"] == "running"
        emit(passed="Malformed completion preserves running job", reply=malformed)
        assert request(port, "/complete", dict(worker="W4", job_id="J2",
                       result=dict(count=1, sum=2, mean=2)))[0] == 200
        assert state.busy["W4"] is None
        assert len(state.queues["A"]) == 1 and not state.queues["B"]
        assert state.assignment["W4"] == "B"
        assert sum(e["event"] == "transfer" for e in state.events) == 1
        emit(passed="FR-01 invalid input", http_status=400, queued=False, id_reusable=True)
        emit(passed="T4 idle transfer and last-worker retention",
             assignments=state.assignment, events=state.events)

    with run("fixed") as (port, state, _):
        # Build the busy-donor fixture without automatic transfers during setup.
        for jid in ("A1", "B1", "A2", "B2"):
            assert request(port, "/jobs", dict(job_id=jid, values=[1]))[0] == 202
        for name, jid in (("W3", "B1"), ("W4", "B2")):
            assert request(port, "/claim", dict(worker=name))[1]["job_id"] == jid
        assert not state.queues["B"] and len(state.queues["A"]) == 2
        with state.lock:
            state.policy = "coordinated"
        assert request(port, "/jobs", dict(job_id="A3", values=[1]))[1]["service"] == "A"
        assert state.assignment == {"W1": "A", "W2": "A", "W3": "B", "W4": "B"}
        assert state.busy["W3"] == "B1" and state.busy["W4"] == "B2"
        assert not any(e["event"] == "transfer" for e in state.events)
        emit(passed="T4 busy-worker retention", assignments=state.assignment,
             busy=state.busy, events=state.events)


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
