"""Telegram Bot API client, and a fake one for dry runs and tests."""
import html
import http.client
import itertools
import json
import uuid
import re
import socket
import threading
import time
import urllib.error
import urllib.request

ALLOWED_TAGS = ("b", "i", "u", "s", "code", "pre", "blockquote")


def to_html(text):
    """Escape model text for parse_mode HTML, keeping only simple formatting tags."""
    out = html.escape(text, quote=False)
    for tag in ALLOWED_TAGS:
        out = out.replace(f"&lt;{tag}&gt;", f"<{tag}>").replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    # Markdown bold slips through sometimes; render it rather than show asterisks.
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    return out


def strip_tags(text):
    return re.sub(r"</?(?:%s)>" % "|".join(ALLOWED_TAGS), "", text)


class TelegramError(Exception):
    pass


class _IPv4HTTPSConnection(http.client.HTTPSConnection):
    """agent-server reaches api.telegram.org over IPv4 only: IPv6 connections hang until the timeout
    (checked 2026-11-05 with curl -6), so every call would first wait the full timeout."""

    def connect(self):
        addr = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)[0][4]
        sock = socket.create_connection(addr, self.timeout, self.source_address)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _IPv4Handler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_IPv4HTTPSConnection, req, context=self._context)


_opener = urllib.request.build_opener(_IPv4Handler())


class Telegram:
    def __init__(self, token):
        self.base = f"https://api.telegram.org/bot{token}/"
        self.file_base = f"https://api.telegram.org/file/bot{token}/"

    def call(self, method, timeout=70, **params):
        params = {k: v for k, v in params.items() if v is not None}
        body = json.dumps(params).encode()
        req = urllib.request.Request(self.base + method, body, {"Content-Type": "application/json"})
        try:
            with _opener.open(req, timeout=timeout) as r:
                out = json.load(r)
        except urllib.error.HTTPError as e:
            raise TelegramError(f"{method}: {e.code} {e.read().decode()[:300]}")
        if not out.get("ok"):
            raise TelegramError(f"{method}: {out}")
        return out["result"]

    def upload(self, method, field, filename, data, timeout=120, **params):
        """sendDocument or sendPhoto: `data` (bytes) goes as multipart field `field`."""
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in params.items():
            if v is None:
                continue
            v = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                     f'Content-Type: application/octet-stream\r\n\r\n'.encode() + data + b"\r\n")
        body = b"".join(parts) + f"--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.base + method, body,
                                     {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with _opener.open(req, timeout=timeout) as r:
                out = json.load(r)
        except urllib.error.HTTPError as e:
            raise TelegramError(f"{method}: {e.code} {e.read().decode()[:300]}")
        if not out.get("ok"):
            raise TelegramError(f"{method}: {out}")
        return out["result"]

    def download(self, file_id, dest):
        """Save a file sent to the bot (such as a voice note) to dest."""
        path = self.call("getFile", file_id=file_id)["file_path"]
        with _opener.open(self.file_base + path, timeout=120) as r, open(dest, "wb") as f:
            f.write(r.read())


class FakeTelegram:
    """Records every call instead of contacting Telegram. Used by BOT_DRY_RUN=1 and tests."""

    def __init__(self, echo=None):
        self.echo = echo
        self.calls = []
        self.updates = []
        self._ids = itertools.count(1000)
        self.lock = threading.Lock()

    def download(self, file_id, dest):
        open(dest, "wb").close()

    def upload(self, method, field, filename, data, timeout=120, **params):
        with self.lock:
            self.calls.append((method, {**params, field: filename, "bytes": len(data)}))
        return {"message_id": next(self._ids), "chat": {"id": params.get("chat_id")}}

    def call(self, method, timeout=70, **params):
        if method != "getUpdates":
            with self.lock:
                self.calls.append((method, params))
            if self.echo:
                self.echo("telegram", method, json.dumps(params, ensure_ascii=False)[:300])
        if method == "getUpdates":
            ups, self.updates = self.updates, []
            if not ups:
                time.sleep(1)  # stands in for long polling
            return ups
        if method in ("sendMessage", "editMessageText", "editMessageReplyMarkup"):
            mid = params.get("message_id") or next(self._ids)
            return {"message_id": mid, "chat": {"id": params.get("chat_id")}, "text": params.get("text")}
        return True

    def methods(self):
        return [m for m, _ in self.calls]

    def last(self, method):
        for m, p in reversed(self.calls):
            if m == method:
                return p
        return None
