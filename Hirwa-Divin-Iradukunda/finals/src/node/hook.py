#!/usr/bin/env python3
"""Ban hook: fail2ban's sshd jail runs it as  hook.py <ban|unban> <address> <jail>.

Only 'ban' calls from the sshd jail are passed on, as POST /local-ban to the node on this
machine (127.0.0.1). 'unban' calls are ignored (no withdrawal in the prototype). The hook never
waits more than 2 seconds and always exits 0, so fail2ban's own ban never depends on the node (C2).
"""
import http.client
import json
import os
import sys

if len(sys.argv) >= 4 and sys.argv[1] == "ban" and sys.argv[3] == "sshd":
    host, _, port = os.environ.get("BLOCKLIST_NODE", "127.0.0.1:8470").partition(":")
    try:
        conn = http.client.HTTPConnection(host, int(port or 8470), timeout=2)
        conn.request("POST", "/local-ban", json.dumps({"address": sys.argv[2]}),
                     {"Content-Type": "application/json"})
        conn.getresponse().read()
    except Exception:
        pass
sys.exit(0)
