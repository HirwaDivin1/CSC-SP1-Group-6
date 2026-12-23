#!/bin/bash
# T5 Non-member (F4): the test machine, which is not in the member list, sends each node a
# report naming campus A for 203.0.113.99.
#   sudo lab/run_t5.sh         evidence -> evidence/tests/T5/run-<UTC time>/
# Expected: every node replies 403 not_member, saves nothing and logs the request.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T5}
start_evidence
X=203.0.113.99
lab_up 1
DB=/var/lib/blocklist/blocklist.db

for c in $CAMPUSES; do
  say "Test machine (203.0.113.2) reports $X as campus A to $(upper $c) at $(ip_attack $c)"
  r=$(docker exec tester python3 /opt/blocklist/node/send_report.py --to "$(ip_attack $c)" --campus A --address $X)
  echo "$r"
  expect "$(upper $c) replies 403 not_member" sh -c "echo '$r' | grep -q 'status=403.*\"not_member\"'"
done
sleep 1
for c in $CAMPUSES; do
  rows=$(in_c $c "sqlite3 $DB \"SELECT (SELECT COUNT(*) FROM report) + (SELECT COUNT(*) FROM shared_ban)\"")
  echo "$(upper $c): rows in report and shared_ban: $rows"
  expect "$(upper $c) saved nothing" [ "$rows" = 0 ]
  expect "$(upper $c) logged the request as not_member from 203.0.113.2" \
    sh -c "docker exec campus-$c cat /var/lib/blocklist/events.jsonl | grep '\"sender\": \"203.0.113.2\"' | grep -q '\"outcome\": \"not_member\"'"
  expect "$(upper $c)'s shared jail is empty" sh -c "! docker exec campus-$c fail2ban-client get shared banned | grep -qw $X"
done
say "Event logs (report events)"
for c in $CAMPUSES; do echo "$(upper $c):"; events $c | grep '"event": "report"'; done

finish_evidence
say "T5 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
