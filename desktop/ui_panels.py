"""Local photo preparation and the two device-controlled desktop pages."""
from pathlib import Path
import time

from PyQt5.QtCore import QIODevice, QRectF, QSaveFile, QStandardPaths, Qt
from PyQt5.QtGui import QColor, QIcon, QImage, QImageIOHandler, QImageReader, QPainter, QPen
from PyQt5.QtWidgets import (QFileDialog, QFrame, QProgressBar, QSizePolicy,
                             QSpinBox, QWidget)

from photo import photo_id
from ui_common import GRAY, Segments, button, divider, font, glyph, label, layout

PANEL = '#101522'
PALE = '#B6BECE'
PRIMARY = """
    QPushButton {color:white;background:#202123;border:1px solid #202123;border-radius:9px;padding:0 15px}
    QPushButton:hover {background:#393A3D}
    QPushButton:pressed {background:#111}
    QPushButton:disabled {color:#97989E;background:#F1F1F2;border-color:#F1F1F2}
    QPushButton:focus {border:2px solid #707176}
"""
LIGHT = """
    QPushButton {color:#171B26;background:#FFF;border:0;border-radius:9px;padding:0 13px}
    QPushButton:hover {background:#E6EAF2}
    QPushButton:pressed {background:#D6DAE1}
    QPushButton:disabled {color:#828B9D;background:#2B3241}
    QPushButton:focus {border:2px solid #8E9BB6}
"""
GHOST = """
    QPushButton {color:#E5E9F2;background:transparent;border:0;border-radius:8px;padding:0 10px}
    QPushButton:hover {background:#272F42}
    QPushButton:disabled {color:#6F788D}
    QPushButton:focus {border:1px solid #8997B2}
"""


def hero(body, square):
    panel = QFrame()
    panel.setObjectName('hero')
    panel.setStyleSheet('#hero {background:' + PANEL + ';border-radius:16px}')
    row = layout(False, panel, 30, (26, 14, 24, 14))
    square.setMinimumSize(179, 179)
    square.setMaximumSize(260, 260)
    row.addWidget(square, 5)
    detail = layout(True)
    row.addLayout(detail, 5)
    body.addWidget(panel, 1)
    return detail


def read_photo(path):
    """Decode a bounded working copy, honoring camera orientation before cropping."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if bytes(reader.format()).lower() not in (b'png', b'jpg', b'jpeg', b'webp') or size.isEmpty():
        raise ValueError('请选择有效的 JPG、PNG 或 WebP 图片。')
    if size.width() * size.height() > 100_000_000:
        raise ValueError('图片太大，请先缩小到 1 亿像素以内。')
    if min(size.width(), size.height()) > 480:
        reader.setScaledSize(size.scaled(480, 480, Qt.KeepAspectRatioByExpanding))
    if reader.transformation() & QImageIOHandler.TransformationRotate90:
        size.transpose()
    image = reader.read()
    if image.isNull():
        raise ValueError('无法打开图片，请检查文件是否完整。')
    return image, size


def render_photo(image, fill):
    """Composite alpha on the panel background and export tightly packed RGB888."""
    if fill:
        side = min(image.width(), image.height())
        image = image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)
    scaled = image.scaled(240, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    screen = QImage(240, 240, QImage.Format_RGB888)
    screen.fill(QColor(PANEL))
    painter = QPainter(screen)
    painter.drawImage((240 - scaled.width()) // 2, (240 - scaled.height()) // 2, scaled)
    painter.end()
    return screen, screen.constBits().asstring(240 * 240 * 3)


def cache_path():
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)) / 'preview.rgb'


class PhotoPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.icon = glyph('photo', 46, '#8994AA')
        self.setAccessibleName('小屏图片预览')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        side = min(self.width(), self.height(), 240)
        rect = QRectF(0, 0, side, side)
        rect.moveCenter(QRectF(self.rect()).center())
        if self.image.isNull():
            painter.setPen(QPen(QColor('#515B72'), 1, Qt.DashLine))
            painter.setBrush(QColor('#192131'))
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 12, 12)
            painter.drawPixmap(int(rect.center().x()) - 23, int(rect.center().y()) - 23, self.icon)
        else:
            painter.drawImage(rect, self.image)
            painter.setPen(QColor(255, 255, 255, 28))
            painter.drawRect(rect.adjusted(.5, .5, -.5, -.5))


class PhotoPage(QWidget):
    def __init__(self, hub, send):
        super().__init__()
        self.hub, self.send = hub, send
        self.ready = self.busy = False
        self.storage = True
        self.device_id = None
        self.confirming = None
        self.source = self.saved = QImage()
        self.rgb = self.file_name = self.selection_id = None
        self.cache = cache_path()
        self.setAcceptDrops(True)
        body = layout(True, self)
        self.preview = PhotoPreview()
        detail = hero(body, self.preview)
        detail.addStretch()
        self.title = label('', 17, '#FFFFFF', True)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        detail.addWidget(self.title)
        detail.addSpacing(8)
        self.info = label('', 13, PALE)
        detail.addWidget(self.info)
        detail.addSpacing(24)
        row = layout(space=5)
        self.choose = button('选择图片', self.pick, LIGHT, 36)
        self.undo = button('撤销选择', self.discard, GHOST, 36)
        row.addWidget(self.choose)
        row.addWidget(self.undo)
        row.addStretch()
        detail.addLayout(row)
        detail.addSpacing(12)
        detail.addWidget(label('也可以拖入 JPG、PNG 或 WebP', 12, PALE))
        detail.addStretch()
        body.addSpacing(22)
        row = layout()
        row.addWidget(label('显示方式', 15, bold=True))
        row.addStretch()
        self.fit = Segments({'fill': '居中裁切', 'fit': '完整显示'}, 'fill', self.render)
        row.addWidget(self.fit)
        body.addLayout(row)
        body.addSpacing(17)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setStyleSheet('QProgressBar{background:#E8EBEF;border:0;border-radius:2px}'
                                        'QProgressBar::chunk{background:#297F67;border-radius:2px}')
        body.addWidget(self.progress_bar)
        self.rule = divider()
        body.addWidget(self.rule)
        body.addSpacing(17)
        row = layout(space=6)
        self.message = label('', 12, GRAY)
        self.message.setWordWrap(True)
        self.message.setFixedHeight(40)
        row.addWidget(self.message, 1)
        self.clear = button('清除图片', self.remove)
        row.addWidget(self.clear)
        self.upload = button('上传到小屏', self.submit, PRIMARY, 36)
        row.addWidget(self.upload)
        body.addLayout(row)
        self.refresh()

    def dragEnterEvent(self, event):
        files = event.mimeData().urls()
        if not self.busy and len(files) == 1 and files[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.load(event.mimeData().urls()[0].toLocalFile())
        event.acceptProposedAction()

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(
            self, '选择图片', '', '图片 (*.jpg *.jpeg *.png *.webp)')
        if path:
            self.load(path)

    def load(self, path):
        if self.busy:
            return
        try:
            self.source, self.dimensions = read_photo(path)
        except ValueError as exc:
            self.refresh(str(exc))
            return
        self.file_name = Path(path).name
        self.render('fill' if self.fit.buttons['fill'].isChecked() else 'fit')

    def render(self, fit):
        self.preview.image, self.rgb = render_photo(self.source, fit == 'fill')
        self.selection_id = photo_id(self.rgb)
        self.refresh()

    def discard(self):
        self.file_name = self.rgb = self.selection_id = None
        self.source = QImage()
        self.preview.image = self.saved
        self.refresh()

    def update_title(self):
        text = self.file_name or ('设备中的图片' if self.device_id else '选择一张图片')
        self.title.setToolTip(text)
        self.title.setText(self.title.fontMetrics().elidedText(text, Qt.ElideMiddle, self.title.width()))

    def resizeEvent(self, event):
        self.update_title()

    def showEvent(self, event):
        self.update_title()

    def refresh(self, note=''):
        self.confirming = None
        self.clear.setText('清除图片')
        if self.upload.styleSheet() != PRIMARY:
            self.upload.setStyleSheet(PRIMARY)
        self.update_title()
        selected = self.rgb is not None
        same = selected and self.device_id == self.selection_id
        if selected:
            size = self.dimensions
            self.info.setText(f'{size.width()} × {size.height()}  →  240 × 240')
        elif self.device_id and self.saved.isNull():
            self.info.setText('本机没有这张图片的预览')
        else:
            self.info.setText('小屏分辨率为 240 × 240 像素')
        self.choose.setText('更换图片' if selected or self.device_id else '选择图片')
        self.choose.setEnabled(not self.busy)
        self.undo.setVisible(selected and not self.busy and not same)
        self.fit.setEnabled(selected and not self.busy)
        self.clear.setVisible(not self.busy and bool(self.device_id))
        self.clear.setEnabled(self.ready and self.storage)
        self.upload.setEnabled(self.busy or (self.ready and self.storage and selected and not same))
        self.upload.setText('取消上传' if self.busy else '已保存' if same else '上传到小屏')
        self.progress_bar.setVisible(self.busy)
        self.rule.setVisible(not self.busy)
        self.preview.update()
        if not note:
            if not self.ready:
                note = '可以先预览图片，连接小屏后再上传。'
            elif not self.storage:
                note = '小屏的图片存储区不可用，暂时无法上传。'
            elif selected and not same and self.device_id:
                note = '上传成功后会替换小屏里原有的图片。'
            else:
                note = '小屏可保存一张图片，断电后仍会保留。'
        self.message.setText(note)

    def device(self, data):
        ready = isinstance(data.get('photo'), bool) and isinstance(data.get('photoId'), str)
        storage = data.get('storage', True)
        if self.ready == ready and self.storage == storage and (not ready or self.device_id == data['photoId']):
            return
        self.ready, self.storage = ready, storage
        if not ready:
            self.device_id = None
            self.saved = QImage()
            if self.rgb is None:
                self.preview.image = self.saved
            self.refresh()
            return
        previous = self.device_id
        self.device_id = data['photoId'] if data['photo'] else ''
        self.saved = QImage()
        if self.device_id == self.selection_id:
            self.saved = self.preview.image
        elif self.device_id:
            # Never display the last preview for a different image or device.
            try:
                raw = self.cache.read_bytes()
                if len(raw) == 240 * 240 * 3 and photo_id(raw) == self.device_id:
                    self.saved = QImage(raw, 240, 240, QImage.Format_RGB888).copy()
            except OSError:
                pass
        elif previous:
            try:
                self.cache.unlink(missing_ok=True)
            except OSError:
                pass
        if not self.busy and previous and previous == self.selection_id and previous != self.device_id:
            self.discard()
        elif not self.busy:
            if self.rgb is None:
                self.preview.image = self.saved
            self.refresh()

    def submit(self):
        if self.confirming:
            if self.ready and self.confirming == self.device_id:
                self.send('PHOTO CLEAR')
            self.refresh('正在清除图片…')
        elif self.busy:
            self.hub.cancel_upload()
            self.message.setText('正在取消上传…')
            self.upload.setEnabled(False)
        elif self.ready and self.storage and self.rgb:
            if self.hub.upload_photo(self.rgb):
                self.progress(0, '正在准备图片')
            else:
                self.refresh('暂时无法上传，请检查连接后重试。')

    def progress(self, percent, text):
        self.busy = 0 <= percent < 100
        if self.busy:
            self.progress_bar.setValue(percent)
            text = f'{percent}%   ·   {text}'
        elif percent == 100 and self.rgb:
            self.device_id = self.selection_id
            self.saved = self.preview.image
            # Only the 240 px rendering is cached. No source pixels, EXIF or file names.
            try:
                self.cache.parent.mkdir(parents=True, exist_ok=True)
                out = QSaveFile(str(self.cache))
                if out.open(QIODevice.WriteOnly) and out.write(self.rgb) == len(self.rgb):
                    out.commit()
            except OSError:
                pass
        self.refresh(text)

    def remove(self):
        if self.confirming:
            self.refresh()
            return
        self.confirming = self.device_id
        self.message.setText('清除小屏保存的图片和本机预览？')
        self.clear.setText('取消')
        self.upload.setText('确认清除')
        self.upload.setEnabled(True)
        self.upload.setStyleSheet(PRIMARY.replace('#202123', '#C03432').replace('#393A3D', '#A72221'))

    def hideEvent(self, event):
        if self.confirming:
            self.refresh()


PHASES = {'work': '专注', 'short': '短休息', 'long': '长休息'}
DEFAULTS = (25, 5, 15)
LIMITS = (90, 30, 60)


class FocusRing(QWidget):
    remaining = total = 1500
    rounds = 0
    work = True

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        side = min(self.width(), self.height(), 222)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.scale(side / 222, side / 222)
        color = QColor('#FF7368' if self.work else '#57DABB')
        track = QColor('#2A3345')
        ring = QRectF(-104, -104, 208, 208)
        painter.setPen(QPen(track, 9))
        painter.drawEllipse(ring)
        painter.setPen(QPen(color, 9, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(ring, 90 * 16, -int(360 * 16 * self.remaining / self.total))
        painter.setPen(Qt.NoPen)
        completed = self.rounds % 4 or (4 if self.rounds and not self.work else 0)
        for i in range(4):
            painter.setBrush(color if i < completed else QColor('#434E65'))
            painter.drawEllipse(QRectF(17 * i - 29, -48, 7, 7))
        painter.setPen(Qt.white)
        painter.setFont(font(51, True, True))
        painter.drawText(QRectF(-96, -39, 192, 70), Qt.AlignCenter, self.text())
        painter.setPen(QColor(PALE))
        painter.setFont(font(13))
        painter.drawText(QRectF(-80, 35, 160, 21), Qt.AlignCenter, f'已完成 {self.rounds} 轮')

    def text(self):
        return '%02d:%02d' % divmod(self.remaining, 60)


class FocusPage(QWidget):
    """The board owns the timer. Interpolate only between recent state packets."""
    def __init__(self, send):
        super().__init__()
        self.send = send
        self.times = DEFAULTS
        self.status = self.phase = None
        body = layout(True, self)
        self.ring = FocusRing()
        detail = hero(body, self.ring)
        detail.addStretch()
        self.title = label('', 24, '#FFF', True)
        detail.addWidget(self.title)
        detail.addSpacing(8)
        self.next = label('', 13, PALE)
        detail.addWidget(self.next)
        detail.addSpacing(26)
        row = layout(space=3)
        self.action = button('开始', self.toggle, LIGHT, 36)
        self.skip = button('跳过', lambda: send('FOCUS SKIP'), GHOST, 36)
        self.skip.setToolTip('跳到下一阶段，不增加完成轮数')
        self.reset = button('重置', self.reset_timer, GHOST, 36)
        self.reset.setToolTip('结束计时，清空轮数并回到专注')
        row.addWidget(self.action)
        row.addWidget(self.skip)
        row.addWidget(self.reset)
        row.addStretch()
        detail.addLayout(row)
        detail.addStretch()
        body.addSpacing(17)
        row = layout()
        row.addWidget(label('计时设置', 15, bold=True))
        row.addStretch()
        self.apply = button('保存时长', self.configure, PRIMARY)
        row.addWidget(self.apply)
        body.addLayout(row)
        body.addSpacing(12)
        body.addWidget(divider())
        body.addSpacing(16)
        row = layout(space=8)
        self.minutes = []
        for i, (phase, maximum, initial) in enumerate(zip(PHASES.values(), LIMITS, DEFAULTS)):
            if i:
                row.addStretch()
            row.addWidget(label(phase, 13))
            spin = QSpinBox()
            spin.setFont(font(13))
            spin.setRange(1, maximum)
            spin.setValue(initial)
            spin.setSuffix(' 分钟')
            spin.setButtonSymbols(QSpinBox.NoButtons)
            spin.setFixedSize(110, 35)
            spin.setAlignment(Qt.AlignCenter)
            spin.setAccessibleName(phase + '时长')
            spin.setToolTip(f'1 至 {maximum} 分钟')
            spin.setStyleSheet("""
                QSpinBox {color:#202124; background:#FFF; border:1px solid #DCDDE0;
                          border-radius:8px; padding:0 21px}
                QSpinBox:focus {border-color:#888B93}
                QSpinBox:disabled {color:#70747B; background:#F7F7F8; border-color:#E7E7EA}
            """)
            for x, symbol, name, step in [(2, '−', '缩短', spin.stepDown), (84, '+', '延长', spin.stepUp)]:
                key = button(symbol, step, """
                    QPushButton {color:#4D4F57; border:0; border-radius:6px}
                    QPushButton:hover {background:#F0F1F2}
                    QPushButton:disabled {color:#BBBDC3}
                """, 29)
                key.setParent(spin)
                key.setGeometry(x, 3, 24, 29)
                key.setFont(font(16, False, True))
                key.setFocusPolicy(Qt.NoFocus)
                key.setAutoRepeat(True)
                key.setAccessibleName(name + phase + '时长')
            self.minutes.append(spin)
            row.addWidget(spin)
            spin.valueChanged.connect(self.edited)
        body.addLayout(row)
        body.addSpacing(11)
        self.hint = label('', 12, GRAY)
        self.hint.setWordWrap(True)
        self.hint.setMinimumHeight(23)
        body.addWidget(self.hint)
        self.device(None)

    def values(self):
        return tuple(spin.value() for spin in self.minutes)

    def edited(self):
        self.apply.setEnabled(self.status in ('idle', 'done') and self.values() != self.times)
        if self.apply.isEnabled():
            self.hint.setText('保存时长后将回到专注待机，已完成的轮数会保留。')
            self.action.setEnabled(False)
            self.skip.setEnabled(False)
        elif self.status:
            self.hint.setText('重置后可修改时长。切换页面或断开连接不影响小屏计时。'
                              if self.status in ('running', 'paused') else
                              '每 4 轮专注后长休息一次。切换页面或断开连接不影响小屏计时。')
            self.action.setEnabled(True)
            self.skip.setEnabled(True)

    def configure(self):
        self.send('FOCUS SET %d %d %d' % self.values())

    def reset_timer(self):
        for spin, value in zip(self.minutes, self.times):
            spin.setValue(value)
        self.send('FOCUS RESET')

    def toggle(self):
        self.send('FOCUS PAUSE' if self.status == 'running' else 'FOCUS START')

    def device(self, state):
        if (not isinstance(state, dict) or state.get('phase') not in PHASES
                or state.get('status') not in ('idle', 'done', 'running', 'paused')
                or type(state.get('left')) is not int or type(state.get('rounds')) is not int
                or not isinstance(state.get('times'), (tuple, list)) or len(state['times']) != 3
                or not all(type(t) is int and 1 <= t <= lim for t, lim in zip(state['times'], LIMITS))):
            state = {}
        status = state.get('status')
        phase = state.get('phase', 'work')
        times = tuple(state.get('times', self.times))
        editable = status in ('idle', 'done')
        replace = not editable or not self.status or times != self.times or phase != self.phase
        self.times, self.status, self.phase = times, status, phase
        for spin, value in zip(self.minutes, times):
            if replace:
                spin.setValue(value)
            spin.setEnabled(editable)
            if not editable:
                spin.lineEdit().deselect()
        self.ring.total = 60 * times[list(PHASES).index(phase)]
        self.ring.work = phase == 'work'
        self.ring.rounds = state.get('rounds', 0)
        self.left = max(0, min(state.get('left', self.ring.total), self.ring.total))
        self.received = time.monotonic()
        self.ring.remaining = self.left
        self.ring.setAccessibleName(PHASES[phase] + ' ' + self.ring.text())
        self.ring.update()
        running = status == 'running'
        self.action.setText('暂停' if running else '继续' if status == 'paused' else '开始')
        self.action.setIcon(QIcon(glyph('pause' if running else 'play', 15, '#171B26')))
        self.reset.setEnabled(bool(status))
        if status:
            if status == 'done':
                heading = '休息结束' if phase == 'work' else '专注完成'
                upcoming = phase
            else:
                heading = PHASES[phase] + {'running': '中', 'paused': '已暂停', 'idle': '待机'}[status]
                upcoming = 'work' if phase != 'work' else 'short' if (self.ring.rounds + 1) % 4 else 'long'
            self.title.setText(heading)
            duration = times[list(PHASES).index(upcoming)]
            self.next.setText(f'下一阶段   ·   {PHASES[upcoming]} {duration} 分钟')
        else:
            self.title.setText('等待连接')
            self.next.setText('连接小屏后即可开始专注')
            self.action.setEnabled(False)
            self.skip.setEnabled(False)
            self.hint.setText('小屏独立计时。重新连接后将自动同步计时进度。')
        self.edited()

    def tick(self):
        elapsed = min(3, int(time.monotonic() - self.received))
        remaining = max(0, self.left - elapsed)
        if remaining != self.ring.remaining:
            self.ring.remaining = remaining
            self.ring.update()

    def badge(self):
        if self.status == 'running':
            return self.ring.text()
        return {'done': '已结束', 'paused': '已暂停'}.get(self.status, '')
