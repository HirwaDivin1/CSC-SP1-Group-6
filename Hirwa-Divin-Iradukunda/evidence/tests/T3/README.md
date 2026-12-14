# T3 Adverse scenario S3 (fail2ban unavailable at C): evidence

**Requirement:** F2 and recovery from S3 (DESIGN.md Section 8, selected demonstration; test T3 in Section 10).

**Run:** [run-20261207T014448Z](run-20261207T014448Z/), December 6, 2026 in New York (01:44:48–01:45:06 UTC on December 7), by `sudo lab/run_t3.sh` ([script](../../../lab/run_t3.sh)).

**Code revision:** `f776fb3fb548d5736b2eb555c874763c5e4b6b20`, no uncommitted changes in `node/` or `lab/`.

**Environment:** the same as [T1](../T1/README.md): three campus containers and one test container on one laptop, Debian 12, fail2ban 1.0.2, Python 3.11.2, k = 2, n = 3, empty databases, one shared clock.

**Setup and input:**

1. Stop fail2ban at C with `fail2ban-client stop`. The design said `systemctl stop fail2ban`; the containers have no service manager, and the effect is the same: `fail2ban-client` commands fail.
2. Test commands at A and B ([node/send_report.py](../../../node/send_report.py)) send C a report for 203.0.113.60, each from its own member address.
3. One SSH attempt from 203.0.113.60 to C.
4. Start fail2ban at C (`fail2ban-client start`); poll every 0.1 s until it answers, then every 0.05 s until its shared jail lists the address.
5. One more SSH attempt to C.

**Expected (DESIGN.md Table 12):** B's reply `unavailable`; state `ban_pending` and SSH not refused while fail2ban is down; within 2 seconds of fail2ban answering commands, state `applied` and SSH refused.

**Observed:** all 8 checks passed (0 failed).

| Step | Caller-visible result | Saved state at C | Raw evidence |
|---|---|---|---|
| A's report | `200 {"outcome": "counted", "current_reports": 1, "k": 2}` in 0.023 s | row (203.0.113.60, A) | [transcript.txt](run-20261207T014448Z/transcript.txt), [events-C.jsonl](run-20261207T014448Z/events-C.jsonl) |
| B's report | `503 {"outcome": "unavailable", "current_reports": 2, "k": 2}` in 0.181 s | row (203.0.113.60, B); `shared_ban` `ban_pending` | transcript, events-C |
| SSH while fail2ban is down | reached C's password check (not refused) | still `ban_pending` | transcript, [auth-C.log](run-20261207T014448Z/auth-C.log) (1 line) |
| fail2ban started | fail2ban answered at 01:45:02.902; C logged `ban` at 01:45:03.010 (0.11 s later); the test's poll saw the address in the shared jail at 0.29 s | `applied` | transcript, events-C, [list-C.txt](run-20261207T014448Z/list-C.txt) |
| SSH after recovery | `Connection refused` | `applied` | transcript, [fail2ban-C.txt](run-20261207T014448Z/fail2ban-C.txt) |

The expiry timer's retry, not a new report, applied the ban: no report arrived after 01:44:55, and the `ban` event follows fail2ban's restart within the timer's 1-second period.

**Unexpected but harmless:** fail2ban printed `WARNING 'allowipv6' not defined in 'Definition'` when it started; this is a fail2ban 1.0.2 configuration notice about an IPv6 setting the prototype does not use, and it appeared in the debug run too.

**Debug run before this one:** a run during development (December 6) also passed T3 (0.33 s from fail2ban answering to the ban); its output is not kept in the repository because it ran on uncommitted code.

**Limits:** two runs (December 6 and 13); fail2ban was stopped cleanly. A hung fail2ban (commands that never answer) is not tested: then each call waits up to 5 s (Section 7).

## Rerun after the stall fix (December 13, 2026)

**Run:** [run-20261213T163227Z](run-20261213T163227Z/) (16:32:27–16:32:43 UTC), by `sudo lab/run_all.sh`, on `7b00c1b` plus the uncommitted Assignment 6 changes (fixed by [code-at-run-20261213.sha256](../../code-at-run-20261213.sha256)); Linux 7.3.6, Docker 29.10.1.

**Observed:** all 8 checks passed again. A's report `counted`, B's `503 unavailable`; `ban_pending` and SSH reached while fail2ban was down; C logged `ban` at 16:32:40.938, 0.06 s after fail2ban answered (16:32:40.876), and the test saw it in the shared jail at 0.19 s; then `applied` and SSH refused ([transcript.txt](run-20261213T163227Z/transcript.txt)). This test does not use the hook, so the fix was not expected to change it.
