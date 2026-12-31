"""Windows companion. Device I/O, audio and location requests live in Hub."""
from datetime import datetime
import hashlib
from pathlib import Path
from queue import Empty
import sys
import time

from PyQt5.QtCore import QRectF, QRegularExpression, QSize, Qt, QTimer
from PyQt5.QtGui import (QColor, QIcon, QLinearGradient, QMovie, QPainter, QPalette,
                         QPainterPath, QPen, QPixmap, QRegularExpressionValidator)
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import (QApplication, QButtonGroup, QDialog, QFrame, QGraphicsDropShadowEffect, QLabel,
                             QLineEdit, QPushButton, QScrollArea, QSizeGrip, QSizePolicy, QSlider,
                             QStackedWidget, QWidget)
from hotspot import valid_password
from modes import HOME_MODES, MODES
from music import BAND_COUNT
from music_preview import SpectrumBars
from ui_common import INK, GRAY, Segments, button, divider, font, glyph, label, layout, picture
from ui_panels import FocusPage, PhotoPage

HERE = Path(__file__).resolve().parent
VERSION_ROOT = HERE if getattr(sys, 'frozen', False) else HERE.parent
APP_VERSION = (VERSION_ROOT / 'VERSION').read_text(encoding='ascii').strip()
TRANSPORTS = {'usb': 'USB', 'ble': '蓝牙'}
BLE_IDLE = '点「搜索」查找附近的小屏'
FACES = ('乖巧', '开心', '好奇', '害羞', '惊讶', '困困')
FACE_DIR = HERE / 'ui_assets' / 'faces'
FACE_BG = '#080818'
LOCATIONS = {'windows': 'Windows 定位', 'ip': 'IP 粗定位', 'manual': '手动城市'}
HINTS = {
    'windows': '在本机匹配城市，仅向 Open-Meteo 发送城市中心。定位失败时使用备用城市。',
    'ip': 'ipwho.is 会读取公网 IP。代理可能影响定位，城市中心会发送给 Open-Meteo。',
    'manual': '城市名或手动填写的经纬度将发送给 Open-Meteo，用于查询天气。',
}
CONDITIONS = {0: '晴', 1: '少云', 2: '多云', 3: '阴', 45: '雾', 48: '雾',
              51: '毛毛雨', 53: '毛毛雨', 55: '毛毛雨', 56: '冻雨', 57: '冻雨',
              61: '小雨', 63: '中雨', 65: '大雨', 66: '冻雨', 67: '冻雨',
              71: '小雪', 73: '中雪', 75: '大雪', 77: '雪粒', 80: '阵雨', 81: '阵雨',
              82: '强阵雨', 85: '阵雪', 86: '阵雪', 95: '雷阵雨', 96: '雷雨冰雹', 99: '雷雨冰雹'}


class WeatherBanner(QWidget):
    """Panoramic crop of the same four original lake scenes as the panel."""
    def __init__(self):
        super().__init__()
        self.scenes = QPixmap(str(HERE / 'ui_assets' / 'lake.png'))
        self.current_time = datetime.now()
        self.forecast = {}
        self.setMinimumHeight(166)
        self.setMaximumHeight(226)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, event):
        now = self.current_time
        h = now.hour
        phase = 3 if h < 5 or h >= 19 else 0 if h < 8 else 1 if h < 17 else 2
        base = QColor(['#404969', '#125D82', '#432F59', '#162449'][phase])
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, height = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 16, 16)
        p.setClipPath(clip)
        p.fillRect(self.rect(), base)
        scenic_width = min(w * .78, height * 2.7)
        p.drawPixmap(QRectF(w - scenic_width, 0, scenic_width, height), self.scenes,
                     QRectF(240 * (phase % 2), 240 * (phase // 2) + 121, 240, 119))
        shade = QLinearGradient(w - scenic_width, 0, w, 0)
        shade.setColorAt(0, base)
        shade.setColorAt(.09, base)
        base.setAlpha(0)
        shade.setColorAt(.46, base)
        p.fillRect(self.rect(), shade)
        mid = height // 2
        p.setPen(QColor('#F3F5FA'))
        p.setFont(font(14))
        day = '一二三四五六日'[now.weekday()]
        p.drawText(28, mid - 43, f'{now.month} 月 {now.day} 日   星期{day}')
        p.setFont(font(54, True, True))
        p.setPen(Qt.white)
        p.drawText(25, mid + 18, now.strftime('%H:%M'))
        p.setFont(font(15))
        if self.forecast:
            v = self.forecast
            name = (v['name'] or '当前位置').split(' · ')[0]
            if ',' in name:
                name = '指定坐标'
            name = p.fontMetrics().elidedText(name, Qt.ElideRight, max(53, int(w * .36) - 105))
            value = f"{name}   {CONDITIONS.get(v['code'], '')}   {v['temp10'] / 10:.1f} °C"
            p.drawPixmap(26, mid + 39, glyph('pin', 17, '#FFFFFF'))
            p.drawText(49, mid + 54, value)
        else:
            p.drawText(28, mid + 54, '本地时间')


class WeatherPage(QWidget):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        body = layout(True, self)
        self.banner = WeatherBanner()
        body.addWidget(self.banner, 3)
        self.message = label('正在读取天气设置…', 12, GRAY)
        self.message.setWordWrap(True)
        self.message.setMinimumHeight(36)
        body.addSpacing(4)
        body.addWidget(self.message)
        body.addSpacing(16)
        head = layout()
        head.addWidget(label('天气设置', 16, bold=True))
        head.addStretch()
        self.off = button('关闭天气', self.disable)
        head.addWidget(self.off)
        body.addLayout(head)
        body.addSpacing(11)
        body.addWidget(divider())
        body.addSpacing(19)
        row = layout()
        row.addWidget(label('定位方式'))
        row.addStretch()
        self.sources = Segments(LOCATIONS, hub.location, self.choose)
        row.addWidget(self.sources)
        body.addLayout(row)
        self.hint = label('', 12, GRAY)
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(38)
        self.hint.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
        body.addWidget(self.hint)
        body.addSpacing(15)
        row = layout(space=10)
        self.city_title = label()
        self.city = QLineEdit(hub.place)
        self.city.setMaxLength(90)
        self.city.setFixedHeight(36)
        self.city.setMaximumWidth(249)
        self.city.setStyleSheet("""
            QLineEdit {background:#FFF;color:#202124; border:1px solid #DCDDE0;border-radius:9px;padding:0 11px}
            QLineEdit:focus {border-color:#888B93}
        """)
        self.city.returnPressed.connect(self.apply)
        self.save = button('查询并保存', self.apply, """
            QPushButton {color:white;background:#202123;border:1px solid #202123;border-radius:9px;padding:0 15px}
            QPushButton:hover {background:#393A3D}
            QPushButton:pressed {background:#111}
            QPushButton:focus {border:2px solid #707176}
        """, 36)
        row.addWidget(self.city_title)
        row.addStretch()
        row.addWidget(self.city, 1)
        row.addWidget(self.save)
        body.addLayout(row)
        body.addStretch(0)
        self.choose(hub.location)
        self.off.setEnabled(bool(hub.place) or hub.location != 'manual')

    def choose(self, key):
        self.source = key
        self.hint.setText(HINTS[key])
        self.city_title.setText('城市' if key == 'manual' else '备用城市')
        self.city.setAccessibleName(self.city_title.text())
        self.city.setPlaceholderText('城市名或纬度,经度' if key == 'manual' else '可选，用于定位失败时')

    def apply(self):
        if self.source == 'manual' and not self.city.text().strip():
            self.city.setFocus()
            self.message.setText('请填写城市或经纬度。如需停用，请点击「关闭天气」。')
            return
        self.message.setText('正在更新天气…')
        self.off.setEnabled(True)
        self.hub.city(self.city.text(), self.source)

    def disable(self):
        self.sources.select('manual')
        self.choose('manual')
        self.city.clear()
        self.off.setEnabled(False)
        self.show_forecast({})
        self.hub.city('', 'manual')

    def show_forecast(self, data):
        self.banner.forecast = data
        self.banner.update()

    def weather_status(self, text):
        data = self.banner.forecast
        if data and data.get('updated') and '备用城市' not in text and text.endswith('°C'):
            updated = datetime.fromtimestamp(data['updated']).strftime('%H:%M')
            text = f'{LOCATIONS[self.hub.location]}    ·    {updated} 更新    ·    每 30 分钟刷新    ·    Open-Meteo'
        self.message.setText(text)


def draw_face(painter, rect, radius, frame):
    """Fill the wider desktop preview without stretching the square panel artwork."""
    painter.save()
    painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(rect, radius, radius)
    painter.setClipPath(clip)
    painter.fillRect(rect, QColor(FACE_BG))
    if not frame.isNull():
        side = min(rect.width(), rect.height(), 480.)
        image = QRectF(0, 0, side, side)
        image.moveCenter(rect.center())
        painter.drawPixmap(image, frame, QRectF(frame.rect()))
    painter.restore()


class FacePreview(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(196)
        self.movie = QMovie(self)
        self.movie.frameChanged.connect(lambda _: self.update())

    def display(self, index):
        self.movie.stop()
        self.movie.setFileName(str(FACE_DIR / f'{index}.gif'))
        self.setAccessibleName('Mochi 表情预览，' + FACES[index])
        if self.isVisible():
            self.movie.start()
        self.update()

    def showEvent(self, event):
        self.movie.start()

    def hideEvent(self, event):
        self.movie.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        draw_face(painter, QRectF(self.rect()), 16, self.movie.currentPixmap())
        if not self.movie.isValid():
            painter.setFont(font(14))
            painter.setPen(Qt.white)
            painter.drawText(self.rect(), Qt.AlignCenter, '预览资源不可用')


class FaceButton(QPushButton):
    """An actual first frame from the panel, with a selection ring and caption."""
    def __init__(self, index):
        super().__init__(FACES[index])
        self.image = QPixmap(str(FACE_DIR / f'{index}.gif'))
        self.setAccessibleName(FACES[index])
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedHeight(112)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = min(self.width() - 2, self.height() - 27)
        x = (self.width() - side) / 2
        ring = QRectF(x, 1, side, side)
        if self.isChecked() or self.underMouse() or self.hasFocus():
            color = '#3871DC' if self.hasFocus() else INK if self.isChecked() else '#C9CACD'
            painter.setPen(QPen(QColor(color), 2))
            painter.drawRoundedRect(ring, 15, 15)
        inset = 5 if self.isDown() else 3.5
        draw_face(painter, ring.adjusted(inset, inset, -inset, -inset), 12, self.image)
        painter.setFont(font(13, self.isChecked()))
        painter.setPen(QColor(INK if self.isChecked() else '#65666C'))
        painter.drawText(QRectF(0, ring.bottom() + 5, self.width(), 20), Qt.AlignCenter, self.text())


class FacePage(QWidget):
    def __init__(self, choose):
        super().__init__()
        self.current = None
        body = layout(True, self)
        self.preview = FacePreview()
        body.addWidget(self.preview, 1)
        body.addSpacing(22)
        row = layout()
        row.addWidget(label('选择表情', 15, bold=True))
        row.addStretch()
        row.addWidget(label('手动切换', 12, GRAY))
        body.addLayout(row)
        body.addSpacing(14)
        row = layout(space=12)
        self.group = QButtonGroup(self)
        self.buttons = []
        for index in range(len(FACES)):
            b = FaceButton(index)
            b.clicked.connect(lambda checked, i=index: choose(i))
            self.group.addButton(b, index)
            self.buttons.append(b)
            row.addWidget(b, 1)
        body.addLayout(row)
        self.display(0)

    def display(self, index):
        if type(index) is int and 0 <= index < len(FACES) and self.current != index:
            self.current = index
            self.buttons[index].setChecked(True)
            self.preview.display(index)


class MusicPage(QWidget):
    def __init__(self, hub):
        super().__init__()
        body = layout(True, self)
        self.bars = SpectrumBars(hub)
        body.addWidget(self.bars, 1)
        self.other_source = label('请在小屏上查看实时频谱', 17, '#C4DAFC', bold=True)
        self.other_source.setStyleSheet('color:#C4DAFC;background:#080C1C;border-radius:16px')
        self.other_source.setAlignment(Qt.AlignCenter)
        self.other_source.hide()
        body.addWidget(self.other_source, 1)
        body.addSpacing(20)
        row = layout(space=8)
        row.addWidget(picture('speaker', 18))
        self.source = label('Windows 默认输出', 14, bold=True)
        row.addWidget(self.source)
        row.addStretch()
        self.status = label('等待播放', 13, GRAY)
        row.addWidget(self.status)
        body.addLayout(row)
        body.addSpacing(10)
        self.local_hint = f'{BAND_COUNT} 根柱子按频率从低到高排列。仅在此页分析电脑声音，不使用麦克风，也不保存音频。'
        self.hint = label(self.local_hint, 12, GRAY)
        self.hint.setWordWrap(True)
        body.addWidget(self.hint)
        self.remote = False

    def device(self, data):
        remote = bool(data.get('live'))
        if remote != self.remote:
            self.remote = remote
            self.bars.setVisible(not remote)
            self.other_source.setVisible(remote)
            self.source.setText('手机或 Mac' if remote else 'Windows 默认输出')
            self.hint.setText('电脑已暂停分析声音。请在发送端停止律动，即可切回电脑音源。'
                              if remote else self.local_hint)
            self.status.setText('等待播放')
        if remote:
            self.status.setText('正在律动' if data.get('playing') else '等待声音')


class ConnectionSheet(QDialog):
    def __init__(self, owner, title, icon):
        super().__init__(owner, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(title)
        self.setFixedWidth(514)
        frame = QFrame()
        frame.setObjectName('sheet')
        frame.setStyleSheet('#sheet{background:white;border:1px solid #DEDFE2;border-radius:18px}')
        shadow = QGraphicsDropShadowEffect(frame)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 43))
        frame.setGraphicsEffect(shadow)
        layout(True, self, margins=(24, 24, 24, 28)).addWidget(frame)
        self.body = layout(True, frame, margins=(26, 24, 26, 24))
        header = layout(space=10)
        header.addWidget(picture(icon, 25))
        header.addWidget(label(title, 20, bold=True))
        header.addStretch()
        self.dismiss = button('', self.reject, """
            QPushButton {background:#F3F3F4;border:0;border-radius:13px}
            QPushButton:hover {background:#E6E7E9}
            QPushButton:focus {border:1px solid #BBBCC2}
        """, 26)
        self.dismiss.setFixedWidth(26)
        self.dismiss.setIcon(QIcon(glyph('close', 16, '#53555A')))
        self.dismiss.setAccessibleName('关闭' + title)
        self.dismiss.setToolTip('关闭 (Esc)')
        self.dismiss.setDefault(True)
        header.addWidget(self.dismiss)
        self.body.addLayout(header)
        self.body.addSpacing(19)


class BluetoothPicker(ConnectionSheet):
    """Show only results of the current explicit scan. No default selection."""
    def __init__(self, owner):
        super().__init__(owner, '选择蓝牙设备', 'bluetooth')
        self.owner = owner
        self.dismiss.setDefault(False)
        self.dismiss.setAutoDefault(False)
        self.choices = []
        self.busy = False
        row = layout(space=10)
        self.status = label('', 13, '#55575A')
        self.status.setWordWrap(True)
        row.addWidget(self.status, 1)
        self.refresh = button('  重新搜索', self.search, """
            QPushButton {background:#F1F1F3;color:#28292D;border:0;padding:0 12px;border-radius:8px}
            QPushButton:hover {background:#E4E5E7}
            QPushButton:focus {border:1px solid #BBBCC2}
            QPushButton:disabled {color:#9A9BA1}
        """, 32)
        self.refresh.setAutoDefault(False)
        self.refresh.setIcon(QIcon(glyph('retry', 15, '#52535A')))
        row.addWidget(self.refresh)
        self.body.addLayout(row)
        self.body.addSpacing(13)
        self.list = QScrollArea()
        self.list.setWidgetResizable(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setStyleSheet('QScrollArea {border:0;background:white}')
        self.body.addWidget(self.list)
        self.pin_token = None
        self.pin_form = QFrame()
        form = layout(True, self.pin_form, space=10)
        form.addStretch()
        form.addWidget(label('请输入小屏上的六位配对码', 15, bold=True))
        self.pin = QLineEdit()
        self.pin.setAccessibleName('六位蓝牙配对码')
        self.pin.setEchoMode(QLineEdit.Password)
        self.pin.setInputMethodHints(Qt.ImhDigitsOnly | Qt.ImhNoPredictiveText | Qt.ImhSensitiveData)
        self.pin.setMaxLength(6)
        self.pin.setValidator(QRegularExpressionValidator(QRegularExpression('[0-9]{6}'), self.pin))
        self.pin.setFixedHeight(42)
        self.pin.setAlignment(Qt.AlignCenter)
        self.pin.setFont(font(22, latin=True))
        self.pin.setStyleSheet("""
            QLineEdit {background:#F5F5F6;border:1px solid #E0E1E3;border-radius:9px;color:#222326}
            QLineEdit:focus {border-color:#75767B}
        """)
        form.addWidget(self.pin)
        actions = layout(space=8)
        actions.addStretch()
        self.cancel_pin = button('取消', self.abort_pin)
        self.cancel_pin.setAutoDefault(False)
        actions.addWidget(self.cancel_pin)
        self.confirm_pin = button('配对', self.submit_pin, """
            QPushButton {background:#222326;color:white;border:0;border-radius:8px;padding:0 21px}
            QPushButton:hover {background:#38393B}
            QPushButton:disabled {background:#E4E4E7;color:#83848B}
        """)
        self.confirm_pin.setAutoDefault(False)
        actions.addWidget(self.confirm_pin)
        form.addLayout(actions)
        form.addStretch()
        self.pin_form.hide()
        self.body.addWidget(self.pin_form)
        self.pin.textChanged.connect(lambda: self.confirm_pin.setEnabled(self.pin.hasAcceptableInput()))
        self.pin.returnPressed.connect(self.submit_pin)
        self.body.addSpacing(16)
        self.body.addWidget(divider())
        self.body.addSpacing(14)
        self.instructions = '首次无线配对时，请在助手中输入小屏上的六位配对码。通过 USB 绑定过的小屏可以直接连接。'
        self.hint = label(self.instructions, 12, GRAY)
        self.hint.setWordWrap(True)
        self.body.addWidget(self.hint)
        self.rejected.connect(self.cancel)

    def ask_pin(self, token):
        self.pin_token = token
        self.list.hide()
        self.refresh.hide()
        self.pin_form.setFixedHeight(self.list.height())
        self.pin_form.show()
        self.pin.setText('')
        self.confirm_pin.setEnabled(False)
        self.status.setText('正在与 Mochi  ·  ' + self.suffix + ' 配对')
        self.hint.setText('请尽快输入，保留开头的零。助手不会保存配对码。')
        self.activateWindow()
        self.raise_()
        self.pin.setFocus(Qt.OtherFocusReason)

    def clear_pin(self):
        self.pin_token = None
        self.pin.setText('')
        self.pin_form.hide()
        self.list.show()
        self.refresh.show()
        self.hint.setText(self.instructions)

    def submit_pin(self):
        if self.pin_token is None or not self.pin.hasAcceptableInput():
            return
        accepted = self.owner.hub.submit_pin(self.pin_token, self.pin.text())
        self.clear_pin()
        self.status.setText('正在验证配对码…' if accepted else '配对请求已结束')

    def abort_pin(self):
        self.cancel()
        self.error('配对已取消，请重新选择设备')

    def results(self, devices, hint=''):
        panel = QWidget()
        panel.setStyleSheet('background:white')
        items = layout(True, panel, space=5)
        self.choices.clear()
        if not devices:
            empty = label(hint or '未找到小屏，请检查供电和蓝牙后重新搜索', 13, GRAY)
            empty.setAlignment(Qt.AlignCenter)
            empty.setWordWrap(True)
            items.addWidget(empty)
        else:
            for device in devices:
                suffix = device.address[-8:]
                pick = button('', lambda checked, d=device: self.choose(d), """
                    QPushButton {background:#F6F6F7;border:1px solid transparent;border-radius:11px}
                    QPushButton:hover {background:#ECEDEF}
                    QPushButton:pressed {background:#E5E6E8}
                    QPushButton:focus {border-color:#93959C}
                """, 62)
                pick.setAutoDefault(False)
                pick.setAccessibleName(f'连接 {device.name}，地址末尾 {suffix}，信号 {device.rssi} dBm')
                row = layout(False, pick, 13, (15, 0, 13, 0))
                row.addWidget(picture('face', 25, '#52545B'))
                details = layout(True, space=2)
                details.addStretch()
                details.addWidget(label(device.name, 16, bold=True, latin=True))
                details.addWidget(label(suffix, 12, GRAY, latin=True))
                details.addStretch()
                row.addLayout(details)
                row.addStretch()
                row.addWidget(label(f'{device.rssi} dBm', 13, '#595B61', latin=True))
                row.addSpacing(9)
                row.addWidget(label('连接', 13, bold=True))
                row.addWidget(picture('next', 15, '#666871'))
                items.addWidget(pick)
                self.choices.append(pick)
            items.addStretch()
        self.list.setWidget(panel)
        rows = min(3, max(2, len(devices)))
        self.list.setFixedHeight(67 * rows - 5)
        self.setFixedHeight(380 + 67 * (rows - 2))
        self.busy = False
        self.refresh.setEnabled(True)
        self.status.setText(f'找到 {len(devices)} 台小屏，点选即可连接' if devices else '未找到可用设备')

    def search(self):
        self.results([], '正在搜索附近的 Mochi…')
        self.busy = True
        self.refresh.setEnabled(False)
        self.status.setText('请保持小屏通电')
        self.owner.connection_status('正在搜索蓝牙设备…')
        self.owner.hub.search_ble()

    def choose(self, device):
        if self.busy:
            return
        self.busy = True
        self.refresh.setEnabled(False)
        for pick in self.choices:
            pick.setEnabled(False)
        self.suffix = device.address[-8:]
        self.status.setText('正在连接 Mochi  ·  ' + self.suffix)
        self.owner.hub.select_ble(device)

    def error(self, message):
        self.clear_pin()
        self.busy = False
        self.refresh.setEnabled(True)
        for pick in self.choices:
            pick.setEnabled(True)
        self.status.setText(message)
        if not self.choices:
            self.results([], '请打开电脑蓝牙，让小屏靠近电脑后再试')
            self.status.setText(message)

    def cancel(self):
        self.clear_pin()
        self.busy = False
        self.owner.hub.disconnect_ble()
        self.owner.connection_pending()


class HotspotForm(QWidget):
    """The device never returns its password. Only a new entry can be submitted."""
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.pending = None
        self.unavailable = '请通过 USB 或蓝牙连接小屏。'
        body = layout(True, self, space=7)
        header = layout()
        header.addWidget(label('修改热点密码', 14, bold=True))
        header.addStretch()
        self.reveal = button('显示密码', self.toggle, height=24)
        self.reveal.setCheckable(True)
        self.reveal.setAutoDefault(False)
        header.addWidget(self.reveal)
        body.addLayout(header)
        inputs = layout(space=8)
        self.password, self.confirm = QLineEdit(), QLineEdit()
        for field, title in ((self.password, '新密码'), (self.confirm, '再次输入新密码')):
            field.setAccessibleName(title)
            field.setPlaceholderText(title)
            field.setFont(font(13))
            field.setFixedHeight(36)
            field.setEchoMode(QLineEdit.Password)
            field.setInputMethodHints(Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase)
            palette = field.palette()
            palette.setColor(QPalette.PlaceholderText, QColor('#777A81'))
            field.setPalette(palette)
            field.setStyleSheet("""
                QLineEdit {background:white;color:#222326;border:1px solid #D9DADD;border-radius:8px;padding:0 10px}
                QLineEdit:focus {border-color:#74767C}
                QLineEdit:disabled {background:#F6F6F7;border-color:#EBEBEE}
            """)
            field.textChanged.connect(self.validate)
            inputs.addWidget(field, 1)
        self.password.returnPressed.connect(self.confirm.setFocus)
        self.confirm.returnPressed.connect(self.submit)
        body.addLayout(inputs)
        actions = layout(space=10)
        self.feedback = label('', 12, GRAY)
        self.feedback.setWordWrap(True)
        self.feedback.setMinimumHeight(36)
        actions.addWidget(self.feedback, 1)
        self.save = button('保存密码', self.submit, """
            QPushButton {background:#222326;color:white;border:0;border-radius:8px;padding:0 15px}
            QPushButton:hover {background:#38393B}
            QPushButton:focus {border:2px solid #75767B}
            QPushButton:disabled {background:#EDEDEF;color:#88898E}
        """)
        self.save.setAutoDefault(False)
        actions.addWidget(self.save)
        body.addLayout(actions)
        self.validate()

    def toggle(self, visible):
        self.reveal.setText('隐藏密码' if visible else '显示密码')
        for field in (self.password, self.confirm):
            field.setEchoMode(QLineEdit.Normal if visible else QLineEdit.Password)

    def clear(self):
        self.reveal.setChecked(False)
        self.toggle(False)
        self.password.setText('')
        self.confirm.setText('')
        self.validate()

    def device(self, ready, data):
        reason = ''
        if not ready:
            reason = '请通过 USB 或蓝牙连接小屏。'
        elif data.get('apKey') is not True:
            reason = '修改密码需要 v1.1.1 或更高版本的小屏固件。'
        if self.unavailable != reason:
            self.unavailable = reason
            self.clear()

    def note(self, text, color=GRAY):
        self.feedback.setText(text)
        self.feedback.setStyleSheet(f'color:{color};background:transparent')

    def validate(self):
        enabled = not self.unavailable and self.pending is None
        for control in (self.password, self.confirm, self.reveal):
            control.setEnabled(enabled)
        text, confirm = self.password.text(), self.confirm.text()
        valid = valid_password(text)
        self.save.setEnabled(enabled and valid and text == confirm)
        if self.unavailable:
            self.note(self.unavailable)
        elif self.pending is not None:
            self.note('正在等待小屏确认…')
        elif text and not valid:
            self.note('请填 8–63 位半角英文字母、数字或符号，不含空格。', '#AB4928')
        elif confirm and text != confirm:
            self.note('两次输入的密码不一致。', '#AB4928')
        else:
            self.note('8–63 位半角英文字母、数字或符号，不含空格。\n修改后请用新密码重新加入热点。')

    def submit(self):
        if not self.save.isEnabled():
            return
        self.pending = self.hub.change_password(self.password.text())
        self.clear()
        if self.pending is None:
            self.note('未发送，请确认小屏连接后重试。', '#AB4928')

    def result(self, token, result):
        if token is not self.pending:
            return
        self.pending = None
        self.validate()
        if result == 'saved':
            self.note('密码已保存。请用新密码重新加入热点。', '#137751')
        elif result == 'same':
            self.note('与当前密码相同，热点保持连接。', '#137751')
        elif result == 'failed':
            self.note('小屏未保存密码。请确认没有设备在传图后重试。', '#AB4928')
        else:
            self.note('未收到确认，请在小屏上查看热点信息。', '#AB4928')


class ConnectionGuide(ConnectionSheet):
    """Connect other clients or change the hotspot over USB or authenticated BLE."""
    def __init__(self, owner):
        super().__init__(owner, '连接手机和 Mac', 'devices')
        self.setFixedHeight(540)
        self.dismiss.setDefault(False)
        self.dismiss.setAutoDefault(False)
        body = self.body
        body.addWidget(label('通过蓝牙连接', 14, bold=True))
        body.addSpacing(6)
        intro = label('在助手里搜索并点选 Mochi，首次配对需输入小屏上的六位码。小屏一次只能连接一台蓝牙设备。', 13, '#5D6066')
        intro.setWordWrap(True)
        body.addWidget(intro)
        body.addSpacing(12)
        body.addWidget(divider())
        body.addSpacing(12)
        body.addWidget(label('通过 Wi-Fi 热点连接', 14, bold=True))
        body.addSpacing(10)
        status = QFrame()
        status.setObjectName('hotspot')
        status.setMinimumHeight(70)
        status.setStyleSheet('#hotspot{background:#F5F5F6;border-radius:12px}')
        summary = layout(False, status, 10, (15, 14, 15, 14))
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        summary.addWidget(self.dot)
        details = layout(True, space=3)
        self.status = label('', 14, bold=True)
        self.details = label('', 12, GRAY)
        details.addWidget(self.status)
        details.addWidget(self.details)
        summary.addLayout(details, 1)
        self.pair = button('显示热点信息', lambda: owner.send('PAIR'), """
            QPushButton {background:#222326;color:#FFF;border:0;padding:0 15px;border-radius:9px}
            QPushButton:hover {background:#38393B}
            QPushButton:pressed {background:#111}
            QPushButton:focus {border:2px solid #75767B}
            QPushButton:disabled {background:#E4E4E7;color:#83848B}
        """)
        self.pair.setAutoDefault(False)
        self.pair.setToolTip('让小屏显示 Wi-Fi 名称和密码 15 秒')
        summary.addWidget(self.pair)
        body.addWidget(status)
        body.addSpacing(12)
        text = label('加入小屏上显示的 Mochi- 热点，若提示无法上网，请保持连接。', 13, '#5D6066')
        text.setWordWrap(True)
        body.addWidget(text)
        browser = layout(space=6)
        browser.addWidget(label('用浏览器打开', 13, '#5D6066'))
        self.address = label('http://192.168.4.1', 14, bold=True, latin=True)
        self.address.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        browser.addWidget(self.address)
        browser.addStretch()
        body.addSpacing(3)
        body.addLayout(browser)
        body.addSpacing(12)
        body.addWidget(divider())
        body.addSpacing(10)
        self.form = HotspotForm(owner.hub)
        body.addWidget(self.form)
        self.finished.connect(self.form.clear)

    def device(self, ready, data):
        self.form.device(ready, data)
        available = ready and data.get('ap', False)
        self.pair.setEnabled(available)
        self.dot.setStyleSheet('border-radius:4px;background:' + ('#22A575' if available else '#A8AAB0'))
        if not ready:
            self.status.setText('尚未连接小屏')
            self.details.setText('请先用 USB 或蓝牙连接小屏')
        elif not available:
            self.status.setText('热点未开启')
            self.details.setText('请尝试重新设置密码' if data.get('apKey') is True else '请重新给小屏通电后再试')
        else:
            clients = data.get('stations')
            self.status.setText('小屏热点已开启')
            if type(clients) is int and clients >= 0:
                self.details.setText(f'{clients} 台设备已接入' if clients else '等待设备加入')
            else:
                self.details.setText('可以连接手机或 Mac')
            if data.get('pair'):
                self.status.setText('热点信息已显示在小屏上')


class TitleBar(QWidget):
    def __init__(self, owner, sidebar):
        super().__init__()
        self.owner = owner
        self.setFixedHeight(52)
        if sidebar:
            row = layout(False, self, 8, (19, 0, 0, 0))
            for text, action, color, symbol in [
                    ('关闭', owner.close, '#FF6059', '×'),
                    ('最小化', owner.showMinimized, '#FFBD44', '−'),
                    ('最大化或还原', owner.toggle_maximized, '#29C840', '+')]:
                b = button(symbol, action, f"""
                    QPushButton {{background:{color};border:1px solid rgba(0,0,0,18);border-radius:6px;color:transparent}}
                    QPushButton:hover, QPushButton:focus {{color:rgba(0,0,0,150)}}
                """, 13)
                b.setFixedWidth(13)
                b.setFont(font(10, True, True))
                b.setToolTip(text)
                b.setAccessibleName(text)
                b.setFocusPolicy(Qt.NoFocus)
                row.addWidget(b)
            row.addStretch()
        else:
            row = layout(False, self, margins=(0, 0, 21, 0))
            row.addStretch()
            self.connect_devices = button('  连接手机和 Mac', owner.show_guide, height=30)
            self.connect_devices.setIcon(QIcon(glyph('devices', 18, '#56585E')))
            self.connect_devices.setIconSize(QSize(18, 18))
            self.connect_devices.setAccessibleName('连接手机和 Mac')
            self.connect_devices.setFocusPolicy(Qt.TabFocus)
            row.addWidget(self.connect_devices)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.owner.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.owner.toggle_maximized()


class Window(QWidget):
    def __init__(self, hub):
        super().__init__()
        self.hub, self.state = hub, {}
        self.pending = None
        self.status = BLE_IDLE if hub.transport == 'ble' else '正在检查设备…'
        self.setWindowTitle('Mochi · 桌面助手')
        self.setWindowIcon(QIcon(glyph('logo', 48)))
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowSystemMenuHint |
                            Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(800, 552)
        self.resize(902, 604)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()
        row = layout(False, self, 0, (1, 1, 1, 1))
        side = QWidget()
        side.setFixedWidth(210)
        row.addWidget(side)
        sidebar = layout(True, side)
        sidebar.addWidget(TitleBar(self, True))
        self.make_sidebar(sidebar)
        main = layout(True)
        row.addLayout(main, 1)
        self.header = TitleBar(self, False)
        main.addWidget(self.header)
        self.guide = ConnectionGuide(self)
        self.picker = BluetoothPicker(self)
        column = QWidget()
        column.setMaximumWidth(1000)
        center = layout()
        center.addStretch(0)
        center.addWidget(column, 1)
        center.addStretch(0)
        main.addLayout(center, 1)
        column.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        content = layout(True, column, margins=(44, 6, 44, 36))
        head = layout()
        self.title = label(MODES['clock'], 23, bold=True)
        self.sync = label('等待设备', 12, GRAY)
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.sync)
        content.addLayout(head)
        content.addSpacing(25)
        self.pages = QStackedWidget()
        self.clock = WeatherPage(hub)
        self.face = FacePage(self.choose_face)
        self.photo = PhotoPage(hub, self.send)
        self.focus = FocusPage(self.send)
        self.music = MusicPage(hub)
        self.views = {'clock': self.clock, 'face': self.face, 'photo': self.photo,
                      'focus': self.focus, 'music': self.music}
        for view in self.views.values():
            self.pages.addWidget(view)
        content.addWidget(self.pages, 1)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(16, 16)
        self.grip.setStyleSheet('background:transparent')
        self.select('clock')
        self.device({})
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(150)

    def make_sidebar(self, side):
        menu = layout(True, space=2, margins=(12, 2, 12, 10))
        side.addLayout(menu, 1)
        brand = layout(space=7, margins=(8, 0, 0, 5))
        brand.addWidget(picture('logo', 26))
        brand.addWidget(label('Mochi', 19, bold=True, latin=True))
        self.version = label('v' + APP_VERSION, 12, GRAY, latin=True)
        self.version.setAccessibleName('Windows 助手版本 ' + APP_VERSION)
        brand.addWidget(self.version)
        brand.addStretch()
        menu.addLayout(brand)
        self.nav = {}
        for key, title in MODES.items():
            b = button('  ' + title, lambda checked, k=key: self.navigate(k), """
                QPushButton {color:#292A2D;border:0;background:transparent;text-align:left;padding:0 11px;border-radius:9px}
                QPushButton:hover {background:#EBEBEC}
                QPushButton:checked {background:#E4E4E6;color:#17181B}
                QPushButton:focus {border:1px solid #B4B5B6;padding-left:10px}
            """, 34)
            b.setIcon(QIcon(glyph(key, 19)))
            b.setIconSize(QSize(19, 19))
            b.setFont(font(14))
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setAccessibleName(title)
            self.nav[key] = b
            menu.addWidget(b)
        self.badges = {}
        for key in ('photo', 'focus'):
            badge = label('', 12, '#545760', True)
            badge.setParent(self.nav[key])
            badge.setGeometry(121, 5, 55, 24)
            badge.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
            badge.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.badges[key] = badge
        menu.addStretch()
        controls = layout(True, margins=(9, 0, 9, 0))
        menu.addLayout(controls)
        row = layout(space=7)
        row.addWidget(picture('sun', 17, '#55575A'))
        row.addWidget(label('屏幕亮度', 13))
        row.addStretch()
        self.light = label('—', 13, GRAY, latin=True)
        row.addWidget(self.light)
        controls.addLayout(row)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setAccessibleName('屏幕亮度')
        self.slider.setRange(0, 100)
        self.slider.setFixedHeight(27)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.slider.setStyleSheet("""
            QSlider::groove:horizontal {height:4px;background:#D9D9DC;border-radius:2px}
            QSlider::sub-page:horizontal {background:#454649;border-radius:2px}
            QSlider::sub-page:horizontal:disabled {background:#BFBFC1}
            QSlider::handle:horizontal {background:#FFF;border:1px solid #C8C9CA;border-radius:7px;width:14px;margin:-6px 0}
            QSlider::handle:horizontal:focus {border-color:#65676A}
        """)
        self.send_light = QTimer(self)
        self.send_light.setSingleShot(True)
        self.send_light.timeout.connect(lambda: self.send(f'BRIGHT {self.slider.value()}'))
        self.slider.valueChanged.connect(self.change_light)
        self.slider.sliderPressed.connect(self.send_light.stop)
        self.slider.sliderReleased.connect(lambda: self.send_light.start(0))
        controls.addWidget(self.slider)
        controls.addSpacing(5)
        row = layout(space=7)
        row.addWidget(picture('power', 17, '#55575A'))
        self.home_title = label('开机页面', 13)
        row.addWidget(self.home_title)
        row.addStretch()
        controls.addLayout(row)
        controls.addSpacing(5)
        self.home = Segments({'clock': '时钟', 'face': 'Mochi', 'photo': '图片'},
                             'clock', lambda k: self.send('HOME ' + k), True)
        for key, option in self.home.buttons.items():
            option.setToolTip(HOME_MODES[key])
            option.setAccessibleName(HOME_MODES[key])
        controls.addWidget(self.home)
        controls.addSpacing(2)
        self.pair = button('  显示热点信息', lambda: self.send('PAIR'), """
            QPushButton {background:transparent; border:0;border-radius:8px;text-align:left;padding:0 10px;color:#46474B}
            QPushButton:hover {background:#EAEAEB}
            QPushButton:disabled {color:#9B9CA0}
            QPushButton:focus {border:1px solid #B8B9BB}
        """, 34)
        self.pair.setToolTip('在小屏上显示 Wi-Fi 名称、密码和控制页地址，15 秒后恢复')
        self.pair.setIcon(QIcon(glyph('wifi', 18)))
        self.pair.setIconSize(QSize(18, 18))
        hotspot = layout(space=3)
        hotspot.addWidget(self.pair, 1)
        self.edit_hotspot = button('改密码', self.show_password, """
            QPushButton {background:transparent;color:#52545B;border:0;padding:0 7px;border-radius:7px}
            QPushButton:hover {background:#EAEAEB}
            QPushButton:focus {border:1px solid #B8B9BB}
        """, 30)
        self.edit_hotspot.setAccessibleName('修改 Wi-Fi 热点密码')
        self.edit_hotspot.setToolTip('打开热点设置，修改小屏的 Wi-Fi 密码')
        hotspot.addWidget(self.edit_hotspot)
        menu.addLayout(hotspot)
        bottom = layout(True, margins=(9, 2, 9, 2))
        menu.addLayout(bottom)
        bottom.addWidget(divider())
        bottom.addSpacing(7)
        connection = layout(space=7)
        connection.addWidget(picture('link', 17, '#55575A'))
        connection.addWidget(label('连接方式', 13))
        connection.addStretch()
        self.retry = button('', self.retry_connection, """
            QPushButton {color:#3A3B40;background:transparent;border:0;border-radius:6px}
            QPushButton:hover {background:#E5E5E7}
            QPushButton:focus {border:1px solid #ABADB2}
        """, 24)
        self.retry.setIconSize(QSize(15, 15))
        self.connection_action()
        connection.addWidget(self.retry)
        bottom.addLayout(connection)
        bottom.addSpacing(6)
        self.transport = Segments(TRANSPORTS, self.hub.transport, self.change_transport, True)
        for key, tip in {
                'usb': '仅通过 USB 数据线连接',
                'ble': '切到蓝牙后，点「搜索」并选择要连接的 Mochi。'
        }.items():
            self.transport.buttons[key].setToolTip(tip)
        bottom.addWidget(self.transport)
        bottom.addSpacing(7)
        meta = layout(space=8)
        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        meta.addWidget(self.dot)
        self.usb = label('', 13, '#535458')
        self.usb.setWordWrap(True)
        self.usb.setMaximumHeight(37)
        meta.addWidget(self.usb, 1)
        self.signal = label('', 11, GRAY, latin=True)
        self.signal.hide()
        self.signal.setToolTip('搜索到设备时的蓝牙信号强度。越接近 0，信号越强。')
        meta.addWidget(self.signal)
        bottom.addLayout(meta)

    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def show_guide(self):
        self.guide.adjustSize()
        self.guide.open()
        self.guide.dismiss.setFocus(Qt.TabFocusReason)

    def show_password(self):
        self.show_guide()
        if self.guide.form.password.isEnabled():
            self.guide.form.password.setFocus(Qt.TabFocusReason)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        shape = QPainterPath()
        radius = 0 if self.isMaximized() else 15
        shape.addRoundedRect(bounds, radius, radius)
        p.setClipPath(shape)
        p.fillRect(self.rect(), Qt.white)
        p.fillRect(0, 0, 211, self.height(), QColor('#F6F6F7'))
        p.setPen(QColor('#E9E9EA'))
        p.drawLine(211, 0, 211, self.height())
        p.setClipping(False)
        p.setPen(QColor('#DADBDE'))
        p.drawPath(shape)

    def resizeEvent(self, event):
        if hasattr(self, 'grip'):
            self.grip.move(self.width() - 19, self.height() - 19)

    def send(self, text):
        if self.state and self.hub.connected:
            self.hub.cmd.put(text)

    def change_transport(self, key):
        if key != self.hub.transport:
            self.hub.set_transport(key)
            self.connection_pending()

    def retry_connection(self):
        if self.hub.transport == 'ble':
            if not self.hub.connected:
                self.picker.search()
                self.picker.adjustSize()
                self.picker.open()
                self.picker.dismiss.setFocus(Qt.TabFocusReason)
                return
            self.hub.disconnect_ble()
        else:
            self.hub.retry_connection()
        self.connection_pending()

    def connection_action(self):
        if self.hub.transport == 'usb':
            action, hint, icon = '', '重试 USB 连接', 'retry'
        elif self.hub.connected:
            action, hint, icon = '断开', '断开当前蓝牙连接', None
        else:
            action, hint, icon = '搜索', '搜索附近的 Mochi 蓝牙设备', 'search'
        if self.retry.toolTip() == hint:
            return
        self.retry.setFixedWidth(64 if action else 24)
        self.retry.setText(action)
        self.retry.setIcon(QIcon(glyph(icon, 15, '#55575A')) if icon else QIcon())
        self.retry.setToolTip(hint)
        self.retry.setAccessibleName(hint)

    def connection_pending(self):
        self.status = BLE_IDLE if self.hub.transport == 'ble' else '正在检查设备…'
        self.device({})

    def connection_status(self, text):
        self.status = text.strip()
        self.usb.setToolTip(self.status)
        # Reserve up to two lines for errors without shrinking sidebar controls.
        metrics = self.usb.fontMetrics()
        self.usb.setText(metrics.elidedText(self.status, Qt.ElideRight, 274))

    def change_light(self, n):
        self.light.setText(f'{n}%')
        if not self.slider.isSliderDown():
            self.send_light.start(180)

    def select(self, key):
        for k, b in self.nav.items():
            b.setChecked(k == key)
        self.title.setText(MODES[key])
        self.pages.setCurrentWidget(self.views[key])
        self.hub.music_visible(key == 'music' and not self.music.remote)

    def navigate(self, key):
        self.select(key)
        self.request_page(key)

    def choose_face(self, index):
        self.face.display(index)
        self.request_page('face', index)

    def request_page(self, key, face=None):
        if self.state and self.hub.connected:
            self.pending = (key, face, time.monotonic() + 3)
            self.sync.setText('正在切换…')
            self.send('MODE ' + key if face is None else f'FACE {face}')

    def device(self, data):
        self.state = data
        ready = bool(data) and self.hub.connected
        self.music.device(data if ready else {})
        self.photo.device(data if ready else {})
        self.focus.device(data.get('focus') if ready else None)
        self.badges['focus'].setText(self.focus.badge())
        self.slider.setEnabled(ready)
        self.home.setEnabled(ready)
        self.home_title.setText('请选择开机页面' if ready and data.get('home') is None else '开机页面')
        self.pair.setEnabled(ready and data.get('ap', False))
        self.guide.device(ready, data)
        self.connection_action()
        self.connection_status(self.status)
        self.dot.setStyleSheet('border-radius:4px;background:' + ('#22A575' if ready else '#ABAEB4'))
        if not ready:
            self.pending = None
            self.signal.clear()
            self.signal.hide()
            self.send_light.stop()
            self.light.setText('—')
            self.sync.setText('本机预览')
            return
        if not self.slider.isSliderDown() and not self.send_light.isActive():
            self.slider.blockSignals(True)
            self.slider.setValue(data.get('brightness', 0))
            self.slider.blockSignals(False)
            self.light.setText(f'{self.slider.value()}%')
        self.home.select(data.get('home'))
        if self.pending:
            key, face, expires = self.pending
            # A preceding poll or a rapid second click may still be in flight.
            matches = key == data.get('mode') and (face is None or face == data.get('face'))
            if not matches and time.monotonic() < expires:
                return
        self.pending = None
        self.face.display(data.get('face'))
        if data.get('mode') in MODES:
            self.select(data['mode'])
        if data.get('mode') == 'music' and data.get('bands') != BAND_COUNT:
            self.sync.setText('请更新小屏固件')
        else:
            online = data.get('online', data.get('usb') or data.get('ble'))
            self.sync.setText('正在显示热点信息' if data.get('pair') else '已同步到设备' if online else '正在同步…')

    def poll(self):
        now = datetime.now()
        if now.replace(second=0, microsecond=0) != self.clock.banner.current_time.replace(second=0, microsecond=0):
            self.clock.banner.current_time = now
            self.clock.banner.update()
        while True:
            try:
                key, data = self.hub.notices.get_nowait()
            except Empty:
                break
            if key == 'connection_event':
                revision, key, data = data
                if revision != self.hub.revision:
                    continue
            if key == 'status':
                self.connection_status(data)
                if self.picker.isVisible() and self.picker.busy and self.picker.choices:
                    self.picker.status.setText(data)
            elif key == 'ble_pin':
                revision, token = data
                if revision == self.hub.revision and self.picker.isVisible() and self.picker.busy:
                    self.picker.ask_pin(token)
            elif key == 'ble_pin_end':
                if self.picker.pin_token is data:
                    self.picker.clear_pin()
                    self.picker.status.setText('配对请求已结束')
            elif key == 'ble_devices':
                revision, devices = data
                if revision == self.hub.revision and self.picker.isVisible():
                    self.picker.results(devices)
                    self.connection_status('请选择小屏' if devices else '未找到附近的小屏')
            elif key == 'ble_error':
                revision, notice = data
                if revision == self.hub.revision:
                    self.connection_status(notice)
                    self.connection_action()
                    if self.picker.isVisible():
                        self.picker.error(notice)
            elif key == 'ble_ready':
                if data == self.hub.revision and self.hub.connected:
                    self.picker.clear_pin()
                    self.picker.busy = False
                    self.picker.accept()
                    self.connection_action()
            elif key == 'device':
                self.device(data)
            elif key == 'hotspot':
                self.guide.form.result(*data)
            elif key == 'upload':
                progress, message = data
                self.photo.progress(progress, message)
                self.badges['photo'].setText(f'{progress}%' if 0 <= progress < 100 else '')
            elif key == 'signal':
                self.signal.setText(f'{data} dBm' if isinstance(data, int) else '')
                self.signal.setVisible(isinstance(data, int))
            elif key == 'weather':
                self.clock.weather_status(data)
            elif key == 'forecast':
                self.clock.show_forecast(data)
            elif key == 'music_status' and not self.music.remote:
                self.music.status.setText(data)
        if self.focus.status == 'running':
            self.focus.tick()
            self.badges['focus'].setText(self.focus.badge())

    def closeEvent(self, event):
        self.timer.stop()
        self.guide.form.clear()
        self.picker.clear_pin()
        self.hub.music_visible(False)
        self.hub.stop.set()
        event.accept()


def run_ui(hub):
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication([])
    app.setApplicationName('Mochi')
    app.setApplicationVersion(APP_VERSION)
    app.setStyle('Fusion')
    app.setFont(font(14))
    # One serial owner per Windows user. A second launch raises the first window.
    name = 'MochiDesk-' + hashlib.sha256(str(Path.home()).encode()).hexdigest()[:20]
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    socket = QLocalSocket()
    socket.connectToServer(name)
    if socket.waitForConnected(250):
        socket.disconnectFromServer()
        return
    if not server.listen(name):
        return
    window = Window(hub)

    def focus_existing():
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            client.disconnectFromServer()
            client.deleteLater()
        if window.isMinimized():
            window.showNormal()
        window.raise_()
        window.activateWindow()

    server.newConnection.connect(focus_existing)
    app.aboutToQuit.connect(hub.stop.set)
    window.show()
    window.setFocus()
    hub.launch()
    app.exec_()
