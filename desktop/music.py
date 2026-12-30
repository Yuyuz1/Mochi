"""Local default-output meter. Only 16 band amplitudes cross the DLL boundary."""
import ctypes
from pathlib import Path
import threading
import time

BAND_COUNT = 16
SILENCE = (0,) * BAND_COUNT


class OutputMeter:
    def __enter__(self):
        self.dll = ctypes.CDLL(str(Path(__file__).with_name('mochi_audio.dll')))
        self.dll.music_open.argtypes = []
        self.dll.music_open.restype = ctypes.c_void_p
        self.dll.music_read_bands.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8), ctypes.c_uint]
        self.dll.music_read_bands.restype = ctypes.c_int
        self.dll.music_close.argtypes = [ctypes.c_void_p]
        self.dll.music_close.restype = None
        self.buffer = (ctypes.c_uint8 * BAND_COUNT)()
        self.handle = self.dll.music_open()
        if not self.handle:
            raise OSError('No usable playback device')
        return self

    def read(self):
        if not self.dll.music_read_bands(self.handle, self.buffer, len(self.buffer)):
            raise OSError('Playback device changed')
        return tuple(self.buffer)

    def __exit__(self, *_):
        self.dll.music_close(self.handle)


class Music:
    def __init__(self, notify, stop):
        self.notify, self.stop = notify, stop
        self.requested = threading.Event()
        self.latest = None
        self.status = None

    def show(self, visible):
        if visible:
            self.requested.set()
        else:
            self.requested.clear()
            self.latest = None

    @property
    def levels(self):
        latest = self.latest
        if latest and self.requested.is_set() and time.monotonic() - latest[0] < .3:
            return latest[1]
        return SILENCE

    def message(self, text):
        if self.status != text:
            self.status = text
            self.notify('music_status', text)

    def run(self):
        # All COM resources must be acquired and released by this same thread.
        while not self.stop.is_set():
            if not self.requested.wait(.25) or self.stop.is_set():
                continue
            try:
                self.message('正在连接播放设备…')
                with OutputMeter() as meter:
                    last_sound = 0
                    while self.requested.is_set() and not self.stop.is_set():
                        levels = meter.read()
                        now = time.monotonic()
                        self.latest = (now, levels)
                        if any(levels):
                            last_sound = now
                        self.message('正在律动' if now - last_sound < .5 else '等待播放')
                        self.stop.wait(.016)
            except (OSError, AttributeError):
                self.message('播放设备不可用，正在重试…')
                self.stop.wait(.8)
            finally:
                self.latest = None
