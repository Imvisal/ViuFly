"""Encrypted clipboard relay client."""
import base64
import hashlib
import json
import os
import secrets
import threading
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SERVER = os.environ.get("VIUFLY_SERVER", "wss://viufly.vercel.app/api/ws")
CONFIG = Path.home() / ".viufly.json"
MAX_CHARS = 20_000


def load_secret(reset=False):
    if not reset:
        try:
            return json.loads(CONFIG.read_text())["secret"]
        except (OSError, ValueError, KeyError):
            pass
    secret = secrets.token_urlsafe(16)
    CONFIG.write_text(json.dumps({"secret": secret}))
    return secret


def room_id(secret):
    return hashlib.sha256(f"room:{secret}".encode()).hexdigest()


def _key(secret):
    return hashlib.sha256(f"key:{secret}".encode()).digest()


def encrypt(secret, text):
    iv = os.urandom(12)
    return base64.b64encode(iv + AESGCM(_key(secret)).encrypt(iv, text.encode(), None)).decode()


def decrypt(secret, payload):
    raw = base64.b64decode(payload)
    return AESGCM(_key(secret)).decrypt(raw[:12], raw[12:], None).decode()


class Relay:
    """Keeps a WebSocket open and reconnects when the server closes it."""

    def __init__(self, secret, on_text, on_state):
        self.secret, self.on_text, self.on_state = secret, on_text, on_state
        self.ws, self.connected = None, False
        self.stopped = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        import websocket

        while not self.stopped.is_set():
            self.ws = websocket.WebSocketApp(
                f"{SERVER}?room={room_id(self.secret)}",
                on_open=lambda ws: self._state(True),
                on_message=lambda ws, msg: self._message(msg),
            )
            self.ws.run_forever(ping_interval=30, ping_timeout=10)
            self._state(False)
            self.stopped.wait(2)

    def _state(self, up):
        self.connected = up
        if not self.stopped.is_set():
            self.on_state(up)

    def _message(self, msg):
        try:
            text = decrypt(self.secret, msg)
        except Exception:  # not encrypted with our key
            return
        self.on_text(text)

    def send(self, text):
        if not self.connected or not text or len(text) > MAX_CHARS:
            return False
        try:
            self.ws.send(encrypt(self.secret, text))
            return True
        except Exception:  # connection dropped between check and send
            return False

    def stop(self):
        self.stopped.set()
        if self.ws:
            self.ws.close()
