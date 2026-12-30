"""Mochi's 240 px square, little-endian RGB565 photo and stop-and-wait transfer."""
from base64 import b64encode
import threading
import zlib

PIXELS = 240 * 240
BLOCK = 600  # 800 base64 characters plus offset fit in one USB/BLE command.


def rgb565(rgb):
    if len(rgb) != PIXELS * 3:
        raise ValueError('图片需要为 240 × 240 像素')
    out = bytearray(PIXELS * 2)
    for i in range(PIXELS):
        p = i * 3
        out[2*i] = (rgb[p+1] & 28) << 3 | rgb[p+2] >> 3
        out[2*i+1] = rgb[p] & 248 | rgb[p+1] >> 5
    return bytes(out)


def photo_id(rgb):
    return f'{zlib.crc32(rgb565(rgb)):08x}'


class Upload:
    """Advance one acknowledged chunk at a time alongside the normal device loop."""
    def __init__(self, rgb):
        self.data = rgb565(rgb)
        self.id = f'{zlib.crc32(self.data):08x}'
        self.cancel = threading.Event()
        self.offset = -1
        self.awaiting = None
        self.deadline = 0
        self.retries = 0
        self.result = None

    def command(self, now):
        if self.result:
            return
        if self.cancel.is_set() and self.awaiting != 'PHOTO CANCEL' and self.offset != len(self.data):
            self.awaiting = None
            self.retries = 0
        if self.awaiting:
            if now < self.deadline:
                return
            if self.retries >= 2 or self.awaiting == 'PHOTO END':
                self.result = (-1, '小屏未确认，请检查连接后再试')
                return 'PHOTO CANCEL'
            self.retries += 1
        elif self.cancel.is_set():
            self.awaiting = 'PHOTO CANCEL'
        elif self.offset < 0:
            self.awaiting = 'PHOTO BEGIN ' + self.id
        elif self.offset < len(self.data):
            block = b64encode(self.data[self.offset:self.offset+BLOCK]).decode('ascii')
            self.awaiting = f'PHOTO DATA {self.offset} {block}'
        else:
            self.awaiting = 'PHOTO END'
        self.deadline = now + 3
        return self.awaiting

    def receive(self, message):
        if not self.awaiting or self.result:
            return
        if message == 'PHOTO ERROR':
            self.result = (-1, '小屏未接收图片，请稍后重试')
        elif self.awaiting == 'PHOTO CANCEL':
            if message == 'PHOTO CANCELED':
                self.result = (-1, '已取消上传')
        elif self.awaiting == 'PHOTO END':
            if message == 'PHOTO SAVED ' + self.id:
                self.result = (100, '图片已保存在小屏上')
        else:
            next_offset = 0 if self.offset == -1 else min(self.offset + BLOCK, len(self.data))
            if message != f'PHOTO OK {next_offset}':
                return
            self.offset = next_offset
            self.awaiting = None
            self.retries = 0
            percent = min(99, self.offset * 100 // len(self.data))
            return (percent, '正在校验图片…' if self.offset == len(self.data) else '上传完成后将自动显示图片')
