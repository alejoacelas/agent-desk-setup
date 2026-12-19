#!/bin/sh
# Keep the agent user off the deputy runner: its local port (8791), where agent could write the
# Tailscale-User-Login header itself, and the server's own tailnet port (8443), where Tailscale
# Serve would name the caller as the machine's owner, Alejo. Run as root: guard.sh add|remove
set -e
flag=$([ "$1" = remove ] && echo -D || echo -I)
for table in iptables ip6tables; do
  for port in 8791 8443; do
    rule="OUTPUT -p tcp --dport $port -m owner --uid-owner agent -j REJECT"
    if [ "$flag" = -I ]; then /usr/sbin/$table -C $rule 2>/dev/null || /usr/sbin/$table -I $rule
    else /usr/sbin/$table -D $rule 2>/dev/null || true; fi
  done
done
