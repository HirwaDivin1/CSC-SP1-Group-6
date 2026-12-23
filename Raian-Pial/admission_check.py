"""Week 3 feasibility check. Run with python3 admission_check.py."""
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
import platform


class Coordinator:
    def __init__(self):
        self.queues = {s: deque(f"{s}{i}" for i in range(n))
                       for s, n in (("A", 8), ("B", 7))}
        self.lock = Lock()

    def reserve(self, job):
        # Four busy workers, two per service. No dequeues during this check.
        with self.lock:
            eligible = [s for s in self.queues if len(self.queues[s]) < 8]
            if not eligible:
                return "rejected-capacity", None
            service = min(eligible, key=lambda s: len(self.queues[s]))
            self.queues[service].append(job)
            return "accepted", service


def trial(pool):
    coordinator = Coordinator()
    start = Barrier(2)

    def submit(job):
        start.wait(timeout=5)
        return coordinator.reserve(job)

    jobs = ("J21", "J22")
    calls = [pool.submit(submit, job) for job in jobs]
    results = [call.result(timeout=10) for call in calls]
    assert Counter(results) == {("accepted", "B"): 1, ("rejected-capacity", None): 1}
    assert [len(q) for q in coordinator.queues.values()] == [8, 8]
    for job, (outcome, _) in zip(jobs, results):
        assert sum(q.count(job) for q in coordinator.queues.values()) == int(outcome == "accepted")
    return results


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(100):
            results = trial(pool)
            if i == 0:
                print("First trial (J21, J22):", results)
    print(f"Python {platform.python_version()} on {platform.system()}")
    print("100/100 trials: one acceptance at B, one capacity rejection, final queues A=8 B=8.")
