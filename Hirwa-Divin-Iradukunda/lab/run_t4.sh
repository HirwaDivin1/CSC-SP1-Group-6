#!/bin/bash
# T4 Expiry (F5), Section 10, with the report lifetime set to 60 seconds.
#   sudo lab/run_t4.sh         evidence -> evidence/tests/T4/run-<UTC time>/
# Failed logins from 203.0.113.70 at A until fail2ban bans it; 20 seconds after A's ban, at B
# until fail2ban bans it; then a test command at A sends C a report with a banned_at 61 s old.
# Expected: C bans the address after B's report and lifts it within 5 s after A's report expires;
# the test machine reaches C's password check again; A's and B's local bans remain; the old
# report returns expired. One shared clock: no clock difference is tested here (Section 10).
. "$(dirname "$0")/lib.sh"
EXPIRY=60
EVIDENCE_ROOT=${EVIDENCE_ROOT:-$PROJECT_DIR/evidence/tests/T4}
start_evidence
X=203.0.113.70
lab_up 1
add_attacker $X
DB=/var/lib/blocklist/blocklist.db
epoch() { python3 -c "from datetime import datetime, timezone; import sys; print(f'{datetime.strptime(sys.argv[1], \"%Y-%m-%dT%H:%M:%S.%fZ\").replace(tzinfo=timezone.utc).timestamp():.3f}')" "$1"; }
ev_time() {  # ev_time <campus> <event> : time of the first such event for $X
  events "$1" | grep "\"event\": \"$2\"" | grep "\"address\": \"$X\"" | head -1 | sed 's/.*"time": "\([^"]*\)".*/\1/'
}

say "Step 1: failed logins from $X at A until fail2ban at A bans it ($(now))"
echo "attempts that reached A's password check: $(fail_until_banned $X a)"
expect "A's fail2ban banned $X locally" locally_banned $X a
for i in $(seq 1 40); do ta=$(in_c a "sqlite3 $DB \"SELECT banned_at FROM report WHERE address='$X' AND campus='A'\""); [ -n "$ta" ] && break; sleep 0.25; done
echo "A's report banned_at: $ta (expires at +60 s)"
TA=$(epoch "$ta")

say "Step 2: wait until 20 s after A's ban, then failed logins at B"
python3 -c "import time; time.sleep(max(0, $TA + 20 - time.time()))"
echo "start at B: $(now)"
echo "attempts that reached B's password check: $(fail_until_banned $X b)"
expect "B's fail2ban banned $X locally" locally_banned $X b
for i in $(seq 1 50); do shared_banned $X c && break; sleep 0.1; done
expect "C banned $X after B's report" shared_banned $X c
tb=$(ev_time c ban); echo "C's ban event: $tb"

say "Step 3: wait for A's report to expire at C ($(date -u -d @${TA%.*} +%H:%M:%S) + 60 s)"
for i in $(seq 1 200); do
  [ -n "$(ev_time c lift)" ] && break
  python3 -c "import time; import sys; sys.exit(time.time() < $TA + 75)" && break
  sleep 0.5
done
tl=$(ev_time c lift); echo "C's lift event: ${tl:-none}"
if [ -n "$tl" ]; then
  d=$(python3 -c "print(f'{$(epoch "$tl") - ($TA + 60):.3f}')")
  echo "lift came $d s after A's report expired"
  expect "C lifted within 5 s after A's report expired, not before (got $d s)" python3 -c "import sys; sys.exit(not (0 <= $d <= 5))"
else
  expect "C lifted the shared ban" false
fi
expect "C's shared jail no longer lists $X" sh -c "! docker exec campus-c fail2ban-client get shared banned | grep -qw $X"
r=$(attempt $X c); echo "SSH attempt from $X to C: $r"
expect "the test machine reaches C's password check again" [ "$r" = reached ]
expect "A's local ban of $X remains" locally_banned $X a
expect "B's local ban of $X remains" locally_banned $X b

say "Step 4: a test command at A sends C a report with banned_at 61 s old"
old=$(date -u -d '-61 seconds' +%Y-%m-%dT%H:%M:%S.%3NZ)
r=$(in_c a "python3 /opt/blocklist/node/send_report.py --to 192.0.2.13 --campus A --address $X --banned-at $old")
echo "$r"
expect "the old report returns 200 expired" sh -c "echo '$r' | grep -q 'status=200.*\"expired\"'"

say "Event logs for $X"
for c in $CAMPUSES; do echo "$(upper $c):"; events $c | grep "\"address\": \"$X\""; done

finish_evidence
say "T4 finished $(now): $FAILS failed checks"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
exit $((FAILS > 0))
