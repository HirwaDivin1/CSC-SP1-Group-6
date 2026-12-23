# Distributed SSH blocklist: run instructions

The design is in [DESIGN.md](DESIGN.md). This file explains how to run the prototype: three campus nodes (A, B, C) beside fail2ban, k = 2 of n = 3, in Docker containers on one machine.

## What is here

| Path | What it is | Status |
|---|---|---|
| [node/blocklist_node.py](node/blocklist_node.py) | The node: `POST /report`, `POST /local-ban`, SQLite store, decision logic under one lock, expiry timer, start-up reconciliation, report sender (DESIGN.md Sections 5–7). Python standard library only. `/local-ban` replies `202 accepted` before recording the ban (DESIGN.md Section 5) | Built; observed in T1–T7 |
| [node/hook.py](node/hook.py) | fail2ban action for the `sshd` jail: passes each local ban to the node, gives up after 2 seconds | Built |
| [node/blocklist_list.py](node/blocklist_list.py) | List command (F3): shared bans and the campuses that caused them | Built |
| [node/send_report.py](node/send_report.py) | Test command: sends one report as a member, used by T2–T5 and S2 | Built (test tool) |
| [lab/](lab/) | Container lab: image, fail2ban jails, start script and test scripts | Built; containers stand in for the campus machines |
| [lab/sim/run_sim.py](lab/sim/run_sim.py) | Local simulation: the real nodes on loopback addresses with a stand-in for `fail2ban-client` (no SSH, no firewall) | Built; simulated fail2ban |
| [evidence/](evidence/) | Test and benchmark output, one folder per run | Generated |

## Requirements

- Linux with Docker 20 or later and permission to use it (root, `sudo`, or membership of the `docker` group). The lab gives containers the `NET_ADMIN` capability so fail2ban can add firewall rules inside them.
- Python 3.9 or later on the host, for the local simulation and the result steps of T2–T4, T6, T7, S2 and the benchmark summary.
- About 500 MB of disk for the image. The first build downloads `debian:12-slim` and Debian packages (fail2ban 1.0.2, OpenSSH, Python 3.11).

## Quick check without Docker (under a minute)

```bash
python3 lab/sim/run_sim.py
```

It starts three real nodes on 127.0.0.11–13 with a stand-in `fail2ban-client` and runs 28 checks, among them the normal path, repeated and simultaneous reports, every refusal outcome, fail2ban being unavailable, lost bans, start-up and the early `202` reply to the hook. It needs no root, but it does not test SSH or the firewall. Exit status 0 means every check passed.

## Run the tests in containers

From this folder (`Hirwa-Divin-Iradukunda/`):

```bash
sudo systemctl start docker        # if Docker is not running
sudo lab/run_all.sh                # everything below in order, about 55 minutes

sudo lab/run_t1.sh                 # T1 normal path (F1-F3), about 1 minute
sudo lab/run_t3.sh                 # T3: fail2ban unavailable at C (S3), under 1 minute
sudo lab/run_t5.sh                 # T5: reports from a non-member (F4), under 1 minute
sudo lab/run_t2.sh                 # T2: repeated and simultaneous reports (C1), about 1 minute
sudo lab/run_t4.sh                 # T4: expiry with a 60-second lifetime (F5), about 2 minutes
sudo lab/run_t6.sh                 # T6: other nodes down (C2), about 1.5 minutes
sudo lab/run_s2.sh                 # S2: a node stops after saving a decision, about 1 minute
sudo lab/run_t7.sh                 # T7: 100 addresses, one every 2 s (Q1), about 4 minutes
sudo lab/run_bench.sh              # baseline vs k-of-n, 20 addresses each, about 45 minutes
```

Each script builds the image, creates two networks and four containers, runs its steps, prints `PASS`/`FAIL` lines, copies the evidence and removes the containers. For every `run_t*.sh` and `run_s2.sh` script the exit status is 0 only if every check passed; `run_bench.sh` reports measurements, not checks, and `run_all.sh` prints the other scripts' exit statuses at the end. `run_bench.sh 5 2` runs a shorter benchmark (5 addresses, 2 s between campuses).

| Machine | Node network (member list) | Attack network |
|---|---|---|
| campus-a / b / c | 192.0.2.11 / .12 / .13, node port 8470 | 203.0.113.11 / .12 / .13, SSH port 22 |
| tester | — | 203.0.113.2, plus one added address per simulated attacker |

Both ranges are documentation address ranges, so no real host is ever involved.

**Evidence:** each run writes `evidence/tests/<test>/run-<UTC time>/` (for example `evidence/tests/T2/…`) or `evidence/bench/run-<UTC time>/`:

- `transcript.txt`: everything the script printed, starting with the code revision;
- `events-A.jsonl` … `events-C.jsonl`: each node's event log;
- `list-*.txt`: the list command, with all reports;
- `fail2ban-*.txt`: the shared and `sshd` jails;
- `auth-*.log`: SSH logs;
- `node-err-*.txt`: each node's error output (its start line, plus any errors).

Environment variables: `EVIDENCE_ROOT` changes where a run's folder goes, `EXPIRY` sets the report lifetime in seconds (default 86400), and `KEEP_LAB=1` leaves the containers running afterwards.

The benchmark also writes `results.csv` and `summary.txt`; T2 writes `t2b.csv`, T6 `fail2ban-log-A.txt`, and T7 `sends.csv` and `latency.csv`. To check the code later against the December 13 runs, `sha256sum -c evidence/code-at-run-20261213.sha256` from this folder.

The S2 test starts C's node with `BLOCKLIST_TEST_STOP_AFTER_PENDING=1`, a test-only switch that makes the node exit right after saving a ban decision. Never set it outside that test.

## Running one campus by hand

Inside a campus container (`sudo docker exec -it campus-c bash` while a lab is up, for example with `sudo KEEP_LAB=1 lab/run_t1.sh`):

```bash
python3 /opt/blocklist/node/blocklist_list.py --db /var/lib/blocklist/blocklist.db --reports
fail2ban-client get shared banned
tail -f /var/lib/blocklist/events.jsonl
```

Start order on a campus machine is fail2ban, then the node (`lab/campus-start.sh`). The node waits for fail2ban to answer, makes fail2ban's `shared` jail match its database, and only then accepts reports.

## Stop and reset

```bash
sudo docker rm -f campus-a campus-b campus-c tester
sudo docker network rm bl-node bl-attack
```

Every test script does this itself before starting and after finishing, unless `KEEP_LAB=1` is set. Each lab starts with empty databases. To reset one node by hand, stop it, move `blocklist.db` aside, and start it again: it then lifts every shared ban it finds (DESIGN.md Section 6).

## Continuous integration

[`.github/workflows/blocklist-hirwa.yml`](../.github/workflows/blocklist-hirwa.yml), at the repository root, runs on each push to the `Hirwa-Divin-Iradukunda` branch that changes this folder or the workflow file (it can also be started by hand). It runs the local simulation and then T1 in containers, with a 15-minute limit, and uploads the evidence as an artifact. Recorded runs are listed in DESIGN.md Section 9.

## Known limits

- Containers share the host's clock, so clock differences between campuses are not exercised; T4 and T7 ran on one clock (DESIGN.md Section 10).
- Reports are not signed; membership rests on network addresses (DESIGN.md Section 8, M1).
- The lab runs everything on one machine; it says nothing about real campus networks.
