#!/usr/bin/env python3
"""Local Wi-Fi file transfer server used by the ViuFly desktop app."""
import html
import os
import secrets
import shutil
import socket
import threading
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

PORT = 8000
SHARE_DIR = Path.home() / "ViuFly"
PIN = f"{secrets.randbelow(1_000_000):06d}"
TOKEN = secrets.token_urlsafe(24)
MAX_TRIES = 10
failed = {}  # ip -> wrong PIN count

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>ViuFly</title>
<style>
body{font-family:system-ui,sans-serif;max-width:600px;margin:auto;padding:16px;background:#F3F5FB;color:#121633}
h2{background:#171A45;color:#fff;padding:20px;border-radius:20px}
.box{background:#fff;border-radius:18px;padding:18px;margin-bottom:14px;box-shadow:0 2px 12px #1216330d}
input,button{font-size:16px;padding:12px;margin:4px 0;max-width:100%;box-sizing:border-box}
input:not([type=file]){border:1px solid #D5D9EF;border-radius:12px}
button{background:#3446E0;color:#fff;border:0;border-radius:12px;font-weight:600}
progress{width:100%;accent-color:#3446E0}a{color:#3446E0}li{margin:12px 0;word-break:break-all}
</style></head><body><h2>ViuFly</h2>__BODY__</body></html>"""

LOGIN = """<form class="box" method="post" action="/login">
<p>PC එකේ පෙන්නන PIN එක ගහන්න</p>
<input name="pin" inputmode="numeric" required> <button>Connect</button></form>"""

MAIN = """<div class="box"><input type="file" id="f" multiple>
<button onclick="send()">යවන්න</button><progress id="p" value="0" max="1"></progress>
<div id="s"></div></div>
<div class="box"><b>Files</b> <a href="/">Refresh</a><ul>__FILES__</ul></div>
<script>
async function send(){
  const files=[...document.getElementById('f').files], s=document.getElementById('s'),
        p=document.getElementById('p');
  if(!files.length){s.textContent='File එකක් තෝරන්න';return}
  for(const file of files){
    s.textContent='යවනවා: '+file.name;
    const ok=await new Promise(done=>{
      const x=new XMLHttpRequest();
      x.open('PUT','/upload/'+encodeURIComponent(file.name));
      x.upload.onprogress=e=>p.value=e.loaded/e.total;
      x.onload=()=>done(x.status===201); x.onerror=()=>done(false);
      x.send(file);
    });
    if(!ok){s.textContent='Fail වුණා: '+file.name;return}
  }
  location.reload();
}
</script>"""


def unique_path(name):
    name = os.path.basename(name.replace("\\", "/"))
    name = "".join("_" if c in '<>:"|?*' or ord(c) < 32 else c for c in name).strip(". ")
    name = name or "file"
    path = SHARE_DIR / name
    stem, suffix, n = path.stem, path.suffix, 1
    while path.exists():
        path = SHARE_DIR / f"{stem} ({n}){suffix}"
        n += 1
    return path


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # no console in the packaged app
        pass

    def authed(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return "t" in cookie and secrets.compare_digest(cookie["t"].value.encode(), TOKEN.encode())

    def page(self, body, status=HTTPStatus.OK):
        data = PAGE.replace("__BODY__", body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.authed():
            return self.page(LOGIN)
        if path == "/":
            items = "".join(
                f'<li><a href="/files/{quote(f.name)}">{html.escape(f.name)}</a> '
                f"({f.stat().st_size / 1048576:.2f} MB)</li>"
                for f in sorted(SHARE_DIR.iterdir())
                if f.is_file() and not f.name.endswith(".part")
            ) or "<li>තාම files නෑ</li>"
            return self.page(MAIN.replace("__FILES__", items))
        if path.startswith("/files/"):
            f = SHARE_DIR / os.path.basename(unquote(path[7:]))
            if f.is_file():
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(f.name)}")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.end_headers()
                with f.open("rb") as src:
                    shutil.copyfileobj(src, self.wfile)
                return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if self.path != "/login":
            return self.send_error(HTTPStatus.NOT_FOUND)
        ip = self.client_address[0]
        if failed.get(ip, 0) >= MAX_TRIES:
            return self.page("<p>වැරදි PIN ගොඩක්. App එක restart කරන්න.</p>", HTTPStatus.TOO_MANY_REQUESTS)
        length = min(int(self.headers.get("Content-Length", 0)), 1024)
        pin = parse_qs(self.rfile.read(length).decode(errors="ignore")).get("pin", [""])[0].strip()
        if pin != PIN:
            failed[ip] = failed.get(ip, 0) + 1
            return self.page("<p>PIN එක වැරදියි</p>" + LOGIN, HTTPStatus.FORBIDDEN)
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Set-Cookie", f"t={TOKEN}; HttpOnly; SameSite=Strict; Path=/")
        self.send_header("Location", "/")
        self.end_headers()

    def do_PUT(self):
        if not self.authed() or not self.path.startswith("/upload/"):
            return self.send_error(HTTPStatus.FORBIDDEN)
        remaining = int(self.headers.get("Content-Length", 0))
        final = unique_path(unquote(self.path[8:]))
        temp = final.with_name(f"{secrets.token_hex(8)}.part")
        try:
            with temp.open("wb") as out:
                while remaining > 0:
                    chunk = self.rfile.read(min(remaining, 1 << 20))
                    if not chunk:
                        raise ConnectionError("upload interrupted")
                    out.write(chunk)
                    remaining -= len(chunk)
            final = unique_path(final.name)
            temp.rename(final)
        finally:
            temp.unlink(missing_ok=True)
        self.send_response(HTTPStatus.CREATED)
        self.send_header("Content-Length", "0")
        self.end_headers()


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def names():
    return sorted(f.name for f in SHARE_DIR.iterdir() if f.is_file() and not f.name.endswith(".part"))


def add(source):
    """Copy a PC file into the shared folder so the phone can download it."""
    final = unique_path(os.path.basename(source))
    temp = final.with_name(f"{secrets.token_hex(8)}.part")
    try:
        shutil.copyfile(source, temp)
        temp.rename(unique_path(final.name))
    finally:
        temp.unlink(missing_ok=True)


def start():
    SHARE_DIR.mkdir(exist_ok=True)
    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    except OSError:  # port busy
        server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
