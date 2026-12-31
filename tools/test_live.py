"""Check mobile spectrum endpoints on loopback, with no real audio or hardware."""
from http.client import HTTPConnection
import json
from threading import Thread
import unittest

from preview import Live, make_server


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.server = make_server(0, offline=True)
        thread = Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, code=200, mime='text/plain'):
        http = HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        try:
            http.request('GET' if body is None else 'POST', '/api/' + path, body,
                         {'Content-Type': mime} if mime else {})
            response = http.getresponse()
            self.assertEqual(response.status, code)
            data = json.load(response)
            if path != 'state':
                self.assertEqual(data, {'ok': code == 200})
            return data
        finally:
            http.close()

    def test_phone_without_desktop(self):
        send = 'LIVE 0123abcd '
        self.assertEqual(self.request('state')['live'], '')
        self.request('live', send + 'START', mime='text/plain; charset=utf-8')
        self.request('live', send + '00' * 16)
        sample = self.request('state')
        self.assertEqual((sample['mode'], sample['home'], sample['live']), ('music', 'clock', '0123abcd'))
        self.assertTrue(sample['audio'])
        self.assertFalse(sample['online'] or sample['playing'])
        self.request('live', send + 'fe' * 16)
        self.request('set?brightness=45')
        self.request('focus?action=start')
        self.request('time?epoch=1800000000&offset=480')
        sample = self.request('state')
        self.assertTrue(sample['playing'] and sample['time'])
        self.assertEqual(sample['focus']['status'], 'running')
        self.request('live', send + 'STOP')
        sample = self.request('state')
        self.assertFalse(sample['live'] or sample['audio'] or sample['playing'])
        self.assertEqual(sample['mode'], 'music')

    def test_stale_frames_and_conflicts(self):
        start = 'LIVE 0011ffff START'
        frame = 'LIVE 0011ffff ' + 'fa' * 16
        for mime in (None, 'application/json', 'application/x-www-form-urlencoded'):
            self.request('live', start, 400, mime)
        for invalid in (frame, start + '\n', start.lower(), 'LIVE 1234567Z START', 'LIVE 0011ffff STOP'):
            self.request('live', invalid, 400)
        self.request('live', start)
        for invalid in ('LIVE 12345678 START', 'LIVE 12345678 STOP', frame[0:-1], frame + '0'):
            self.request('live', invalid, 400)
        self.request('live', frame)
        self.request('set?face=1')
        self.request('live', frame, 400)
        sample = self.request('state')
        self.assertFalse(sample['audio'] or sample['live'])
        self.assertEqual((sample['mode'], sample['face']), ('face', 1))

    def test_idle_and_windows_fallback(self):
        live = Live()
        state = dict(online=True, live='', mode='music', frames=0)
        client = '192.168.4.2'
        live.apply(state, 'LIVE aabbccdd START', client, 0)
        self.assertFalse(live.indicators(state, 0)['audio'])
        frame = 'LIVE aabbccdd ' + '44' * 16
        live.apply(state, frame, client, 1)
        self.assertTrue(live.indicators(state, 1)['playing'])
        self.assertEqual(live.indicators(state, 1.5), dict(audio=True, playing=False))
        self.assertFalse(live.indicators(state, 1.75)['audio'])
        with self.assertRaises(ValueError):
            live.apply(state, frame, '192.168.4.3', 2)
        self.assertFalse(live.indicators(state, 3.49)['audio'])
        self.assertTrue(live.indicators(state, 3.5)['playing'])
        self.assertEqual(state['live'], '')
        with self.assertRaises(ValueError):
            live.apply(state, frame, client, 4)


if __name__ == '__main__':
    unittest.main()
