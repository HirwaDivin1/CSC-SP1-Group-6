#!/bin/bash
# T1 Normal path (F1, F2, F3), Section 10. Needs Docker (run with sudo, or as a docker user in CI).
#   sudo lab/run_t1.sh         evidence -> evidence/tests/T1/run-<UTC time>/
# Attacker 203.0.113.7 fails logins at A until fail2ban bans it, then at B until banned.
# Expected: B and C count A's report; after B's ban, C bans the address and refuses its SSH
# connection before it has tried C; C's list shows it with A and B; A and B get no report from C.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T1}
start_evidence
X=203.0.113.7
lab_up 1
add_attacker $X

say "Step 1: failed logins from $X at A until fail2ban at A bans it ($(now))"
echo "attempts that reached A's password check: $(fail_until_banned $X a)"
expect "A's fail2ban banned $X locally" locally_banned $X a
sleep 3
say "Step 1 result: B and C saved A's report"
for c in b c; do events $c | grep "\"address\": \"$X\"" | grep '"event": "report"'; done
expect "B replied counted to A's report" sh -c "docker exec campus-b cat /var/lib/blocklist/events.jsonl | grep '\"address\": \"$X\"' | grep -q '\"campus\": \"A\", \"address\": \"$X\", \"outcome\": \"counted\"'"
expect "C replied counted to A's report" sh -c "docker exec campus-c cat /var/lib/blocklist/events.jsonl | grep -q '\"campus\": \"A\", \"address\": \"$X\", \"outcome\": \"counted\"'"
expect "no shared ban at C after one campus" sh -c "! docker exec campus-c fail2ban-client get shared banned | grep -qw $X"

say "Step 2: failed logins from $X at B until fail2ban at B bans it ($(now))"
echo "attempts that reached B's password check: $(fail_until_banned $X b)"
expect "B's fail2ban banned $X locally" locally_banned $X b
for i in $(seq 1 50); do shared_banned $X c && break; sleep 0.1; done
say "Step 2 result at C ($(now))"
events c | grep "\"address\": \"$X\""
expect "C logged banned for B's report" sh -c "docker exec campus-c cat /var/lib/blocklist/events.jsonl | grep -q '\"campus\": \"B\", \"address\": \"$X\", \"outcome\": \"banned\"'"
expect "C's shared jail lists $X" shared_banned $X c
r=$(attempt $X c); echo "SSH attempt from $X to C: $r"
expect "C refused $X before it tried C (connection refused)" [ "$r" = refused ]
n=$(auth_attempts $X c); echo "lines in C's SSH log from $X: $n"
expect "C's SSH server never saw a login attempt from $X" [ "$n" = 0 ]

say "Step 3: C's list command (F3)"
in_c c "python3 /opt/blocklist/node/blocklist_list.py --db /var/lib/blocklist/blocklist.db"
expect "C's list shows $X with A and B, applied" sh -c "docker exec campus-c python3 /opt/blocklist/node/blocklist_list.py --db /var/lib/blocklist/blocklist.db | grep -w $X | grep applied | grep -q 'A,B'"
expect "A and B received no report from C for $X" sh -c "! (docker exec campus-a cat /var/lib/blocklist/events.jsonl; docker exec campus-b cat /var/lib/blocklist/events.jsonl) | grep '\"event\": \"report\"' | grep -q '\"campus\": \"C\", \"address\": \"$X\"'"

finish_evidence
say "T1 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
