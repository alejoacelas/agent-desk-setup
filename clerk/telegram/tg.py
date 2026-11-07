"""Read-only Telegram archive: a Telethon user session on Alejo's own account.

    tg.py link      ask for the API id and hash, log in by QR code, save the session (run by ./link)
    tg.py receive   append messages newer than the last run, per chat (run by the timer)

Messages go, one JSON line each, to ~/.local/share/telegram-archive/messages-YYYY-MM.jsonl.
Nothing here sends, marks read or changes the account. The first receive takes the last 30 days.
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

HOME = Path.home()
CONF = HOME / ".config/clerk/telegram.json"  # {"api_id": ..., "api_hash": ...} from my.telegram.org
SESSION = HOME / ".local/share/telegram-cli/session"
OUT = HOME / ".local/share/telegram-archive"
STATE = OUT / "state.json"


def client():
    conf = json.loads(CONF.read_text())
    SESSION.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    return TelegramClient(str(SESSION), conf["api_id"], conf["api_hash"],
                          device_model="agent-server (read only)", receive_updates=False)


async def link():
    if not CONF.exists():
        print("Create an app at https://my.telegram.org > API development tools, then paste:")
        conf = {"api_id": int(input("api_id: ").strip()), "api_hash": getpass("api_hash: ").strip()}
        CONF.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        CONF.write_text(json.dumps(conf))
        CONF.chmod(0o600)
    c = client()
    await c.connect()
    if await c.is_user_authorized():
        print("Already linked as", (await c.get_me()).username)
        return
    qr_py = Path(__file__).resolve().parent.parent / "signal/qr.js"
    while True:
        qr = await c.qr_login()
        os.system(f"node {qr_py} '{qr.url}'")
        print("Scan in Telegram > Settings > Devices > Link Desktop Device (code valid ~30 s).")
        try:
            await qr.wait(30)
            break
        except asyncio.TimeoutError:
            continue
        except SessionPasswordNeededError:
            await c.sign_in(password=getpass("Two-step verification password: "))
            break
    print("Linked as", (await c.get_me()).username)
    await c.disconnect()


async def receive():
    if not CONF.exists() or not SESSION.with_suffix(".session").exists():
        print("telegram-receive: not linked; run ~/work/clerk/telegram/link", file=sys.stderr)
        return
    c = client()
    await c.connect()
    if not await c.is_user_authorized():
        print("telegram-receive: session no longer authorised; run ./link", file=sys.stderr)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    since = datetime.now(timezone.utc) - timedelta(days=30)
    lines = []
    async for d in c.iter_dialogs():
        key = str(d.id)
        last = state.get(key, 0)
        if d.message is None or d.message.id <= last:
            continue
        start = {"min_id": last} if last else {"offset_date": since}
        async for m in c.iter_messages(d.entity, reverse=True, **start):
            lines.append({"chat_id": d.id, "chat": d.name, "id": m.id, "date": m.date.isoformat(),
                          "from_id": getattr(m.sender_id, "real", m.sender_id), "out": m.out,
                          "text": m.message, "reply_to": m.reply_to_msg_id,
                          "media": type(m.media).__name__ if m.media else None})
        state[key] = d.message.id
    if lines:
        f = OUT / f"messages-{datetime.now(timezone.utc):%Y-%m}.jsonl"
        with f.open("a") as fh:
            fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in lines)
    STATE.write_text(json.dumps(state))
    await c.disconnect()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("link", "receive"):
        sys.exit("usage: tg.py link|receive")
    asyncio.run(link() if mode == "link" else receive())
