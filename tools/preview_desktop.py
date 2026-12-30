"""Render and exercise the actual desktop widgets without serial or network I/O."""
from datetime import datetime
import os
from pathlib import Path
import queue
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'desktop'))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QT_AUTO_SCREEN_SCALE_FACTOR'] = '0'
os.environ['QT_SCALE_FACTOR'] = '1'
import ui
from ui_panels import PANEL, read_photo, render_photo
from photo import photo_id
from music import BAND_COUNT, SILENCE
from PyQt5.QtGui import QFontDatabase
from PyQt5.QtTest import QTest


class SampleHub:
    def __init__(self):
        self.notices = queue.Queue()
        self.cmd = queue.Queue()
        self.connected = True
        self.place, self.location = '上海', 'windows'
        self.stop = threading.Event()
        self.music_levels = SILENCE
        self.listening = False
        self.transport = 'auto'
        self.retries = 0
        self.uploaded = None
        self.canceled = False

    def set_transport(self, key):
        self.transport = key

    def retry_connection(self):
        self.retries += 1

    def music_visible(self, visible):
        self.listening = visible

    def city(self, place, location):
        self.place, self.location = place, location

    def upload_photo(self, rgb):
        self.uploaded = rgb
        return True

    def cancel_upload(self):
        self.canceled = True


def exercise_photo(app, window, state, save, folder):
    from PIL import Image
    from PyQt5.QtGui import QColor

    hub, page = window.hub, window.photo
    page.cache = folder / 'preview.rgb'
    window.nav['photo'].click()
    assert hub.cmd.get_nowait() == 'MODE photo'
    empty = dict(state, mode='photo')
    window.device(empty)
    app.processEvents()
    assert not page.upload.isEnabled() and not page.clear.isVisible()
    path = folder / '湖畔日落.png'
    path.write_bytes((ROOT / 'previews' / 'Mochi-photo-example.png').read_bytes())
    page.load(path)
    assert page.dimensions == ui.QSize(1080, 720) and page.fit.isEnabled()
    assert page.upload.isEnabled() and len(page.rgb) == 240 * 240 * 3
    cover = page.rgb
    page.fit.buttons['fit'].click()
    assert page.rgb != cover and page.preview.image.pixelColor(0, 0) == QColor(PANEL)
    page.fit.buttons['fill'].click()
    assert page.rgb == cover and page.preview.image.size() == ui.QSize(240, 240)
    save('photo')
    page.load(folder / 'missing.png')
    assert page.rgb == cover and '有效' in page.message.text()
    window.device(dict(empty, storage=False))
    assert not page.upload.isEnabled() and '存储区不可用' in page.message.text()
    window.device(empty)
    page.upload.click()
    assert page.busy and hub.uploaded == cover and not page.choose.isEnabled()
    hub.notices.put(('upload', (45, '上传完成后将自动显示图片')))
    window.poll()
    assert window.badges['photo'].text() == '45%' and page.progress_bar.value() == 45
    page.upload.click()
    assert hub.canceled
    hub.notices.put(('upload', (-1, '已取消上传')))
    window.poll()
    assert not page.busy and page.upload.isEnabled() and not page.cache.exists()
    page.upload.click()
    hub.notices.put(('upload', (100, '图片已保存在小屏上')))
    window.poll()
    stored = dict(empty, photo=True, photoId=photo_id(cover))
    window.device(stored)
    assert not page.upload.isEnabled() and page.clear.isVisible() and page.cache.read_bytes() == cover
    page.discard()
    window.device({})
    assert page.preview.image.isNull()
    window.device(dict(stored, photoId='a1234567'))
    assert page.preview.image.isNull()
    window.device(stored)
    assert not page.preview.image.isNull() and not page.fit.isEnabled()

    page.clear.click()
    assert hub.cmd.empty() and page.upload.text() == '确认清除'
    page.clear.click()
    assert hub.cmd.empty() and not page.confirming
    page.clear.click()
    page.upload.click()
    assert hub.cmd.get_nowait() == 'PHOTO CLEAR'
    window.device(empty)
    assert not page.cache.exists() and page.preview.image.isNull()
    exif = Image.Exif()
    exif[274] = 6
    portrait = folder / 'portrait.jpg'
    Image.new('RGB', (200, 100), 'red').save(portrait, exif=exif)
    decoded, size = read_photo(portrait)
    assert decoded.size() == size == ui.QSize(100, 200)
    for fmt in ('png', 'webp'):
        alpha = folder / ('alpha.' + fmt)
        Image.new('RGBA', (72, 72), (255, 255, 255, 0)).save(alpha)
        assert render_photo(read_photo(alpha)[0], True)[0].pixelColor(0, 0) == QColor(PANEL)


def exercise_focus(app, window, state, save):
    hub, page = window.hub, window.focus
    window.nav['focus'].click()
    assert hub.cmd.get_nowait() == 'MODE focus'
    focus = dict(state, mode='focus')
    window.device(focus)
    app.processEvents()
    assert page.action.isEnabled() and not page.apply.isEnabled()
    assert page.ring.text() == '25:00'
    for i, spin in enumerate(page.minutes):
        assert (spin.minimum(), spin.maximum()) == (1, [90, 30, 60][i])
        spin.stepUp()
    window.device(focus)
    assert page.values() == (26, 6, 16) and page.apply.isEnabled()
    page.apply.click()
    assert hub.cmd.get_nowait() == 'FOCUS SET 26 6 16'
    window.device(dict(focus, focus=dict(focus['focus'], times=[26, 6, 16], left=1560)))
    assert not page.apply.isEnabled() and page.ring.text() == '26:00'
    window.device(focus)
    page.action.click()
    assert hub.cmd.get_nowait() == 'FOCUS START'
    running = dict(focus['focus'], status='running', left=938, rounds=2)
    window.device(dict(focus, focus=running))
    assert not any(spin.isEnabled() for spin in page.minutes)
    assert window.badges['focus'].text() == '15:38'
    save('focus')
    page.received -= 1.1
    window.poll()
    assert page.ring.text() == '15:37'
    page.action.click()
    assert hub.cmd.get_nowait() == 'FOCUS PAUSE'
    window.device(dict(focus, focus=dict(running, status='paused')))
    assert page.action.text() == '继续' and not page.minutes[0].isEnabled()
    page.action.click()
    assert hub.cmd.get_nowait() == 'FOCUS START'
    window.device(dict(focus, focus=dict(running, status='done', phase='long', left=900, rounds=4)))
    assert page.title.text() == '专注完成' and '长休息' in page.next.text() and page.ring.text() == '15:00'
    assert page.minutes[0].isEnabled()
    page.skip.click()
    page.reset.click()
    assert hub.cmd.get_nowait() == 'FOCUS SKIP' and hub.cmd.get_nowait() == 'FOCUS RESET'
    for width, height in ((800, 552), (902, 604), (1920, 1080)):
        window.resize(width, height)
        for mode in ('photo', 'focus'):
            window.device(dict(state, mode=mode))
            app.processEvents()
            view = window.views[mode]
            assert window.size() == ui.QSize(width, height)
            assert view.minimumSizeHint().width() <= view.width()
            assert view.minimumSizeHint().height() <= view.height()
    window.resize(902, 604)
    window.device({})
    assert not page.action.isEnabled() and not page.skip.isEnabled()
    assert not page.reset.isEnabled() and not window.photo.upload.isEnabled()


def main():
    app = ui.QApplication([])
    for face in ('msyh.ttc', 'msyhbd.ttc', 'segoeui.ttf', 'seguisb.ttf'):
        QFontDatabase.addApplicationFont(str(Path(os.environ['WINDIR']) / 'Fonts' / face))
    app.setStyle('Fusion')
    app.setFont(ui.font(14))
    hub = SampleHub()
    window = ui.Window(hub)
    window.timer.stop()
    window.show()
    window.setFocus()
    state = dict(mode='clock', face=0, brightness=70, usb=True, ble=False, online=True,
                 home='clock', weather=True, ap=True, bands=BAND_COUNT, photo=False, photoId='', storage=True,
                 focus=dict(phase='work', status='idle', left=1500, rounds=0, times=[25, 5, 15]))
    when = datetime(2026, 12, 30, 18, 26)
    hub.notices.put(('status', 'COM9   ·   USB 已连接'))
    hub.notices.put(('device', state))
    hub.notices.put(('forecast', dict(name='上海', temp10=98, code=2, updated=when.timestamp())))
    hub.notices.put(('weather', 'Windows 定位  ·  上海   9.8 °C'))
    window.poll()
    window.clock.banner.current_time = when

    def save(suffix):
        if '--music-only' in sys.argv and suffix != 'music':
            return
        app.processEvents()
        target = ROOT / 'previews' / f'Mochi-desktop-{suffix}.png'
        assert window.grab().save(str(target))
        print(target, window.width(), window.height())

    save('weather')
    assert set(window.nav) == {'clock', 'face', 'photo', 'focus', 'music'}
    assert set(window.home.buttons) == set(ui.HOME_MODES) == {'clock', 'face', 'photo'}
    assert set(window.transport.buttons) == {'auto', 'usb', 'ble'}
    assert window.transport.buttons['auto'].isChecked()
    window.transport.buttons['ble'].click()
    assert hub.transport == 'ble' and not window.slider.isEnabled()
    window.retry.click()
    assert hub.retries == 1 and hub.cmd.empty()
    hub.notices.put(('signal', -55))
    hub.notices.put(('status', '蓝牙已连接'))
    wireless = dict(state, usb=False, ble=True, mode='face')
    hub.notices.put(('device', wireless))
    window.poll()
    assert window.usb.text() == '蓝牙已连接' and window.signal.text() == '-55 dBm'
    assert window.sync.text() == '已同步到设备'
    window.nav['face'].click()
    assert hub.cmd.get_nowait() == 'MODE face'
    window.device(state)
    assert window.pages.currentWidget() is window.face
    window.device(wireless)
    face = window.face
    movie = face.preview.movie
    assert len(face.buttons) == len(ui.FACES) == 6
    for index, choice in enumerate(face.buttons):
        choice.click()
        assert hub.cmd.get_nowait() == f'FACE {index}'
        assert face.current == index and choice.isChecked()
        assert movie.isValid() and movie.state() == ui.QMovie.Running
        assert not choice.image.isNull() and choice.image.width() == choice.image.height() == 240
        window.device(dict(wireless, face=(index+5)%6))
        assert face.current == index and window.pending
        window.device(dict(wireless, face=index))
        assert window.pending is None and face.current == index
        assert movie.currentPixmap().size() == choice.image.size()
    # Repeated state messages must leave the animation running.
    QTest.qWait(150)
    previous = movie.currentFrameNumber()
    window.device(dict(wireless, face=5))
    assert previous > 0 and movie.currentFrameNumber() == previous
    # A mobile selection updates the desktop without echoing a command.
    window.device(dict(wireless, face=1))
    assert face.current == 1 and hub.cmd.empty()
    save('face')
    with tempfile.TemporaryDirectory() as folder:
        exercise_photo(app, window, wireless, save, Path(folder))
        exercise_focus(app, window, wireless, save)
    window.device(dict(wireless, face=1))
    # A legacy timer boot preference must not masquerade as another selection.
    window.device(dict(wireless, mode='focus', home=None))
    assert window.pages.currentWidget() is window.focus and hub.cmd.empty()
    assert window.home_title.text() == '请选择开机页面'
    assert not any(b.isChecked() for b in window.home.buttons.values())
    for mode in ('photo', 'clock'):
        window.home.buttons[mode].click()
        assert hub.cmd.get_nowait() == 'HOME ' + mode
        window.device(dict(wireless, home=mode))
        assert window.home.buttons[mode].isChecked() and window.home_title.text() == '开机页面'
    for width, height in ((800, 552), (902, 604), (1920, 1080)):
        window.resize(width, height)
        app.processEvents()
        assert window.size() == ui.QSize(width, height)
        assert all(b.width() > 60 and b.isVisible() for b in face.buttons)
        assert window.retry.isVisible() and window.signal.width() >= window.signal.sizeHint().width()
    window.resize(800, 552)
    detail = '未收到设备回复，请检查固件或关闭串口监视器'
    hub.notices.put(('status', detail))
    hub.notices.put(('device', {}))
    window.poll()
    app.processEvents()
    assert not window.signal.text() and window.usb.toolTip() == detail
    assert window.home.height() >= window.home.sizeHint().height()
    assert window.transport.height() >= window.transport.sizeHint().height()
    assert window.usb.height() >= window.usb.heightForWidth(window.usb.width())
    window.resize(902,604)
    window.transport.buttons['usb'].click()
    assert hub.transport == 'usb' and not window.signal.text()
    window.transport.buttons['auto'].click()
    assert hub.transport == 'auto'
    hub.notices.put(('status', 'COM9   ·   USB 已连接'))
    hub.notices.put(('device', state))
    window.poll()
    assert movie.state() == ui.QMovie.NotRunning
    bars = window.music.bars
    assert not hub.listening and not bars.timer.isActive()
    window.nav['music'].click()
    assert hub.cmd.get_nowait() == 'MODE music'
    assert hub.listening and bars.timer.isActive()
    for bands in (None, 4):
        window.device({**state, 'mode': 'music', 'bands': bands})
        assert window.sync.text() == '请更新小屏固件'
    window.device({**state, 'mode': 'music'})
    assert window.sync.text() == '已同步到设备'
    hub.notices.put(('music_status', '正在律动'))
    window.poll()
    assert window.music.status.text() == '正在律动'
    bars.timer.stop()
    # Deterministic band levels. No render device or microphone is opened.
    assert len(bars.levels) == len(SILENCE) == BAND_COUNT == 16
    bars.advance((255,) + SILENCE[1:], 1 / 30)
    assert bars.levels[0] > .7 and not any(bars.levels[1:])
    first_peak = bars.peaks[0]
    bars.advance(SILENCE, 1 / 30)
    assert bars.levels[0] < bars.peaks[0] == first_peak
    bars.reset()
    for _ in range(10):
        bars.advance((112, 184, 233, 188, 131, 87, 144, 200, 169, 105, 77, 134, 153, 113, 72, 45), 1 / 30)
    for _ in range(3):
        bars.advance((100, 175, 206, 199, 105, 78, 128, 212, 151, 95, 82, 124, 166, 94, 58, 38), 1 / 30)
    save('music')
    assert all(0 < level <= peak <= 1 for level, peak in zip(bars.levels, bars.peaks))
    for _ in range(50):
        bars.advance(SILENCE, 1 / 30)
    assert not any(bars.peaks) and not any(bars.levels)
    still = bars.grab().toImage()
    bars.advance(SILENCE, 1 / 30)
    assert still == bars.grab().toImage()
    window.device(state)
    assert not hub.listening
    window.device({**state, 'mode': 'music'})
    assert hub.listening and bars.timer.isActive() and hub.cmd.empty()
    hub.music_levels = SILENCE[:-1] + (255,)
    QTest.qWait(85)
    assert bars.levels[-1] and not any(bars.levels[:-1])
    window.device(state)
    assert not hub.listening and not bars.timer.isActive()
    assert not any(bars.levels) and not any(bars.peaks)
    window.home.buttons['face'].click()
    assert hub.cmd.get_nowait() == 'HOME face'
    window.pair.click()
    assert hub.cmd.get_nowait() == 'PAIR'
    window.slider.setSliderDown(True)
    window.slider.setValue(55)
    window.slider.setValue(44)
    assert hub.cmd.empty()
    window.slider.setSliderDown(False)
    QTest.qWait(20)
    assert hub.cmd.get_nowait() == 'BRIGHT 44'
    QTest.keyClick(window.slider, ui.Qt.Key_Right)
    QTest.qWait(250)
    assert hub.cmd.get_nowait() == 'BRIGHT 45'
    window.resize(800, 552)
    window.device(state)
    assert window.pages.currentWidget() is window.clock
    window.clock.sources.buttons['ip'].click()
    window.clock.save.click()
    assert (hub.place, hub.location) == ('上海', 'ip')
    window.clock.off.click()
    assert (hub.place, hub.location) == ('', 'manual')
    hub.connected = False
    window.device({})
    window.nav['face'].click()
    face.buttons[2].click()
    assert face.current == 2 and not window.slider.isEnabled() and hub.cmd.empty()
    assert window.sync.text() == '本机预览' and movie.state() == ui.QMovie.Running
    window.nav['music'].click()
    assert hub.listening and hub.cmd.empty() and bars.timer.isActive()
    window.close()
    assert hub.stop.is_set() and not hub.listening and not bars.timer.isActive()


if __name__ == '__main__':
    main()
