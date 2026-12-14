# Continuous integration (CI) record

**Workflow:** [`.github/workflows/blocklist-hirwa.yml`](../../../.github/workflows/blocklist-hirwa.yml) at the repository root. It runs on GitHub Actions for each push to the `Hirwa-Divin-Iradukunda` branch that changes this folder or the workflow, or when started by hand, on an `ubuntu-24.04` runner with a 15-minute limit. Steps:

1. `python3 lab/sim/run_sim.py`: the local simulation, 26 checks until Assignment 5 and 28 since Assignment 6 (three real nodes on loopback addresses with a stand-in `fail2ban-client`).
2. `bash lab/run_t1.sh`: T1 in containers with real fail2ban and SSH, the same script as [evidence/tests/T1](../tests/T1/README.md).
3. Upload the T1 evidence folder as a run artifact, kept by GitHub for its default retention period.

**Recorded runs:**

| Run | Commit | Started (UTC) | Result | Output |
|---|---|---|---|---|
| [47718302506](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47718302506) | `64e3727` Assignment 5: node, container lab and CI | December 6, 2026, 23:47 UTC | **Failure**, finished 16 s after the run was created (the job log spans about 9 s): the simulation passed its first 21 checks, then crashed with `JSONDecodeError` while reading the stand-in fail2ban's ban list; T1 was skipped | [run-47718302506-failure.log](run-47718302506-failure.log) |
| [47730720954](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47730720954) | `f776fb3` Fix race in simulation's stand-in fail2ban | December 7, 2026, 01:42 UTC (December 6 in New York) | **Success**, finished 75 s after the run was created (the job log spans about 68 s): simulation 26 of 26; T1 11 of 11 checks, 0 failed | [run-47730720954-success.log](run-47730720954-success.log) |
| [47936125397](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/47936125397) | `7b00c1b` Assignment 5: design reconciled, evidence and CI record | December 7, 2026, 22:37 UTC | **Success**, finished 71 s after the run was created: simulation 26 of 26; T1 11 of 11 checks, 0 failed | [run-47936125397-success.log](run-47936125397-success.log) |
| [49313033663](https://github.com/HirwaDivin1/CSC-SP1-Group-6/actions/runs/49313033663) | `9c7ee55` Assignment 6: final design, stall fix, all container tests observed | December 14, 2026, 14:46 UTC | **Success**, finished 73 s after the run was created: simulation 28 of 28; T1 11 of 11 checks, 0 failed | [run-49313033663-success.log](run-49313033663-success.log) |

**Cause of the failure:** a defect in the test tool, not the node. The stand-in `fail2ban-client` ([lab/sim/fake_fail2ban_client.py](../../lab/sim/fake_fail2ban_client.py)) rewrote its `banned.json` file in place, and the simulation read the file at the moment it had been emptied for rewriting. It had not happened in any local run before the push, including 5 runs made right after the failure on the unfixed code. Commit `f776fb3` writes a new file and renames it over the old one, which a reader never sees half written; the simulation then passed 5 of 5 local runs and the CI run above.

**Excerpt from run 47730720954** (`f776fb3`, the first successful run; the T1 step; runner: Ubuntu 24.04, Linux 7.0.0-1020-azure, Docker 28.0.4):

```text
=== Run 20261207T014222Z started 2026-12-07T01:42:22.634Z ===
code revision: f776fb3fb548d5736b2eb555c874763c5e4b6b20
lab up: campuses A B C, nodes=1, k=2, expiry_seconds=86400
PASS  A's fail2ban banned 203.0.113.7 locally
PASS  B replied counted to A's report
PASS  C replied counted to A's report
PASS  no shared ban at C after one campus
PASS  B's fail2ban banned 203.0.113.7 locally
PASS  C logged banned for B's report
PASS  C's shared jail lists 203.0.113.7
PASS  C refused 203.0.113.7 before it tried C (connection refused)
PASS  C's SSH server never saw a login attempt from 203.0.113.7
PASS  C's list shows 203.0.113.7 with A and B, applied
PASS  A and B received no report from C for 203.0.113.7
=== T1 finished 2026-12-07T01:43:16.815Z: 0 failed checks ===
```

**Limits:** CI runs the simulation and T1 only; T3 and the benchmark run on the laptop ([evidence/tests/T3](../tests/T3/README.md), [evidence/bench](../bench/README.md)). Each commit that adds a run to this record also triggers the workflow; that later run's result is on the Actions page, not in this file.
