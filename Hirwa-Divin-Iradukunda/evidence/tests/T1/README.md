# T1 Normal path: evidence

**Requirement:** F1, F2, F3 (DESIGN.md Section 2; test T1 in Section 10).

**Run:** [run-20261207T014358Z](run-20261207T014358Z/), December 6, 2026 in New York (01:43:58–01:44:47 UTC on December 7), by `sudo lab/run_t1.sh` ([script](../../../lab/run_t1.sh)).

**Code revision:** `f776fb3fb548d5736b2eb555c874763c5e4b6b20`, with no uncommitted changes in `node/` or `lab/` (first lines of [transcript.txt](run-20261207T014358Z/transcript.txt)).

**Environment:** one laptop (Linux 7.2.15, Docker 29.9.2). Three campus containers and one test container built from [lab/Dockerfile](../../../lab/Dockerfile): Debian 12, fail2ban 1.0.2, OpenSSH, Python 3.11.2. Node network 192.0.2.11–13 (member list), attack network 203.0.113.0/24. k = 2, n = 3, report lifetime 86,400 s, empty databases. All containers share the laptop's clock.

**Setup and input:** from the test container at 203.0.113.7, failed SSH password logins at A until A's fail2ban bans the address, then at B until B's fail2ban bans it, then one SSH attempt at C.

**Expected (written before the run, DESIGN.md Table 12):** B and C log A's report as `counted`; after B's ban, C logs `banned`, C's shared jail lists 203.0.113.7, and an SSH attempt from 203.0.113.7 to C is refused before it has tried C; C's list shows the address with A and B; A and B receive no report from C.

**Observed:** all 11 checks passed (0 failed).

| Step | Observation | Raw evidence |
|---|---|---|
| Logins at A | 3 attempts reached A's password check; A's fail2ban banned the address; A's node logged `local_ban` … `counted` at 01:44:18.468 | [auth-A.log](run-20261207T014358Z/auth-A.log), [events-A.jsonl](run-20261207T014358Z/events-A.jsonl) |
| A's report | B and C replied `counted` (`current_reports` 1) within 22 ms | [events-B.jsonl](run-20261207T014358Z/events-B.jsonl), [events-C.jsonl](run-20261207T014358Z/events-C.jsonl) |
| Logins at B | 3 attempts reached B's password check; B's node logged `local_ban` … `banned` at 01:44:44.556 (B also reached 2 of 2) | [auth-B.log](run-20261207T014358Z/auth-B.log), events-B |
| B's report at C | C logged `ban` at 01:44:44.731 and replied `banned` (2 of 2) | events-C |
| SSH to C | `Connection refused`; C's SSH log has 0 lines for 203.0.113.7 | [transcript.txt](run-20261207T014358Z/transcript.txt), [auth-C.log](run-20261207T014358Z/auth-C.log) |
| List command at C (F3) | `203.0.113.7  applied  …  A,B` | [list-C.txt](run-20261207T014358Z/list-C.txt) |
| fail2ban at C | shared jail `['203.0.113.7']`; `sshd` jail empty (C never banned it locally) | [fail2ban-C.txt](run-20261207T014358Z/fail2ban-C.txt) |
| No report from C | A's and B's logs contain no report from C (192.0.2.13) | events-A, events-B |

**Unexpected:** B's own report has `banned_at` 01:44:42.479 (when the hook's request arrived), but B logged its `local_ban` 2.08 s later. At A, where the count stayed at 1, the gap was 17 ms. B's [node-err-B.txt](run-20261207T014358Z/node-err-B.txt) holds one `BrokenPipeError` from replying to the hook after it had given up. The same 2-second stall appears for every address in the benchmark; DESIGN.md Section 10 explains it; it was fixed on December 13 (rerun below). It did not change any T1 outcome.

**Also run in CI:** the same script ran on GitHub's runner for the same revision and passed ([evidence/ci](../../ci/README.md)).

**Limits:** two runs (December 6 and 13); one attacker address; containers on one laptop sharing one clock, so the times above carry no clock offset but say nothing about real campus networks.

## Rerun after the stall fix (December 13, 2026)

**Run:** [run-20261213T163136Z](run-20261213T163136Z/) (16:31:36–16:32:26 UTC), by `sudo lab/run_all.sh`, on `7b00c1b` plus the uncommitted Assignment 6 changes (fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256)); Linux 7.3.6, Docker 29.10.1, otherwise the same environment. `POST /local-ban` now replies `202 accepted` before the node records the ban (DESIGN.md Section 5).

**Observed:** all 11 checks passed again. The "Unexpected" result above is gone: B's report has `banned_at` 16:32:21.569, B logged `ban` at 16:32:21.697 and `local_ban` … `banned` at 16:32:21.845 (**0.28 s**, was 2.08 s), and C logged `ban` at 16:32:22.007, 0.44 s after B's hook request. [node-err-B.txt](run-20261213T163136Z/node-err-B.txt) has no `BrokenPipeError`.
