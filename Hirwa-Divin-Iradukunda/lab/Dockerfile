# One image for the campus machines (SSH server, fail2ban, node) and the test machine.
# Build from the project folder:  docker build -f lab/Dockerfile -t blocklist-lab .
FROM debian:12-slim

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      openssh-server openssh-client sshpass fail2ban rsyslog iptables iproute2 python3 procps sqlite3 \
 && rm -rf /var/lib/apt/lists/* \
 && rm -f /etc/fail2ban/jail.d/defaults-debian.conf \
 && mkdir -p /run/sshd /opt/blocklist /var/lib/blocklist \
 && touch /var/log/auth.log /var/log/blocklist-shared.log

COPY lab/config/jail.local /etc/fail2ban/jail.local
COPY lab/config/action.d/blocklist-report.conf /etc/fail2ban/action.d/blocklist-report.conf
COPY lab/config/filter.d/blocklist-shared.conf /etc/fail2ban/filter.d/blocklist-shared.conf
COPY node /opt/blocklist/node
COPY lab/campus-start.sh /usr/local/bin/campus-start.sh
RUN chmod +x /opt/blocklist/node/*.py /usr/local/bin/campus-start.sh
