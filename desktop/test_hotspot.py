"""Exercise hotspot setup without USB, Bluetooth, credentials or a running Qt app."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import hotspot
import mochi
from test_mochi import FakeDevice, SessionLink, state


SAMPLE = '!demo#9~'
COMMAND = 'APKEY ' + SAMPLE.encode('ascii').hex()


class IsolatedHub:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        local = patch.object(mochi, 'LOCAL', Path(folder.name) / 'settings.json')
        local.start()
        self.addCleanup(local.stop)

    def connected(self, wireless=False, **values):
        hub = mochi.Hub(None)
        hub.connected = True
        hub.transport = 'ble' if wireless else 'usb'
        hub.event_revision = hub.revision
        mochi.parse_message(hub, state(**values))
        return hub


class HotspotTests(IsolatedHub, unittest.IsolatedAsyncioTestCase):
    def test_validation_and_capability(self):
        for bad in (None, 12345678, '', 'a' * 7, 'b' * 64, SAMPLE + ' ', ' ' + SAMPLE,
                    SAMPLE + '\x7f', SAMPLE + '\n', SAMPLE + '！', '密码12345678', 'one two three'):
            self.assertFalse(hotspot.valid_password(bad))
        for valid in (SAMPLE, 'z' * 63, ''.join(map(chr, range(33, 96))), ''.join(map(chr, range(96, 127)))):
            self.assertTrue(hotspot.valid_password(valid))
        for flag in (None, 1, 'true', 'false'):
            self.assertEqual(mochi.parse_message(mochi.Hub(None), state(apKey=flag)), '')
        for fields in ({}, {'apKey': False}, {'ap': True}):
            self.assertIsNone(self.connected(**fields).change_password(SAMPLE))
        hub = self.connected(ap=False, apKey=True)
        self.assertIsNone(hub.change_password(SAMPLE + ' '))
        self.assertIsNotNone(hub.change_password(SAMPLE))
        self.assertIsNone(hub.change_password(SAMPLE))
        self.assertTrue(hub.cmd.empty())

    async def test_acknowledgements_and_non_disclosure_on_both_transports(self):
        for wireless in (False, True):
            for reply, result in [('APKEY OK', 'saved'), ('APKEY SAME', 'same'), ('APKEY ERROR', 'failed')]:
                hub = self.connected(wireless, ap=True, apKey=True)
                token = hub.change_password(SAMPLE)
                link = SessionLink(hub, ['APKEY OK extra', 'APKEY OK ', state(apKey=True), reply, 'APKEY OK'], wireless)
                await hub.session(link, hub.revision)
                self.assertEqual([cmd for cmd in link.output if cmd.startswith('APKEY')], [COMMAND])
                self.assertIsNone(hub.password_change)
                notices = list(hub.notices.queue)
                self.assertEqual([data for key, data in notices if key == 'hotspot'], [(token, result)])
                for secret in (SAMPLE, COMMAND, SAMPLE.encode().hex()):
                    self.assertNotIn(secret, repr(notices))
                self.assertTrue(hub.cmd.empty())
                self.assertFalse(mochi.LOCAL.exists())

    async def test_serial_ack_is_exact(self):
        hub = self.connected(ap=True, apKey=True)
        dev = FakeDevice(b'APKEY OK \r\n', b'APKEY OK\xff\r\n', b'APKEY ERROR\r\n')
        link = mochi.Link(dev, hub)
        change = hotspot.PasswordChange(SAMPLE)
        await change.send_once(link)
        await change.send_once(link)
        self.assertEqual(dev.output, [(COMMAND + '\n').encode()])
        self.assertIsNone(change.response(await link.read(.05)))
        self.assertIsNone(change.response(await link.read(.05)))
        self.assertEqual(change.response(await link.read(.05)), 'failed')

    async def test_reboot_invalidates_pending_ack_and_capability(self):
        hub = self.connected(ap=True, apKey=True)
        token = hub.change_password(SAMPLE)
        link = SessionLink(hub, [mochi.HANDSHAKE, 'APKEY OK'])
        await hub.session(link, hub.revision)
        self.assertEqual(link.output.count(COMMAND), 1)
        self.assertIsNone(hub.password_change)
        self.assertFalse(hub.hotspot_available)
        self.assertEqual(dict(hub.notices.queue)['hotspot'], (token, 'unconfirmed'))

    async def test_timeout_and_write_error_never_retry_or_expose_command(self):
        for error in (True, False):
            hub = self.connected(ap=True, apKey=True)
            token = hub.change_password(SAMPLE)
            link = SessionLink(hub, [''])
            async def send(command):
                link.output.append(command)
                if command == COMMAND and error:
                    raise ConnectionError(command)
            link.send = send
            with patch.object(hotspot, 'time') as clock:
                clock.monotonic.side_effect = [0, 6]
                with self.assertRaises(ConnectionError) as caught:
                    await hub.session(link, hub.revision)
            self.assertNotIn(COMMAND, str(caught.exception))
            self.assertEqual(link.output.count(COMMAND), 1)
            self.assertIsNone(hub.password_change.command)
            hub.finish_password()
            self.assertEqual(dict(hub.notices.queue)['hotspot'], (token, 'unconfirmed'))

    async def test_disconnect_drops_unsent_request_across_usb_retries(self):
        hub = self.connected(ap=True, apKey=True)
        token = hub.change_password(SAMPLE)
        first = hub.revision
        hub.retry_connection()
        self.assertIsNone(hub.change_password(SAMPLE))
        link = SessionLink(hub)
        await hub.session(link, first)
        self.assertEqual(link.output, [])
        attempts = []
        async def connect(*args):
            attempts.append(args)
            if len(attempts) == 1:
                raise OSError
            hub.connected = True
            mochi.parse_message(hub, state(apKey=True))
            await hub.session(link, hub.revision)
        with patch.object(mochi, 'choose_port', return_value='mock'), \
                patch.object(hub, 'connect_usb', side_effect=connect), patch.object(asyncio, 'sleep'):
            await hub.manage_connections()
        self.assertNotIn(COMMAND, link.output)
        self.assertEqual(dict(hub.notices.queue)['hotspot'], (token, 'unconfirmed'))
        self.assertIsNone(hub.password_change)


class HotspotUiTests(IsolatedHub, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM='offscreen'):
            import ui
            from PyQt5.QtTest import QTest
            cls.app = ui.QApplication.instance() or ui.QApplication([])
            cls.ui, cls.qt = ui, QTest

    def setUp(self):
        super().setUp()
        self.hub = self.connected(ap=True, apKey=True)
        self.window = self.ui.Window(self.hub)
        self.window.timer.stop()
        self.addCleanup(self.window.close)
        self.window.poll()
        self.window.show()
        self.window.edit_hotspot.click()
        self.app.processEvents()
        self.form = self.window.guide.form

    def test_submission_reveal_validation_and_acknowledgement(self):
        form = self.form
        self.assertTrue(form.isVisible())
        self.assertEqual(form.password.echoMode(), self.ui.QLineEdit.Password)
        self.assertEqual(form.confirm.echoMode(), self.ui.QLineEdit.Password)
        for value in (SAMPLE + ' ', 'y' * 64, 'abc'):
            form.password.setText(value)
            form.confirm.setText(value)
            self.assertFalse(form.save.isEnabled())
        form.password.setText(SAMPLE)
        self.assertFalse(form.save.isEnabled())
        self.assertIn('不一致', form.feedback.text())
        form.reveal.click()
        self.assertEqual(form.password.echoMode(), self.ui.QLineEdit.Normal)
        form.confirm.setText(SAMPLE)
        self.window.device(json.loads(state(ap=True, apKey=True)[6:]))
        self.assertTrue(form.save.isEnabled())
        self.qt.keyClick(form.confirm, self.ui.Qt.Key_Return)
        self.assertFalse(form.save.isEnabled())
        self.assertTrue(form.isVisible())
        for field in (form.password, form.confirm):
            self.assertFalse(field.isEnabled() or field.text() or field.isUndoAvailable())
            self.assertEqual(field.echoMode(), self.ui.QLineEdit.Password)
        self.assertIn('等待', form.feedback.text())
        self.hub.set('hotspot', (object(), 'saved'))
        self.window.poll()
        self.assertIn('等待', form.feedback.text())
        self.hub.finish_password('saved')
        self.window.poll()
        self.assertIn('重新加入', form.feedback.text())
        self.assertTrue(form.password.isEnabled())
        self.assertFalse(form.reveal.isChecked() or form.save.isEnabled())
        self.assertTrue(self.hub.cmd.empty())

    def test_close_connection_loss_and_legacy_firmware_clear_fields(self):
        form = self.form
        for action in ('close', 'disconnect', 'legacy'):
            self.window.device(json.loads(state(ap=False, apKey=True)[6:]))
            self.assertTrue(form.password.isEnabled())
            self.assertFalse(self.window.guide.pair.isEnabled())
            form.password.setText(SAMPLE)
            form.confirm.setText(SAMPLE)
            form.reveal.click()
            if action == 'close':
                self.window.guide.reject()
                self.window.show_guide()
            elif action == 'disconnect':
                self.window.device({})
                self.assertFalse(form.password.isEnabled())
            else:
                self.window.device(json.loads(state(ap=True)[6:]))
                self.assertTrue(self.window.guide.pair.isEnabled())
                self.assertIn('v1.1.1', form.feedback.text())
            self.assertFalse(form.save.isEnabled() or form.password.text() or form.confirm.text())
            self.assertFalse(form.reveal.isChecked())
            self.assertIsNone(self.hub.password_change)
            self.assertTrue(self.hub.cmd.empty())
