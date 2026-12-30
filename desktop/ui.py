"""Windows companion. Device I/O, audio and location requests live in Hub."""
from datetime import datetime
import hashlib
from pathlib import Path
from queue import Empty
import time

from PyQt5.QtCore import QRectF, QSize, Qt, QTimer
from PyQt5.QtGui import (QColor, QIcon, QLinearGradient, QMovie, QPainter,
                         QPainterPath, QPen, QPixmap)
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import (QApplication, QButtonGroup, QLabel,
                             QLineEdit, QPushButton, QSizeGrip, QSizePolicy, QSlider,
                             QStackedWidget, QWidget)
from modes import HOME_MODES, MODES
from music import BAND_COUNT
from music_preview import SpectrumBars
from ui_common import INK, GRAY, Segments, button, divider, font, glyph, label, layout, picture
from ui_panels import FocusPage, PhotoPage

HERE = Path(__file__).resolve().parent
TRANSPORTS = {'auto': '自动', 'usb': 'USB', 'ble': '蓝牙'}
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
        body.addSpacing(20)
        row = layout(space=8)
        row.addWidget(picture('speaker', 18))
        row.addWidget(label('Windows 默认输出', 14, bold=True))
        row.addStretch()
        self.status = label('等待播放', 13, GRAY)
        row.addWidget(self.status)
        body.addLayout(row)
        body.addSpacing(10)
        hint = label(f'{BAND_COUNT} 根柱子按频率从低到高排列。仅在此页分析电脑声音，不使用麦克风，也不保存音频。', 12, GRAY)
        hint.setWordWrap(True)
        body.addWidget(hint)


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
        self.status = '正在检查设备…'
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
        main.addWidget(TitleBar(self, False))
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
        menu.addWidget(self.pair)
        bottom = layout(True, margins=(9, 2, 9, 2))
        menu.addLayout(bottom)
        bottom.addWidget(divider())
        bottom.addSpacing(7)
        connection = layout(space=7)
        connection.addWidget(picture('link', 17, '#55575A'))
        connection.addWidget(label('连接方式', 13))
        connection.addStretch()
        self.signal = label('', 11, GRAY, latin=True)
        self.signal.setToolTip('搜索到设备时的蓝牙信号强度。越接近 0，信号越强。')
        connection.addWidget(self.signal)
        self.retry = button('', self.retry_connection, """
            QPushButton {background:transparent;border:0;border-radius:6px}
            QPushButton:hover {background:#E5E5E7}
            QPushButton:focus {border:1px solid #ABADB2}
        """, 24)
        self.retry.setFixedWidth(24)
        self.retry.setIcon(QIcon(glyph('retry', 16, '#55575A')))
        self.retry.setToolTip('重新搜索并连接设备')
        self.retry.setAccessibleName('重新搜索并连接设备')
        connection.addWidget(self.retry)
        bottom.addLayout(connection)
        bottom.addSpacing(6)
        self.transport = Segments(TRANSPORTS, self.hub.transport, self.change_transport, True)
        for key, tip in {
                'auto': '优先使用 USB，断开后自动搜索已绑定的蓝牙设备',
                'usb': '仅通过 USB 数据线连接',
                'ble': '仅通过蓝牙连接。首次使用请先用 USB 连接一次，之后通电自动重连。'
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
        bottom.addLayout(meta)

    def toggle_maximized(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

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
        self.hub.retry_connection()
        self.connection_pending()

    def connection_pending(self):
        self.status = '正在检查设备…'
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
        self.hub.music_visible(key == 'music')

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
        self.photo.device(data if ready else {})
        self.focus.device(data.get('focus') if ready else None)
        self.badges['focus'].setText(self.focus.badge())
        self.slider.setEnabled(ready)
        self.home.setEnabled(ready)
        self.home_title.setText('请选择开机页面' if ready and data.get('home') is None else '开机页面')
        self.pair.setEnabled(ready and data.get('ap', True))
        self.connection_status(self.status)
        self.dot.setStyleSheet('border-radius:4px;background:' + ('#22A575' if ready else '#ABAEB4'))
        if not ready:
            self.pending = None
            self.signal.clear()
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
            if key == 'status':
                self.connection_status(data)
            elif key == 'device':
                self.device(data)
            elif key == 'upload':
                progress, message = data
                self.photo.progress(progress, message)
                self.badges['photo'].setText(f'{progress}%' if 0 <= progress < 100 else '')
            elif key == 'signal':
                self.signal.setText(f'{data} dBm' if isinstance(data, int) else '')
            elif key == 'weather':
                self.clock.weather_status(data)
            elif key == 'forecast':
                self.clock.show_forecast(data)
            elif key == 'music_status':
                self.music.status.setText(data)
        if self.focus.status == 'running':
            self.focus.tick()
            self.badges['focus'].setText(self.focus.badge())

    def closeEvent(self, event):
        self.timer.stop()
        self.hub.music_visible(False)
        self.hub.stop.set()
        event.accept()


def run_ui(hub):
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication([])
    app.setApplicationName('Mochi')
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
