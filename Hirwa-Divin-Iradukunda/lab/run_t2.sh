#!/bin/bash
# T2 Correctness rule (C1, and F2 under overlap), Section 10.
#   sudo lab/run_t2.sh         evidence -> evidence/tests/T2/run-<UTC time>/
# (a) A test command at C sends the same report for 198.51.100.20 to A and B three times; then a
#     test account logs in over SSH from 198.51.100.20 at A and at B.
#     Expected: A and B each reply counted, then duplicate twice; each holds one row
#     (198.51.100.20, C); no shared ban at A or B; both legitimate logins succeed.
# (b) Test commands at A and B send reports for a fresh address (203.0.113.80 + run number) to C
#     at the same instant; 20 runs. Expected in every run: C replies counted to one and banned to
#     the other, holds two rows and one applied row, logs exactly one ban event; never two counted.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T2}
start_evidence
L=198.51.100.20
lab_up 1
DB=/var/lib/blocklist/blocklist.db
SEND="python3 /opt/blocklist/node/send_report.py"
q() { in_c "$1" "sqlite3 $DB \"$2\""; }

say "Part (a): the same report from C, three times, to A and B ($(now))"
for c in a b; do
  for i in 1 2 3; do
    r=$(in_c c "$SEND --to $(ip_node $c) --campus C --address $L"); echo "to $(upper $c), send $i: $r"
    echo "$r" | sed 's/.*"outcome": "\([a-z_]*\)".*/\1/' >> "$OUT/t2a-$c.txt"
  done
  got=$(tr '\n' ' ' < "$OUT/t2a-$c.txt")
  expect "$(upper $c) replied counted, duplicate, duplicate (got: $got)" [ "$got" = "counted duplicate duplicate " ]
  rows=$(q $c "SELECT campus FROM report WHERE address='$L'" | tr '\n' ' ')
  expect "$(upper $c) holds one row ($L, C) (got: $rows)" [ "$rows" = "C " ]
  expect "no shared ban for $L at $(upper $c)" sh -c "! docker exec campus-$c fail2ban-client get shared banned | grep -qw $L"
done

say "Part (a): legitimate logins from $L at A and B"
# 198.51.100.20 is outside the attack network, so the test machine carries it and each campus
# sends its replies for 198.51.100.0/24 back through the test machine.
docker exec tester ip addr add $L/32 dev eth0
for c in a b; do
  in_c $c "ip route add 198.51.100.0/24 via 203.0.113.2"
  in_c $c "id labuser >/dev/null 2>&1 || useradd -m labuser; echo 'labuser:lab-only-password' | chpasswd"
  r=$(docker exec tester sh -c "sshpass -p lab-only-password ssh -b $L -o StrictHostKeyChecking=no \
      -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o PreferredAuthentications=password \
      -o NumberOfPasswordPrompts=1 -o ConnectTimeout=4 labuser@$(ip_attack $c) 'echo login-ok' 2>&1 | grep -v '^Warning' | tail -1")
  echo "login from $L at $(upper $c): $r"
  expect "legitimate login from $L at $(upper $c) succeeds" [ "$r" = login-ok ]
done

say "Part (b): reports from A and B to C at the same instant, 20 runs ($(now))"
echo "run,address,reply_A,reply_B,rows_at_C,applied_rows_at_C,ban_events_at_C" > "$OUT/t2b.csv"
for run in $(seq 0 19); do
  X=203.0.113.$((80 + run))
  T=$(python3 -c "import time; print(f'{time.time() + 1.5:.3f}')")   # both start at T (one clock)
  WAIT="python3 -c 'import time; time.sleep(max(0, $T - time.time()))'"
  in_c a "$WAIT; $SEND --to 192.0.2.13 --campus A --address $X" > "$OUT/t2b-$run-A.txt" &
  in_c b "$WAIT; $SEND --to 192.0.2.13 --campus B --address $X" > "$OUT/t2b-$run-B.txt" &
  wait
  ra=$(sed 's/.*"outcome": "\([a-z_]*\)".*/\1/' "$OUT/t2b-$run-A.txt")
  rb=$(sed 's/.*"outcome": "\([a-z_]*\)".*/\1/' "$OUT/t2b-$run-B.txt")
  sleep 0.5
  rows=$(q c "SELECT COUNT(*) FROM report WHERE address='$X'")
  applied=$(q c "SELECT COUNT(*) FROM shared_ban WHERE address='$X' AND state='applied'")
  bans=$(events c | grep '"event": "ban"' | grep -c "\"address\": \"$X\"")
  echo "$run,$X,$ra,$rb,$rows,$applied,$bans" | tee -a "$OUT/t2b.csv"
  pair=$(printf '%s\n%s\n' "$ra" "$rb" | sort | tr '\n' ' ')
  expect "run $run: one counted and one banned (got: $ra / $rb)" [ "$pair" = "banned counted " ]
  expect "run $run: C holds 2 rows, 1 applied, logged 1 ban" [ "$rows/$applied/$bans" = "2/1/1" ]
done
say "Send times in part (b): seconds between A's and B's reply times"
python3 - "$OUT" <<'EOF'
import re, sys, glob, statistics
from datetime import datetime
d = []
for run in range(20):
    t = []
    for c in "AB":
        s = open(f"{sys.argv[1]}/t2b-{run}-{c}.txt").read()
        t.append(datetime.strptime(s.split()[0], "%Y-%m-%dT%H:%M:%S.%fZ").timestamp())
    d.append(abs(t[0] - t[1]))
print(f"reply-time difference: median {statistics.median(d):.3f} s, max {max(d):.3f} s over 20 runs")
EOF

finish_evidence
say "T2 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
