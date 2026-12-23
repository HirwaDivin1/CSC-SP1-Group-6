# T5 Non-member: evidence

**Requirement:** F4 (DESIGN.md Section 2; test T5 in Section 10).

**Run:** [run-20261213T163244Z](run-20261213T163244Z/), December 13, 2026 (16:32:44–16:32:55 UTC), by `sudo lab/run_t5.sh` ([script](../../../lab/run_t5.sh)), as part of `sudo lab/run_all.sh`.

**Code revision:** `7b00c1b` plus the uncommitted Assignment 6 changes (11 files in `node/` and `lab/`, first lines of the transcript). The exact files that ran are fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256) and committed unchanged in the Assignment 6 commit.

**Environment:** the container lab of [T1](../T1/README.md) on one laptop (Linux 7.3.6, Docker 29.10.1): Debian 12, fail2ban 1.0.2, Python 3.11.2; k = 2, n = 3, empty databases, one shared clock. Report lifetime 86,400 s.

**Setup and input:** the test machine (203.0.113.2, not in the member list) sends each node, on its attack-network address, a report naming campus A for 203.0.113.99.

**Expected (written before the run, DESIGN.md Table 12):** every node replies `not_member` (403), saves nothing and logs it.

**Observed:** all 12 checks passed (0 failed).

| Step | Observation | Raw evidence |
|---|---|---|
| Replies | A, B and C each replied `403` `not_member` within 4 ms | [transcript.txt](run-20261213T163244Z/transcript.txt) |
| Database | 0 rows in `report` and `shared_ban` at every node | [transcript.txt](run-20261213T163244Z/transcript.txt) |
| Event logs | each node logged one `report` event, sender 203.0.113.2, outcome `not_member` | [events-A.jsonl](run-20261213T163244Z/events-A.jsonl), [events-B.jsonl](run-20261213T163244Z/events-B.jsonl), [events-C.jsonl](run-20261213T163244Z/events-C.jsonl) |
| fail2ban | no shared ban for 203.0.113.99 at any node | [fail2ban-A.txt](run-20261213T163244Z/fail2ban-A.txt) and the B and C files |

**Limits:** one run. The sender is refused by its network address before the body is parsed, so the logged `campus` and `address` are empty. A machine faking a member's address (misuse case M1) is not tested.
