# T6 Other nodes down: evidence

**Requirement:** C2, and scenario S1 (DESIGN.md Sections 2 and 8; test T6 in Section 10).

**Run:** [run-20261213T163531Z](run-20261213T163531Z/), December 13, 2026 (16:35:31–16:36:53 UTC), by `sudo lab/run_t6.sh` ([script](../../../lab/run_t6.sh)), as part of `sudo lab/run_all.sh`.

**Code revision:** `7b00c1b` plus the uncommitted Assignment 6 changes (11 files in `node/` and `lab/`, first lines of the transcript). The exact files that ran are fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256) and committed unchanged in the Assignment 6 commit.

**Environment:** the container lab of [T1](../T1/README.md) on one laptop (Linux 7.3.6, Docker 29.10.1): Debian 12, fail2ban 1.0.2, Python 3.11.2; k = 2, n = 3, empty databases, one shared clock. Report lifetime 86,400 s.

**Setup and input:** first, with every node running, failed logins from 203.0.113.89 at A until A's fail2ban bans it (an existing ban, and the attempt count for comparison). (a) Stop the nodes at B and C (only the node process; fail2ban keeps running); failed logins from 203.0.113.90 at A. (b) Also stop A's node; failed logins from 203.0.113.91 at A; then run the hook as fail2ban runs it and time it.

**Expected (written before the run, DESIGN.md Table 12):** (a) fail2ban at A bans the address within its usual threshold; A's existing bans remain; A's sender logs `lost` for B and C after 4 attempts each. (b) fail2ban at A still bans 203.0.113.91, and the hook exits within 2 seconds.

**Observed:** all 15 checks passed (0 failed).

| Step | Observation | Raw evidence |
|---|---|---|
| Before | 3 attempts reached A's password check for 203.0.113.89, then A banned it | [transcript.txt](run-20261213T163531Z/transcript.txt) |
| (a) B and C stopped | 3 attempts for 203.0.113.90 (maxretry is 5), then A banned it at 16:36:21.759; 203.0.113.89 still banned | [transcript.txt](run-20261213T163531Z/transcript.txt), [fail2ban-log-A.txt](run-20261213T163531Z/fail2ban-log-A.txt) |
| (a) A's sender | `lost` for B and for C at attempt 4, at 16:36:27.86, about 6 s after A's ban: a stopped node refuses connections at once, so only the three 2-second gaps between attempts count (the 14-second figure in Section 7 is for a peer that does not answer at all) | [events-A.jsonl](run-20261213T163531Z/events-A.jsonl) |
| (b) A's node stopped too | 3 attempts for 203.0.113.91, then A banned it at 16:36:48.072; 203.0.113.89 and 203.0.113.90 still banned | [transcript.txt](run-20261213T163531Z/transcript.txt), fail2ban-log-A |
| (b) the hook | exit status 0 after 0.065 s with no node to answer; no hook error in A's fail2ban log | [transcript.txt](run-20261213T163531Z/transcript.txt), fail2ban-log-A |

**Limits:** one run. The hook's time in (b) is measured by running it directly the way fail2ban does, not from inside fail2ban, which does not log action times. A network split (peers running but unreachable) is not tested; stopping a node makes connections fail at once.
