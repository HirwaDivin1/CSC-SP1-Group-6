# T7 Timing: evidence

**Requirement:** Q1 (DESIGN.md Section 2; test T7 in Section 10).

**Run:** [run-20261213T163749Z](run-20261213T163749Z/), December 13, 2026 (16:37:49–16:41:26 UTC), by `sudo lab/run_t7.sh` ([script](../../../lab/run_t7.sh)), as part of `sudo lab/run_all.sh`.

**Code revision:** `7b00c1b` plus the uncommitted Assignment 6 changes (11 files in `node/` and `lab/`, first lines of the transcript). The exact files that ran are fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256) and committed unchanged in the Assignment 6 commit.

**Environment:** the container lab of [T1](../T1/README.md) on one laptop (Linux 7.3.6, Docker 29.10.1): Debian 12, fail2ban 1.0.2, Python 3.11.2; k = 2, n = 3, empty databases, one shared clock. Report lifetime 86,400 s.

**Setup and input:** 100 addresses (198.18.0.1–100, a range reserved for network testing), one new address every 2 s. For each, a test command at A and then at B runs the ban hook for that address (`POST /local-ban`, the path a real local ban takes), so each node counts the report as its own campus's (Section 2's wording for Q1). The second report is B's; its send time is read on B just before its hook runs. Each node's `ban` event time is read from its event log.

**Expected (written before the run, DESIGN.md Table 12 and Q1):** at least 95 of 100 addresses banned at every running node within 5 seconds of the second report being sent, using the uncertainty rule of Section 2.

**Observed:** **100 of 100** addresses were banned at all three nodes within 5 s (1 check, passed).

| Step | Observation | Raw evidence |
|---|---|---|
| Sending | 100 addresses, one every 2 s (first hook 16:37:56.309, last 16:41:14.482) | [sends.csv](run-20261213T163749Z/sends.csv), [transcript.txt](run-20261213T163749Z/transcript.txt) |
| A | 100 banned; median 0.396 s, max 0.506 s after B's report | [latency.csv](run-20261213T163749Z/latency.csv), [t7-events-A.jsonl](run-20261213T163749Z/t7-events-A.jsonl) |
| B | 100 banned; median 0.210 s, max 0.333 s | latency.csv, [t7-events-B.jsonl](run-20261213T163749Z/t7-events-B.jsonl) |
| C | 100 banned; median 0.402 s, max 0.539 s | latency.csv, [t7-events-C.jsonl](run-20261213T163749Z/t7-events-C.jsonl) |
| Slowest node per address | median 0.404 s, max 0.539 s; no address near the 5-second limit | latency.csv |
| Clock rule | all containers share one clock, so every offset is 0 and no address is uncertain | [transcript.txt](run-20261213T163749Z/transcript.txt) |

**Limits:** the hook is run directly by the test command, not by fail2ban, so this test does not exercise the fix for the 2-second wait (the benchmark does). **One shared clock** (decided December 11, recorded in DESIGN.md Sections 10 and 12): this does not test Section 2's clock tolerance, which needs separate clocks (virtual machines with chrony, or a time-shifting library), deferred to Semester II. No network delay between containers. One run. The reports come from the hook, not from fail2ban detecting real logins, so fail2ban's own detection time is not included (the benchmark measures that path).
