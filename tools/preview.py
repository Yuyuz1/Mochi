"""本机模拟 Mochi 的显示页面，不会访问串口、音频或外网。"""

import argparse
from base64 import b64decode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from math import ceil
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from urllib.parse import parse_qsl, urlsplit
from zlib import crc32


HEADER = Path(__file__).resolve().parents[1] / "mochi_plus" / "controller.h"
HOME_MODES = {"clock", "face", "photo"}
MODES = HOME_MODES | {"focus", "music"}
BANNER = '<div class="demo">本机预览 · 使用示例数据，不会操作实物</div>'


def controller():
    source = HEADER.read_text(encoding="utf-8")
    body = re.search(r'R"html\((.*?)\)html"', source, re.S)
    if body is None:
        raise ValueError("在固件中找不到控制页面。")
    html = body[1].replace("<body>", "<body>" + BANNER, 1)
    return html.replace("<title>", "<title>本机预览 · ", 1).encode()


def number(value, low, high):
    if not re.fullmatch(r"-?[0-9]{1,10}", value) or not low <= int(value) <= high:
        raise ValueError
    return int(value)


def settings(params):
    changes = {}
    for k, v in params.items():
        if (k == "mode" and v in MODES) or (k == "home" and v in HOME_MODES):
            changes[k] = v
        elif k == "brightness":
            changes[k] = number(v, 0, 100)
        elif k == "face" and re.fullmatch("[0-5]", v):
            changes[k] = int(v)
        else:
            raise ValueError
    if not changes:
        raise ValueError
    if "face" in changes:
        if changes.get("mode", "face") != "face":
            raise ValueError
        changes["mode"] = "face"
    return changes


class Timer:
    phases = ("work", "short", "long")

    def __init__(self):
        self.times = [25, 5, 15]
        self.rounds = 0
        self.select(0)

    def select(self, phase, status="idle"):
        self.phase, self.status = phase, status
        self.left = 60 * self.times[phase]

    def tick(self):
        if self.status == "running":
            self.left = self.end - monotonic()
            if self.left <= 0:
                if self.phase == 0:
                    self.rounds = min(self.rounds + 1, 65535)
                    self.select(1 if self.rounds % 4 else 2, "done")
                else:
                    self.select(0, "done")
                return True
        return False

    def snapshot(self):
        self.tick()
        return dict(phase=self.phases[self.phase], status=self.status,
                    left=ceil(self.left), rounds=self.rounds, times=self.times)

    def apply(self, params):
        action = params.get("action")
        completed = self.tick()
        if action == "set":
            if self.status in ("running", "paused") or set(params) != {"action", *self.phases}:
                raise ValueError
            self.times = [number(params[k], 1, limit)
                          for k, limit in zip(self.phases, (90, 30, 60))]
            self.select(0)
        elif len(params) != 1:
            raise ValueError
        elif completed and action in ("pause", "skip"):
            return
        elif action == "start" and self.status != "running":
            self.end = monotonic() + self.left
            self.status = "running"
        elif action == "pause" and self.status == "running":
            self.status = "paused"
        elif action == "skip":
            self.select(1 if self.phase == 0 else 0)
        elif action == "reset":
            self.rounds = 0
            self.select(0)
        else:
            raise ValueError


class Photos:
    size = 240 * 240 * 2
    upload = None
    saved = ""

    def apply(self, command):
        if self.upload is not None and monotonic() - self.last_write >= 20:
            self.upload = None
        if command == "PHOTO CLEAR":
            if self.upload is not None:
                raise ValueError
            self.saved = ""
        elif command == "PHOTO CANCEL":
            self.upload = None
        elif re.fullmatch(r"PHOTO BEGIN [0-9a-f]{8}", command):
            self.upload, self.expected = bytearray(), command[-8:]
            self.last_size = 0
            self.last_write = monotonic()
        elif self.upload is None:
            raise ValueError
        elif command.startswith("PHOTO DATA "):
            offset, encoded = command[11:].split(" ")
            raw = b64decode(encoded, validate=True)
            pos = number(offset, 0, self.size)
            n = len(raw)
            if not 0 < n <= 2880 or n % 2 or pos + n > self.size:
                raise ValueError
            if pos + n == len(self.upload) and n == self.last_size and raw == self.upload[pos:]:
                self.last_write = monotonic()
                return
            if pos != len(self.upload):
                raise ValueError
            self.upload.extend(raw)
            self.last_size = n
            self.last_write = monotonic()
        elif command == "PHOTO END":
            buf, self.upload = self.upload, None
            if len(buf) != self.size or f"{crc32(buf):08x}" != self.expected:
                raise ValueError
            self.saved = self.expected
        else:
            raise ValueError


class Live:
    """Model the panel's single foreground audio source without opening any devices."""
    owner = None
    updated = last_frame = last_sound = None

    def expire(self, state, now):
        if state['live'] and (state['mode'] != 'music' or now - self.updated >= 2.5):
            self.release(state)

    def release(self, state):
        state['live'] = ''
        self.owner = self.updated = self.last_frame = self.last_sound = None

    def apply(self, state, command, peer, now):
        self.expire(state, now)
        match = re.fullmatch(r'LIVE ([0-9a-f]{8}) (START|STOP|[0-9a-f]{32})', command)
        if not match:
            raise ValueError
        session, value = match.groups()
        if state['live'] and (state['live'] != session or peer != self.owner):
            raise ValueError
        if value == 'START':
            state.update(mode='music', pair=False, live=session)
            self.owner = peer
        elif not state['live']:
            raise ValueError
        elif value == 'STOP':
            self.release(state)
            return
        else:
            self.last_frame = now
            state['frames'] += 1
            if int(value, 16):
                self.last_sound = now
        self.updated = now

    def indicators(self, state, now):
        self.expire(state, now)
        if not state['live']:
            # The simulated Windows client supplies a signal whenever music is selected.
            active = state['mode'] == 'music' and state['online']
            return dict(audio=active, playing=active)
        audio = self.last_frame is not None and now - self.last_frame < .65
        return dict(audio=audio, playing=audio and self.last_sound is not None and now - self.last_sound < .45)


class Preview(BaseHTTPRequestHandler):
    def send_body(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def reply(self, obj=None, status=200):
        if obj is None:
            obj = {"ok": status == 200}
        self.send_body(json.dumps(obj).encode(), "application/json", status)

    def do_GET(self):
        request = urlsplit(self.path)
        if request.path == "/":
            return self.send_body(controller(), "text/html; charset=utf-8")
        if request.path == "/api/state":
            with self.server.lock:
                photo = self.server.photos.saved
                levels = self.server.live.indicators(self.server.state, monotonic())
                snapshot = dict(self.server.state, up=int(monotonic() - self.server.started),
                                focus=self.server.timer.snapshot(), photo=bool(photo), photoId=photo, **levels)
            return self.reply(snapshot)
        if request.path not in ("/api/time", "/api/set", "/api/focus"):
            return self.reply(status=404)
        try:
            pairs = parse_qsl(request.query, keep_blank_values=True, max_num_fields=4)
            params = dict(pairs)
            if len(pairs) != len(params):
                raise ValueError
            if request.path == "/api/time":
                if set(params) != {"epoch", "offset"}:
                    raise ValueError
                number(params["epoch"], 1609459200, 2147483646)
                number(params["offset"], -720, 840)
                changes = {"time": True, "pair": False}
            elif request.path == "/api/focus":
                with self.server.lock:
                    self.server.timer.apply(params)
                changes = {}
            else:
                changes = settings(params)
                if "mode" in changes:
                    changes["pair"] = False
        except ValueError:
            return self.reply(status=400)
        with self.server.lock:
            self.server.state.update(changes)
            self.server.live.expire(self.server.state, monotonic())
        self.reply()

    def do_POST(self):
        if self.path not in ("/api/photo", "/api/live"):
            return self.reply(status=404)
        try:
            live = self.path == "/api/live"
            if live and (not self.headers.get("Content-Type") or self.headers.get_content_type() != "text/plain"):
                raise ValueError
            size = number(self.headers.get("Content-Length", ""), 1, 46 if live else 3880)
            command = self.rfile.read(size).decode("ascii")
            with self.server.lock:
                if live:
                    self.server.live.apply(self.server.state, command, self.client_address[0], monotonic())
                else:
                    self.server.photos.apply(command)
                    if command == "PHOTO END":
                        self.server.state.update(mode="photo", pair=False)
                        self.server.live.release(self.server.state)
        except ValueError:
            return self.reply(status=400)
        self.reply()

    def log_message(self, *args):
        pass


def make_server(port=8765, offline=False, ble=False):
    controller()
    server = ThreadingHTTPServer(("127.0.0.1", port), Preview)
    server.lock = Lock()
    server.started = monotonic()
    server.timer, server.photos = Timer(), Photos()
    server.live = Live()
    server.state = dict(version=4, music=True, bands=16, mode="clock", home="clock", brightness=78, face=0,
                        faceFrames=0, frames=0, storage=True,
                        online=not offline, usb=not offline and not ble, bt=True, ble=not offline and ble,
                        time=not offline, weather=not offline, ap=True, apKey=True, pair=offline, up=0, heap=101232,
                        stations=1, city=not offline, temp10=216, code=2,
                        live="")
    if offline:
        server.state.update(code=0, temp10=0)
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    link = parser.add_mutually_exclusive_group()
    link.add_argument("--offline", action="store_true", help="模拟电脑助手未连接")
    link.add_argument("--ble", action="store_true", help="模拟电脑助手通过蓝牙连接")
    args = parser.parse_args()
    with make_server(args.port, args.offline, args.ble) as preview:
        print(f"本机预览 http://127.0.0.1:{preview.server_port}/   (Ctrl+C 停止)", flush=True)
        try:
            preview.serve_forever()
        except KeyboardInterrupt:
            pass
