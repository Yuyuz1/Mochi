"""Mochi BLE link. Bind over USB and store the radio credential in Windows DPAPI."""
import asyncio
import ctypes
import hmac
import os
from pathlib import Path
import re
import tempfile

SERVICE = '7a2e4a30-6383-47a8-9a8b-090b9c69de22'
RX = '7a2e4a31-6383-47a8-9a8b-090b9c69de22'
TX = '7a2e4a32-6383-47a8-9a8b-090b9c69de22'
SALT = '7a2e4a33-6383-47a8-9a8b-090b9c69de22'
BINDING = Path(os.getenv('LOCALAPPDATA', Path.home())) / 'Mochi' / 'radio.dat'
_ADDRESS = re.compile(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}')


class _Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('data', ctypes.c_void_p)]


def _protect(data, save):
    # Per-user Windows protection. No device credentials in preferences or logs.
    buf = ctypes.create_string_buffer(data)
    src, dst = _Blob(len(data), ctypes.addressof(buf)), _Blob()
    api = ctypes.WinDLL('crypt32', use_last_error=True)
    fn = api.CryptProtectData if save else api.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def load_binding():
    try:
        raw = _protect(BINDING.read_bytes(), False)
        address = raw[:17].decode('ascii')
        if len(raw) == 49 and _ADDRESS.fullmatch(address):
            return address, raw[17:]
    except (OSError, ValueError, AttributeError):
        pass
    return None


def remember(reply):
    parts = reply.split()
    if (len(parts) != 3 or parts[0] != 'BOUND' or not _ADDRESS.fullmatch(parts[1])
            or not re.fullmatch('[0-9a-fA-F]{64}', parts[2])):
        raise ValueError('蓝牙绑定信息无效')
    address, key = parts[1].upper(), bytes.fromhex(parts[2])
    if load_binding() == (address, key):
        return
    sealed = _protect(address.encode('ascii') + key, True)
    BINDING.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=BINDING.parent, delete=False)
    try:
        with tmp:
            tmp.write(sealed)
        os.replace(tmp.name, BINDING)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class Channel:
    """Authenticate complete commands before parsing. ATT fragments may be small."""
    def __init__(self, key, salt):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        if len(salt) != 16 or len(key) != 32:
            raise ConnectionError('蓝牙会话未就绪')
        self.cipher = AESGCM(hmac.digest(key, salt, 'sha256'))
        self.sent = self.received = 0
        self.buffer = bytearray()
        self.index = 0

    def encode(self, text, size):
        if not 19 <= size <= 243 or not 0 < len(text) <= 832:
            raise ValueError('蓝牙数据长度无效')
        self.sent += 1
        seq = self.sent.to_bytes(4, 'little')
        wire = seq + self.cipher.encrypt(bytes(8) + seq, text.encode('ascii'), None)
        for index, start in enumerate(range(0, len(wire), size)):
            flag = 128 if start + size >= len(wire) else 0
            yield bytes([index | flag]) + wire[start:start + size]

    def feed(self, block):
        from cryptography.exceptions import InvalidTag
        if not 2 <= len(block) <= 244:
            return
        index = block[0] & 127
        if not index:
            self.buffer.clear()
            self.index = 0
        if self.index != index or len(self.buffer) + len(block) - 1 > 660:
            self.index = -1
            return
        self.buffer.extend(block[1:])
        self.index += 1
        if block[0] & 128 and len(self.buffer) > 20:
            self.index = -1
            seq = bytes(self.buffer[:4])
            counter = int.from_bytes(seq, 'little')
            if counter <= self.received:
                return
            try:
                decoded = self.cipher.decrypt(b'\x01' + bytes(7) + seq, bytes(self.buffer[4:]), None)
                self.received = counter
                return decoded.decode('ascii')
            except (InvalidTag, UnicodeDecodeError):
                return


class BleLink:
    wireless = True

    def __init__(self, hub):
        self.hub = hub
        self.client = self.channel = None
        self.inbox = asyncio.Queue(maxsize=32)

    async def open(self):
        from bleak import BleakClient, BleakScanner
        binding = load_binding()
        if not binding:
            raise ConnectionError('请先用 USB 连接一次')
        address, key = binding
        self.hub.set('status', '正在搜索 Mochi…')

        def match(device, adv):
            if device.address.upper() == address and SERVICE in adv.service_uuids:
                self.hub.set('signal', adv.rssi)
                return True
            return False

        target = await BleakScanner.find_device_by_filter(match, timeout=4, service_uuids=[SERVICE])
        if not target:
            raise ConnectionError('等待小屏通电或靠近…')
        self.hub.set('status', '正在连接蓝牙…')
        self.client = BleakClient(target, timeout=8, winrt={'use_cached_services': False})
        await self.client.connect()
        await self.client.start_notify(TX, self.on_message)
        salt = await self.client.read_gatt_char(SALT, use_cached=False)
        self.channel = Channel(key, bytes(salt))
        self.size = min(243, max(19, self.client.mtu_size - 4))

    def on_message(self, _, data):
        if self.channel:
            text = self.channel.feed(data)
            if text and not self.inbox.full():
                self.inbox.put_nowait(text)

    async def send(self, text):
        # Photo blocks already have a device-level acknowledgement. Use ATT
        # responses on small MTUs to avoid overflowing the panel's fragment queue.
        reliable = not (text.startswith('BANDS ') or
                        (text.startswith('PHOTO DATA ') and self.size >= 128))
        for part in self.channel.encode(text, self.size):
            await asyncio.wait_for(self.client.write_gatt_char(RX, part, response=reliable), 3)

    async def read(self, timeout):
        if not self.client.is_connected:
            raise ConnectionError('蓝牙已断开，正在重连…')
        try:
            return await asyncio.wait_for(self.inbox.get(), timeout)
        except asyncio.TimeoutError:
            return ''

    async def close(self):
        if self.client:
            try:
                if self.client.is_connected:
                    await asyncio.wait_for(self.client.stop_notify(TX), 1.5)
            except Exception:
                pass
            try:
                await asyncio.wait_for(self.client.disconnect(), 3)
            except Exception:
                pass
            self.client = self.channel = None
