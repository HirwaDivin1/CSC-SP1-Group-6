# Shared functions for the container lab. Sourced by every lab/run_*.sh test script.
#
# Machines (one Docker image, lab/Dockerfile):
#   campus-a/b/c  node network 192.0.2.11-13 (member list), attack network 203.0.113.11-13
#   tester        attack network 203.0.113.2, plus one extra address per attacker in each test
# Both networks use documentation address ranges (RFC 5737), as in DESIGN.md.
set -u
LAB_DIR=$(cd "$(dirname "$0")" && pwd)
PROJECT_DIR=$(cd "$LAB_DIR/.." && pwd)
IMG=blocklist-lab
NODE_NET=bl-node
ATTACK_NET=bl-attack
CAMPUSES="a b c"
EXPIRY=${EXPIRY:-86400}

ip_node()   { case $1 in a) echo 192.0.2.11;; b) echo 192.0.2.12;; c) echo 192.0.2.13;; esac; }
ip_attack() { case $1 in a) echo 203.0.113.11;; b) echo 203.0.113.12;; c) echo 203.0.113.13;; esac; }
upper()     { echo "$1" | tr a-z A-Z; }
now()       { date -u +%Y-%m-%dT%H:%M:%S.%3NZ; }
say()       { printf '\n=== %s ===\n' "$*"; }
in_c()      { docker exec "campus-$1" sh -c "$2"; }

# Evidence folder for this run: $EVIDENCE_ROOT/run-<UTC time>
start_evidence() {
  RUN_ID=$(date -u +%Y%m%dT%H%M%SZ)
  OUT="${EVIDENCE_ROOT}/run-${RUN_ID}"
  mkdir -p "$OUT"
  exec > >(tee "$OUT/transcript.txt") 2>&1
  say "Run $RUN_ID started $(now)"
  echo "code revision: $(git -c safe.directory='*' -C "$PROJECT_DIR" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "uncommitted changes in node/ or lab/: $(git -c safe.directory='*' -C "$PROJECT_DIR" status --porcelain -- node lab 2>/dev/null | wc -l) files"
  echo "host: $(uname -sr); $(docker --version)"
}

finish_evidence() {   # copy each campus's event log, database listing and jail state
  for c in $CAMPUSES; do
    docker cp "campus-$c:/var/lib/blocklist/events.jsonl" "$OUT/events-$(upper $c).jsonl" >/dev/null 2>&1
    in_c $c "python3 /opt/blocklist/node/blocklist_list.py --db /var/lib/blocklist/blocklist.db --reports" \
      > "$OUT/list-$(upper $c).txt" 2>&1
    in_c $c "fail2ban-client get shared banned; fail2ban-client status sshd" > "$OUT/fail2ban-$(upper $c).txt" 2>&1
    in_c $c "cat /var/lib/blocklist/node.err" > "$OUT/node-err-$(upper $c).txt" 2>/dev/null
    docker cp "campus-$c:/var/log/auth.log" "$OUT/auth-$(upper $c).log" >/dev/null 2>&1
  done
  [ -n "${SUDO_USER:-}" ] && chown -R "$SUDO_USER": "$EVIDENCE_ROOT"
}

lab_down() {
  docker rm -f campus-a campus-b campus-c tester >/dev/null 2>&1
  docker network rm "$NODE_NET" "$ATTACK_NET" >/dev/null 2>&1
  true
}

# lab_up [nodes]   nodes=1 starts the blocklist node on each campus, 0 leaves it stopped (baseline)
lab_up() {
  local nodes=${1:-1} c cfg
  lab_down
  docker build -q -f "$LAB_DIR/Dockerfile" -t "$IMG" "$PROJECT_DIR" >/dev/null || { echo "BUILD FAILED"; exit 2; }
  docker network create --subnet 192.0.2.0/24 "$NODE_NET" >/dev/null
  docker network create --subnet 203.0.113.0/24 "$ATTACK_NET" >/dev/null
  cfg=$(mktemp -d)
  for c in $CAMPUSES; do
    cat > "$cfg/members-$c.json" <<EOF
{"own_campus": "$(upper $c)", "k": 2, "expiry_seconds": $EXPIRY, "port": 8470,
 "members": {"A": "192.0.2.11", "B": "192.0.2.12", "C": "192.0.2.13"}}
EOF
    chmod 644 "$cfg/members-$c.json"
    docker run -d --name "campus-$c" --hostname "campus-$c" --network "$NODE_NET" --ip "$(ip_node $c)" \
      --cap-add NET_ADMIN --cap-add NET_RAW -e NODE="$nodes" \
      -v "$cfg/members-$c.json:/etc/blocklist/members.json:ro" \
      "$IMG" /usr/local/bin/campus-start.sh >/dev/null
    docker network connect --ip "$(ip_attack $c)" "$ATTACK_NET" "campus-$c"
  done
  docker run -d --name tester --hostname tester --network "$ATTACK_NET" --ip 203.0.113.2 \
    --cap-add NET_ADMIN "$IMG" sleep infinity >/dev/null
  for c in $CAMPUSES; do   # wait for fail2ban, and for the node's START when nodes run
    for i in $(seq 1 60); do
      in_c $c "fail2ban-client ping" >/dev/null 2>&1 && break; sleep 0.5
    done
    if [ "$nodes" = 1 ]; then
      for i in $(seq 1 60); do
        in_c $c "grep -q '\"event\": \"start\"' /var/lib/blocklist/events.jsonl 2>/dev/null" && break; sleep 0.5
      done
    fi
  done
  echo "lab up: campuses A B C, nodes=$nodes, k=2, expiry_seconds=$EXPIRY"
  in_c a "fail2ban-client --version; python3 --version; . /etc/os-release; echo \$PRETTY_NAME" | sed 's/^/  /'
}

# Give the test machine another source address (one per simulated attacker).
add_attacker() { docker exec tester ip addr add "$1/24" dev eth0 2>/dev/null; true; }

# One SSH password login from attacker address $1 to campus $2.
# Prints: reached (got to the password check), refused, or other:<message>.
attempt() {
  local r
  r=$(docker exec tester sh -c "sshpass -p wrong-password ssh -b $1 -o StrictHostKeyChecking=no \
      -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o PreferredAuthentications=password \
      -o NumberOfPasswordPrompts=1 -o ConnectTimeout=4 test@$(ip_attack $2) true 2>&1 | grep -v '^Warning' | tail -1")
  case "$r" in
    *"Permission denied"*) echo reached ;;
    *"Connection refused"*) echo refused ;;
    *) echo "other:$r" ;;
  esac
}

locally_banned() { in_c "$2" "fail2ban-client status sshd" 2>/dev/null | grep -qw "$1"; }
shared_banned()  { in_c "$2" "fail2ban-client get shared banned" 2>/dev/null | grep -qw "$1"; }

# Failed logins from $1 at campus $2 until fail2ban there bans it (at most $3 attempts, default 10).
# Prints the number of attempts that reached the password check.
fail_until_banned() {
  local addr=$1 c=$2 max=${3:-10} n=0 i r
  for i in $(seq 1 "$max"); do
    r=$(attempt "$addr" "$c")
    [ "$r" = reached ] && n=$((n + 1))
    [ "$r" = refused ] && break
    for j in 1 2 3 4 5 6; do locally_banned "$addr" "$c" && break 2; sleep 0.5; done
  done
  echo "$n"
}

# Count SSH log lines at campus $2 showing a login attempt from $1 reaching the password check.
auth_attempts() { in_c "$2" "grep -c 'Invalid user test from $1 ' /var/log/auth.log || true" 2>/dev/null; }

events() { in_c "$1" "cat /var/lib/blocklist/events.jsonl"; }

# Stop or start the blocklist node at campus $1 (fail2ban keeps running). The node's process id
# is kept in node.pid, so only that process is stopped. start_node takes optional VAR=value
# settings for the node's environment (S2 uses its test-only switch).
stop_node() {
  in_c "$1" 'p=$(cat /var/lib/blocklist/node.pid 2>/dev/null); [ -n "$p" ] && kill "$p" 2>/dev/null;
    for i in $(seq 1 50); do [ -n "$p" ] && kill -0 "$p" 2>/dev/null || break; sleep 0.1; done;
    rm -f /var/lib/blocklist/node.pid'
}
node_running() {
  in_c "$1" 'p=$(cat /var/lib/blocklist/node.pid 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null'
}
node_stopped() { ! node_running "$1"; }
start_node() {
  local c=$1 n; shift
  n=$(in_c "$c" "grep -c '\"event\": \"start\"' /var/lib/blocklist/events.jsonl 2>/dev/null || true")
  docker exec -d "campus-$c" env "$@" sh -c 'python3 /opt/blocklist/node/blocklist_node.py \
    --config /etc/blocklist/members.json --db /var/lib/blocklist/blocklist.db \
    --log /var/lib/blocklist/events.jsonl 2>>/var/lib/blocklist/node.err & echo $! > /var/lib/blocklist/node.pid; wait'
  for i in $(seq 1 60); do   # wait for this start's START event
    [ "$(in_c "$c" "grep -c '\"event\": \"start\"' /var/lib/blocklist/events.jsonl")" -gt "${n:-0}" ] && return 0
    sleep 0.5
  done
  echo "node at $c did not start"; return 1
}

# Seconds between two epoch times, 3 decimals.
secs() { python3 -c "print(f'{float(\"$2\") - float(\"$1\"):.3f}')"; }

# expect <description> <command...>: run a check, print PASS/FAIL, remember failures.
FAILS=0
expect() {
  local d=$1; shift
  if "$@"; then echo "PASS  $d"; else echo "FAIL  $d"; FAILS=$((FAILS + 1)); fi
}
