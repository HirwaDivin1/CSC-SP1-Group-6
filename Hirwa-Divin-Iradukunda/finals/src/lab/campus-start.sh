#!/bin/sh
# Campus machine: logging, SSH server, fail2ban, then (unless NODE=0) the blocklist node.
# The member list is mounted at /etc/blocklist/members.json.
rsyslogd
/usr/sbin/sshd
fail2ban-client start >/dev/null
if [ "${NODE:-1}" = 1 ]; then
  python3 /opt/blocklist/node/blocklist_node.py --config /etc/blocklist/members.json \
    --db /var/lib/blocklist/blocklist.db --log /var/lib/blocklist/events.jsonl \
    2>>/var/lib/blocklist/node.err &
  echo $! > /var/lib/blocklist/node.pid
fi
exec sleep infinity
