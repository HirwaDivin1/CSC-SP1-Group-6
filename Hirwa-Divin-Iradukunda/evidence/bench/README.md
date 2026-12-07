# Benchmark against the baseline: evidence

**Question (DESIGN.md Section 10, "Benchmark against the baseline"):** how many failed login attempts reach campus C's SSH server per attacker address when C relies on its own fail2ban only (baseline), compared with k-of-n sharing (k = 2, n = 3)? And how long after B's local ban is the shared ban in place at C?

**Run:** [run-20261207T014507Z](run-20261207T014507Z/), December 6, 2026 in New York (UTC times on December 7): baseline 01:45:07–02:09:44, k-of-n 02:09:44–02:28:29, about 43 minutes in all, by `sudo lab/run_bench.sh` ([script](../../lab/run_bench.sh)) with its defaults (20 addresses, 10 s between campuses).

**Code revision:** `f776fb3fb548d5736b2eb555c874763c5e4b6b20`, no uncommitted changes in `node/` or `lab/`.

**Environment:** one laptop (Linux 7.2.15, Docker 29.9.2, 16 cores), the same container lab as [T1](../tests/T1/README.md): Debian 12, fail2ban 1.0.2 (`sshd` jail: 5 matching log lines within 1 hour), Python 3.11.2. Each mode starts a fresh lab with empty databases. All containers share the laptop's clock, so time differences need no clock-offset correction.

**Workload, the same in both modes:** 20 attacker addresses, one at a time (baseline 203.0.113.100–119, k-of-n 203.0.113.150–169, so no address is reused across modes). Each address makes failed SSH password logins at A until A's fail2ban bans it, waits 10 s, does the same at B, waits 10 s, then tries C until C refuses or C's fail2ban bans it (at most 10 attempts per campus).

| Mode | Nodes | What protects C |
|---|---|---|
| Baseline | stopped (`NODE=0`) | C's own fail2ban only |
| k-of-n | running | C's own fail2ban plus shared bans |

**Measures and units:**

1. Attempts reaching C's password check per address (attempts per address): lines `Invalid user test from <address>` in C's SSH log ([auth-C.log](run-20261207T014507Z/kofn/auth-C.log) for each mode).
2. Time in seconds from B's `local_ban` event to C's `ban` event, from the two event logs (k-of-n only).
3. Added after the run, from the same saved files ([analyze_stall.py](analyze_stall.py), output [stall.txt](run-20261207T014507Z/stall.txt)): time from B's hook request (the `banned_at` of B's report, set when B's node received it) to B's `local_ban` event, and to C's `ban` event.

**Results** ([results.csv](run-20261207T014507Z/results.csv), [summary.txt](run-20261207T014507Z/summary.txt), [transcript.txt](run-20261207T014507Z/transcript.txt)):

| Measure | Baseline (n = 20) | k-of-n (n = 20) |
|---|---|---|
| Attempts reaching A's password check per address | 3 every time | 3 every time |
| Attempts reaching B's password check per address | 3 every time | 3 every time |
| **Attempts reaching C's password check per address** | **3 every time (total 60)** | **0 every time (total 0)** |
| How C stopped the address | C's own local ban, 20 of 20 | shared ban, 20 of 20 |
| B's `local_ban` event → C's `ban` event | n/a | median 0.137 s (min 0.131, max 0.312) |
| B's hook request → C's `ban` event | n/a | median 2.213 s (min 2.189, max 2.386) |
| B's hook request → B's `local_ban` event | n/a | median 2.066 s (min 2.054, max 2.166) |
| A's hook request → A's `local_ban` event (count 1, no fail2ban call) | n/a | median 0.060 s (min 0.016, max 0.172) |
| Addresses with no measured time (unsuccessful) | — | 0 |

**Finding: a 2-second stall at the campus whose own local ban reaches k.** When B's local ban made the count 2, B's node called `fail2ban-client set shared banip` while fail2ban was still running B's ban hook, and the hook was waiting for the node's reply. In every one of the 20 runs, B finished about 2.07 s after the hook's request, which matches the hook's 2-second limit; the same call at C, where no hook was running, finished in about 0.17 s (T1). The likely cause is that fail2ban does not complete the `banip` command while the `sshd` jail's ban action (which runs the hook) is still in progress, so the node waits until the hook gives up. B's node also logged one `BrokenPipeError` per address in [node-err-B.txt](run-20261207T014507Z/kofn/node-err-B.txt) (20 in all; none at A or C): it tried to reply to a hook that had already closed the connection, which fits this explanation. It remains an inference; fail2ban's code has not been checked yet. Because B sends its report only after its own decision, C's ban is also about 2 s later than it needs to be. And because the node holds its single lock during that call, B handles no other report, local ban or expiry pass for those 2 s. Local bans and C's protection were not affected: B's `sshd` jail lists its firewall action before the hook ([jail.local](../../lab/config/jail.local)), B refused the attacker after 3 attempts as in the baseline, and C still saw 0 attempts.

**What the result establishes:** for this workload, sharing stopped every address at C before it reached C's password check (0 attempts per address versus 3 with local bans only), and C's shared ban was in place about 2.2 s after B's node learned of B's local ban, well before the attacker's next campus 10 s later.

**What it does not establish:**

- How sharing performs with real attack timing: here the attacker waits 10 s between campuses; an attacker who moved on within about 2 s would reach C before the ban.
- Q1 (Section 2): T7 measures 100 addresses, one every 2 seconds, sent by test commands rather than by fail2ban; not run yet.
- Anything about false bans: there are no legitimate users in this workload.
- Real networks or separate clocks: one laptop, one clock, no network delay between containers.

**Unsuccessful outcomes:** none in this run (20 of 20 addresses in each mode completed, 0 without a measured time). A shorter debug run on December 6 (3 addresses, 2 s between campuses, uncommitted code) gave the same attempt counts and 0.134–0.158 s for measure 2; it is not kept.

**Correction plan for the stall:** see DESIGN.md Section 10.
