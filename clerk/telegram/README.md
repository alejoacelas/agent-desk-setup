# Telegram (read only)

Hermes Agent reaches Telegram through a bot, which sees only messages sent to the bot, so it
can't read Alejo's own chats. This uses a user session instead:
[Telethon](https://github.com/LonamiWebs/Telethon) 1.45.0 in `~/.local/opt/telegram-venv`,
logged in to his account as an extra device. Applied from the 2 Nov 2026 docket, entry 4.

- `link`: Alejo first makes an app at https://my.telegram.org > API development tools (only
  he can: it logs in with a code sent to his Telegram), then runs
  `ssh -t agent-server 'sudo -iu agent /home/agent/work/clerk/telegram/link'`, pastes the api_id and
  api_hash (saved to `~/.config/clerk/telegram.json`, mode 600) and scans the QR code
  (Telegram > Settings > Devices > Link Desktop Device). It asks for the two-step password
  if he has one.
- `receive` with `telegram-receive.timer`: every 15 minutes, appends messages newer than the
  last run in each chat to `~/.local/share/telegram-archive/messages-YYYY-MM.jsonl`; the
  first run takes the last 30 days.
- The session, `~/.local/share/telegram-cli/session.session`, is a full login to the account.

Nothing here sends or marks read. Revoke from Telegram > Settings > Devices.
