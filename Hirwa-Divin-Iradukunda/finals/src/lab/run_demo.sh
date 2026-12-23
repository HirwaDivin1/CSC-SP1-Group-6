#!/bin/bash
# Narrated demo for the finals video: three scenes on one lab, each printing its input,
# the expected outcome (from DESIGN.md), then what actually happened.
#   sudo finals/src/demo.sh            pauses before each step (press Enter)
#   sudo NO_PAUSE=1 finals/src/demo.sh  runs straight through (rehearsal)
# Scene 1 (F2, Section 4 trace): an attacker banned at A, then at B; C bans it without seeing it.
# Scene 2 (C1): one campus reports the same address three times; nobody bans it.
# Scene 3 (S2, Section 8): C's node stops right after saving its decision; a restart applies it.
# A transcript is written to finals/src/demo-runs/run-<UTC time>.txt.
. "$(dirname "$0")/lib.sh"
EVIDENCE_ROOT=${DEMO_OUT:-$PROJECT_DIR/demo-runs}
mkdir -p "$EVIDENCE_ROOT"
OUT_FILE="$EVIDENCE_ROOT/run-$(date -u +%Y%m%dT%H%M%SZ).txt"
exec > >(tee "$OUT_FILE") 2>&1

B=$'\e[1m'; D=$'\e[2m'; G=$'\e[32m'; R=$'\e[31m'; Y=$'\e[33m'; C=$'\e[36m'; N=$'\e[0m'
DB=/var/lib/blocklist/blocklist.db
LIST="python3 /opt/blocklist/node/blocklist_list.py --db $DB"
SEND="python3 /opt/blocklist/node/send_report.py"
ROWS=()

pause()    { [ "${NO_PAUSE:-0}" = 1 ] || { read -rp "${D}   [Enter]${N} " _ </dev/tty; }; }
scene()    { printf '\n%s━━━ %s ━━━%s\n' "$B$C" "$*" "$N"; }
input()    { printf '%sINPUT%s     %s\n' "$B" "$N" "$*"; }
expected() { printf '%sEXPECTED%s  %s\n' "$B$Y" "$N" "$*"; }
action()   { printf '%sACTION%s    %s\n' "$B" "$N" "$*"; }
observed() { printf '%sOBSERVED%s  %s\n' "$B$G" "$N" "$*"; }

# check <scene> <what> <expected> <observed>: compare and remember for the final table
check() {
  local s
  if [ "$3" = "$4" ]; then s="${G}match${N}"; else s="${R}DIFFERENT${N}"; fi
  printf '          %-46s expected %-10s observed %-10s %s\n' "$2" "$3" "$4" "$s"
  ROWS+=("$1|$2|$3|$4|$([ "$3" = "$4" ] && echo match || echo DIFFERENT)")
}

# Event-log lines at campus $1 for address $2, one short line each
show_events() {
  events "$1" | grep "\"address\": \"$2\"" | python3 -c '
import json, sys
for line in sys.stdin:
    e = json.loads(line)
    extra = " ".join("%s=%s" % (k, e[k]) for k in ("current_reports", "to", "attempt") if k in e)
    print("   %s  %-9s %-2s %-14s %s" % (e["time"][11:23], e["event"], e.get("campus") or "", e.get("outcome") or "", extra))'
}
yesno() { "$@" && echo yes || echo no; }

clear 2>/dev/null
scene "Distributed SSH blocklist: k = 2 of n = 3 campuses, no central operator"
echo "Three campus machines A, B, C (Docker containers on one laptop), each running an SSH server,"
echo "fail2ban 1.0.2 and the blocklist node; one test machine plays the attacker."
echo "A node applies a shared ban only when 2 different campuses have reported the address."
pause
action "start the lab (build the image, start 3 campuses and the attacker machine)"
lab_up 1
observed "all three nodes started (k=2)"
pause

# ---------------------------------------------------------------- Scene 1
X=203.0.113.7
add_attacker $X
scene "Scene 1 · Normal path (requirement F2): two campuses catch an attacker, the third is protected"
input "failed SSH logins from $X at campus A until A's fail2ban bans it"
expected "A reports to B and C; C counts 1 of 2 and does NOT ban yet (one campus is not enough)"
pause
action "attacking A ..."
n=$(fail_until_banned $X a); echo "   attempts that reached A's password check: $n"
for i in $(seq 1 40); do events c | grep "\"address\": \"$X\"" | grep -q '"outcome": "counted"' && break; sleep 0.25; done
observed "C's event log for $X:"; show_events c $X
check 1 "A's fail2ban banned the attacker" yes "$(yesno locally_banned $X a)"
check 1 "C counted A's report (1 of 2)" yes "$(yesno sh -c "docker exec campus-c cat /var/lib/blocklist/events.jsonl | grep '\"campus\": \"A\", \"address\": \"$X\"' | grep -q counted")"
check 1 "C has a shared ban after one campus" no "$(yesno shared_banned $X c)"
pause

input "failed SSH logins from $X at campus B until B's fail2ban bans it"
expected "B's report is the 2nd campus at C: C bans $X and refuses its SSH before it ever tried C"
pause
action "attacking B ..."
n=$(fail_until_banned $X b); echo "   attempts that reached B's password check: $n"
for i in $(seq 1 60); do shared_banned $X c && break; sleep 0.1; done
observed "C's event log for $X:"; show_events c $X
observed "C's list of shared bans (who reported each):"; in_c c "$LIST" | sed 's/^/   /'
r=$(attempt $X c); observed "SSH attempt from $X to C: $r"
check 1 "C's shared jail lists the attacker" yes "$(yesno shared_banned $X c)"
check 1 "SSH from the attacker to C" refused "$r"
check 1 "attempts that ever reached C's SSH server" 0 "$(auth_attempts $X c)"
pause

# ---------------------------------------------------------------- Scene 2
L=198.51.100.20
scene "Scene 2 · Correctness rule C1: one campus alone can never cause a shared ban"
input "campus C wrongly reports $L (a shared research address) to A and B, three times each"
expected "A and B reply counted, then duplicate, duplicate; neither bans $L"
pause
action "sending C's report 3 times to A and to B ..."
for c in a b; do
  got=""
  for i in 1 2 3; do
    r=$(in_c c "$SEND --to $(ip_node $c) --campus C --address $L")
    o=$(echo "$r" | sed 's/.*"outcome": "\([a-z_]*\)".*/\1/'); got="$got$o "
    echo "   to $(upper $c), send $i: $o"
  done
  check 2 "$(upper $c)'s replies" "counted,duplicate,duplicate" "$(echo $got | tr ' ' ',')"
  check 2 "$(upper $c) has a shared ban for $L" no "$(yesno shared_banned $L $c)"
done
observed "A's list for $L:"; in_c a "$LIST --reports" | grep -w "$L" | sed 's/^/   /'
pause

# ---------------------------------------------------------------- Scene 3
S=203.0.113.50
add_attacker $S
scene "Scene 3 · Adverse case S2: C's node crashes right after deciding to ban"
echo "C's node is restarted with a test-only switch that stops it right after it saves its decision"
echo "(state ban_pending), before it asks fail2ban to ban."
stop_node c; start_node c BLOCKLIST_TEST_STOP_AFTER_PENDING=1 >/dev/null
input "failed SSH logins from $S at A, then at B, until each one bans it"
expected "C saves ban_pending with reports from A and B, then stops; no ban yet, SSH still reaches C"
pause
action "attacking A, then B ..."
fail_until_banned $S a >/dev/null
for i in $(seq 1 40); do events c | grep "\"address\": \"$S\"" | grep -q counted && break; sleep 0.25; done
fail_until_banned $S b >/dev/null
for i in $(seq 1 40); do node_stopped c && break; sleep 0.25; done
observed "C's event log for $S:"; show_events c $S
observed "C's saved state:"; in_c c "$LIST" | grep -w "$S" | sed 's/^/   /'
r=$(attempt $S c); observed "SSH attempt from $S to C while its node is down: $r"
check 3 "C's node stopped after saving" yes "$(yesno node_stopped c)"
check 3 "C's saved state" ban_pending "$(in_c c "sqlite3 $DB \"SELECT state FROM shared_ban WHERE address='$S'\"")"
check 3 "SSH from the attacker to C (node down)" reached "$r"
pause

input "the operator restarts C's node (normal mode)"
expected "START finds 2 current reports and no ban in fail2ban, applies the ban; SSH refused"
pause
action "restarting C's node ..."
t0=$(date +%s.%N); start_node c >/dev/null
for i in $(seq 1 100); do shared_banned $S c && break; sleep 0.05; done
t1=$(date +%s.%N)
observed "ban applied $(secs $t0 $t1) s after the restart command"
observed "C's event log for $S:"; show_events c $S
r=$(attempt $S c); observed "SSH attempt from $S to C: $r"
check 3 "C's saved state after restart" applied "$(in_c c "sqlite3 $DB \"SELECT state FROM shared_ban WHERE address='$S'\"")"
check 3 "SSH from the attacker to C" refused "$r"
pause

# ---------------------------------------------------------------- Summary
scene "Expected vs observed"
printf '%-6s %-46s %-28s %-28s %s\n' Scene Check Expected Observed Result
for row in "${ROWS[@]}"; do
  IFS='|' read -r s w e o m <<<"$row"
  [ "$m" = match ] && m="${G}match${N}" || m="${R}DIFFERENT${N}"
  printf '%-6s %-46s %-28s %-28s %s\n' "$s" "$w" "$e" "$o" "$m"
done
diff=$(printf '%s\n' "${ROWS[@]}" | grep -c '|DIFFERENT$')
echo; echo "${B}${#ROWS[@]} checks, $diff different from the design.${N}  Transcript: $OUT_FILE"
[ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER": "$EVIDENCE_ROOT"
[ "${KEEP_LAB:-0}" = 1 ] || lab_down
