"""Offline photo transport, state filtering and concurrent timer tests."""
import asyncio
from base64 import b64decode
import json
from pathlib import Path
from runpy import run_path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

import mochi
from photo import PIXELS, BLOCK, Upload, rgb565, photo_id

SIM = run_path(str(Path(__file__).resolve().parents[1] / 'tools' / 'preview.py'))
RGB = bytes(range(256)) * (PIXELS * 3 // 256)


def packet(**changes):
    data = dict(mode='focus', home='photo', face=2, version=4, photo=True,
                photoId='00be18df', focus=SIM['Timer']().snapshot())
    data.update(changes)
    return 'STATE ' + json.dumps(data)


class PhotoFocusTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        loc = patch.object(mochi, 'LOCAL', Path(folder.name) / 'test.json')
        loc.start()
        self.addCleanup(loc.stop)
        self.hub = mochi.Hub(None)
        self.hub.transport = 'ble'

    def test_pixels(self):
        expected = b''.join(struct.pack('<H', (r >> 3) << 11 | (g >> 2) << 5 | b >> 3)
                            for r,g,b in struct.iter_unpack('BBB', RGB))
        self.assertEqual(rgb565(RGB), expected)
        self.assertEqual(photo_id(RGB), f'{zlib.crc32(expected):08x}')
        self.assertEqual(len(expected), 115200)
        with self.assertRaises(ValueError):
            rgb565(RGB[:-1])

    def test_packets_match_phone(self):
        job = Upload(RGB)
        firmware = SIM['Photos']()
        stamp = 0
        for offset in [-1, *range(0, PIXELS * 2, BLOCK)]:
            text = job.command(stamp)
            self.assertLess(len(text), 832)
            firmware.apply(text)
            if offset >= 0:
                _, _, start, payload = text.split(' ')
                self.assertEqual(int(start), offset)
                self.assertEqual(len(b64decode(payload)), BLOCK)
            self.assertIsNone(job.command(stamp + 1))
            job.receive(f'PHOTO OK {len(firmware.upload)}')
            stamp += 2
        self.assertEqual(firmware.upload, rgb565(RGB))
        firmware.apply(job.command(stamp))
        job.receive('PHOTO SAVED ' + firmware.saved)
        self.assertEqual(job.result[0], 100)

    def test_retry_cancel_and_stale_ack(self):
        job = Upload(RGB)
        job.command(0)
        job.receive('PHOTO OK 0')
        msg = job.command(1)
        job.receive('PHOTO OK 0')
        self.assertEqual(job.command(4.1), msg)
        job.receive('PHOTO OK 600')
        self.assertTrue(job.command(5).startswith('PHOTO DATA 600 '))
        job.cancel.set()
        self.assertEqual(job.command(5.1), 'PHOTO CANCEL')
        job.receive('PHOTO OK 1200')
        self.assertIsNone(job.result)
        job.receive('PHOTO CANCELED')
        self.assertEqual(job.result[0], -1)

    def test_failure_and_disconnect(self):
        self.assertFalse(self.hub.upload_photo(RGB))
        self.hub.connected = True
        self.assertFalse(self.hub.upload_photo(RGB[:-1]))
        self.assertTrue(self.hub.upload_photo(RGB))
        self.assertFalse(self.hub.upload_photo(RGB))
        self.hub.finish_upload()
        self.assertIsNone(self.hub.upload)
        self.assertEqual(dict(self.hub.notices.queue)['upload'][0], -1)
        job = Upload(RGB)
        for stamp in (0, 4, 8):
            self.assertIn('PHOTO BEGIN ', job.command(stamp))
        self.assertEqual(job.command(12), 'PHOTO CANCEL')
        self.assertEqual(job.result[0], -1)

    def test_validation(self):
        for values in (dict(photoId=''), dict(photoId='12345xyz'), dict(photo=False),
                       dict(focus=None), dict(version=3), dict(photo=1)):
            self.assertEqual(mochi.parse_message(self.hub, packet(**values)), '')
        for values in (dict(phase='rest'), dict(times=[25,5,61]), dict(status='starting'),
                       dict(left=1501), dict(rounds=-1), dict(times=[25,False,15])):
            msg = packet(focus={**SIM['Timer']().snapshot(), **values})
            self.assertEqual(mochi.parse_message(self.hub, msg), '')
        self.assertTrue(self.hub.notices.empty())
        self.assertTrue(mochi.parse_message(self.hub, packet()))

    async def test_full_hub_session(self):
        outer = self
        class Peer:
            wireless = True
            received = []
            waiting = asyncio.Queue()
            photos = SIM['Photos']()
            async def send(self, cmd):
                self.received.append(cmd)
                if cmd.startswith('PHOTO '):
                    self.photos.apply(cmd)
                    if cmd == 'PHOTO END':
                        self.waiting.put_nowait('PHOTO SAVED ' + self.photos.saved)
                    else:
                        self.waiting.put_nowait('PHOTO OK ' + str(len(self.photos.upload)))
                        if len(self.photos.upload) == BLOCK:
                            outer.hub.cmd.put('FOCUS PAUSE')
                if cmd == 'INFO':
                    self.waiting.put_nowait(packet())

            async def read(self, timeout):
                if self.photos.saved and outer.hub.upload is None:
                    outer.hub.stop.set()
                return self.waiting.get_nowait()

        self.hub.connected = True
        self.assertTrue(self.hub.upload_photo(RGB))
        peer = Peer()
        await self.hub.session(peer, 0)
        self.assertLess(peer.received.index('FOCUS PAUSE'), peer.received.index('PHOTO END'))
        self.assertEqual(dict(self.hub.notices.queue)['upload'][0], 100)
        self.assertEqual(peer.photos.saved, photo_id(RGB))
