#!/bin/bash
# T6 Other nodes down (C2, and S1), Section 10.
#   sudo lab/run_t6.sh         evidence -> evidence/tests/T6/run-<UTC time>/
# (a) Stop the nodes at B and C; make failed logins from 203.0.113.90 at A.
#     Expected: fail2ban at A bans it within its usual threshold; A's existing bans remain;
#     A's sender logs lost for B and C after 4 attempts each.
# (b) Also stop A's own node; make failed logins from 203.0.113.91 at A.
#     Expected: fail2ban at A still bans it, and the hook exits within 2 seconds.
# "Usual threshold": at most maxretry = 5 attempts (lab/config/jail.local); the attempts needed
# for 203.0.113.89 with every node running are printed for comparison.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T6}
start_evidence
E=203.0.113.89; X=203.0.113.90; Y=203.0.113.91
lab_up 1
for a in $E $X $Y; do add_attacker $a; done

say "Before: an existing local ban at A, every node running ($(now))"
n0=$(fail_until_banned $E a); echo "attempts that reached A's password check for $E: $n0"
expect "A's fail2ban banned $E" locally_banned $E a

say "Part (a): stop the nodes at B and C ($(now))"
stop_node b; stop_node c
expect "B's node is stopped" node_stopped b
expect "C's node is stopped" node_stopped c
n1=$(fail_until_banned $X a); echo "attempts that reached A's password check for $X: $n1"
expect "A's fail2ban banned $X" locally_banned $X a
expect "within fail2ban's usual threshold: at most maxretry = 5 attempts ($n1; $n0 with every node running)" [ "$n1" -le 5 ]
expect "A's existing ban of $E remains" locally_banned $E a
echo "waiting for A's sender to give up (4 attempts, about 14 s)"
for i in $(seq 1 60); do
  [ "$(events a | grep '"event": "send"' | grep "\"address\": \"$X\"" | grep -c '"outcome": "lost"')" -ge 2 ] && break
  sleep 0.5
done
events a | grep '"event": "send"' | grep "\"address\": \"$X\""
for p in B C; do
  expect "A logged lost for $p after 4 attempts" sh -c "docker exec campus-a cat /var/lib/blocklist/events.jsonl | grep '\"event\": \"send\"' | grep '\"address\": \"$X\"' | grep '\"outcome\": \"lost\"' | grep '\"to\": \"$p\"' | grep -q '\"attempt\": 4'"
done

say "Part (b): also stop A's node ($(now))"
stop_node a
expect "A's node is stopped" node_stopped a
n2=$(fail_until_banned $Y a); echo "attempts that reached A's password check for $Y: $n2"
expect "A's fail2ban still banned $Y" locally_banned $Y a
expect "within the usual threshold: at most 5 attempts ($n2)" [ "$n2" -le 5 ]
expect "A's existing ban of $E remains" locally_banned $E a
expect "A's ban of $X remains" locally_banned $X a
# The hook's exit time, measured by running it as fail2ban runs it, with no node at A.
h=$(in_c a 's=$(date +%s.%N); /opt/blocklist/node/hook.py ban 203.0.113.92 sshd; e=$(date +%s.%N); echo "$s $e"')
hs=$(secs $h); echo "hook with A's node stopped: exit status 0 after $hs s"
expect "the hook exits within 2 s ($hs s)" python3 -c "import sys; sys.exit(not $hs < 2)"
expect "fail2ban at A logged no error running the hook" sh -c "docker exec campus-a test -f /var/log/fail2ban.log && ! docker exec campus-a grep -E 'ERROR.*(hook|blocklist-report)' /var/log/fail2ban.log"
docker cp campus-a:/var/log/fail2ban.log "$OUT/fail2ban-log-A.txt" >/dev/null 2>&1

finish_evidence
say "T6 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
