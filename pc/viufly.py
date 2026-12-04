"""ViuFly desktop app: clipboard sync (internet) and file transfer (local Wi-Fi)."""
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pyperclip
import pystray
import webview
from PIL import Image, ImageDraw

import files
import sync

UI = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "ui.html"


def read_clipboard():
    try:
        return pyperclip.paste() or ""
    except pyperclip.PyperclipException:  # clipboard busy
        return ""


class Api:
    """Methods called from ui.html. Underscore attributes are not exposed to the page."""

    def __init__(self):
        self._lock = threading.RLock()
        self._relay = None
        self._online = False
        self._sync = True
        self._history = []
        self._last = read_clipboard()
        self._window = None
        self._server = files.start()
        self._email, secret = sync.load_account()
        if secret:
            self._connect(secret)
        threading.Thread(target=self._watch, daemon=True).start()

    def _connect(self, secret):
        relay = sync.Relay(secret, lambda t: self._receive(relay, t), lambda up: self._state_changed(relay, up))
        self._relay = relay

    def _state_changed(self, relay, up):
        if relay is self._relay or self._relay is None:
            self._online = up

    def _receive(self, relay, text):
        with self._lock:
            if relay is self._relay and self._sync:
                try:
                    pyperclip.copy(text)
                except pyperclip.PyperclipException:
                    return
                self._last = read_clipboard()  # do not echo it back
                self._add("From phone", text)

    def _add(self, source, text):
        self._history.insert(0, {"source": source, "text": text, "time": time.strftime("%H:%M")})
        del self._history[30:]

    def _watch(self):
        while True:
            with self._lock:
                if self._relay and self._sync:
                    text = read_clipboard()
                    if text and text != self._last:
                        self._last = text
                        if self._relay.send(text):
                            self._add("From this PC", text)
            time.sleep(0.7)

    def state(self):
        with self._lock:
            return {
                "email": self._email if self._relay else "",
                "online": self._online,
                "sync": self._sync,
                "history": list(self._history),
                "files": files.names(),
                "address": f"http://{files.local_ip()}:{self._server.server_port}",
                "pin": files.PIN,
            }

    def login(self, email, password):
        email = email.strip().lower()
        if "@" not in email or len(password) < 10:
            return "Enter an email and a password of at least 10 characters."
        secret = sync.derive_secret(email, password)
        with self._lock:
            sync.save_account(email, secret)
            self._email, self._last = email, read_clipboard()
            self._connect(secret)
        return ""

    def logout(self):
        with self._lock:
            relay, self._relay = self._relay, None
            self._email, self._online = "", False
            self._history.clear()
            sync.forget_account()
        if relay:
            relay.stop()

    def toggle(self):
        with self._lock:
            self._sync = not self._sync
            self._last = read_clipboard()  # never send what was copied while paused

    def copy(self, index):
        with self._lock:
            if 0 <= index < len(self._history):
                pyperclip.copy(self._history[index]["text"])
                self._last = read_clipboard()

    def send_clipboard(self):
        """Send the current clipboard on demand (window button and tray menu)."""
        with self._lock:
            text = read_clipboard()
            if self._relay and text and self._relay.send(text):
                self._last = text
                self._add("From this PC", text)
                return True
            return False

    def clear(self):
        with self._lock:
            self._history.clear()

    def add_files(self):
        for path in self._window.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True) or []:
            threading.Thread(target=files.add, args=(path,), daemon=True).start()

    def open_folder(self):
        if sys.platform == "win32":
            os.startfile(files.SHARE_DIR)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(files.SHARE_DIR)])


def tray_image():
    image = Image.new("RGBA", (64, 64), (23, 26, 69, 255))
    ImageDraw.Draw(image).polygon([(10, 12), (56, 32), (10, 52), (18, 36), (38, 32), (18, 28)], fill=(94, 234, 212))
    return image


def already_running():
    if sys.platform != "win32":
        return False
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    already_running.handle = kernel.CreateMutexW(None, False, "ViuFlySingleInstance")  # held until exit
    if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
        return False
    ctypes.windll.user32.MessageBoxW(None, "ViuFly is already running. Look in the tray near the clock.", "ViuFly", 0)
    return True


def main():
    if already_running():
        return
    api = Api()
    window = webview.create_window("ViuFly", str(UI), js_api=api, width=780, height=500, min_size=(640, 420))
    api._window = window
    quitting = threading.Event()

    def send(icon, item):
        if not api.send_clipboard():
            icon.notify("Sign in, check the connection and copy some text first.", "Not sent")

    def quit_app(icon, item):
        quitting.set()
        icon.stop()
        window.destroy()

    icon = pystray.Icon("ViuFly", tray_image(), "ViuFly", pystray.Menu(
        pystray.MenuItem("Open ViuFly", lambda: window.show(), default=True),
        pystray.MenuItem("Send clipboard", send),
        pystray.MenuItem("Clipboard sync", lambda: api.toggle(), checked=lambda item: api._sync),
        pystray.MenuItem("Quit", quit_app),
    ))

    def on_closing():
        if quitting.is_set():
            return True
        threading.Thread(target=window.hide, daemon=True).start()
        return False  # keep running in the tray

    window.events.closing += on_closing
    icon.run_detached()
    webview.start()
    icon.stop()


if __name__ == "__main__":
    main()
