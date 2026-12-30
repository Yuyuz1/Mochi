"""Shared visual primitives and icons for the desktop pages."""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout)

INK, GRAY, HAIR = '#202123', '#747579', '#E8E8E9'
PATHS = {
    'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
    'face': '<rect x="2" y="4" width="20" height="16" rx="6"/><path d="M8 9v2m8-2v2m-6 3q2 2 4 0"/>',
    'photo': '<rect x="2.5" y="3.5" width="19" height="17" rx="4"/><path d="m3 17 5-5 4.5 4.5 4-4 5 5"/><circle cx="15.5" cy="8.5" r="1.5"/>',
    'focus': '<circle cx="12" cy="14" r="8"/><path d="M9 2h6m-3 0v4m6 2 2-2m-8 8 3-4"/>',
    'upload': '<path d="M12 16V3m-5 5 5-5 5 5M4 15v3a3 3 0 0 0 3 3h10a3 3 0 0 0 3-3v-3"/>',
    'add': '<path d="M5 12h14M12 5v14"/>',
    'play': '<path d="M6 4.5q0-1 1-.5l12 7.4q1 .6 0 1.2L7 20q-1 .5-1-.5Z" fill="#171B26"/>',
    'pause': '<path d="M8.5 5v14m7-14v14" stroke-width="4"/>',
    'link': '<path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 1 0-7-7l-1 1M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 1 0 7 7l1-1"/>',
    'retry': '<path d="M20 10a8.2 8.2 0 1 0-.8 6M20 4v6h-6"/>',
    'bluetooth': '<path d="m5.5 6.5 13 11-6.5 4V2.5l6.5 4-13 11"/>',
    'search': '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
    'next': '<path d="m9 5 7 7-7 7"/>',
    'music': '<path d="M3 10v4m4.5-8v12M12 3v18m4.5-13v8M21 10v4"/>',
    'speaker': '<path d="M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/>',
    'wifi': '<path d="M2 8q10-9 20 0M5.5 12q6.5-6 13 0M9 16q3-3 6 0"/><circle cx="12" cy="19" r=".7"/>',
    'devices': '<rect x="2" y="3.5" width="16" height="12" rx="2.5"/><path d="M10 16v4m-4 0h8"/>'
               '<rect x="14" y="8.5" width="8" height="13" rx="2" fill="white"/><path d="M17.5 18.5h1"/>',
    'close': '<path d="M6 6l12 12M6 18 18 6"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
    'power': '<path d="M12 2v9M7 5a9 9 0 1 0 10 0"/>',
    'pin': '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="2.8"/>',
    'logo': '<rect x="2" y="2" width="20" height="20" rx="6" fill="#242529" stroke="none"/>'
            '<path d="m6 15 4-5 3 4 2-2 3 3" stroke="white"/><circle cx="15.7" cy="8" r="1.1" fill="white" stroke="none"/>',
}


def glyph(name, size=18, color=INK):
    data = (f'<svg width="24" height="24" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" '
            f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round">{PATHS[name]}</svg>')
    pm = QPixmap(size * 3, size * 3)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(data.encode()).render(p)
    p.end()
    pm.setDevicePixelRatio(3)
    return pm


def font(size, bold=False, latin=False):
    f = QFont('Segoe UI' if latin else 'Microsoft YaHei UI')
    f.setPixelSize(size)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def label(text='', size=14, color=INK, bold=False, latin=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setFont(font(size, bold, latin))
    w.setStyleSheet(f'color:{color};background:transparent;')
    return w


def picture(name, size=18, color=INK):
    w = label()
    w.setPixmap(glyph(name, size, color))
    return w


def layout(vertical=False, owner=None, space=0, margins=(0, 0, 0, 0)):
    row = (QVBoxLayout if vertical else QHBoxLayout)(owner)
    row.setContentsMargins(*margins)
    row.setSpacing(space)
    return row


def divider():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet('background:' + HAIR)
    return line


def button(text, action, style='', height=34):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setFont(font(13))
    b.setFixedHeight(height)
    b.setStyleSheet(style or """
        QPushButton {background:transparent; color:#5C5D62; border:0; padding:0 10px; border-radius:7px}
        QPushButton:hover {background:#F0F0F0;color:#222}
        QPushButton:disabled {color:#ABACAE}
        QPushButton:focus {border:1px solid #BCBEC1}
    """)
    b.clicked.connect(action)
    return b


class Segments(QFrame):
    """Small exclusive buttons with a quiet, native-style selection."""
    def __init__(self, choices, selected, changed, sidebar=False):
        super().__init__()
        self.setObjectName('track')
        self.setStyleSheet('#track {background:' + ('#E9E9EB' if sidebar else '#F1F1F2') + ';border-radius:9px}')
        if sidebar:
            self.setFixedHeight(34)
        self.group = QButtonGroup(self)
        self.buttons = {}
        row = layout(False, self, 2, (3, 3, 3, 3))
        for key, title in choices.items():
            b = button(title, lambda checked, k=key: changed(k), """
                QPushButton {color:#636467;border:1px solid transparent;border-radius:7px;padding:0 10px}
                QPushButton:hover {color:#17181A}
                QPushButton:checked {background:white;color:#1D1E20;border:1px solid #DFDFE1}
                QPushButton:disabled {color:#9A9B9F}
                QPushButton:focus {border-color:#ABADB2}
            """, 28 if sidebar else 30)
            b.setCheckable(True)
            self.group.addButton(b)
            self.buttons[key] = b
            row.addWidget(b, 1 if sidebar else 0)
        self.select(selected)

    def select(self, key):
        if key in self.buttons:
            self.buttons[key].setChecked(True)
        elif key is None and self.group.checkedButton() is not None:
            self.group.setExclusive(False)
            self.group.checkedButton().setChecked(False)
            self.group.setExclusive(True)
