# S2 Node stops after saving a decision: evidence

**Requirement:** recovery from adverse scenario S2 (DESIGN.md Section 8, Table 10).

**Run:** [run-20261213T163654Z](run-20261213T163654Z/), December 13, 2026 (16:36:54–16:37:48 UTC), by `sudo lab/run_s2.sh` ([script](../../../lab/run_s2.sh)), as part of `sudo lab/run_all.sh`.

**Code revision:** `7b00c1b` plus the uncommitted Assignment 6 changes (11 files in `node/` and `lab/`, first lines of the transcript). The exact files that ran are fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256) and committed unchanged in the Assignment 6 commit.

**Environment:** the container lab of [T1](../T1/README.md) on one laptop (Linux 7.3.6, Docker 29.10.1): Debian 12, fail2ban 1.0.2, Python 3.11.2; k = 2, n = 3, empty databases, one shared clock. Report lifetime 86,400 s. C's node is restarted with the test-only switch `BLOCKLIST_TEST_STOP_AFTER_PENDING=1` ([node code](../../../node/blocklist_node.py), top of file), which stops the process right after it commits `ban_pending`, before calling fail2ban or replying. The switch is off unless set.

**Setup and input:** failed logins from 203.0.113.50 at A, then at B, until each one's fail2ban bans it. After C stops, an SSH attempt at C; then C's node is restarted without the switch, and a test command at B repeats B's report to C.

**Expected (written before the run, DESIGN.md Table 10):** B's report and the shared-ban row `ban_pending` remain in C's database, no ban in fail2ban; B gets no reply, repeats, and logs `lost`. When C restarts, `START` finds 2 current reports and no ban in fail2ban, and applies it. A repeat after the restart returns `duplicate`.

**Observed:** all 13 checks passed (0 failed).

| Step | Observation | Raw evidence |
|---|---|---|
| A's report | C replied `counted` and kept running | [events-C.jsonl](run-20261213T163654Z/events-C.jsonl) |
| B's report | C logged `test_stop` at 16:37:37.763 (`current_reports` 2) and its process ended | events-C, [transcript.txt](run-20261213T163654Z/transcript.txt) |
| While C is down | C's database: 203.0.113.50, `ban_pending`, campuses A,B; C's shared jail empty; an SSH attempt reached C's password check | [transcript.txt](run-20261213T163654Z/transcript.txt) |
| B's sender | `lost` for C at attempt 4, 16:37:43.769 (6 s after B's local ban; connections refused at once) | [events-B.jsonl](run-20261213T163654Z/events-B.jsonl) |
| Restart | C logged `ban` at 16:37:44.921, 0.78 s after the restart command (16:37:44.141); the test saw it in the shared jail 1.19 s after the restart command; state `applied`; the next SSH attempt was refused | events-C, [transcript.txt](run-20261213T163654Z/transcript.txt) |
| Repeat | `200` `duplicate`, `current_reports` 2 | [transcript.txt](run-20261213T163654Z/transcript.txt) |

**Limits:** one run. The stop is made by a switch in the node, at exactly the point the scenario names; a real crash could happen at other points (for example after `banip` but before `applied` is saved); those are not tested.
