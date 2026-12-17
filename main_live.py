"""Launcher for iPhone Remote Keyboard with the optional live keyboard feature."""
from __future__ import annotations

import ctypes
import json
import os
import secrets
import socket
import threading
import webbrowser
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import soundcard as sc
import numpy as np
from websockets.sync.server import serve

import customtkinter as ctk
import qrcode
from PIL import Image

from main import App

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class INPUT_UNION(ctypes.Union):
    # Windows INPUT contains a union of MOUSEINPUT, KEYBDINPUT and HARDWAREINPUT.
    # Including all members is essential: SendInput expects sizeof(INPUT) == 40
    # on 64-bit Windows (and 28 on 32-bit Windows).
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", INPUT_UNION)]


class KeyboardSender:
    KEYS = {"Enter": 0x0D, "Tab": 0x09, "Backspace": 0x08, "Delete": 0x2E,
            "ArrowLeft": 0x25, "ArrowUp": 0x26, "ArrowRight": 0x27,
            "ArrowDown": 0x28, "Escape": 0x1B}

    @staticmethod
    def send(events):
        if os.name != "nt":
            raise RuntimeError("Live-Tastatur ist nur unter Windows verfügbar.")
        array = INPUT * len(events)
        sent = ctypes.windll.user32.SendInput(len(events), array(*events), ctypes.sizeof(INPUT))
        if sent != len(events):
            raise ctypes.WinError()

    @classmethod
    def press(cls, vk):
        down = INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=KEYBDINPUT(vk, 0, 0, 0, 0)))
        up = INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP, 0, 0)))
        cls.send([down, up])

    @classmethod
    def text(cls, value):
        events = []
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        for char in value:
            if char in "\n\t":
                cls.press(cls.KEYS["Enter" if char == "\n" else "Tab"])
                continue
            raw = char.encode("utf-16-le", errors="surrogatepass")
            for i in range(0, len(raw), 2):
                unit = int.from_bytes(raw[i:i + 2], "little")
                events.append(INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, 0))))
                events.append(INPUT(type=INPUT_KEYBOARD, union=INPUT_UNION(ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0))))
        for i in range(0, len(events), 300):
            cls.send(events[i:i + 300])

    @classmethod
    def backspaces(cls, count):
        for _ in range(min(max(count, 0), 500)):
            cls.press(cls.KEYS["Backspace"])

    @classmethod
    def key(cls, name):
        if name not in cls.KEYS:
            raise ValueError("Taste nicht unterstützt")
        cls.press(cls.KEYS[name])


PAGE = r'''<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no"><title>iPhone Live-Tastatur</title>
<style>*{box-sizing:border-box}body{margin:0;padding:18px;background:#090d14;color:#f4f7fb;font-family:system-ui,-apple-system,sans-serif}main{max-width:650px;margin:auto}.panel{background:#141c29;border:1px solid #29364b;border-radius:18px;padding:18px}h1{font-size:23px;margin:0 0 7px}.muted{color:#9aabc0;font-size:14px;line-height:1.45}textarea{width:100%;height:160px;margin-top:15px;padding:14px;border:1px solid #34445e;border-radius:13px;background:#0d131d;color:white;font:18px/1.45 system-ui;resize:vertical;outline:none}textarea:focus{border-color:#2785ff}.row{display:grid;grid-template-columns:repeat(4,1fr);gap:9px;margin-top:11px}button{border:0;border-radius:12px;padding:14px 8px;background:#26364d;color:white;font-size:15px;font-weight:650;min-height:50px;touch-action:manipulation}.status{min-height:22px;margin-top:12px;color:#8fb8ff;font-size:13px}.hint{margin-top:14px;font-size:12px;color:#8494a9}</style>
<main><section class="panel"><h1>Live-Tastatur</h1><div class="muted">Tippe in das Feld. Deine Eingaben werden live an den Windows-PC gesendet.</div><textarea id="typing" placeholder="Hier tippen …" autocomplete="off" autocapitalize="sentences" spellcheck="false"></textarea>
<div class="row"><button data-key="Backspace">⌫ Löschen</button><button data-key="Enter">↵ Enter</button><button data-key="Tab">Tab</button><button data-key="Escape">Esc</button></div><div class="status" id="status">Bereit. Tippe in das Textfeld.</div><div class="hint">Klicke am PC zuerst in das gewünschte Textfeld. Beende die Verbindung anschließend im Windows-Programm.</div></section></main>
<script>
const field=document.getElementById('typing'),status=document.getElementById('status');let previous='';let queue=Promise.resolve();
function post(payload){queue=queue.catch(()=>{}).then(async()=>{const token=new URLSearchParams(location.search).get('token');const r=await fetch('/type?token='+encodeURIComponent(token),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),cache:'no-store'});if(!r.ok)throw new Error('Verbindung fehlgeschlagen ('+r.status+')');});queue=queue.catch(e=>{status.textContent=e.message;status.style.color='#ff8b8b';});return queue;}
field.addEventListener('input',()=>{const current=field.value,a=Array.from(previous),b=Array.from(current);let prefix=0;while(prefix<a.length&&prefix<b.length&&a[prefix]===b[prefix])prefix++;const remove=a.length-prefix,insert=b.slice(prefix).join('');previous=current;if(remove)post({backspaces:remove});if(insert)post({text:insert});status.textContent='Sende …';queue.then(()=>{status.textContent='Verbunden – Eingaben gesendet.';}).catch(()=>{});});
document.querySelectorAll('button[data-key]').forEach(button=>button.addEventListener('click',()=>{const key=button.dataset.key;if(key==='Backspace'){const s=field.selectionStart,e=field.selectionEnd;if(s!==e)field.setRangeText('',s,e,'end');else if(s>0)field.setRangeText('',s-1,s,'end');field.dispatchEvent(new Event('input'));}else post({key});field.focus();}));
</script></html>'''


AUDIO_PAGE = r'''<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PC-Audio hören</title>
<style>body{margin:0;padding:22px;background:#090d14;color:#f4f7fb;font-family:system-ui}main{max-width:560px;margin:auto;background:#141c29;border:1px solid #29364b;border-radius:18px;padding:22px}h1{font-size:23px}p{color:#aab8ca;line-height:1.5}button{width:100%;padding:16px;border:0;border-radius:12px;background:#2785ff;color:white;font-size:17px;font-weight:700;margin-top:12px}.status{margin-top:16px;color:#8fb8ff}</style>
<main><h1>PC-Audio auf dem iPhone</h1><p>Verbinde dein Headset mit dem iPhone. Tippe dann auf Start und erlaube die Audiowiedergabe.</p><button id="start">Audio starten</button><div class="status" id="status">Bereit</div><p>Diese Seite überträgt den PC-Ton über dein lokales WLAN. Zum Beenden einfach die Seite schließen oder im Windows-Programm stoppen.</p></main>
<script>
const status=document.getElementById('status'),button=document.getElementById('start');let ws,ctx,nextTime=0;
button.addEventListener('click',async()=>{button.disabled=true;try{
ctx=new AudioContext({sampleRate:48000});await ctx.resume();
const p=new URLSearchParams(location.search),port=p.get('wsport'),token=p.get('token');
ws=new WebSocket('ws://'+location.hostname+':'+port+'/?token='+encodeURIComponent(token));ws.binaryType='arraybuffer';
ws.onopen=()=>{status.textContent='Verbunden – PC-Audio wird abgespielt.';};
ws.onmessage=e=>{if(!(e.data instanceof ArrayBuffer))return;const samples=new Float32Array(e.data);if(!samples.length)return;
const buffer=ctx.createBuffer(1,samples.length,48000);buffer.copyToChannel(samples,0);
const source=ctx.createBufferSource();source.buffer=buffer;source.connect(ctx.destination);
const now=ctx.currentTime;if(nextTime<now+0.04)nextTime=now+0.06;source.start(nextTime);nextTime+=buffer.duration;};
ws.onerror=()=>{status.textContent='Verbindung fehlgeschlagen. Prüfe WLAN und Windows-Firewall.';button.disabled=false;};
ws.onclose=()=>{status.textContent='Audioverbindung beendet.';button.disabled=false;};
}catch(err){status.textContent='Audio konnte nicht gestartet werden: '+err.message;button.disabled=false;}});
</script></html>'''


class AudioServer:
    """Streams Windows default-speaker loopback audio to one token-authorized LAN client."""
    def __init__(self):
        self.token = secrets.token_urlsafe(24)
        self.httpd = None
        self.ws_server = None
        self.ready = threading.Event()
        self.error = None

    def _audio_client(self, websocket):
        query = parse_qs(urlparse(websocket.request.path).query)
        if query.get("token", [""])[0] != self.token:
            websocket.close(code=1008, reason="Unauthorized")
            return
        try:
            speaker = sc.default_speaker()
            loopback = sc.get_microphone(id=str(speaker.name), include_loopback=True)
            while True:
                block = loopback.record(samplerate=48000, numframes=960)
                audio = np.asarray(block, dtype=np.float32)
                if audio.ndim == 2:
                    audio = audio.mean(axis=1)
                audio = np.nan_to_num(audio, copy=False)
                websocket.send(audio.astype("<f4", copy=False).tobytes())
        except Exception:
            try:
                websocket.close()
            except Exception:
                pass

    def _run_websocket(self):
        try:
            with serve(self._audio_client, "0.0.0.0", 0, max_size=2**20) as server:
                self.ws_server = server
                self.ws_port = server.sockets[0].getsockname()[1]
                self.ready.set()
                server.serve_forever()
        except Exception as exc:
            self.error = exc
            self.ready.set()

    def start(self):
        threading.Thread(target=self._run_websocket, daemon=True).start()
        if not self.ready.wait(8):
            raise RuntimeError("Audio-WebSocket konnte nicht gestartet werden.")
        if self.error:
            raise RuntimeError(f"Audio-WebSocket: {self.error}")
        token = self.token
        page = AUDIO_PAGE.encode("utf-8")
        class Handler(BaseHTTPRequestHandler):
            def do_GET(handler):
                parsed = urlparse(handler.path)
                params = parse_qs(parsed.query)
                if parsed.path != "/audio" or params.get("token", [""])[0] != token:
                    handler.send_error(404)
                    return
                handler.send_response(200)
                handler.send_header("Content-Type", "text/html; charset=utf-8")
                handler.send_header("Content-Length", str(len(page)))
                handler.send_header("Cache-Control", "no-store")
                handler.end_headers()
                handler.wfile.write(page)
            def log_message(handler, *_):
                pass
        self.httpd = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.httpd.daemon_threads = True
        http_port = self.httpd.server_address[1]
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("192.0.2.1", 80))
            ip = sock.getsockname()[0]
        except OSError:
            ip = "127.0.0.1"
        finally:
            sock.close()
        self.url = f"http://{ip}:{http_port}/audio?token={self.token}&wsport={self.ws_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self.url

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        if self.ws_server:
            self.ws_server.shutdown()
            self.ws_server = None


class LiveServer:
    def __init__(self):
        self.token = secrets.token_urlsafe(24)
        self.httpd = None
        self.thread = None
        self.url = None

    def start(self):
        token = self.token
        class Handler(BaseHTTPRequestHandler):
            def authorized(self):
                return parse_qs(urlparse(self.path).query).get("token", [""])[0] == token

            def do_GET(self):
                if urlparse(self.path).path != "/keyboard" or not self.authorized():
                    self.send_error(404)
                    return
                data = PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                if urlparse(self.path).path != "/type" or not self.authorized():
                    self.send_error(404)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 1 <= length <= 20000:
                        self.send_error(413)
                        return
                    data = json.loads(self.rfile.read(length).decode("utf-8"))
                    if isinstance(data.get("text"), str) and len(data["text"]) <= 3000:
                        KeyboardSender.text(data["text"])
                    elif isinstance(data.get("backspaces"), int):
                        KeyboardSender.backspaces(data["backspaces"])
                    elif isinstance(data.get("key"), str):
                        KeyboardSender.key(data["key"])
                    else:
                        self.send_error(400)
                        return
                    body = b'{"ok":true}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                except (ValueError, UnicodeError, json.JSONDecodeError):
                    self.send_error(400)
                except Exception:
                    self.send_error(500)

            def log_message(self, *_):
                pass

        self.httpd = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
        self.httpd.daemon_threads = True
        port = self.httpd.server_address[1]
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("192.0.2.1", 80))
            ip = sock.getsockname()[0]
        except OSError:
            ip = "127.0.0.1"
        finally:
            sock.close()
        self.url = f"http://{ip}:{port}/keyboard?token={self.token}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self.url

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


class LiveApp(App):
    def _build_ui(self):
        super()._build_ui()
        self.live_button = ctk.CTkButton(self, text="Live-Tastatur starten", height=48,
            corner_radius=12, font=ctk.CTkFont(size=14, weight="bold"), command=self.start_live)
        self.live_button.pack(fill="x", padx=30, pady=(0, 8), before=self.feedback)
        self.audio_button = ctk.CTkButton(self, text="PC-Audio zum iPhone starten", height=48,
            corner_radius=12, fg_color="#26364d", hover_color="#344a68",
            font=ctk.CTkFont(size=14, weight="bold"), command=self.start_audio)
        self.audio_button.pack(fill="x", padx=30, pady=(0, 10), before=self.feedback)
        self.audio_server = None

    def start_audio(self):
        if os.name != "nt":
            self.feedback.configure(text="PC-Audio-Streaming ist nur unter Windows verfügbar.")
            return
        try:
            if self.audio_server:
                self.audio_server.stop()
            self.audio_server = AudioServer()
            url = self.audio_server.start()
            qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
            qr.add_data(url)
            qr.make(fit=True)
            image = qr.make_image(fill_color="#101827", back_color="white").convert("RGB")
            image = image.resize((300, 300), Image.Resampling.NEAREST)
            win = ctk.CTkToplevel(self)
            win.title("PC-Audio verbinden")
            win.geometry("430x520")
            win.configure(fg_color="#0d131d")
            win.resizable(False, False)
            ctk.CTkLabel(win, text="PC-Audio zum iPhone", font=ctk.CTkFont(size=21, weight="bold")).pack(pady=(22, 8))
            ctk.CTkLabel(win, text="QR-Code mit dem iPhone scannen. Headset mit dem iPhone verbinden und auf „Audio starten“ tippen.", text_color="#9aabc0", wraplength=360, justify="center").pack(padx=24, pady=(0, 12))
            self._audio_qr_photo = ctk.CTkImage(light_image=image, dark_image=image, size=(300, 300))
            ctk.CTkLabel(win, text="", image=self._audio_qr_photo).pack(pady=8)
            ctk.CTkButton(win, text="Link am PC öffnen", command=lambda: webbrowser.open(url)).pack(pady=6)
            ctk.CTkButton(win, text="Audioübertragung beenden", fg_color="#9b3434", hover_color="#782828", command=lambda: self.stop_audio(win)).pack(pady=6)
            ctk.CTkButton(win, text="Schließen", fg_color="#26364d", command=win.destroy).pack(pady=(2, 14))
            win.transient(self)
            win.grab_set()
            self.feedback.configure(text="Audio-Server aktiv. Beide Geräte müssen im selben privaten WLAN sein.")
        except Exception as exc:
            if self.audio_server:
                self.audio_server.stop()
            self.audio_server = None
            self.feedback.configure(text=f"Audio konnte nicht gestartet werden: {exc}")

    def stop_audio(self, window=None):
        if self.audio_server:
            self.audio_server.stop()
            self.audio_server = None
        self.feedback.configure(text="Audioübertragung beendet.")
        if window and window.winfo_exists():
            window.destroy()

    def on_close(self):
        if getattr(self, "audio_server", None):
            self.audio_server.stop()
        super().on_close()

    def start_live(self):
        if os.name != "nt":
            self.feedback.configure(text="Die Live-Tastatur funktioniert nur unter Windows.")
            return
        if self.server:
            self.server.stop()
        try:
            self.server = LiveServer()
            url = self.server.start()
            qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
            qr.add_data(url)
            qr.make(fit=True)
            image = qr.make_image(fill_color="#101827", back_color="white").convert("RGB")
            image = image.resize((300, 300), Image.Resampling.NEAREST)
            self.status_label.configure(text="Live-Tastatur aktiv – iPhone kann verbunden werden")
            self.status_dot.configure(text_color="#35c98a")
            self.feedback.configure(text="PC und iPhone im selben privaten WLAN. Am PC das Ziel-Textfeld anklicken.")
            win = ctk.CTkToplevel(self)
            win.title("Live-Tastatur verbinden")
            win.geometry("430x520")
            win.configure(fg_color="#0d131d")
            win.resizable(False, False)
            ctk.CTkLabel(win, text="Live-Tastatur verbinden", font=ctk.CTkFont(size=21, weight="bold")).pack(pady=(22, 8))
            ctk.CTkLabel(win, text="QR-Code mit der iPhone-Kamera scannen. Beide Geräte müssen im selben WLAN sein.", text_color="#9aabc0", wraplength=360, justify="center").pack(padx=24, pady=(0, 12))
            self._live_qr_photo = ctk.CTkImage(light_image=image, dark_image=image, size=(300, 300))
            ctk.CTkLabel(win, text="", image=self._live_qr_photo).pack(pady=8)
            ctk.CTkButton(win, text="Link im PC-Browser öffnen", command=lambda: webbrowser.open(url)).pack(pady=6)
            ctk.CTkButton(win, text="Verbindung beenden", fg_color="#9b3434", hover_color="#782828", command=lambda: self.stop_live(win)).pack(pady=6)
            ctk.CTkButton(win, text="Schließen", fg_color="#26364d", command=win.destroy).pack(pady=(2, 14))
            win.transient(self)
            win.grab_set()
        except OSError as exc:
            self.server = None
            self.feedback.configure(text=f"Live-Verbindung konnte nicht gestartet werden: {exc}")

    def stop_live(self, window=None):
        if self.server:
            self.server.stop()
            self.server = None
        self.status_label.configure(text="Bereit – keine Verbindung aktiv")
        self.status_dot.configure(text_color="#8191a7")
        self.feedback.configure(text="Live-Tastatur-Verbindung beendet.")
        if window and window.winfo_exists():
            window.destroy()


if __name__ == "__main__":
    LiveApp().mainloop()
