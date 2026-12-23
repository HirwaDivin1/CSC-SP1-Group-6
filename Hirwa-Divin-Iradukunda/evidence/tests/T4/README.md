# T4 Expiry: evidence

**Requirement:** F5 (DESIGN.md Section 2; test T4 in Section 10).

**Run:** [run-20261213T163400Z](run-20261213T163400Z/), December 13, 2026 (16:34:00–16:35:30 UTC), by `sudo lab/run_t4.sh` ([script](../../../lab/run_t4.sh)), as part of `sudo lab/run_all.sh`.

**Code revision:** `7b00c1b` plus the uncommitted Assignment 6 changes (11 files in `node/` and `lab/`, first lines of the transcript). The exact files that ran are fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256) and committed unchanged in the Assignment 6 commit.

**Environment:** the container lab of [T1](../T1/README.md) on one laptop (Linux 7.3.6, Docker 29.10.1): Debian 12, fail2ban 1.0.2, Python 3.11.2; k = 2, n = 3, empty databases, one shared clock. Report lifetime set to **60 s** for this test (`EXPIRY=60`).

**Setup and input:** failed logins from 203.0.113.70 at A until A's fail2ban bans it; 20 s after A's ban, at B until B's fail2ban bans it; then, after the lift, a test command at A sends C a report for 203.0.113.70 with a `banned_at` 61 s old.

**Expected (written before the run, DESIGN.md Table 12):** C bans the address after B's report and lifts it within 5 seconds after A's report expires; the test machine reaches C's password check again; A's and B's own local bans remain; the old report returns `expired`.

**Observed:** all 9 checks passed (0 failed).

| Step | Observation | Raw evidence |
|---|---|---|
| A's ban | A's report `banned_at` 16:34:22.619 | [events-A.jsonl](run-20261213T163400Z/events-A.jsonl) |
| B's ban | B's logins started 16:34:42.6 (20 s later); C logged `ban` at 16:35:00.681 | [events-C.jsonl](run-20261213T163400Z/events-C.jsonl) |
| Expiry | A's report expired at 16:35:22.619; C logged `lift` at 16:35:23.632, **1.013 s** later (the expiry timer runs once a second); A and B lifted their shared bans at 16:35:23.208 and 16:35:22.933 | events-A, events-B, events-C |
| After the lift | an SSH attempt from 203.0.113.70 reached C's password check; A's and B's `sshd` jails still listed it | [transcript.txt](run-20261213T163400Z/transcript.txt), [fail2ban-A.txt](run-20261213T163400Z/fail2ban-A.txt), [fail2ban-B.txt](run-20261213T163400Z/fail2ban-B.txt) |
| Old report | `banned_at` 16:34:26.551 sent at 16:35:27.741: `200` `expired`, nothing saved | [transcript.txt](run-20261213T163400Z/transcript.txt), events-C |

**Limits:** one run, one address. One shared clock, so the planned check of expiry under clock differences (Section 2's 200-millisecond tolerance) is not tested. The 60-second lifetime stands in for the 24-hour one; only the length differs.
