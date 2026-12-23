#!/bin/bash
# Adverse scenario S2 (Section 8): C's node stops right after committing ban_pending, before
# calling fail2ban or replying.
#   sudo lab/run_s2.sh         evidence -> evidence/tests/S2/run-<UTC time>/
# C's node runs with the test-only switch BLOCKLIST_TEST_STOP_AFTER_PENDING=1 (node code, top).
# Failed logins from 203.0.113.50 at A, then at B, until fail2ban bans it at each.
# Expected: C saves B's report and the row ban_pending, with no ban in fail2ban; B gets no reply,
# repeats, and logs lost after 4 attempts. When C restarts (switch off), START finds 2 current
# reports and no ban in fail2ban, and applies it. A repeat of B's report after the restart
# returns duplicate.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/S2}
start_evidence
S=203.0.113.50
lab_up 1
add_attacker $S
DB=/var/lib/blocklist/blocklist.db
LIST="python3 /opt/blocklist/node/blocklist_list.py --db $DB"

say "Setup: restart C's node with the test-only switch ($(now))"
stop_node c
start_node c BLOCKLIST_TEST_STOP_AFTER_PENDING=1
expect "C's node is running with the switch" node_running c

say "Step 1: failed logins from $S at A until fail2ban at A bans it ($(now))"
echo "attempts that reached A's password check: $(fail_until_banned $S a)"
for i in $(seq 1 40); do events c | grep "\"address\": \"$S\"" | grep -q '"outcome": "counted"' && break; sleep 0.25; done
expect "C counted A's report and is still running" sh -c "docker exec campus-c cat /var/lib/blocklist/events.jsonl | grep '\"campus\": \"A\", \"address\": \"$S\"' | grep -q counted"
expect "C's node still running after one report" node_running c

say "Step 2: failed logins from $S at B until fail2ban at B bans it ($(now))"
echo "attempts that reached B's password check: $(fail_until_banned $S b)"
for i in $(seq 1 40); do node_stopped c && break; sleep 0.25; done
echo "C's node stopped at $(now)"
expect "C's node stopped after committing the decision" node_stopped c
events c | grep "\"address\": \"$S\""
expect "C logged test_stop for B's report" sh -c "docker exec campus-c cat /var/lib/blocklist/events.jsonl | grep '\"campus\": \"B\", \"address\": \"$S\"' | grep -q test_stop"
in_c c "$LIST"
expect "C's database: $S with A,B and state ban_pending" sh -c "docker exec campus-c $LIST | grep -w $S | grep ban_pending | grep -q A,B"
expect "no ban for $S in C's fail2ban" sh -c "! docker exec campus-c fail2ban-client get shared banned | grep -qw $S"
r=$(attempt $S c); echo "SSH attempt from $S to C: $r"
expect "C does not refuse $S while its node is down" [ "$r" = reached ]
echo "waiting for B's sender to give up on C (4 attempts, about 14 s)"
for i in $(seq 1 60); do
  events b | grep '"event": "send"' | grep "\"address\": \"$S\"" | grep '"to": "C"' | grep -q '"outcome": "lost"' && break
  sleep 0.5
done
events b | grep '"event": "send"' | grep "\"address\": \"$S\""
expect "B logged lost for C after 4 attempts" sh -c "docker exec campus-b cat /var/lib/blocklist/events.jsonl | grep '\"event\": \"send\"' | grep '\"address\": \"$S\"' | grep '\"to\": \"C\"' | grep '\"outcome\": \"lost\"' | grep -q '\"attempt\": 4'"

say "Step 3: restart C's node without the switch ($(now))"
t0=$(date +%s.%N)
start_node c
for i in $(seq 1 100); do shared_banned $S c && break; sleep 0.05; done
t1=$(date +%s.%N)
echo "shared jail at C lists $S $(secs $t0 $t1) s after the restart began"
expect "START applied the ban: C's shared jail lists $S" shared_banned $S c
in_c c "$LIST"
expect "C's database: state applied" sh -c "docker exec campus-c $LIST | grep -w $S | grep -q applied"
r=$(attempt $S c); echo "SSH attempt from $S to C: $r"
expect "C now refuses $S" [ "$r" = refused ]

say "Step 4: B's report repeated after the restart"
r=$(in_c b "python3 /opt/blocklist/node/send_report.py --to 192.0.2.13 --campus B --address $S"); echo "$r"
expect "the repeat returns duplicate" sh -c "echo '$r' | grep -q 'status=200.*\"duplicate\"'"
say "C's event log for $S"
events c | grep "\"address\": \"$S\""

finish_evidence
say "S2 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
