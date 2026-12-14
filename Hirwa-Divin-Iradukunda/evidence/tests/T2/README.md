# T2 Correctness rule: evidence

**Requirement:** C1, and F2 under overlap (DESIGN.md Section 2; test T2 in Section 10).

**Run:** [run-20261213T163256Z](run-20261213T163256Z/), December 13, 2026 (16:32:56–16:33:59 UTC), by `sudo lab/run_t2.sh` ([script](../../../lab/run_t2.sh)), as part of `sudo lab/run_all.sh`.

**Code revision:** `7b00c1b` plus the uncommitted Assignment 6 changes (11 files in `node/` and `lab/`, first lines of [transcript.txt](run-20261213T163256Z/transcript.txt)). The exact files that ran are fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256) and committed unchanged in the Assignment 6 commit.

**Environment:** the container lab of [T1](../T1/README.md) on one laptop (Linux 7.3.6, Docker 29.10.1): Debian 12, fail2ban 1.0.2, Python 3.11.2; k = 2, n = 3, report lifetime 86,400 s, empty databases, one shared clock.

**Setup and input:** (a) a test command at C sends the same report for 198.51.100.20 to A and to B three times; then a test account (`labuser`, created for this run) logs in over SSH from 198.51.100.20 at A and at B. The test machine carries 198.51.100.20, and A and B route replies for 198.51.100.0/24 back through it. (b) Test commands at A and B send reports for a fresh address (203.0.113.80 + run number) to C, both starting at the same agreed instant on the shared clock; 20 runs.

**Expected (written before the run, DESIGN.md Table 12):** (a) A and B each reply `counted`, then `duplicate` twice; each holds one row (198.51.100.20, C); no shared ban at A or B; both legitimate logins succeed. (b) In every run, C replies `counted` to one and `banned` to the other, holds two rows and one `applied` row, and logs exactly one `ban` event; never two `counted`.

**Observed:** all 48 checks passed (0 failed).

| Part | Observation | Raw evidence |
|---|---|---|
| (a) repeats at A | `counted`, `duplicate`, `duplicate`; one row with campus C; no shared ban | [transcript.txt](run-20261213T163256Z/transcript.txt), [events-A.jsonl](run-20261213T163256Z/events-A.jsonl) |
| (a) repeats at B | the same | [events-B.jsonl](run-20261213T163256Z/events-B.jsonl) |
| (a) legitimate logins | `login-ok` at A and at B | transcript |
| (b) 20 overlapping runs | 20 of 20: one `counted` and one `banned` (A's report was the one counted 14 times, B's 6); 2 rows, 1 `applied`, 1 `ban` event each time; never two `counted` | [t2b.csv](run-20261213T163256Z/t2b.csv), [events-C.jsonl](run-20261213T163256Z/events-C.jsonl) |
| (b) how close the two reports were | A's and B's reply times differed by median 0.161 s, at most 0.249 s | transcript |

**Limits:** one run. "The same report" in part (a) means the same campus and address sent three times by the test command; each send carries its own `banned_at` (the current time), which is how a real repeat after no reply looks too. In part (b) both requests start at the same instant on the shared clock, but each starts its own process in its own container, so they may reach C slightly apart; the reply-time difference above includes C's `banip` call for the `banned` reply, so it shows the two overlapped but does not measure how far apart they arrived. The local simulation ([lab/sim](../../../lab/sim/run_sim.py)) also runs 20 overlapping pairs on one machine.
