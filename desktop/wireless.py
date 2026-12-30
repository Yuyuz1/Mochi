"""Manual BLE discovery and selected-device connections for Windows."""
import asyncio
import ctypes
from dataclasses import dataclass
import hmac
import os
from pathlib import Path
import re
import tempfile

SERVICE = '7a2e4a30-6383-47a8-9a8b-090b9c69de22'
RX = '7a2e4a31-6383-47a8-9a8b-090b9c69de22'
TX = '7a2e4a32-6383-47a8-9a8b-090b9c69de22'
SALT = '7a2e4a33-6383-47a8-9a8b-090b9c69de22'
PAIRED_RX = '7a2e4a34-6383-47a8-9a8b-090b9c69de22'
PAIRED_TX = '7a2e4a35-6383-47a8-9a8b-090b9c69de22'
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


@dataclass(frozen=True)
class Device:
    device: object
    address: str
    rssi: int
    name: str = 'Mochi'


async def scan(timeout=5.0):
    """Return nearby Mochi peripherals without opening or pairing with any of them."""
    from bleak import BleakScanner
    found = await BleakScanner.discover(timeout=timeout, return_adv=True, service_uuids=[SERVICE])
    devices = {}
    for device, adv in found.values():
        if SERVICE in (uuid.lower() for uuid in adv.service_uuids):
            address = device.address.upper()
            devices[address] = Device(device, address, adv.rssi)
    return sorted(devices.values(), key=lambda item: (-item.rssi, item.address))


async def pair_windows(address, request_pin):
    # Bleak's WinRT helper only supports CONFIRM_ONLY. Use the Windows
    # PROVIDE_PIN ceremony and complete its deferral on the BLE event loop.
    from winrt.windows.devices.bluetooth import BluetoothLEDevice
    from winrt.windows.devices.enumeration import (
        DeviceInformation, DevicePairingKinds, DevicePairingProtectionLevel, DevicePairingResultStatus)
    device = await BluetoothLEDevice.from_bluetooth_address_async(int(address.replace(':', ''), 16))
    if device is None:
        raise ConnectionError('小屏已离线，请重新搜索')
    loop = asyncio.get_running_loop()
    active = True
    pending = None
    expired = False

    def complete(deferral):
        try:
            deferral.complete()
        except Exception:
            pass  # Windows may already have ended the ceremony.

    def prompt(args, deferral):
        nonlocal pending
        if not active or pending is not None:
            complete(deferral)
            return

        async def provide():
            code = await asyncio.wait_for(request_pin(), 28)
            if active and isinstance(code, str) and re.fullmatch('[0-9]{6}', code):
                args.accept_with_pin(code)

        def respond(task):
            nonlocal expired
            try:
                task.result()
            except asyncio.TimeoutError:
                expired = True
            except (asyncio.CancelledError, Exception):
                pass  # Decline without surfacing credentials or raw WinRT errors.
            finally:
                complete(deferral)

        pending = loop.create_task(provide())
        pending.add_done_callback(respond)

    def requested(_, args):
        if args.pairing_kind != DevicePairingKinds.PROVIDE_PIN:
            return
        deferral = args.get_deferral()
        try:
            loop.call_soon_threadsafe(prompt, args, deferral)
        except RuntimeError:
            complete(deferral)

    try:
        # The BluetoothLEDevice's embedded information may predate a saved bond.
        info = await DeviceInformation.create_from_id_async(device.device_information.id)
        pairing = info.pairing
        if pairing.is_paired:
            return
        custom = pairing.custom
        token = custom.add_pairing_requested(requested)
        try:
            result = await custom.pair_with_protection_level_async(
                DevicePairingKinds.PROVIDE_PIN, DevicePairingProtectionLevel.ENCRYPTION_AND_AUTHENTICATION)
        finally:
            active = False
            try:
                custom.remove_pairing_requested(token)
            finally:
                if pending is not None:
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
        if expired or result.status == DevicePairingResultStatus.AUTHENTICATION_TIMEOUT:
            raise ConnectionError('配对超时，请重新选择小屏')
        if result.status not in (DevicePairingResultStatus.PAIRED, DevicePairingResultStatus.ALREADY_PAIRED):
            raise ConnectionError('配对未完成，请重新选择设备')
    finally:
        device.close()


class PairedChannel:
    """Frame complete messages for the firmware's authenticated GATT characteristics."""
    limit = 640

    def __init__(self):
        self.buffer = bytearray()
        self.index = 0

    def pack(self, text):
        return text.encode('ascii')

    def unpack(self, data):
        return data.decode('ascii')

    def encode(self, text, size):
        if not 19 <= size <= 243 or not 0 < len(text) <= 832:
            raise ValueError('蓝牙数据长度无效')
        wire = self.pack(text)
        for index, start in enumerate(range(0, len(wire), size)):
            flag = 128 if start + size >= len(wire) else 0
            yield bytes([index | flag]) + wire[start:start + size]

    def feed(self, block):
        if not 2 <= len(block) <= 244:
            self.index = -1
            return
        index = block[0] & 127
        if not index:
            self.buffer.clear()
            self.index = 0
        if self.index != index or len(self.buffer) + len(block) - 1 > self.limit:
            self.index = -1
            return
        self.buffer.extend(block[1:])
        self.index += 1
        if block[0] & 128:
            self.index = -1
            try:
                return self.unpack(bytes(self.buffer))
            except UnicodeDecodeError:
                return


class Channel(PairedChannel):
    """Preserve the original USB-bound encrypted command protocol."""
    limit = 660

    def __init__(self, key, salt):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        super().__init__()
        if len(salt) != 16 or len(key) != 32:
            raise ConnectionError('蓝牙会话未就绪')
        self.cipher = AESGCM(hmac.digest(key, salt, 'sha256'))
        self.sent = self.received = 0

    def pack(self, text):
        self.sent += 1
        seq = self.sent.to_bytes(4, 'little')
        return seq + self.cipher.encrypt(bytes(8) + seq, text.encode('ascii'), None)

    def unpack(self, data):
        from cryptography.exceptions import InvalidTag
        seq = data[:4]
        counter = int.from_bytes(seq, 'little')
        if len(data) <= 20 or counter <= self.received:
            return
        try:
            decoded = self.cipher.decrypt(b'\x01' + bytes(7) + seq, data[4:], None)
        except InvalidTag:
            return
        self.received = counter
        return decoded.decode('ascii')


class BleLink:
    wireless = True

    def __init__(self, hub):
        self.hub = hub
        self.client = self.channel = None
        self.rx = self.tx = None
        self.inbox = asyncio.Queue(maxsize=32)

    async def open(self, target):
        from bleak import BleakClient
        if not isinstance(target, Device) or target.device.address.upper() != target.address:
            raise ConnectionError('请先搜索并选择小屏')
        binding = load_binding()
        self.hub.set('signal', target.rssi)
        self.hub.set('status', '正在连接蓝牙…')
        self.client = BleakClient(target.device, timeout=12, winrt={'use_cached_services': False})
        await self.client.connect()
        if binding and binding[0].upper() == target.address:
            self.rx, self.tx = RX, TX
            await self.client.start_notify(self.tx, self.on_message)
            salt = await self.client.read_gatt_char(SALT, use_cached=False)
            self.channel = Channel(binding[1], bytes(salt))
        else:
            if not self.client.services.get_characteristic(PAIRED_RX):
                raise ConnectionError('请升级固件或先用 USB 绑定')
            self.hub.set('status', '正在验证蓝牙设备…')
            try:
                await asyncio.wait_for(self.pair(target.address), 60)
                hello = await asyncio.wait_for(
                    self.client.read_gatt_char(PAIRED_RX, use_cached=False), 10)
            except asyncio.TimeoutError:
                raise ConnectionError('配对超时，请重新选择小屏') from None
            except ConnectionError:
                raise
            except Exception:
                raise ConnectionError('配对失败，请检查系统蓝牙设置') from None
            if hello != b'MOCHI 4':
                raise ConnectionError('小屏版本不匹配，请更新固件')
            self.rx, self.tx = PAIRED_RX, PAIRED_TX
            self.channel = PairedChannel()
            await self.client.start_notify(self.tx, self.on_message)
        self.size = min(243, max(19, self.client.mtu_size - 4))

    async def pair(self, address):
        task = asyncio.create_task(pair_windows(address, self.hub.request_pin))
        try:
            while not task.done():
                if not self.client.is_connected:
                    raise ConnectionError('蓝牙已断开，请重新选择小屏')
                await asyncio.wait([task], timeout=.15)
            if task.cancelled():
                raise ConnectionError('配对已取消，请重新选择设备')
            await task
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def on_message(self, _, data):
        if self.channel:
            text = self.channel.feed(data)
            if text and not self.inbox.full():
                self.inbox.put_nowait(text)

    async def send(self, text):
        # Photo blocks already have a device-level acknowledgement. Use ATT
        # responses on small MTUs to avoid overflowing the panel's fragment queue.
        reliable = self.rx == PAIRED_RX or not (text.startswith('BANDS ') or
                                               (text.startswith('PHOTO DATA ') and self.size >= 128))
        for part in self.channel.encode(text, self.size):
            await asyncio.wait_for(self.client.write_gatt_char(self.rx, part, response=reliable), 3)

    async def read(self, timeout=1.8):
        if not self.client.is_connected:
            raise ConnectionError('蓝牙已断开，请重新选择小屏')
        try:
            return await asyncio.wait_for(self.inbox.get(), timeout)
        except asyncio.TimeoutError:
            return ''

    async def close(self):
        if self.client:
            try:
                if self.tx and self.client.is_connected:
                    await asyncio.wait_for(self.client.stop_notify(self.tx), 1.5)
            except Exception:
                pass
            try:
                await asyncio.wait_for(self.client.disconnect(), 3)
            except Exception:
                pass
            self.client = self.channel = None
            self.rx = self.tx = None
            self.inbox = asyncio.Queue(maxsize=32)
