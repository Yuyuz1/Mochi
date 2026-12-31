"""Offline bridge tests. All devices, playback, position requests and settings are isolated."""
import asyncio
from contextlib import nullcontext
import json
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import time
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

import mochi
import music
import sources


WEB = run_path(str(Path(__file__).resolve().parents[1] / 'tools' / 'preview.py'))


def state(**changes):
    data = dict(version=4, mode='face', home='clock', face=0, brightness=70, bands=16,
                online=True, usb=True, ble=False, bt=True, photo=False, photoId='',
                focus=dict(phase='work', status='idle', left=1500, rounds=0, times=[25,5,15]))
    data.update(changes)
    return 'STATE ' + json.dumps(data)


class FakeDevice:
    def __init__(self, *lines):
        self.lines = list(lines)
        self.output = []
        self.timeout = .05

    def read_until(self, *args):
        return self.lines.pop(0) if self.lines else b''

    def write(self, data):
        self.output.append(data)
        return len(data)


class SessionLink:
    """A read advances the scripted peer by one step. Stop after the last reply."""
    def __init__(self, hub, replies=(), wireless=False):
        self.hub, self.replies = hub, iter(replies)
        self.wireless = wireless
        self.output, self.timeouts = [], []

    async def send(self, command):
        self.output.append(command)

    async def read(self, timeout):
        self.timeouts.append(timeout)
        try:
            text = next(self.replies)
        except StopIteration:
            self.hub.stop.set()
            return ''
        return text if self.wireless else mochi.parse_message(self.hub, text)


class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for module, attr, value in (
                (mochi, 'LOCAL', Path(tmp.name) / 'settings.json'),
                (mochi.wireless, 'BINDING', Path(tmp.name) / 'radio.dat')):
            change = patch.object(module, attr, value)
            change.start()
            self.addCleanup(change.stop)
        # If an unmocked I/O path is introduced it must fail before touching the host.
        for module, attr in ((mochi.serial, 'Serial'), (mochi.list_ports, 'comports'),
                             (mochi.wireless, 'BleLink'), (mochi.wireless, 'remember'), (mochi.wireless, 'scan'),
                             (sources, 'urlopen'), (sources.subprocess, 'check_output'),
                             (music, 'OutputMeter')):
            guard = patch.object(module, attr, side_effect=AssertionError(f'Unexpected I/O: {attr}'))
            guard.start()
            self.addCleanup(guard.stop)

    def test_select(self):
        esp = NS(vid=0x303a, pid=0x1001, device='COM7')
        bt = NS(vid=None, pid=None, device='COM5')
        with patch.object(mochi.list_ports, 'comports', return_value=[esp, bt]):
            self.assertEqual(mochi.choose_port(), 'COM7')
        for devices in ([bt], [esp, esp]):
            with patch.object(mochi.list_ports, 'comports', return_value=devices):
                with self.assertRaises(ConnectionError):
                    mochi.choose_port()
                self.assertEqual(mochi.choose_port('COM4'), 'COM4')
        with patch.object(mochi.serial, 'Serial', return_value=Mock()) as factory:
            dev = mochi.open_port('COM7')
            self.assertIsNone(factory.call_args.kwargs['port'])
            self.assertFalse(dev.dtr or dev.rts)
            dev.open.assert_called_once()

    def test_packet(self):
        with patch.object(sources, 'utc_offset', return_value=480), patch.object(time, 'time', return_value=1800000000):
            self.assertEqual(mochi.sync_packet(), 'SYNC 1800000000 480')
        self.assertEqual(mochi.HANDSHAKE, 'MOCHI 4')
        self.assertEqual(set(mochi.MODES), {'face', 'clock', 'music', 'focus', 'photo'})
        self.assertEqual(set(mochi.HOME_MODES), {'face', 'clock', 'photo'})

    def test_manual_face_and_startup_options(self):
        settings = WEB['settings']
        self.assertEqual(WEB['HOME_MODES'], set(mochi.HOME_MODES))
        self.assertEqual(WEB['MODES'], set(mochi.MODES))
        for mood in range(6):
            self.assertEqual(settings({'face': str(mood)}), {'mode': 'face', 'face': mood})
            self.assertEqual(settings({'face': str(mood), 'mode': 'face', 'home': 'face'}),
                             {'mode': 'face', 'face': mood, 'home': 'face'})
        for bad in ('', '-1', '6', '05', '0.5', '+2', ' 1', '1 '):
            with self.assertRaises(ValueError):
                settings({'face': bad})
        for values in ({'mode': 'clock', 'face': '1'}, {'mode': 'music', 'face': '0'},
                       {'mode': 'music', 'home': 'music'}, {'home': 'focus'}, {'home': 'invalid'}):
            with self.assertRaises(ValueError):
                settings(values)
        self.assertEqual(settings({'mode': 'music', 'home': 'clock'}), {'mode': 'music', 'home': 'clock'})
        self.assertEqual(settings({'mode': 'focus', 'home': 'photo'}), {'mode': 'focus', 'home': 'photo'})
        html = WEB['controller']().decode()
        for mode in mochi.MODES:
            self.assertIn(f'data-mode="{mode}"', html)
        options = html.split('<select id="home"')[1].split('</select>')[0]
        self.assertEqual(options.count('<option '), 3)
        for home in mochi.HOME_MODES:
            self.assertIn(f'value="{home}"', options)
        self.assertNotIn('value="music"', options)
        self.assertNotIn('value="focus"', options)

    def test_legacy_timer_home_keeps_live_mode_until_user_selects_home(self):
        hub = mochi.Hub(None)
        for home, expected in [('focus', None), ('photo', 'photo')]:
            msg = state(mode='focus', home=home)
            self.assertEqual(mochi.parse_message(hub, msg), msg)
            key, panel = hub.notices.get_nowait()
            self.assertEqual((key, panel['mode'], panel['home']), ('device', 'focus', expected))
        self.assertTrue(hub.cmd.empty())

    def test_state_validation(self):
        hub = mochi.Hub(None)
        for bad in (-1, 6, True, False, 1.0, '3', None, {}, []):
            self.assertEqual(mochi.parse_message(hub, state(face=bad)), '')
        for msg in ('STATE {bad}', 'STATE []', 'STATE {}', state(mode='invalid'), state(home='music'),
                    'STATE {"mode":"face","home":"clock"}'):
            self.assertEqual(mochi.parse_message(hub, msg), '')
        self.assertTrue(hub.notices.empty())
        for mood in range(6):
            msg = state(face=mood, home='face')
            self.assertEqual(mochi.parse_message(hub, msg), msg)
            self.assertEqual(hub.notices.get_nowait(), ('device', json.loads(msg[6:])))

    async def test_link(self):
        hub = mochi.Hub(None)
        msg = state(face=5)
        dev = FakeDevice(b'MOC', b'HI 4\n', b'STATE {bad}\n', b'STATE {"mode":"unknown"}\n',
                         msg[:8].encode(), msg[8:].encode() + b'\n')
        link = mochi.Link(dev, hub)
        link.connect()
        self.assertEqual(dev.output, [b'HELLO\n'])
        for _ in range(3):
            self.assertEqual(await link.read(.012), '')
        self.assertEqual(dev.timeout, .012)
        self.assertEqual(await link.read(.05), msg)
        self.assertEqual(hub.notices.get_nowait(), ('device', json.loads(msg[6:])))
        self.assertTrue(hub.notices.empty())
        await link.send('FACE 3')
        self.assertEqual(dev.output[-1], b'FACE 3\n')
        dev.write = Mock(return_value=0)
        with self.assertRaises(ConnectionError):
            await link.send('INFO')

    def test_mismatched_firmware(self):
        for reply in (b'MOCHI 1\n', b'MOCHI 2\n', b'MOCHI 3\n'):
            dev = FakeDevice(reply)
            with self.assertRaises(ConnectionError):
                mochi.Link(dev, mochi.Hub(None)).connect()
            self.assertEqual(dev.output, [b'HELLO\n'])

    def test_preference_and_manual_retry(self):
        mochi.LOCAL.write_text('{"city":"上海","location":"windows","other":9}', encoding='utf-8')
        hub = mochi.Hub(None)
        self.assertEqual(hub.transport, 'usb')
        for value in ('ble', 'usb', 'ble'):
            old_revision = hub.revision
            hub.set_transport(value)
            self.assertEqual(hub.transport, value)
            self.assertFalse(hub.active(old_revision))
            self.assertEqual(mochi.Hub(None).transport, value)
        saved = json.loads(mochi.LOCAL.read_text('utf-8'))
        self.assertEqual(saved, dict(city='上海', location='windows', other=9, transport='ble'))
        self.assertEqual(mochi.Hub('COM7').transport, 'usb')
        revision = hub.revision
        for invalid in ('auto', 'invalid'):
            hub.set_transport(invalid)
        hub.retry_connection()
        self.assertEqual((hub.revision, hub.transport), (revision, 'ble'))
        self.assertEqual(json.loads(mochi.LOCAL.read_text('utf-8')), saved)

    def test_legacy_auto_setting_migrates_in_memory_only(self):
        raw = '{"transport":"auto","city":"上海"}'
        mochi.LOCAL.write_text(raw, encoding='utf-8')
        hub = mochi.Hub(None)
        self.assertEqual(hub.transport, 'usb')
        self.assertEqual(mochi.LOCAL.read_text('utf-8'), raw)
        hub.search_ble()
        hub.select_ble(object())
        self.assertEqual(hub.revision, 0)

    def test_preference_save_failure_is_temporary(self):
        hub = mochi.Hub(None)
        with patch.object(mochi, 'save_config', side_effect=PermissionError):
            hub.set_transport('ble')
        self.assertEqual(hub.transport, 'ble')
        self.assertEqual(hub.notices.get_nowait()[0], 'status')
        self.assertEqual(mochi.Hub(None).transport, 'usb')

    async def test_usb_binding_is_optional(self):
        for response, error, expected in [(b'BOUND test\n', None, True), (b'NO BLE\n', None, False),
                                          (b'BOUND test\n', ValueError('mock'), False)]:
            hub = mochi.Hub(None)
            dev = FakeDevice(b'MOCHI 4\n', response)
            with patch.object(mochi, 'open_port', return_value=nullcontext(dev)), \
                    patch.object(mochi.wireless, 'remember', side_effect=error) as save, \
                    patch.object(hub, 'session', new_callable=AsyncMock) as session:
                await hub.connect_usb('COM7', hub.revision)
            self.assertEqual(dev.output, [b'HELLO\n', b'BIND\n'])
            self.assertEqual(save.called, response.startswith(b'BOUND'))
            session.assert_awaited_once()
            self.assertFalse(session.await_args.args[0].wireless)
            status = dict(hub.notices.queue)['status']
            self.assertIn('USB 已连接', status)
            self.assertEqual('未绑定' not in status, expected)
            self.assertNotIn('BOUND', status)

    async def test_bluetooth_handshake_retry_and_cleanup(self):
        for valid in (False, True):
            hub = mochi.Hub(None)
            target = object()
            link = AsyncMock()
            link.read.side_effect = ['', 'MOCHI 4' if valid else '']
            with patch.object(mochi.wireless, 'BleLink', return_value=link), \
                    patch.object(hub, 'session', new_callable=AsyncMock) as session:
                if valid:
                    await hub.connect_ble(hub.revision, target)
                    session.assert_awaited_once_with(link, hub.revision)
                    self.assertEqual(dict(hub.notices.queue)['status'], '蓝牙已连接')
                else:
                    with self.assertRaises(ConnectionError):
                        await hub.connect_ble(hub.revision, target)
                    session.assert_not_awaited()
            link.open.assert_awaited_once_with(target)
            self.assertEqual(link.send.await_args_list, [call('HELLO'), call('HELLO')])
            link.close.assert_awaited_once()
            self.assertFalse(hub.connected)

    async def test_usb_always_retries_only_usb(self):
        hub = mochi.Hub(None)
        hub.cmd.put('FACE 4')
        attempts = []
        def connect(*args):
            attempts.append(args)
            if len(attempts) == 2:
                hub.stop.set()
            raise OSError('busy')
        with patch.object(mochi, 'choose_port', return_value='COM7'), \
                patch.object(hub, 'connect_usb', side_effect=connect), \
                patch.object(hub, 'connect_ble') as ble, \
                patch.object(asyncio, 'sleep', new_callable=AsyncMock):
            await hub.manage_connections()
        self.assertEqual(attempts, [('COM7', 0), ('COM7', 0)])
        ble.assert_not_awaited()
        mochi.wireless.scan.assert_not_called()
        self.assertTrue(hub.cmd.empty())
        self.assertFalse(hub.connected)

    async def test_ble_waits_for_scan_and_selection_without_retry_or_usb_fallback(self):
        mochi.LOCAL.write_text('{"transport":"ble"}', encoding='utf-8')
        hub = mochi.Hub(None)
        devices = [object(), object()]
        def interrupted(*args):
            raise ConnectionError('蓝牙已断开，请重新选择小屏')
        with patch.object(mochi.wireless, 'scan', new_callable=AsyncMock, return_value=devices) as scan, \
                patch.object(hub, 'connect_ble', side_effect=interrupted) as ble:
            worker = asyncio.create_task(hub.manage_connections())
            try:
                await asyncio.sleep(.15)
                scan.assert_not_awaited()
                ble.assert_not_awaited()
                hub.search_ble()
                await asyncio.sleep(.25)
                scan.assert_awaited_once()
                ble.assert_not_awaited()
                self.assertEqual(dict(hub.notices.queue)['ble_devices'], (hub.revision, devices))
                hub.select_ble(devices[1])
                await asyncio.sleep(.3)
                ble.assert_awaited_once_with(hub.revision, devices[1])
                scan.assert_awaited_once()
                self.assertIn('重新选择', dict(hub.notices.queue)['ble_error'][1])
                self.assertFalse(hub.connected)
                self.assertEqual(hub.transport, 'ble')
                mochi.list_ports.comports.assert_not_called()
            finally:
                hub.stop.set()
                await asyncio.wait_for(worker, 1)

    async def test_cancel_stops_scan_or_pairing_no_stale_results(self):
        for action in ('scan', 'connect'):
            hub = mochi.Hub(None)
            hub.set_transport('ble')
            started, cancelled = asyncio.Event(), asyncio.Event()
            async def operation(*args):
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()
            link = AsyncMock()
            link.open.side_effect = operation
            with patch.object(mochi.wireless, 'scan', side_effect=operation), \
                    patch.object(mochi.wireless, 'BleLink', return_value=link):
                if action == 'scan':
                    hub.search_ble()
                else:
                    hub.select_ble(object())
                worker = asyncio.create_task(hub.manage_connections())
                try:
                    await asyncio.wait_for(started.wait(), 1)
                    hub.disconnect_ble()
                    await asyncio.wait_for(cancelled.wait(), 1)
                finally:
                    hub.stop.set()
                    await asyncio.wait_for(worker, 1)
                self.assertNotIn('ble_devices', dict(hub.notices.queue))
                self.assertNotIn('ble_ready', dict(hub.notices.queue))
                link.send.assert_not_awaited()
                self.assertEqual(link.close.await_count, int(action == 'connect'))

    async def test_pin_is_single_use_and_never_in_config_or_notices(self):
        hub = mochi.Hub(None)
        hub.set_transport('ble')
        hub.event_revision = hub.revision
        task = asyncio.create_task(hub.request_pin())
        await asyncio.sleep(0)
        key, (revision, token) = hub.notices.get_nowait()
        self.assertEqual((key, revision), ('ble_pin', hub.revision))
        for bad in (None, 123456, '01234', '1234567', '００００００', '12abc3'):
            self.assertFalse(hub.submit_pin(token, bad))
        self.assertFalse(hub.submit_pin(object(), '032010'))
        self.assertTrue(await asyncio.to_thread(hub.submit_pin, token, '032010'))
        self.assertFalse(hub.submit_pin(token, '032010'))
        self.assertEqual(await asyncio.wait_for(task, 1), '032010')
        self.assertIsNone(hub.pin_request)
        self.assertEqual(list(hub.notices.queue), [('ble_pin_end', token)])
        self.assertEqual(json.loads(mochi.LOCAL.read_text('utf-8')), {'transport': 'ble'})
        self.assertTrue(hub.cmd.empty())

    async def test_pin_request_expires_when_user_disconnects(self):
        hub = mochi.Hub(None)
        hub.set_transport('ble')
        hub.event_revision = hub.revision
        task = asyncio.create_task(hub.cancellable(hub.request_pin(), hub.revision))
        key, (revision, token) = await asyncio.to_thread(hub.notices.get, True, 1)
        self.assertEqual((key, revision), ('ble_pin', hub.revision))
        hub.disconnect_ble()
        self.assertFalse(hub.submit_pin(token, '001212'))
        await asyncio.wait_for(task, 1)
        self.assertIsNone(hub.pin_request)
        self.assertEqual(list(hub.notices.queue), [('ble_pin_end', token)])
        self.assertIsNone(await hub.request_pin())

    async def test_active_bluetooth_never_probes_usb(self):
        hub = mochi.Hub(None)
        hub.transport = 'ble'
        with patch.object(mochi, 'time', wraps=time) as clock:
            clock.monotonic.return_value = 20.
            def replies():
                for instant in (23., 26., 29.):
                    clock.monotonic.return_value = instant
                    yield state(usb=False, ble=True)
            link = SessionLink(hub, replies(), wireless=True)
            await hub.session(link, hub.revision)
        mochi.list_ports.comports.assert_not_called()
        self.assertTrue(hub.stop.is_set())

    async def test_control_stream_only_for_selected_music_page(self):
        for device, visible, age, expected in [
                ('clock', False, 0, False), ('face', True, 0, False),
                ('music', False, 0, False), ('music', True, 1, False),
                ('music', True, 0, True)]:
            for ble in (False, True):
                with self.subTest(device=device, visible=visible, age=age, ble=ble):
                    hub = mochi.Hub(None)
                    mochi.parse_message(hub, state(mode=device))
                    hub.music_visible(visible)
                    hub.music.latest = (time.monotonic()-age, tuple(range(0, 256, 17)))
                    link = SessionLink(hub, wireless=ble)
                    await hub.session(link, hub.revision)
                    sent = [command for command in link.output if command.startswith('BANDS ')]
                    self.assertEqual(sent, ['BANDS 00112233445566778899aabbccddeeff'] if expected else [])
                    hub.music_visible(False)
                    self.assertEqual(hub.music_levels, music.SILENCE)

    def test_unsupported_band_count_does_not_stream(self):
        hub = mochi.Hub(None)
        for bands in (None, 4, 15, 17):
            mochi.parse_message(hub, state(mode='music', bands=bands))
            self.assertFalse(hub.device_music)
        mochi.parse_message(hub, state(mode='music', bands=16))
        self.assertTrue(hub.device_music)
        hub.set('device', {})
        self.assertFalse(hub.device_music)

    async def test_live_audio_yields_windows_bands_but_keeps_sync(self):
        for ble in (False, True):
            hub = mochi.Hub(None)
            hub.music_visible(True)
            hub.music.latest = (time.monotonic(), (55,) * 16)
            mochi.parse_message(hub, state(mode='music', live='00ab1234'))
            self.assertFalse(hub.device_music)
            link = SessionLink(hub, [state(mode='music', live='')], wireless=ble)
            await hub.session(link, hub.revision)
            self.assertTrue(hub.device_music)
            self.assertTrue(any(c.startswith('SYNC ') for c in link.output))
            self.assertEqual([c for c in link.output if c.startswith('BANDS ')], ['BANDS ' + 16*'37'])
            self.assertGreater(link.output.index('BANDS ' + 16*'37'), link.output.index('INFO'))

    def test_malformed_audio_owner(self):
        hub = mochi.Hub(None)
        for value in (None, 3, True, [], 'a', '12g45678', 'ABCDEF12', '0' * 9):
            self.assertEqual(mochi.parse_message(hub, state(mode='music', live=value)), '')
        self.assertTrue(hub.notices.empty())

    async def test_fast_onset_and_pause(self):
        hub = mochi.Hub(None)
        mochi.parse_message(hub, state(mode='music'))
        hub.music_visible(True)
        self.assertEqual(music.SILENCE, (0,)*16)
        active = music.SILENCE[:-1]+(255,)
        hub.music.latest = (30., music.SILENCE)
        def steps():
            for levels in (music.SILENCE, active, active, music.SILENCE, music.SILENCE):
                hub.music.latest = (30., levels)
                yield ''
        with patch.object(mochi, 'time', wraps=time) as clock:
            clock.monotonic.return_value = 30.
            link = SessionLink(hub, steps())
            await hub.session(link, hub.revision)
        frames = [command for command in link.output if command.startswith('BANDS ')]
        self.assertEqual(frames, ['BANDS '+'00'*16, 'BANDS '+'00'*15+'ff', 'BANDS '+'00'*16])

    async def test_reboot_resends_data(self):
        hub = mochi.Hub(None)
        hub.weather_data = ('上海', 'WEATHER 201 2')
        link = SessionLink(hub, [mochi.HANDSHAKE, state()])
        with patch.object(mochi, 'sync_packet', return_value='SYNC 1800000000 480'):
            await hub.session(link, hub.revision)
        self.assertEqual(link.output, ['SYNC 1800000000 480', mochi.city_packet('上海'), 'WEATHER 201 2', 'INFO']*2)

    async def test_face_command_only_once_and_state_is_received(self):
        for ble in (False, True):
            hub = mochi.Hub(None)
            hub.cmd.put('FACE 5')
            reply = state(face=5, usb=not ble, ble=ble)
            link = SessionLink(hub, [reply, '', ''], wireless=ble)
            await hub.session(link, hub.revision)
            self.assertEqual(len([s for s in link.output if s.startswith('SYNC ')]), 1)
            self.assertEqual(link.output[-2:], ['FACE 5', 'INFO'])
            self.assertEqual(hub.notices.get_nowait(), ('device', json.loads(reply[6:])))
            self.assertFalse(hub.device_music)
            self.assertFalse(hub.music.requested.is_set())

    async def test_disconnected_peer_times_out(self):
        hub = mochi.Hub(None)
        hub.transport = 'ble'
        with patch.object(mochi, 'time', wraps=time) as clock:
            clock.monotonic.return_value = 30.
            def replies():
                clock.monotonic.return_value = 41.
                yield 'STATE {}'
                yield ''
            link = SessionLink(hub, replies(), wireless=True)
            with self.assertRaises(ConnectionError):
                await hub.session(link, hub.revision)
        self.assertTrue(hub.notices.empty())

    async def test_pending_retry_invalidates_old_session(self):
        hub = mochi.Hub(None)
        revision = hub.revision
        hub.retry_connection()
        link = SessionLink(hub)
        await hub.session(link, revision)
        self.assertFalse(link.output)

    async def test_city_before_weather(self):
        hub = mochi.Hub(None)
        hub.weather_data = ('上海', 'WEATHER 125 2')
        link = SessionLink(hub)
        with patch.object(mochi, 'sync_packet', return_value='SYNC 1800000000 480'):
            await hub.session(link, hub.revision)
        self.assertEqual(link.output[1], mochi.city_packet('上海'))
        self.assertTrue(link.output[1].startswith('CITY '))
        self.assertEqual(link.output[2], 'WEATHER 125 2')
        self.assertEqual(sources.city_label('31.12,121.3', '31.12,121.3'), '')

    def test_music_worker_lifecycle(self):
        hub=mochi.Hub(None)
        with patch.object(music, 'OutputMeter') as create:
            meter=create.return_value.__enter__.return_value
            reads=[]
            def read():
                reads.append(True)
                if len(reads) == 2:
                    hub.music_visible(False)
                    hub.stop.set()
                return tuple(range(music.BAND_COUNT))
            meter.read.side_effect=read
            self.assertFalse(hub.music.requested.is_set())
            hub.music_visible(True)
            hub.music_visible(True)
            hub.music.run()
            create.assert_called_once()
            create.return_value.__exit__.assert_called_once()
            self.assertEqual(hub.music_levels,music.SILENCE)
            self.assertEqual(len(reads),2)

    def test_weather(self):
        with patch.object(sources,'get_json',side_effect=[{'results':[{'name':'测试','country':'中国','latitude':31,'longitude':121}]},{'current':{'temperature_2m':-3.7,'weather_code':71}}]):
            self.assertEqual(sources.lookup('测试'),('测试 · 中国',31,121))
            self.assertEqual(sources.weather(31,121),(-37,71))
        self.assertEqual(sources.lookup('31,121'),('31,121',31,121))

    def test_gazetteer(self):
        self.assertEqual(sources.nearest_city(31.26,121.52),('上海',31.222,121.458))
        self.assertEqual(sources.nearest_city(32.05,118.78)[0],'南京')
        self.assertEqual(sources.nearest_city(39.91,116.4)[0],'北京')
        self.assertEqual(sources.nearest_city(48.858,2.35)[0],'Paris')
        with self.assertRaises(sources.LocationError): sources.nearest_city(0,0)
        with self.assertRaises(sources.LocationError): sources.nearest_city(float('nan'),10)

    def test_windows_requires_explicit_selection(self):
        with patch.object(sources.subprocess,'check_output',return_value=b'31.26,121.52\r\n') as sensor, \
                patch.object(sources,'get_json') as network:
            self.assertEqual(sources.locate('windows'),('上海',31.222,121.458))
            sensor.assert_called_once()
            sensor.return_value=b'denied'
            with self.assertRaisesRegex(sources.LocationError,'未授权'): sources.locate('windows')
            sensor.side_effect=sources.subprocess.TimeoutExpired('mock',1)
            with self.assertRaisesRegex(sources.LocationError,'不可用'): sources.locate('windows')
            network.assert_not_called()

    def test_ip_is_separate(self):
        response = {'success':True,'latitude':39.9101,'longitude':116.4002}
        with patch.object(sources,'get_json',return_value=response) as network, \
                patch.object(sources,'windows_position') as sensor:
            self.assertEqual(sources.locate('ip'),('北京',39.907,116.397))
            network.assert_called_once_with('https://ipwho.is/',fields='success,latitude,longitude')
            network.return_value={'success':False}
            with self.assertRaises(sources.LocationError): sources.locate('ip')
            sensor.assert_not_called()

    def test_auto_fallback_and_settings(self):
        with TemporaryDirectory() as tmp, patch.object(mochi,'LOCAL',Path(tmp)/'settings.json'), \
                patch.object(sources,'locate') as find, patch.object(sources,'lookup') as lookup, \
                patch.object(sources,'weather',return_value=(125,2)) as weather:
            mochi.LOCAL.write_text('{"city":"上海","other":9}',encoding='utf-8')
            hub=mochi.Hub(None)
            lookup.return_value=('上海 · 中国',31.2,121.4)
            self.assertEqual(hub.update_weather(),1800)
            find.assert_not_called()
            self.assertEqual(hub.weather_data,('上海','WEATHER 125 2'))
            hub.city('上海','windows')
            find.return_value=('南京',32.062,118.778)
            self.assertEqual(hub.update_weather(),1800)
            weather.assert_called_with(32.062,118.778)
            self.assertEqual(hub.city_label,'南京')
            result = dict(hub.notices.queue)['forecast']
            self.assertEqual((result['name'], result['temp10'], result['code']), ('南京',125,2))
            self.assertEqual(json.loads(mochi.LOCAL.read_text('utf-8')),{'city':'上海','location':'windows','other':9})
            again=mochi.Hub(None)
            self.assertEqual((again.place,again.location),('上海','windows'))
            find.side_effect=sources.LocationError('Windows 未授权定位')
            self.assertEqual(again.update_weather(),300)
            self.assertEqual(again.city_label,'上海')
            self.assertIn('使用备用城市',list(again.notices.queue)[-1][1])
            again.city('','ip')
            again.update_weather()
            self.assertEqual(again.weather_data,('','WEATHER OFF'))
            again.city('')
            self.assertEqual(again.location,'manual')
            self.assertEqual(again.update_weather(),1800)
            self.assertEqual(find.call_count,3)

    def test_canceled_lookup(self):
        with TemporaryDirectory() as tmp, patch.object(mochi,'LOCAL',Path(tmp)/'settings.json'), \
                patch.object(sources,'locate') as find, patch.object(sources,'lookup') as lookup, \
                patch.object(sources,'weather') as weather:
            hub=mochi.Hub(None)
            hub.city('上海','windows')
            def cancel(_):
                hub.city('')
                return ('南京',32,119)
            find.side_effect=cancel
            hub.update_weather()
            lookup.assert_not_called()
            weather.assert_not_called()
            self.assertEqual(hub.forecast,'WEATHER OFF')


if __name__ == '__main__':
    unittest.main()
