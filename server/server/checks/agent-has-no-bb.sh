#!/bin/sh
# Fails if the `agent` user can reach Alejo's BB. Any BB credential can start a full-access thread on
# his Mac, so only the deputy runner (as alejo, after his confirmation) may hold one. Run as alejo:
#   sh ~/work/ops/server/server/checks/agent-has-no-bb.sh
# Exit 0: agent has no BB machine data, no bb on PATH, and no readable BB credential under its home.
bad=0
found=$(sudo -n -H -u agent sh -c 'cd /tmp; ls -d ~/.bb-machines ~/.bb 2>/dev/null; command -v bb; grep -rls "serverHeaders\|X-BB-Enrollment" ~/.config ~/.local/share ~/.local/bin 2>/dev/null | head -5')
if [ -n "$found" ]; then echo "FAIL: agent can still reach BB through:"; echo "$found"; bad=1; fi
# alejo's BB data must stay out of agent's reach.
if sudo -n -u agent test -r /home/alejo/.bb-machines/host.example/config.json; then
  echo "FAIL: agent can read alejo's BB machine config"; bad=1
fi
[ $bad = 0 ] && echo "ok: agent has no way to reach BB"
exit $bad
