#!/bin/bash
# T7 Timing (Q1), Section 10, on one shared clock.
#   sudo lab/run_t7.sh         evidence -> evidence/tests/T7/run-<UTC time>/
# 100 addresses (198.18.0.1-100, a range reserved for network tests), one new address every
# 2 seconds. For each, a test command at A and then at B sends that campus's report through the
# ban hook (POST /local-ban, the path a local ban takes), so each node counts it as its own
# campus's report. The k-th (second) report is B's; its send time is taken just before B's hook.
# Expected: at least 95 of 100 addresses banned at every running node within 5 seconds of the
# second report being sent. Limit: the containers share the laptop's clock, so every recorded
# offset is 0 and no address is uncertain under Section 2's rule; separate clocks are Semester II.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T7}
start_evidence
N=${T7_ADDRESSES:-100}
lab_up 1
HOOK=/opt/blocklist/node/hook.py
echo "address,a_sent,b_sent" > "$OUT/sends.csv"

say "Sending: $N addresses, one every 2 s ($(now))"
T0=$(python3 -c "import time; print(f'{time.time() + 2:.3f}')")
for i in $(seq 1 "$N"); do
  X=198.18.0.$i
  python3 -c "import time; time.sleep(max(0, $T0 + 2 * ($i - 1) - time.time()))"
  (
    a=$(in_c a "date +%s.%N; $HOOK ban $X sshd" | head -1)
    b=$(in_c b "date +%s.%N; $HOOK ban $X sshd" | head -1)
    echo "$X,$a,$b" >> "$OUT/sends.csv"
  ) &
  [ $((i % 10)) = 0 ] && echo "  $i sent ($(now))"
done
wait
echo "last address sent at $(now); waiting 10 s for the last bans"
sleep 10
for c in $CAMPUSES; do events $c > "$OUT/t7-events-$(upper $c).jsonl"; done

say "Result"
python3 - "$OUT" "$N" <<'EOF'
import csv, json, sys, statistics
from datetime import datetime, timezone
out, n = sys.argv[1], int(sys.argv[2])
def ep(s): return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()
sent = {r["address"]: max(float(r["a_sent"]), float(r["b_sent"])) for r in csv.DictReader(open(f"{out}/sends.csv"))}
ban = {}
for c in "ABC":
    for line in open(f"{out}/t7-events-{c}.jsonl"):
        e = json.loads(line)
        if e["event"] == "ban" and e["address"] in sent:
            ban.setdefault((c, e["address"]), ep(e["time"]))
rows, ok, worst = [], 0, []
for addr in sorted(sent, key=lambda a: int(a.split(".")[-1])):
    d = {c: (ban[(c, addr)] - sent[addr]) if (c, addr) in ban else None for c in "ABC"}
    good = all(v is not None and v <= 5 for v in d.values())
    ok += good
    if all(v is not None for v in d.values()):
        worst.append(max(d.values()))
    rows.append([addr] + [f"{d[c]:.3f}" if d[c] is not None else "never" for c in "ABC"] + [good])
with open(f"{out}/latency.csv", "w") as f:
    w = csv.writer(f); w.writerow(["address", "A_s", "B_s", "C_s", "within_5s_at_all"]); w.writerows(rows)
print(f"addresses sent: {len(sent)} of {n}")
print(f"banned at every node within 5 s of the second report: {ok} of {n}")
for c in "ABC":
    v = [ban[(c, a)] - sent[a] for a in sent if (c, a) in ban]
    if v:
        print(f"  {c}: banned {len(v)}, median {statistics.median(v):.3f} s, max {max(v):.3f} s")
if worst:
    print(f"slowest node per address: median {statistics.median(worst):.3f} s, max {max(worst):.3f} s")
print("clock offsets: 0 (one shared clock), so no address is uncertain under Section 2's rule")
open(f"{out}/result.txt", "w").write(f"{ok}\n")
EOF
ok=$(cat "$OUT/result.txt")
expect "Q1: at least 95 of $N addresses banned at every node within 5 s ($ok)" [ "$ok" -ge $((N * 95 / 100)) ]

finish_evidence
say "T7 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
