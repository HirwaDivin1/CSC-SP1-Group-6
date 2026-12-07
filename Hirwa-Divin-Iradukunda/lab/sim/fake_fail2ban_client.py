#!/usr/bin/env python3
"""Stand-in for fail2ban-client in the local simulation (no firewall, no SSH).

Keeps the shared jail's banned addresses in $FAKE_F2B_DIR/banned.json. If the file
$FAKE_F2B_DIR/down exists, every command fails, as when fail2ban is not running.
Supports: ping | get shared banned | set shared banip <ip> | set shared unbanip <ip>
"""
import json
import os
import sys

d = os.environ["FAKE_F2B_DIR"]
if os.path.exists(os.path.join(d, "down")):
    print("ERROR  Failed to access socket path: fail2ban is not running", file=sys.stderr)
    sys.exit(255)
path = os.path.join(d, "banned.json")
banned = json.load(open(path)) if os.path.exists(path) else []
a = sys.argv[1:]
if a == ["ping"]:
    print("Server replied: pong")
elif a == ["get", "shared", "banned"]:
    print(repr(banned))
elif len(a) == 4 and a[:2] == ["set", "shared"] and a[2] in ("banip", "unbanip"):
    if a[2] == "banip" and a[3] not in banned:
        banned.append(a[3])
    elif a[2] == "unbanip" and a[3] in banned:
        banned.remove(a[3])
    # Write a new file and rename it over the old one, so a reader never sees a half-written file.
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(banned, f)
    os.replace(tmp, path)
    print(1)
else:
    print("ERROR unsupported", a, file=sys.stderr)
    sys.exit(255)
