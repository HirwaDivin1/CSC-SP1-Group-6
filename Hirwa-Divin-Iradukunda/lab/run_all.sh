#!/bin/bash
# Runs T1, T3 and the benchmark in order (about 30 minutes). Needs Docker: sudo lab/run_all.sh
cd "$(dirname "$0")"
systemctl is-active --quiet docker 2>/dev/null || systemctl start docker
./run_t1.sh; t1=$?
./run_t3.sh; t3=$?
./run_bench.sh "$@"; b=$?
echo "T1 exit $t1, T3 exit $t3, benchmark exit $b"
