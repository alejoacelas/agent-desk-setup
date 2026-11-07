# Signal (read only)

Gives the agents read access to Alejo's Signal, the way Hermes Agent does it: `signal-cli`
linked as a secondary device of his account (his phone stays primary). Applied from the
2 Nov 2026 docket, entry 3.

- `signal-cli` 0.14.9, native Linux build (no Java), signature checked against AsamK's key
  `FA10826A74907F9EC6BBB7FC2BA2CD21B5B09570`, in `~/.local/opt/`, linked from `~/.local/bin`.
- `link`: Alejo runs `ssh agent-server 'sudo -iu agent /home/agent/work/clerk/signal/link'` with his
  phone at hand and scans the QR code (Signal > Settings > Linked devices > Link new
  device). Codes expire after about 2 minutes, so a code can't be left waiting for him.
- `receive` with `signal-receive.timer` (installed in `~/.config/systemd/user/`): every 15
  minutes, appends new messages as JSON lines to
  `~/.local/share/signal-archive/messages-YYYY-MM.jsonl`. Receiving regularly also keeps
  the device linked (Signal drops linked devices unused for 30 days).
- `qr.js` renders the link code in the terminal with the vendored MIT
  `qrcode-generator` 1.4.4.

Nothing here sends. History from before linking isn't synced to signal-cli. Unlink from
the phone's Linked devices list to revoke.
