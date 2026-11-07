"""The local HTTP server every bot gets.

Local (127.0.0.1:<local_port>), for other services on the server:
  POST /notify   {"text": "..."}                    the bot sends the text as is
  POST /message  {"text": "...", "channel": "..."}  the bot answers it like a message from Alejo
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .telegram import to_html

MAX_BODY = 1_000_000


class Base(BaseHTTPRequestHandler):
    bot = None

    def send_body(self, body, ctype, status=200):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, status=200):
        self.send_body(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            raise ValueError("body too large")
        return json.loads(self.rfile.read(length) or b"{}")

    def log_message(self, fmt, *args):
        pass


class LocalHandler(Base):
    def do_POST(self):
        try:
            data = self.read_json()
        except ValueError as e:
            return self.send_json({"error": str(e)}, 400)
        text = (data.get("text") or "").strip()
        if not text:
            return self.send_json({"error": "empty"}, 400)
        path = self.path.split("?")[0]
        if path == "/notify":
            self.bot.send(to_html(text))
            return self.send_json({"ok": True})
        if path == "/message":
            threading.Thread(target=self.bot.reply, args=(text, data.get("channel") or "local"), daemon=True).start()
            return self.send_json({"ok": True})
        self.send_json({"error": "not found"}, 404)


def make_servers(bot):
    """The servers this bot's config asks for (port 0 in bot.toml means none)."""
    handlers = []
    for port, handler, host in ((bot.cfg.local_port, LocalHandler, "127.0.0.1"),):
        if port:
            h = type(handler.__name__, (handler,), {"bot": bot})
            handlers.append(ThreadingHTTPServer((host, port), h))
    return handlers


def serve(handler_cls, bot, host, port):
    """A server for a bot's own handler class (tests pass port 0)."""
    h = type(handler_cls.__name__, (handler_cls,), {"bot": bot})
    return ThreadingHTTPServer((host, port), h)
