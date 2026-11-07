# WhatsApp (read only)

Gives the agents read access to Alejo's WhatsApp the way Hermes Agent does it: the
[Baileys](https://github.com/WhiskeySockets/Baileys) WhatsApp Web client (`baileys` 6.7.24,
pinned in `package.json`, installed with `--ignore-scripts`) linked as a device of his account.
Applied from the 2 Nov 2026 docket, entry 4.

- `link`: Alejo runs `ssh agent-server 'sudo -iu agent /home/agent/work/clerk/whatsapp/link'` with his
  phone at hand and scans the QR code (WhatsApp > Settings > Linked devices > Link a device).
  It then stays connected for 2 minutes to take the recent history WhatsApp sends new devices.
- `receive` with `whatsapp-receive.timer` (installed in `~/.config/systemd/user/`): every 15
  minutes, connects for a minute and appends new messages as JSON lines to
  `~/.local/share/whatsapp-archive/messages-YYYY-MM.jsonl`. Regular connections keep the
  device linked (WhatsApp drops linked devices unused for about 14 days).
- The session, in `~/.local/share/whatsapp-cli/`, is the account's keys.

Nothing here sends, marks messages read or shows presence. Baileys is unofficial; WhatsApp
says unofficial clients risk restrictions, which is low for a client that only reads. Unlink
from the phone's Linked devices list to revoke.
