"""Desktop spectrum for the same low-to-high bands sent to the panel."""
from math import exp
import time

from PyQt5.QtCore import QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QLinearGradient, QPainter, QPainterPath
from PyQt5.QtWidgets import QWidget

from music import BAND_COUNT


def band_colors():
    stops = [QColor(s).getRgb()[:3] for s in
             ('#43F5C0', '#25D9FA', '#478FFF', '#806AFF', '#C17BFF')]
    for index in range(BAND_COUNT):
        pos = index * (len(stops) - 1) / (BAND_COUNT - 1)
        left = min(int(pos), len(stops) - 2)
        yield tuple(round(a + (b - a) * (pos - left))
                    for a, b in zip(stops[left], stops[left + 1]))


class SpectrumBars(QWidget):
    """Only repaint while the visible spectrum or its peak markers are moving."""
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.setAccessibleName('音乐频谱，从左向右由低频到高频')
        self.setMinimumHeight(220)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.colors = tuple(band_colors())
        self.reset()

    def reset(self):
        self.levels = [0.] * BAND_COUNT
        self.peaks = [0.] * BAND_COUNT
        self.hold = [0.] * BAND_COUNT

    def showEvent(self, event):
        self.previous = time.monotonic()
        self.timer.start(33)

    def hideEvent(self, event):
        self.timer.stop()
        self.reset()

    def tick(self):
        now = time.monotonic()
        self.advance(self.hub.music_levels, min(.1, now - self.previous))
        self.previous = now

    def advance(self, values, dt):
        if not any(values) and not any(self.peaks):
            return
        # Match the panel's 166-pixel range, fast attack and slower falling caps.
        attack = 1 - exp(-dt / .024)
        for i, value in enumerate(values):
            target = value / 255
            previous = self.levels[i]
            if target > previous:
                level = previous + (target - previous) * attack
            else:
                level = max(target, previous - dt * 280 / 166)
            self.levels[i] = level
            if level >= self.peaks[i]:
                self.hold[i] = .11
                self.peaks[i] = level
            else:
                fall = max(0., dt - self.hold[i])
                self.hold[i] = max(0., self.hold[i] - dt)
                self.peaks[i] = max(level, self.peaks[i] - fall * 150 / 166)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 16, 16)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), QColor('#050816'))
        painter.setPen(Qt.NoPen)
        # Keep the panel's spacing and baseline across wider desktop windows.
        painter.scale(self.width() / 240, self.height() / 240)
        for i, rgb in enumerate(self.colors):
            # Layer translucent strokes behind the entire bar for a soft edge.
            cx, top = 15 + 14 * i, 199 - 166 * self.levels[i]
            for radius, alpha in ((12, 4), (9, 6), (7, 10), (6, 8)):
                painter.setBrush(QColor(*rgb, alpha))
                box = QRectF(cx - radius, top - radius, radius * 2, 199 - top + radius * 2)
                painter.drawRoundedRect(box, radius, radius)

        for i, rgb in enumerate(self.colors):
            level, peak = self.levels[i], self.peaks[i]
            x, top = 10 + 14 * i, 196 - 166 * level
            color = QColor(*rgb)
            highlight = QColor(*(round(c + (255 - c) * .17) for c in rgb))
            fill = QLinearGradient(0, top, 0, 202)
            fill.setColorAt(0, highlight)
            fill.setColorAt(.16, color)
            fill.setColorAt(1, color.darker(170))
            painter.setBrush(fill)
            radius = min(5, (202 - top) / 2)
            shape = QPainterPath()
            shape.moveTo(x, top + radius)
            shape.quadTo(x, top, x + radius, top)
            shape.lineTo(x + 10 - radius, top)
            shape.quadTo(x + 10, top, x + 10, top + radius)
            shape.lineTo(x + 10, 199)
            shape.quadTo(x + 10, 202, x + 7, 202)
            shape.lineTo(x + 3, 202)
            shape.quadTo(x, 202, x, 199)
            shape.closeSubpath()
            painter.drawPath(shape)
            if peak > 1 / 166:
                cap = QColor(*(round(c + (255 - c) * .6) for c in rgb))
                cap.setAlpha(min(255, round(peak * 3500)))
                painter.setBrush(cap)
                painter.drawRoundedRect(QRectF(x + 1, 189 - 166 * peak, 8, 3), 1.5, 1.5)
            depth = min(24, 202 - top)
            reflection = QLinearGradient(0, 206, 0, 206 + depth)
            reflection.setColorAt(0, QColor(*rgb, 42))
            reflection.setColorAt(.5, QColor(*rgb, 10))
            reflection.setColorAt(1, QColor(*rgb, 0))
            painter.setBrush(reflection)
            painter.drawRoundedRect(QRectF(x, 206, 10, depth), 3, 3)
