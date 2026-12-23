# Finals prototype: how to run

The core workflow of the submitted DESIGN.md (Assignment 6, commit `a6ee975`): a local fail2ban
ban becomes a report, and a campus applies a shared ban once k = 2 different campuses have
reported the address. `node/` is the blocklist node (Python standard library only); `lab/` builds
three campus containers (SSH server, fail2ban 1.0.2, node) and an attacker container.

**Needs:** Linux with Docker (run as root or with `sudo`), Python 3 on the host, internet access
for the first image build.

**Demo (the one shown in the video):**

```bash
sudo ./demo.sh              # pauses before each step: press Enter
sudo NO_PAUSE=1 ./demo.sh   # runs straight through (rehearsal)
```

It runs three scenes and prints, for each step, the input, the expected outcome from DESIGN.md,
and what was observed, then a table of expected vs observed:

| Scene | Input | Expected outcome |
|---|---|---|
| 1 Normal path (F2) | Failed SSH logins from 203.0.113.7 at A, then at B | After A: C counts 1 of 2, no ban. After B: C bans the address, refuses its SSH, and lists A and B |
| 2 One campus alone (C1) | C reports 198.51.100.20 to A and B three times | Replies `counted`, `duplicate`, `duplicate`; no shared ban at A or B |
| 3 Crash after deciding (S2) | Logins from 203.0.113.50 at A, then B, while C's node stops right after saving `ban_pending` | Nothing banned at C while its node is down; after a restart the ban is applied and SSH is refused |

The demo checks the main outcome of each scene; the full checks for each requirement (for example, in S2, B's sender logging `lost` and the repeat after restart returning `duplicate`) are in `lab/run_t1.sh`, `run_t2.sh` and `run_s2.sh`. A transcript goes to `demo-runs/`. The lab is removed at the end (`KEEP_LAB=1` keeps it running).

**Full test scripts** (the evidence in DESIGN.md Section 10): `sudo lab/run_t1.sh` … `run_t7.sh`,
`run_s2.sh`, `run_bench.sh`, or `sudo lab/run_all.sh` (about 55 minutes); their results go to `evidence/tests/` (not committed). Quick check without
Docker: `python3 lab/sim/run_sim.py` (28 checks).
