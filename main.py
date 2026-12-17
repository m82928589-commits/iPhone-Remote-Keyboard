from __future__ import annotations

import secrets
import socket
import threading
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import webbrowser

import customtkinter as ctk
import qrcode
from PIL import Image


APP_TITLE = "iPhone Remote Keyboard"
MAX_QR_BYTES = 1800
MAX_WIFI_BYTES = 100_000


class TransferServer:
    """Temporary, token-protected LAN server. Text is kept in memory only."""

    def __init__(self, text: str):
        self.text = text
        self.token = secrets.token_urlsafe(24)
        self.httpd = None
        self.thread = None
        self.url = None

    def start(self):
        text = self.text
        token = self.token

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlparse(self.path)
                params = parse_qs(parsed.query)
                if parsed.path != "/text" or params.get("token", [""])[0] != token:
                    self.send_error(404)
                    return
                safe_text = (
                    text.replace("&", "&amp;")
                        .replace("<", "&lt;")
                        .replace(">", "&gt;")
                )
                page = f"""<!doctype html>
<html lang="de"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta charset="utf-8"><title>Text empfangen</title>
<style>
body{{font-family:system-ui;background:#10131a;color:#f4f7fb;padding:24px;max-width:760px;margin:auto}}
main{{background:#1b2230;border:1px solid #29364b;border-radius:18px;padding:20px}}
textarea{{box-sizing:border-box;width:100%;min-height:45vh;background:#0d1118;color:#fff;
border:1px solid #34445e;border-radius:12px;padding:14px;font:16px/1.5 system-ui}}
button{{background:#2785ff;color:white;border:0;border-radius:12px;padding:14px 20px;
font-size:16px;font-weight:650;margin-top:14px}}
p{{color:#aab8ca}}
</style><main><h1>Dein Text</h1><p>Tippe auf „Text kopieren“, um ihn in die iPhone-Zwischenablage zu übernehmen.</p>
<textarea id="t" readonly>{safe_text}</textarea><br><button onclick="copyText()">Text kopieren</button>
<p id="status" aria-live="polite"></p></main>
<script>
async function copyText(){{const t=document.getElementById('t');try{{
await navigator.clipboard.writeText(t.value);document.getElementById('status').textContent='Kopiert.';
}}catch(e){{t.focus();t.select();try{{document.execCommand('copy');document.getElementById('status').textContent='Text markiert – falls nötig lange drücken und Kopieren wählen.';}}catch(_){{document.getElementById('status').textContent='Bitte Text markieren und kopieren.';}}}}}}
</script></html>""".encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(page)

            def log_message(self, *_):
                pass

        self.httpd = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.httpd.daemon_threads = True
        port = self.httpd.server_address[1]
        ip = self._get_lan_ip()
        self.url = f"http://{ip}:{port}/text?token={token}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self.url

    @staticmethod
    def _get_lan_ip():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("192.0.2.1", 80))
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"
        finally:
            sock.close()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("900x690")
        self.minsize(720, 580)
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.server = None
        self.qr_window = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._build_ui()

    def _build_ui(self):
        self.configure(fg_color="#090d14")
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=30, pady=(26, 12))
        ctk.CTkLabel(header, text=APP_TITLE, font=ctk.CTkFont(size=27, weight="bold"),
                     text_color="#f4f7fb").pack(anchor="w")
        ctk.CTkLabel(header, text="Texte sicher und einfach vom PC aufs iPhone übertragen",
                     font=ctk.CTkFont(size=13), text_color="#91a0b5").pack(anchor="w", pady=(5, 0))

        status_row = ctk.CTkFrame(self, fg_color="#141c29", corner_radius=14)
        status_row.pack(fill="x", padx=30, pady=10)
        self.status_dot = ctk.CTkLabel(status_row, text="●", text_color="#35c98a",
                                       font=ctk.CTkFont(size=16))
        self.status_dot.pack(side="left", padx=(16, 8), pady=12)
        self.status_label = ctk.CTkLabel(status_row, text="Bereit – keine Verbindung aktiv",
                                         text_color="#c7d2e2")
        self.status_label.pack(side="left", pady=12)

        editor = ctk.CTkFrame(self, fg_color="#141c29", corner_radius=18)
        editor.pack(fill="both", expand=True, padx=30, pady=12)
        ctk.CTkLabel(editor, text="Dein Text", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#edf3fb").pack(anchor="w", padx=18, pady=(16, 8))
        self.textbox = ctk.CTkTextbox(editor, corner_radius=12, border_width=1,
                                      border_color="#2b3a50", fg_color="#0d131d",
                                      text_color="#f4f7fb", font=ctk.CTkFont(size=14),
                                      wrap="word")
        self.textbox.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        self.textbox.insert("1.0", "")

        self.counter = ctk.CTkLabel(editor, text="0 Zeichen", text_color="#8191a7")
        self.counter.pack(anchor="e", padx=20, pady=(0, 12))
        self.textbox.bind("<KeyRelease>", self.update_counter)
        self.textbox.bind("<Control-c>", self.copy_selection)
        self.textbox.bind("<Control-v>", self.paste_clipboard)

        buttons = ctk.CTkFrame(self, fg_color="transparent")
        buttons.pack(fill="x", padx=30, pady=(4, 8))
        ctk.CTkButton(buttons, text="Text übertragen (WLAN)", height=46,
                      corner_radius=12, font=ctk.CTkFont(size=14, weight="bold"),
                      command=self.transfer_wifi).pack(side="left", fill="x", expand=True, padx=(0, 7))
        ctk.CTkButton(buttons, text="QR-Code anzeigen", height=46, corner_radius=12,
                      fg_color="#26364d", hover_color="#344a68",
                      command=self.show_text_qr).pack(side="left", fill="x", expand=True, padx=7)
        ctk.CTkButton(buttons, text="Text kopieren", height=46, corner_radius=12,
                      fg_color="#26364d", hover_color="#344a68",
                      command=self.copy_all).pack(side="left", fill="x", expand=True, padx=(7, 0))

        self.feedback = ctk.CTkLabel(self, text="Tipp: PC und iPhone müssen im selben WLAN sein.",
                                     text_color="#8191a7", anchor="w")
        self.feedback.pack(fill="x", padx=34, pady=(4, 18))

    def get_text(self):
        return self.textbox.get("1.0", "end-1c")

    def update_counter(self, _event=None):
        self.counter.configure(text=f"{len(self.get_text()):,} Zeichen")

    def copy_selection(self, _event=None):
        try:
            selected = self.textbox.get("sel.first", "sel.last")
            self.clipboard_clear()
            self.clipboard_append(selected)
            self.feedback.configure(text="Auswahl in die Windows-Zwischenablage kopiert.")
        except tk.TclError:
            pass
        return "break"

    def paste_clipboard(self, _event=None):
        try:
            self.textbox.insert("insert", self.clipboard_get())
        except tk.TclError:
            self.feedback.configure(text="Die Zwischenablage enthält keinen lesbaren Text.")
        return "break"

    def copy_all(self):
        text = self.get_text()
        if not text:
            self.feedback.configure(text="Bitte zuerst Text eingeben.")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.feedback.configure(text="Gesamter Text wurde kopiert.")

    def _make_qr(self, value):
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,
                           box_size=8, border=3)
        qr.add_data(value)
        qr.make(fit=True)
        return qr.make_image(fill_color="#101827", back_color="white").convert("RGB")

    def show_text_qr(self):
        text = self.get_text()
        if not text.strip():
            self.feedback.configure(text="Bitte zuerst Text eingeben.")
            return
        if len(text.encode("utf-8")) > MAX_QR_BYTES:
            self.feedback.configure(text="Der Text ist für einen direkten QR-Code zu lang. Nutze WLAN-Übertragung.")
            return
        self._show_qr_window(self._make_qr(text), "Text-QR-Code",
                             "Mit der iPhone-Kamera scannen und den erkannten Text kopieren.")

    def transfer_wifi(self):
        text = self.get_text()
        if not text.strip():
            self.feedback.configure(text="Bitte zuerst Text eingeben.")
            return
        if len(text.encode("utf-8")) > MAX_WIFI_BYTES:
            self.feedback.configure(text="Der Text ist zu lang (maximal 100.000 UTF-8-Bytes).")
            return
        if self.server:
            self.server.stop()
        try:
            self.server = TransferServer(text)
            url = self.server.start()
            qr_image = self._make_qr(url)
            self.status_label.configure(text="WLAN-Übertragung aktiv – QR-Code scannen")
            self.status_dot.configure(text_color="#35c98a")
            self.feedback.configure(text="Temporärer lokaler Link aktiv. Beim Schließen der App wird er beendet.")
            self._show_qr_window(qr_image, "iPhone verbinden",
                                 "iPhone und PC müssen im selben WLAN sein. QR-Code mit der Kamera scannen.")
        except OSError as exc:
            self.server = None
            self.feedback.configure(text=f"Lokaler Server konnte nicht gestartet werden: {exc}")

    def _show_qr_window(self, image, title, description):
        if self.qr_window and self.qr_window.winfo_exists():
            self.qr_window.destroy()
        win = ctk.CTkToplevel(self)
        self.qr_window = win
        win.title(title)
        win.geometry("430x520")
        win.resizable(False, False)
        win.configure(fg_color="#0d131d")
        ctk.CTkLabel(win, text=title, font=ctk.CTkFont(size=21, weight="bold")).pack(pady=(22, 8))
        ctk.CTkLabel(win, text=description, text_color="#9aabc0",
                     wraplength=360, justify="center").pack(padx=24, pady=(0, 16))
        image = image.resize((300, 300), Image.Resampling.NEAREST)
        self._qr_photo = ctk.CTkImage(light_image=image, dark_image=image, size=(300, 300))
        ctk.CTkLabel(win, text="", image=self._qr_photo).pack(pady=8)
        if self.server and title == "iPhone verbinden":
            ctk.CTkButton(win, text="Link im PC-Browser öffnen",
                          command=lambda: webbrowser.open(self.server.url)).pack(pady=10)
        ctk.CTkButton(win, text="Schließen", fg_color="#26364d",
                      hover_color="#344a68", command=win.destroy).pack(pady=(4, 18))
        win.transient(self)
        win.grab_set()

    def on_close(self):
        if self.server:
            self.server.stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
