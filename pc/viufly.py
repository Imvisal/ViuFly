"""ViuFly desktop app: clipboard sync (internet) and file transfer (local Wi-Fi)."""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import qrcode
from PIL import ImageTk

import files
import sync

BG, CARD, SIDE, INK, MUTED = "#F3F5FB", "#FFFFFF", "#171A45", "#121633", "#555B7E"
BLUE, TEAL, GREEN = "#3446E0", "#5EEAD4", "#0B6E5F"


def button(parent, text, command, bg=BLUE, fg="white"):
    return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=bg,
                     activeforeground=fg, relief="flat", bd=0, padx=16, pady=8,
                     font=("Segoe UI", 10, "bold"), cursor="hand2")


def label(parent, text="", size=10, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                    font=("Segoe UI", size, "bold" if bold else "normal"), **kw)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("ViuFly")
        self.geometry("900x620")
        self.minsize(760, 560)
        self.configure(bg=BG)
        self.events = queue.Queue()  # network threads -> UI thread
        self.last_clip = self.read_clipboard()
        self.history = []
        self.sync_on = True
        self.server = files.start()
        self.secret = sync.load_secret()

        side = tk.Frame(self, bg=SIDE, width=180)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        label(side, "ViuFly", 20, TEAL, True).pack(pady=24)
        body = tk.Frame(self, bg=BG)
        body.pack(side="left", fill="both", expand=True, padx=24, pady=20)
        self.pages = {}
        for name, build in (("Home", self.build_home), ("Clipboard", self.build_clipboard),
                            ("Pair phone", self.build_pair)):
            self.pages[name] = tk.Frame(body, bg=BG)
            build(self.pages[name])
            button(side, name, lambda n=name: self.show(n), SIDE).pack(fill="x", padx=12, pady=3)
        self.status = label(side, "Connecting...", 9, "#C9CDF2")
        self.status.pack(side="bottom", pady=16)
        self.show("Home")

        self.relay = self.new_relay()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(500, self.tick)

    # pages
    def show(self, name):
        for page in self.pages.values():
            page.pack_forget()
        self.pages[name].pack(fill="both", expand=True)

    def build_home(self, page):
        label(page, "Send files", 18, bold=True).pack(anchor="w")
        card = tk.Frame(page, bg=CARD, padx=20, pady=16)
        card.pack(fill="x", pady=12)
        label(card, "Phone and PC must be on the same Wi-Fi. Open this address on the phone:",
              color=MUTED).pack(anchor="w")
        label(card, f"http://{files.local_ip()}:{self.server.server_port}", 15, BLUE, True).pack(anchor="w", pady=4)
        label(card, f"PIN: {files.PIN}", 22, BLUE, True).pack(anchor="w")
        row = tk.Frame(page, bg=BG)
        row.pack(fill="x")
        button(row, "Choose files to send", self.add_files).pack(side="left")
        button(row, "Open folder", self.open_folder, "#E6E9FF", "#2535B8").pack(side="left", padx=8)
        label(page, "Shared files", 12, bold=True).pack(anchor="w", pady=(16, 4))
        self.file_list = tk.Listbox(page, relief="flat", bg=CARD, fg=INK, font=("Segoe UI", 10))
        self.file_list.pack(fill="both", expand=True)

    def build_clipboard(self, page):
        label(page, "Clipboard", 18, bold=True).pack(anchor="w")
        label(page, "While sync is on, text you copy here is sent to your phone.", color=MUTED).pack(anchor="w")
        self.toggle = button(page, "Sync is on", self.toggle_sync, GREEN)
        self.toggle.pack(anchor="w", pady=10)
        self.clip_list = tk.Listbox(page, relief="flat", bg=CARD, fg=INK, font=("Segoe UI", 10))
        self.clip_list.pack(fill="both", expand=True)
        row = tk.Frame(page, bg=BG)
        row.pack(fill="x", pady=8)
        button(row, "Copy selected", self.copy_selected).pack(side="left")
        button(row, "Clear history", self.clear_history, "#E6E9FF", "#2535B8").pack(side="left", padx=8)

    def build_pair(self, page):
        label(page, "Pair phone", 18, bold=True).pack(anchor="w")
        label(page, "Scan with the phone camera, or copy the code into the ViuFly app.\n"
                    "Anyone who has this code can read your synced clipboard. Keep it private.",
              color=MUTED, justify="left").pack(anchor="w", pady=6)
        self.qr = tk.Label(page, bg=BG)
        self.qr.pack(pady=8)
        self.code = tk.Entry(page, justify="center", font=("Consolas", 12), width=30, relief="flat")
        self.code.pack()
        button(page, "New code (unpairs old phone)", self.reset_pair).pack(pady=12)
        self.draw_pair()

    def draw_pair(self):
        image = qrcode.make(f"viufly://pair?k={self.secret}").get_image().resize((240, 240))
        self.qr.image = ImageTk.PhotoImage(image)
        self.qr.configure(image=self.qr.image)
        self.code.configure(state="normal")
        self.code.delete(0, "end")
        self.code.insert(0, self.secret)
        self.code.configure(state="readonly")

    # actions
    def new_relay(self):
        return sync.Relay(self.secret,
                          lambda text: self.events.put(("text", text)),
                          lambda up: self.events.put(("state", up)))

    def reset_pair(self):
        if messagebox.askyesno("ViuFly", "Create a new code? The paired phone must pair again."):
            self.relay.stop()
            self.secret = sync.load_secret(reset=True)
            self.relay = self.new_relay()
            self.draw_pair()

    def add_files(self):
        for path in filedialog.askopenfilenames():
            threading.Thread(target=files.add, args=(path,), daemon=True).start()

    def open_folder(self):
        if sys.platform == "win32":
            os.startfile(files.SHARE_DIR)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(files.SHARE_DIR)])

    def toggle_sync(self):
        self.sync_on = not self.sync_on
        self.last_clip = self.read_clipboard()  # never send what was copied while paused
        colour = GREEN if self.sync_on else MUTED
        self.toggle.configure(text="Sync is on" if self.sync_on else "Sync is off",
                              bg=colour, activebackground=colour)

    def read_clipboard(self):
        try:
            return self.clipboard_get()
        except tk.TclError:  # empty or not text
            return ""

    def write_clipboard(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.last_clip = text  # avoid echoing it back

    def add_history(self, source, text):
        self.history.insert(0, text)
        self.clip_list.insert(0, f"{source}:  {' '.join(text.split())[:90]}")
        del self.history[30:]
        self.clip_list.delete(30, "end")

    def copy_selected(self):
        if self.clip_list.curselection():
            self.write_clipboard(self.history[self.clip_list.curselection()[0]])

    def clear_history(self):
        self.history.clear()
        self.clip_list.delete(0, "end")

    def tick(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "state":
                self.status.configure(text="Online" if value else "Reconnecting...")
            elif self.sync_on:
                self.write_clipboard(value)
                self.add_history("Phone", value)
        if self.sync_on:
            text = self.read_clipboard()
            if text and text != self.last_clip:
                self.last_clip = text
                if self.relay.send(text):
                    self.add_history("This PC", text)
        names = tuple(files.names())
        if names != self.file_list.get(0, "end"):
            self.file_list.delete(0, "end")
            self.file_list.insert("end", *names)
        self.after(700, self.tick)

    def close(self):
        self.relay.stop()
        self.server.shutdown()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
