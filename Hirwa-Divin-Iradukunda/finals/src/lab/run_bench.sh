#!/bin/bash
# Benchmark against the baseline (Section 10, "Baseline and measurement").
#   sudo lab/run_bench.sh [addresses] [pause]     defaults: 20 addresses, 10 s between campuses
# Runs the same attack sequence twice on fresh labs:
#   baseline  local bans only (nodes stopped)      attackers 203.0.113.100 + i
#   kofn      k-of-n sharing (nodes running, k=2)  attackers 203.0.113.150 + i
# Each attacker fails logins at A until banned, then at B until banned, then at C until refused
# or banned, with <pause> seconds between campuses.
# Measures, per attacker: login attempts that reached C's SSH password check (count of
# "Invalid user test from <address>" lines in C's SSH log), and for kofn the time from B's
# local_ban event to C's ban event (one host clock: containers share it).
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/bench}
N=${1:-20}
PAUSE=${2:-10}
start_evidence
echo "workload: $N attacker addresses per run, $PAUSE s between campuses"
CSV="$OUT/results.csv"
echo "mode,address,attempts_reaching_A,attempts_reaching_B,attempts_reaching_C,c_outcome,b_local_ban,c_ban,seconds_b_to_c" > "$CSV"

run_mode() {
  local mode=$1 base=$2 nodes=$3 i addr na nb nc r
  say "Mode $mode ($(now))"
  lab_up "$nodes"
  for i in $(seq 0 $((N - 1))); do
    addr=203.0.113.$((base + i))
    add_attacker "$addr"
    na=$(fail_until_banned "$addr" a); sleep "$PAUSE"
    nb=$(fail_until_banned "$addr" b); sleep "$PAUSE"
    nc=$(fail_until_banned "$addr" c)
    if shared_banned "$addr" c; then r=shared_ban
    elif locally_banned "$addr" c; then r=local_ban
    else r=none; fi
    nc_log=$(auth_attempts "$addr" c)
    bt=""; ct=""; dt=""
    if [ "$nodes" = 1 ]; then
      bt=$(events b | grep "\"event\": \"local_ban\"" | grep "\"address\": \"$addr\"" | head -1 | sed 's/.*"time": "\([^"]*\)".*/\1/')
      ct=$(events c | grep "\"event\": \"ban\"" | grep "\"address\": \"$addr\"" | head -1 | sed 's/.*"time": "\([^"]*\)".*/\1/')
      [ -n "$bt" ] && [ -n "$ct" ] && dt=$(python3 -c "
from datetime import datetime as d
f='%Y-%m-%dT%H:%M:%S.%fZ'
print(f'{(d.strptime(\"$ct\",f)-d.strptime(\"$bt\",f)).total_seconds():.3f}')")
    fi
    echo "$mode,$addr,$na,$nb,$nc_log,$r,$bt,$ct,$dt" >> "$CSV"
    echo "$mode $addr: reached A=$na B=$nb C=$nc_log (script saw $nc), C outcome=$r, B->C ${dt:-n/a} s"
  done
  finish_mode "$mode"
}

finish_mode() {   # keep each mode's logs separately
  local sub="$OUT/$1"; mkdir -p "$sub"
  local saved=$OUT; OUT=$sub; finish_evidence; OUT=$saved
}

run_mode baseline 100 0
run_mode kofn 150 1

say "Summary ($(now))"
python3 - "$CSV" <<'PY' | tee "$OUT/summary.txt"
import csv, statistics, sys
rows = list(csv.DictReader(open(sys.argv[1])))
for mode in ("baseline", "kofn"):
    r = [x for x in rows if x["mode"] == mode]
    c = [int(x["attempts_reaching_C"]) for x in r]
    print(f"{mode}: {len(r)} addresses; attempts reaching C's password check per address: "
          f"mean {statistics.mean(c):.2f}, min {min(c)}, max {max(c)}, total {sum(c)}")
    outs = {}
    for x in r: outs[x["c_outcome"]] = outs.get(x["c_outcome"], 0) + 1
    print(f"  outcome at C: {outs}")
    t = [float(x["seconds_b_to_c"]) for x in r if x["seconds_b_to_c"]]
    if t:
        t.sort()
        print(f"  B local_ban -> C ban: n={len(t)}, median {statistics.median(t):.3f} s, "
              f"max {max(t):.3f} s, min {min(t):.3f} s")
    if mode == "kofn":
        print(f"  addresses without a measured B->C time (unsuccessful): {len(r) - len(t)}")
PY
[ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER": "$EVIDENCE_ROOT"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
