#!/bin/bash
# T3 Adverse scenario S3: fail2ban unavailable at C (Section 8, selected demonstration).
#   sudo lab/run_t3.sh         evidence -> evidence/tests/T3/run-<UTC time>/
# fail2ban is stopped at C; test commands at A and B report 203.0.113.60 to C; fail2ban is started.
# Expected: A's report counted, B's 503 unavailable; state ban_pending and SSH not refused while
# fail2ban is down; within 2 s of fail2ban answering, the ban is applied and SSH refused.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T3}
start_evidence
S=203.0.113.60
lab_up 1
add_attacker $S
LIST="python3 /opt/blocklist/node/blocklist_list.py --db /var/lib/blocklist/blocklist.db"

say "Step 1: stop fail2ban at C ($(now))"
in_c c "fail2ban-client stop"
for i in $(seq 1 20); do in_c c "fail2ban-client ping" >/dev/null 2>&1 || break; sleep 0.5; done
expect "fail2ban at C does not answer" sh -c "! docker exec campus-c fail2ban-client ping >/dev/null 2>&1"

say "Step 2: test commands at A and B report $S to C"
ra=$(docker exec campus-a python3 /opt/blocklist/node/send_report.py --to 192.0.2.13 --campus A --address $S); echo "A: $ra"
rb=$(docker exec campus-b python3 /opt/blocklist/node/send_report.py --to 192.0.2.13 --campus B --address $S); echo "B: $rb"
expect "A's report: 200 counted" sh -c "echo '$ra' | grep -q 'status=200.*\"counted\"'"
expect "B's report: 503 unavailable" sh -c "echo '$rb' | grep -q 'status=503.*\"unavailable\"'"
sleep 2
say "Step 2 result: C while fail2ban is down ($(now))"
in_c c "$LIST"
expect "C's list: $S with A,B and state ban_pending" sh -c "docker exec campus-c $LIST | grep -w $S | grep ban_pending | grep -q A,B"
r=$(attempt $S c); echo "SSH attempt from $S to C: $r"
expect "C does not refuse $S while fail2ban is down (reached the password check)" [ "$r" = reached ]

say "Step 3: start fail2ban at C"
in_c c "fail2ban-client start" >/dev/null
up=""; for i in $(seq 1 300); do
  if in_c c "fail2ban-client ping" >/dev/null 2>&1; then up=$(in_c c "date -u +%s.%N"); break; fi; sleep 0.1
done
echo "fail2ban at C answers commands at $(date -u -d @${up%.*} +%H:%M:%S).${up#*.} (epoch $up)"
ban=""; for i in $(seq 1 100); do
  if shared_banned $S c; then ban=$(in_c c "date -u +%s.%N"); break; fi; sleep 0.05
done
gap=$(python3 -c "print(f'{float(\"${ban:-0}\") - float(\"$up\"):.2f}')")
echo "shared jail lists $S at epoch ${ban:-never}: ${gap} s after fail2ban answered (polled every 0.05 s)"
expect "ban applied within 2 s of fail2ban answering" python3 -c "import sys; sys.exit(not ('$ban' and float('$ban') - float('$up') <= 2))"
sleep 1
in_c c "$LIST"
expect "C's list: state applied" sh -c "docker exec campus-c $LIST | grep -w $S | grep -q applied"
r=$(attempt $S c); echo "SSH attempt from $S to C: $r"
expect "C now refuses $S" [ "$r" = refused ]
say "C's event log for $S"
events c | grep "\"address\": \"$S\""

finish_evidence
say "T3 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
