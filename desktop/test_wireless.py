"""Offline protocol checks. Only synthetic data, an in-memory BLE peer and temp files."""
import asyncio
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
        self.target = wireless.Device(self.device, ADDRESS, -68)
        pairing = patch.object(wireless, 'pair_windows', new_callable=AsyncMock)
        self.pair = pairing.start()
        self.addCleanup(pairing.stop)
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

    async def test_discovery_only_lists_mochi_devices_in_signal_order(self):
        other = SimpleNamespace(address='02:00:00:00:00:01', name='Mochi-0001')
        junk = SimpleNamespace(address='02:00:00:00:00:02', name='Mochi')
        self.scanner.discover.return_value = {
            'alpha': (self.device, SimpleNamespace(service_uuids=[wireless.SERVICE], rssi=-68)),
            'beta': (other, SimpleNamespace(service_uuids=[wireless.SERVICE.upper()], rssi=-54)),
            'gamma': (junk, SimpleNamespace(service_uuids=[], rssi=-12)),
        }
        results = await wireless.scan(3)
        self.scanner.discover.assert_awaited_once_with(
            timeout=3, return_adv=True, service_uuids=[wireless.SERVICE])
        self.assertEqual([d.device for d in results], [other, self.device])
        self.assertEqual([d.name for d in results], ['Mochi', 'Mochi'])
        self.assertEqual(results[1], self.target)
        self.pair.assert_not_awaited()
        self.binding.assert_not_called()
        self.factory.assert_not_called()

    async def test_selected_usb_bound_link_and_notifications(self):
        await self.link.open(self.target)
        self.scanner.discover.assert_not_awaited()
        self.pair.assert_not_awaited()
        self.assertIs(self.factory.call_args.args[0], self.device)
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
        await self.link.open(self.target)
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
            await self.link.open(self.target)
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

    async def test_only_selected_device_with_same_address_can_open(self):
        for bad in (None, ADDRESS, wireless.Device(self.device, '02:00:00:00:12:34', -68)):
            with self.assertRaises(ConnectionError):
                await self.link.open(bad)
        self.scanner.discover.assert_not_awaited()
        self.factory.assert_not_called()
        self.pair.assert_not_awaited()

    async def test_unbound_or_other_address_uses_paired_characteristics(self):
        self.client.services = Mock()
        self.client.read_gatt_char.return_value = bytearray(b'MOCHI 4')
        for binding, mtu in [(None, 23), (('02:00:00:00:12:34', KEY), 247)]:
            self.client.reset_mock()
            self.pair.reset_mock()
            self.client.mtu_size = mtu
            self.binding.return_value = binding
            await self.link.open(self.target)
            self.pair.assert_awaited_once_with(ADDRESS, self.hub.request_pin)
            self.client.read_gatt_char.assert_awaited_once_with(wireless.PAIRED_RX, use_cached=False)
            self.client.start_notify.assert_awaited_once_with(wireless.PAIRED_TX, self.link.on_message)
            for command in ('HELLO', 'PHOTO DATA ' + '12'*300, 'BANDS ' + 'ff'*16):
                self.client.write_gatt_char.reset_mock()
                await self.link.send(command)
                writes = self.client.write_gatt_char.await_args_list
                blocks = [c.args[1] for c in writes]
                self.assertEqual(b''.join(b[1:] for b in blocks), command.encode('ascii'))
                for i, block in enumerate(blocks):
                    self.assertLessEqual(len(block), min(244, mtu - 3))
                    self.assertEqual(block[0], i | (128 if i == len(blocks)-1 else 0))
                    self.assertEqual(writes[i], call(wireless.PAIRED_RX, block, response=True))
            for block in (b'\x81stale', b'\x00partial', b'\x82gap', b'\x80\xff', b'\x00MOCHI', b'\x81 4'):
                self.link.on_message(None, block)
            self.assertEqual(await self.link.read(.05), 'MOCHI 4')
            self.assertTrue(self.link.inbox.empty())
            await self.link.close()
            self.client.stop_notify.assert_awaited_once_with(wireless.PAIRED_TX)
        self.scanner.discover.assert_not_awaited()

    async def test_old_firmware_declined_pair_or_incorrect_reply_never_writes(self):
        self.binding.return_value = None
        self.client.services = Mock()
        for char, error, hello in [(None, None, b''), (True, TimeoutError, b''),
                                   (True, PermissionError, b''), (True, None, b'MOCHI 3')]:
            self.client.services.get_characteristic.return_value = char
            self.pair.side_effect = error
            self.client.read_gatt_char.return_value = hello
            with self.assertRaises(ConnectionError):
                await self.link.open(self.target)
            self.client.write_gatt_char.assert_not_awaited()
            self.client.start_notify.assert_not_awaited()
            await self.link.close()
        self.assertEqual(self.pair.await_count, 3)

    async def test_disconnect_cancels_pending_pairing(self):
        self.binding.return_value = None
        self.client.services = Mock()
        started = asyncio.Event()
        cancelled = asyncio.Event()
        async def wait(*args):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        self.pair.side_effect = wait
        attempt = asyncio.create_task(self.link.open(self.target))
        await asyncio.wait_for(started.wait(), 1)
        self.client.is_connected = False
        with self.assertRaisesRegex(ConnectionError, '断开'):
            await asyncio.wait_for(attempt, 1)
        self.assertTrue(cancelled.is_set())
        self.client.start_notify.assert_not_awaited()
        await self.link.close()

    async def test_invalid_session_can_be_closed(self):
        self.client.read_gatt_char.return_value = b''
        with self.assertRaises(ConnectionError):
            await self.link.open(self.target)
        self.link.on_message(None, b'not ready')
        self.assertTrue(self.link.inbox.empty())
        self.client.stop_notify.side_effect = OSError
        self.client.disconnect.side_effect = OSError
        await self.link.close()
        await self.link.close()
        self.client.disconnect.assert_awaited_once()
        self.assertIsNone(self.link.client)

    async def test_failed_write_and_disconnect(self):
        await self.link.open(self.target)
        self.client.write_gatt_char.side_effect = OSError
        with self.assertRaises(OSError):
            await self.link.send('INFO')
        self.client.is_connected = False
        with self.assertRaises(ConnectionError):
            await self.link.read(.01)
        await self.link.close()
        self.client.stop_notify.assert_not_awaited()
        self.client.disconnect.assert_awaited_once()


class WindowsPairingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.completed = asyncio.Event()
        self.deferral = Mock()
        self.deferral.complete.side_effect = self.completed.set
        self.args = Mock(pairing_kind=4)
        self.args.get_deferral.return_value = self.deferral
        self.custom = Mock()
        self.custom.add_pairing_requested.return_value = 42
        self.custom.pair_with_protection_level_async = AsyncMock(side_effect=self.ceremony)
        self.pairing = SimpleNamespace(is_paired=False, custom=self.custom)
        self.device = SimpleNamespace(device_information=SimpleNamespace(id='panel'), close=Mock())
        self.create = AsyncMock(return_value=self.device)
        self.info = AsyncMock(return_value=SimpleNamespace(pairing=self.pairing))
        self.status = 0
        bt = SimpleNamespace(BluetoothLEDevice=SimpleNamespace(from_bluetooth_address_async=self.create))
        kinds = SimpleNamespace(DevicePairingProtectionLevel=SimpleNamespace(ENCRYPTION_AND_AUTHENTICATION=3),
                                DeviceInformation=SimpleNamespace(create_from_id_async=self.info),
                                DevicePairingKinds=SimpleNamespace(PROVIDE_PIN=4),
                                DevicePairingResultStatus=SimpleNamespace(PAIRED=0, ALREADY_PAIRED=1,
                                                                       AUTHENTICATION_TIMEOUT=3))
        modules = patch.dict(sys.modules, {'winrt.windows.devices.bluetooth': bt,
                                           'winrt.windows.devices.enumeration': kinds})
        modules.start()
        self.addCleanup(modules.stop)

    async def ceremony(self, kind, level):
        handler = self.custom.add_pairing_requested.call_args.args[0]
        # WinRT may invoke the callback on a separate system thread.
        await asyncio.to_thread(handler, None, self.args)
        await asyncio.wait_for(self.completed.wait(), 1)
        return SimpleNamespace(status=self.status)

    def assert_cleanup(self):
        self.deferral.complete.assert_called_once()
        self.custom.remove_pairing_requested.assert_called_once_with(42)
        self.device.close.assert_called_once()

    async def test_provide_pin_accepts_leading_zeros_once(self):
        await wireless.pair_windows(ADDRESS, AsyncMock(return_value='003012'))
        self.create.assert_awaited_once_with(0x02000000ABCD)
        self.info.assert_awaited_once_with('panel')
        self.custom.pair_with_protection_level_async.assert_awaited_once_with(4, 3)
        self.args.accept_with_pin.assert_called_once_with('003012')
        self.assert_cleanup()

    async def test_existing_windows_pairing_skips_prompt(self):
        self.pairing.is_paired = True
        request = AsyncMock()
        await wireless.pair_windows(ADDRESS, request)
        request.assert_not_awaited()
        self.custom.add_pairing_requested.assert_not_called()
        self.device.close.assert_called_once()

    async def test_invalid_or_declined_code_is_not_sent(self):
        for code in ('123', '１２３４５６', None):
            self.custom.reset_mock()
            self.deferral.reset_mock()
            self.device.close.reset_mock()
            self.completed.clear()
            self.status = 2
            with self.assertRaises(ConnectionError):
                await wireless.pair_windows(ADDRESS, AsyncMock(return_value=code))
            self.args.accept_with_pin.assert_not_called()
            self.assert_cleanup()

    async def test_timeout_declines_and_closes_deferral(self):
        self.status = 2
        with self.assertRaisesRegex(ConnectionError, '超时'):
            await wireless.pair_windows(ADDRESS, AsyncMock(side_effect=asyncio.TimeoutError()))
        self.args.accept_with_pin.assert_not_called()
        self.assert_cleanup()

    async def test_cancel_while_typing_releases_deferral_once(self):
        typing = asyncio.Event()
        async def wait():
            typing.set()
            await asyncio.Event().wait()
        task = asyncio.create_task(wireless.pair_windows(ADDRESS, wait))
        await asyncio.wait_for(typing.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.args.accept_with_pin.assert_not_called()
        self.assert_cleanup()

    async def test_os_timeout_cancels_prompt(self):
        typing = asyncio.Event()
        stopped = asyncio.Event()
        async def wait():
            typing.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()
        async def timeout(*args):
            self.custom.add_pairing_requested.call_args.args[0](None, self.args)
            await asyncio.wait_for(typing.wait(), 1)
            return SimpleNamespace(status=3)
        self.custom.pair_with_protection_level_async.side_effect = timeout
        with self.assertRaisesRegex(ConnectionError, '超时'):
            await wireless.pair_windows(ADDRESS, wait)
        self.assertTrue(stopped.is_set())
        self.args.accept_with_pin.assert_not_called()
        self.assert_cleanup()


if __name__ == '__main__':
    unittest.main()
