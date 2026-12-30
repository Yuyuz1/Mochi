"""Windows USB and Bluetooth LE bridge for Mochi. Run with python mochi.py [--port COM9]."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time

import serial
from serial.tools import list_ports
import sources
import wireless
from city_label import city_packet
from modes import HOME_MODES, MODES
from music import BAND_COUNT, Music
from photo import PIXELS, Upload

HERE = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent
LOCAL = HERE / 'settings.local.json'
WEATHER_MODES = {'manual': '手动城市', 'windows': 'Windows 定位', 'ip': 'IP 粗定位'}
HANDSHAKE = 'MOCHI 4'


def save_config(path, values):
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(json.dumps(values, ensure_ascii=False).encode('utf-8'))
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def choose_port(specified=None):
    if specified:
        return specified
    found = [p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x303a, 0x1001)]
    if len(found) != 1:
        raise ConnectionError('等待 ESP32-C3 连接…' if not found else '检测到多块开发板，请用 --port 指定串口')
    return found[0]


def open_port(name):
    dev = serial.Serial(port=None, baudrate=115200, timeout=0.05, write_timeout=3)
    dev.dtr = False
    dev.rts = False
    dev.port = name
    dev.open()
    return dev


def sync_packet():
    return f'SYNC {int(time.time())} {sources.utc_offset()}'


def valid_extras(state):
    focus = state.get('focus')
    if (state.get('version') != 4 or type(state.get('photo')) is not bool
            or not isinstance(state.get('photoId'), str) or not isinstance(focus, dict)):
        return False
    photo_id = state['photoId']
    if (len(photo_id) != (8 if state['photo'] else 0)
            or any(ch not in '0123456789abcdef' for ch in photo_id)):
        return False
    times = focus.get('times')
    return (focus.get('phase') in ('work', 'short', 'long')
            and focus.get('status') in ('idle', 'running', 'paused', 'done')
            and type(focus.get('rounds')) is int and 0 <= focus['rounds'] <= 65535
            and isinstance(times, list) and len(times) == 3
            and all(type(n) is int and 1 <= n <= m for n, m in zip(times, (90, 30, 60)))
            and type(focus.get('left')) is int
            and 0 <= focus['left'] <= 60 * times[('work', 'short', 'long').index(focus['phase'])])


def parse_message(hub, text):
    if text.startswith('STATE '):
        try:
            state = json.loads(text[6:])
            if (not isinstance(state, dict) or state.get('mode') not in MODES
                    or type(state.get('face')) is not int
                    or not 0 <= state['face'] <= 5 or not valid_extras(state)):
                return ''
            # Earlier MOCHI 4 boards could boot into the timer. Keep the live
            # connection usable without claiming or writing a new boot choice.
            if state.get('home') == 'focus':
                state['home'] = None
            elif state.get('home') not in HOME_MODES:
                return ''
            hub.set('device', state)
        except (ValueError, TypeError):
            return ''
    return text


class Link:
    wireless = False

    def __init__(self, dev, hub):
        self.dev, self.hub = dev, hub
        self.partial = b''

    def line(self, command):
        body = (command + '\n').encode('ascii')
        if self.dev.write(body) != len(body):
            raise ConnectionError('写入串口失败')

    def receive(self):
        self.partial += self.dev.read_until(b'\n', 768)
        if len(self.partial) > 1024:
            self.partial = b''
        if not self.partial.endswith(b'\n'):
            return ''
        text = self.partial.decode('ascii', errors='ignore').strip()
        self.partial = b''
        return parse_message(self.hub, text)

    async def send(self, text):
        self.line(text)

    async def read(self, timeout):
        if self.dev.timeout != timeout:
            self.dev.timeout = timeout
        return self.receive()

    def bind(self):
        self.line('BIND')
        deadline = time.monotonic() + 1.2
        while time.monotonic() < deadline and not self.hub.stop.is_set():
            msg = self.receive()
            if msg.startswith('BOUND '):
                wireless.remember(msg)
                return True
            if msg == 'NO BLE':
                break
        return False

    def connect(self):
        for _ in range(3):
            self.line('HELLO')
            deadline = time.monotonic() + 1.2
            while time.monotonic() < deadline and not self.hub.stop.is_set():
                message = self.receive()
                if message == HANDSHAKE:
                    return
                if message.startswith('MOCHI '):
                    raise ConnectionError('设备为旧版固件，请先升级固件')
        raise ConnectionError('未收到设备回复，请检查固件或关闭串口监视器')


class Hub:
    def __init__(self, port):
        self.port = port
        self.stop = threading.Event()
        self.cmd = queue.Queue()
        self.notices = queue.Queue()
        self.place = ''
        self.location = 'manual'
        self.location_id = 0
        self.weather_data = ('', 'WEATHER OFF')
        self.local_config = {}
        self.place_event = threading.Event()
        self.connected = False
        self.transport = 'usb' if port else 'auto'
        self.busy_port = None
        self.revision = 0
        self.reconnect = threading.Event()
        self.bridge = threading.Thread(target=self.connection_loop, daemon=True)
        self.music = Music(self.set, self.stop)
        self.music_thread = threading.Thread(target=self.music.run, daemon=True)
        self.device_music = False
        self.focus_running = False
        self.upload = None
        self.upload_lock = threading.Lock()
        try:
            config = json.loads(LOCAL.read_text(encoding='utf-8-sig'))
            if isinstance(config, dict):
                self.local_config = config
                if not port and config.get('transport') in ('auto', 'usb', 'ble'):
                    self.transport = config['transport']
                if isinstance(config.get('city'), str):
                    self.place = config['city']
                if config.get('location') in ('windows', 'ip'):
                    self.location = config['location']
        except (OSError, ValueError):
            pass

    def set(self, key, value):
        if key == 'device':
            self.device_music = value.get('mode') == 'music' and value.get('bands') == BAND_COUNT
            self.focus_running = value.get('focus', {}).get('status') == 'running'
        self.notices.put((key, value))

    def upload_photo(self, rgb):
        if not self.connected or len(rgb) != PIXELS * 3:
            return False
        job = Upload(rgb)
        with self.upload_lock:
            if not self.connected or self.upload is not None:
                return False
            self.upload = job
            self.set('upload', (0, '正在准备图片…'))
        return True

    def cancel_upload(self):
        with self.upload_lock:
            if self.upload:
                self.upload.cancel.set()

    def finish_upload(self):
        with self.upload_lock:
            if self.upload:
                self.set('upload', self.upload.result or (-1, '连接中断，请重新上传'))
                self.upload = None

    def music_visible(self, visible):
        self.music.show(visible)

    @property
    def music_levels(self):
        return self.music.levels

    def launch(self):
        self.music_thread.start()
        self.bridge.start()
        threading.Thread(target=self.weather_loop, daemon=True).start()

    def retry_connection(self):
        self.busy_port = None
        self.revision += 1
        self.reconnect.set()

    def set_transport(self, value):
        if value not in ('auto', 'usb', 'ble'):
            return
        self.transport = value
        self.local_config['transport'] = value
        try:
            save_config(LOCAL, self.local_config)
        except OSError:
            self.set('status', '连接偏好仅本次生效')
        self.retry_connection()

    @property
    def city_label(self):
        return self.weather_data[0]

    @property
    def forecast(self):
        return self.weather_data[1]

    def clear_weather(self):
        self.weather_data = ('', 'WEATHER OFF')
        self.set('forecast', {})

    def city(self, value, location='manual'):
        if location not in WEATHER_MODES:
            return
        self.place = value.strip()[:90]
        self.location = location
        self.location_id += 1
        self.clear_weather()
        self.place_event.set()
        self.local_config.update(city=self.place, location=location)
        try:
            save_config(LOCAL, self.local_config)
        except OSError:
            self.set('weather', '无法保存设置，本次继续使用')

    def update_weather(self):
        revision, city, source = self.location_id, self.place, self.location

        def current():
            return revision == self.location_id and not self.stop.is_set()

        if source == 'manual' and not city:
            self.clear_weather()
            self.set('weather', '未启用天气')
            return 1800
        place, prefix, delay = None, '', 1800
        if source != 'manual':
            self.set('weather', WEATHER_MODES[source] + '中…')
            try:
                place = sources.locate(source)
                prefix = WEATHER_MODES[source] + '  ·  '
            except sources.LocationError as exc:
                if not current():
                    return 0
                delay = 300
                if not city:
                    self.clear_weather()
                    self.set('weather', f'{exc}。请手动填城市或换定位方式。')
                    return delay
                prefix = f'{exc}，使用备用城市  ·  '
        if not current():
            return 0
        try:
            self.set('weather', prefix + '正在查询天气…')
            name, lat, lon = place or sources.lookup(city)
            if not current():
                return 0
            temp, code = sources.weather(lat, lon)
            if current():
                label = sources.city_label(name, '' if place else city)
                self.weather_data = (label, f'WEATHER {temp} {code}')
                self.set('forecast', dict(name=label or '指定位置', temp10=temp, code=code, updated=time.time()))
                self.set('weather', f'{prefix}{name}   {temp/10:.1f} °C')
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            if current():
                self.clear_weather()
                message = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else '天气查询失败，5 分钟后重试'
                self.set('weather', prefix + message)
            delay = 300
        return delay

    def weather_loop(self):
        while not self.stop.is_set():
            self.place_event.clear()
            self.place_event.wait(self.update_weather())

    def connection_loop(self):
        # Use one event loop for WinRT throughout the lifetime of the worker.
        asyncio.run(self.manage_connections())

    def active(self, revision):
        return not self.stop.is_set() and self.revision == revision

    async def connect_ble(self, revision):
        link = wireless.BleLink(self)
        try:
            task = asyncio.create_task(link.open())
            try:
                while not task.done() and self.active(revision):
                    await asyncio.wait([task], timeout=.15)
                if not self.active(revision):
                    return
                await task
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
            for attempt in range(2):
                await link.send('HELLO')
                if await link.read(1.8) == HANDSHAKE:
                    break
            else:
                raise ConnectionError('请重新用 USB 绑定小屏')
            if self.active(revision):
                self.connected = True
                self.set('status', '蓝牙已连接')
                await self.session(link, revision)
        finally:
            self.connected = False
            await link.close()

    async def connect_usb(self, port, revision):
        self.set('status', f'正在连接 {port}…')
        with open_port(port) as dev:
            link = Link(dev, self)
            link.connect()
            try:
                paired = link.bind()
            except (OSError, ValueError):
                paired = False
            if self.active(revision):
                self.connected = True
                self.set('status', f'{port}   ·   USB 已连接' if paired else 'USB 已连接，蓝牙未绑定')
                await self.session(link, revision)

    async def manage_connections(self):
        usb_retry = 0
        while not self.stop.is_set():
            self.reconnect.clear()
            revision, preference = self.revision, self.transport
            using_usb = False
            retry = 1.6
            try:
                if preference != 'ble' and (preference == 'usb' or time.monotonic() >= usb_retry):
                    try:
                        port = choose_port(self.port)
                    except ConnectionError:
                        if preference == 'usb':
                            raise
                    else:
                        using_usb = True
                        self.busy_port = port
                        await self.connect_usb(port, revision)
                if not using_usb and self.active(revision):
                    await self.connect_ble(revision)
                retry = 0
            except Exception as exc:
                # Never echo raw WinRT errors or provisioning responses to the UI.
                if self.active(revision):
                    if using_usb and preference == 'auto':
                        usb_retry = time.monotonic() + 5
                        retry = .3
                    if isinstance(exc, ConnectionError):
                        notice = str(exc)
                    elif isinstance(exc, ImportError):
                        notice = '请安装蓝牙组件或使用 USB'
                    elif using_usb or preference == 'usb':
                        notice = '串口不可用，正在重试…'
                    else:
                        notice = '蓝牙不可用，请检查后重试'
                    self.set('status', notice)
            finally:
                self.connected = False
                self.finish_upload()
                self.set('device', {})
                self.set('signal', None)
                while not self.cmd.empty():
                    self.cmd.get_nowait()
            while self.active(revision) and retry > 0:
                await asyncio.sleep(.1)
                retry -= .1
            if self.reconnect.is_set():
                usb_retry = 0

    async def session(self, link, revision):
        last_weather = None
        info = weather_due = audio_due = sync_due = 0
        probe_due = time.monotonic() + 2
        has_signal = False
        last_reply = time.monotonic()
        while self.active(revision):
            now = time.monotonic()
            if link.wireless and self.transport == 'auto' and now >= probe_due and not self.upload:
                probe_due = now + 2
                try:
                    candidate = choose_port(self.port)
                except ConnectionError:
                    self.busy_port = None
                else:
                    # A busy serial port should not repeatedly break a healthy BLE session.
                    if candidate != self.busy_port:
                        return
            if now >= sync_due:
                await link.send(sync_packet())
                sync_due = now + 2
            weather_data = self.weather_data
            if now >= weather_due or last_weather != weather_data:
                label, packet = weather_data
                if last_weather is None or last_weather[0] != label:
                    await link.send(city_packet(label))
                await link.send(packet)
                if last_weather != weather_data:
                    info = 0
                last_weather = weather_data
                weather_due = now + 60
            while not self.cmd.empty() and self.active(revision):
                await link.send(self.cmd.get_nowait())
                info = 0
            job = self.upload
            if job:
                command = job.command(time.monotonic())
                if command:
                    await link.send(command)
                if job.result:
                    self.finish_upload()
                    info = 0
            streaming = self.device_music and self.music.requested.is_set()
            if streaming:
                sample = self.music.latest
                if sample and now - sample[0] < .3:
                    levels = sample[1]
                    active = any(levels)
                    if now >= audio_due or active != has_signal:
                        await link.send('BANDS ' + bytes(levels).hex())
                        has_signal = active
                        interval = .046 if link.wireless else .032
                        audio_due = now + (interval if active else .22)
            else:
                audio_due = 0
                has_signal = False
            if now >= info:
                await link.send('INFO')
                info = now + (1 if self.focus_running else 3)
            message = await link.read(.012 if streaming else .05)
            if link.wireless:
                message = parse_message(self, message)
            if message == HANDSHAKE:
                # Boot notification on a CDC port that survived a board reset.
                self.finish_upload()
                self.device_music = False
                info = sync_due = weather_due = 0
                last_weather = None
                last_reply = now
            elif message.startswith('STATE '):
                last_reply = now
                if self.focus_running:
                    info = min(info, now + 1)
            elif message.startswith('PHOTO '):
                last_reply = now
                if job:
                    progress = job.receive(message)
                    if progress:
                        self.set('upload', progress)
                    if job.result:
                        self.finish_upload()
                        info = 0
                elif message == 'PHOTO ERROR':
                    self.set('upload', (-1, '小屏正在接收图片，请稍后重试'))
            elif now - last_reply > 10:
                raise ConnectionError('小屏没有响应，正在重连…')


if __name__ == '__main__':
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Mochi.Desktop')
    from ui import run_ui
    parser = argparse.ArgumentParser(description='Mochi 桌面助手 · USB 和蓝牙')
    parser.add_argument('--port', help='手动指定串口，例如 COM9')
    hub = Hub(parser.parse_args().port)
    try:
        run_ui(hub)
    finally:
        hub.stop.set()
        if hub.music_thread.is_alive():
            hub.music_thread.join(1)
        if hub.bridge.is_alive():
            hub.bridge.join(2)
