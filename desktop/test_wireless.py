"""Offline protocol checks. Only synthetic data, an in-memory BLE peer and temp files."""
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import wireless


ADDRESS = '02:00:00:00:AB:CD'
KEY = bytes(range(32))
SALT = bytes(range(16))
BIND_REPLY = f'BOUND {ADDRESS.lower()} {KEY.hex()}'


def peer_cipher():
    # Derive the simulated panel's per-connection key independently of Channel.
    mac = hmac.HMAC(KEY, hashes.SHA256())
    mac.update(SALT)
    return AESGCM(mac.finalize())


def notification(payload, counter=1, size=19):
    """Frame a response as the ESP32 does in Radio::send."""
    iv = struct.pack('<QI', 1, counter)
    data = struct.pack('<I', counter) + peer_cipher().encrypt(iv, payload, None)
    blocks = [bytes([i // size]) + data[i:i+size] for i in range(0, len(data), size)]
    blocks[-1] = bytes([blocks[-1][0] | 128]) + blocks[-1][1:]
    return blocks


def panel_read(blocks, counter):
    wire = b''.join(block[1:] for block in blocks)
    seq, = struct.unpack('<I', wire[:4])
    if seq != counter:
        raise AssertionError(f'Expected message {counter}, received {seq}')
    return peer_cipher().decrypt(struct.pack('<QI', 0, seq), wire[4:], None).decode('ascii')


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.channel = wireless.Channel(KEY, SALT)

    def test_desktop_commands_sent_as_ordered_gatt_writes(self):
        counter = 0
        for size in (19, 60, 243):
            for text in ('HELLO', 'FACE 5', 'A' * (2 * size - 20), 'CITY ' + 'df' * 400, 'X' * 832):
                with self.subTest(size=size, length=len(text)):
                    counter += 1
                    parts = list(self.channel.encode(text, size))
                    self.assertEqual(len(parts), (len(text)+20+size-1)//size)
                    for i, block in enumerate(parts):
                        final = i == len(parts)-1
                        self.assertEqual(block[0], i | (128 if final else 0))
                        self.assertIn(len(block), range(2, size+2))
                        if not final:
                            self.assertEqual(len(block), size+1)
                    self.assertEqual(panel_read(parts, counter), text)

    def test_small_and_large_panel_notifications(self):
        cases = ((19, 18), (243, 7), (243, 223), (243, 224), (19, 450), (19, 640), (243, 640))
        for counter, (size, length) in enumerate(cases, start=1):
            with self.subTest(size=size, length=length):
                payload = b'STATE ' + b's'*(length-6)
                parts = notification(payload, counter, size)
                for part in parts[:-1]:
                    self.assertIsNone(self.channel.feed(bytearray(part)))
                self.assertEqual(self.channel.feed(bytearray(parts[-1])), payload.decode())

    def test_bad_parameters(self):
        for key, salt in ((KEY[:-1], SALT), (KEY, SALT+b'!'), (KEY, b'')):
            with self.assertRaises(ConnectionError):
                wireless.Channel(key, salt)
        for text, size in (('', 19), ('X'*833, 243), ('INFO', 18), ('INFO', 244)):
            with self.assertRaises(ValueError):
                list(self.channel.encode(text, size))

    def test_interrupted_out_of_order_and_invalid_blocks_are_discarded(self):
        parts = notification(b'STATE '+b'X'*60)
        for sequence in (parts[1:], parts[:1] + parts[2:], parts[:2] + parts[1:],
                         parts[:-1], notification(b'A'*641), [b'', b'\x80', b'\x80'+bytes(244)]):
            for block in sequence:
                self.assertIsNone(self.channel.feed(block))
        self.assertEqual(self.channel.received, 0)
        response, = notification(b'MOCHI 4', 2, 243)
        self.assertEqual(self.channel.feed(response), 'MOCHI 4')

    def test_only_valid_new_responses_are_delivered(self):
        first, = notification(b'MOCHI 4', 1, 243)
        second, = notification(b'STATE {}', 2, 243)
        self.assertIsNone(self.channel.feed(first[:-1]))
        self.assertIsNone(self.channel.feed(second[:-1]+bytes([second[-1]^1])))
        self.assertEqual(self.channel.received, 0)
        self.assertEqual(self.channel.feed(second), 'STATE {}')
        self.assertIsNone(self.channel.feed(second))
        self.assertIsNone(self.channel.feed(first))
        self.assertIsNone(self.channel.feed(notification(b'\xff', 3, 243)[0]))
        self.assertEqual(self.channel.feed(notification(b'OK', 4, 243)[0]), 'OK')


class BindingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'test' / 'radio.dat'
        binding = patch.object(wireless, 'BINDING', self.path)
        binding.start()
        self.addCleanup(binding.stop)
        # Never call the user's DPAPI. This mock only models save/read boundaries.
        def protect(data, save):
            if save:
                return b'test:' + data
            if not data.startswith(b'test:'):
                raise OSError
            return data[5:]
        protector = patch.object(wireless, '_protect', side_effect=protect)
        self.protect = protector.start()
        self.addCleanup(protector.stop)

    def test_first_usb_binding_then_unchanged_binding(self):
        self.assertIsNone(wireless.load_binding())
        wireless.remember(BIND_REPLY)
        self.protect.assert_called_once_with(ADDRESS.encode()+KEY, True)
        self.assertEqual(wireless.load_binding(), (ADDRESS, KEY))
        with patch.object(wireless.os, 'replace') as replace:
            wireless.remember(BIND_REPLY)
            replace.assert_not_called()

    def test_invalid_reply_does_not_replace_binding(self):
        wireless.remember(BIND_REPLY)
        for bad in ('NO BLE', BIND_REPLY[:-2], BIND_REPLY+' 1', BIND_REPLY[:-1]+'z',
                    BIND_REPLY.replace(':', '-'), BIND_REPLY.replace('BOUND', 'OTHER')):
            with self.assertRaises(ValueError):
                wireless.remember(bad)
        self.assertEqual(wireless.load_binding(), (ADDRESS, KEY))

    def test_unreadable_or_incomplete_storage_is_ignored(self):
        self.path.parent.mkdir()
        for bad in (b'damaged', b'test:', b'test:'+bytes(49), b'test:'+b'\xff'*49):
            self.path.write_bytes(bad)
            self.assertIsNone(wireless.load_binding())

    def test_failed_save_preserves_old_file_and_cleans_temp_file(self):
        wireless.remember(BIND_REPLY)
        other = f'BOUND {ADDRESS} {bytes(reversed(KEY)).hex()}'
        with patch.object(wireless.os, 'replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                wireless.remember(other)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(wireless.load_binding(), (ADDRESS, KEY))
        wireless.remember(other)
        self.assertEqual(wireless.load_binding(), (ADDRESS, bytes(reversed(KEY))))


class LinkTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hub = Mock()
        self.link = wireless.BleLink(self.hub)
        self.device = SimpleNamespace(address=ADDRESS.lower())
        self.scanner = AsyncMock()
        self.scanner.find_device_by_filter.return_value = self.device
        self.client = AsyncMock(mtu_size=247, is_connected=True)
        self.client.read_gatt_char.return_value = bytearray(SALT)
        self.factory = Mock(return_value=self.client)
        module = SimpleNamespace(BleakScanner=self.scanner, BleakClient=self.factory)
        modules = patch.dict(sys.modules, {'bleak': module})
        modules.start()
        self.addCleanup(modules.stop)
        binding = patch.object(wireless, 'load_binding', return_value=(ADDRESS, KEY))
        self.binding = binding.start()
        self.addCleanup(binding.stop)

    async def test_scanner_filter_and_notifications(self):
        await self.link.open()
        scan = self.scanner.find_device_by_filter.call_args
        self.assertEqual(scan.kwargs['service_uuids'], [wireless.SERVICE])
        match = scan.args[0]
        adv = SimpleNamespace(service_uuids=[wireless.SERVICE], rssi=-68)
        self.assertFalse(match(SimpleNamespace(address='02:00:00:00:00:01'), adv))
        self.assertFalse(match(self.device, SimpleNamespace(service_uuids=[])))
        self.assertTrue(match(self.device, adv))
        self.hub.set.assert_any_call('signal', -68)
        self.client.start_notify.assert_awaited_once_with(wireless.TX, self.link.on_message)
        self.client.read_gatt_char.assert_awaited_once_with(wireless.SALT, use_cached=False)
        for i, value in enumerate((b'MOCHI 4', b'STATE {"mode":"face","face":5}'), start=1):
            for part in notification(value, i):
                self.link.on_message(None, part)
        self.assertEqual(await self.link.read(.05), 'MOCHI 4')
        self.assertEqual(await self.link.read(.05), 'STATE {"mode":"face","face":5}')
        self.assertEqual(await self.link.read(.001), '')
        await self.link.close()
        self.client.stop_notify.assert_awaited_once_with(wireless.TX)
        self.client.disconnect.assert_awaited_once()
        self.assertIsNone(self.link.channel)

    async def test_notification_queue_is_bounded_and_ordered(self):
        await self.link.open()
        capacity = self.link.inbox.maxsize
        self.assertGreater(capacity, 0)
        for i in range(capacity + 2):
            block, = notification(f'STATE {i}'.encode(), i + 1, 243)
            self.link.on_message(None, block)
        self.assertTrue(self.link.inbox.full())
        for i in range(capacity):
            self.assertEqual(await self.link.read(.05), f'STATE {i}')
        self.assertTrue(self.link.inbox.empty())
        await self.link.close()

    async def test_writes_use_negotiated_size_and_response_mode(self):
        for mtu, size in ((23, 19), (100, 96), (512, 243)):
            self.client.mtu_size = mtu
            await self.link.open()
            self.assertEqual(self.link.size, size)
            for i, text in enumerate(('CITY '+'a5'*400, 'FACE 3', 'BANDS '+'01'*16), start=1):
                write = self.client.write_gatt_char
                write.reset_mock()
                await self.link.send(text)
                blocks = [c.args[1] for c in write.await_args_list]
                self.assertTrue(all(len(block) <= size+1 for block in blocks))
                self.assertEqual(write.await_args_list,
                                 [call(wireless.RX, block, response=(i != 3)) for block in blocks])
                self.assertEqual(panel_read(blocks, i), text)
            await self.link.close()

    async def test_missing_binding_or_device(self):
        self.binding.return_value = None
        with self.assertRaises(ConnectionError):
            await self.link.open()
        self.scanner.find_device_by_filter.assert_not_awaited()
        self.binding.return_value = (ADDRESS, KEY)
        self.scanner.find_device_by_filter.return_value = None
        with self.assertRaises(ConnectionError):
            await self.link.open()
        self.factory.assert_not_called()
        await self.link.close()

    async def test_invalid_session_can_be_closed(self):
        self.client.read_gatt_char.return_value = b''
        with self.assertRaises(ConnectionError):
            await self.link.open()
        self.link.on_message(None, b'not ready')
        self.assertTrue(self.link.inbox.empty())
        self.client.stop_notify.side_effect = OSError
        self.client.disconnect.side_effect = OSError
        await self.link.close()
        await self.link.close()
        self.client.disconnect.assert_awaited_once()
        self.assertIsNone(self.link.client)

    async def test_failed_write_and_disconnect(self):
        await self.link.open()
        self.client.write_gatt_char.side_effect = OSError
        with self.assertRaises(OSError):
            await self.link.send('INFO')
        self.client.is_connected = False
        with self.assertRaises(ConnectionError):
            await self.link.read(.01)
        await self.link.close()
        self.client.stop_notify.assert_not_awaited()
        self.client.disconnect.assert_awaited_once()


if __name__ == '__main__':
    unittest.main()
