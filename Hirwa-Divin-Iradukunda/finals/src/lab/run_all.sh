#!/bin/bash
# Runs every container test in order, then the benchmark (about 45 minutes). Needs Docker:
#   sudo lab/run_all.sh          (arguments are passed to run_bench.sh)
# Each script builds a fresh lab, saves its evidence under evidence/, and removes the lab.
cd "$(dirname "$0")"
systemctl is-active --quiet docker 2>/dev/null || systemctl start docker
summary=""
for t in t1 t3 t5 t2 t4 t6 s2 t7; do
  ./run_$t.sh; summary="$summary $(echo $t | tr a-z A-Z)=$?"
done
./run_bench.sh "$@"; summary="$summary benchmark=$?"
echo "exit codes (0 = every check passed):$summary"
