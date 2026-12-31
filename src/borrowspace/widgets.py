"""Shared, keyboard-accessible desktop controls."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

ASSETS = Path(__file__).with_name("assets")
ORANGE = "#ff5a2e"
INK = "#20221f"
SYMBOLS = {
    "folder": "M2 6 Q2 4 4 4 H9 L11 7 H20 Q22 7 22 9 V18 Q22 20 20 20 H4 Q2 20 2 18 Z M2 10 H22",
    "arrow": "M4 12 H20 M14 6 L20 12 L14 18",
    "back": "M20 12 H4 M10 6 L4 12 L10 18",
    "restore": "M3 11 a9 9 0 1 1 2 7 M3 4 v7 h7 M12 8 v5 l4 2",
    "disk": "M3 12 L6 5 H18 L21 12 M3 12 H21 V18 Q21 20 19 20 H5 Q3 20 3 18 Z M6 16 H7 M10 16 H11",
    "check": "M4 12 L9 17 L20 6",
    "help": "M21.5 12 A9.5 9.5 0 1 1 2.5 12 A9.5 9.5 0 1 1 21.5 12 M9 9 C9 5 16 6 15 10 C15 12 12 12 12 14 M12 17 V17.2",
    "refresh": "M20 10 A8.2 8.2 0 1 0 19 17 M20 4 V10 H14",
    "lock": "M6 10 H18 Q20 10 20 12 V19 Q20 21 18 21 H6 Q4 21 4 19 V12 Q4 10 6 10 Z M7.5 10 V7 A4.5 4.5 0 0 1 16.5 7 V10 M12 14 V17",
    "play": "M7 4 L20 12 L7 20 Z",
    "pause": "M8 5 V19 M16 5 V19",
    "plus": "M4 12 H20 M12 4 V20",
    "shield": "M12 2 L20 5 V11 Q20 18 12 22 Q4 18 4 11 V5 Z M8.5 11.5 L11 14 L16 9",
    "open": "M13 4 H20 V11 M20 4 L10 14 M9 5 H5 Q4 5 4 6 V19 Q4 20 5 20 H18 Q19 20 19 19 V15",
}


def icon(name, color=INK):
    img = QPixmap(48, 48)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    mark = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{SYMBOLS[name]}" stroke="{color}" fill="none" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    QSvgRenderer(mark.encode()).render(painter)
    painter.end()
    return QIcon(img)


def amount(n):
    for scale, unit in [(10**12, "TB"), (10**9, "GB"), (10**6, "MB"), (1000, "KB")]:
        if n >= scale:
            return f"{n / scale:.2f}".rstrip("0").rstrip(".") + " " + unit
    return f"{n} B"


def text(value, role="body", wrap=False):
    w = QLabel()
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setText(str(value))
    w.setObjectName(role)
    w.setWordWrap(wrap)
    return w


def button(title, fn, role="outline", glyph=None):
    b = QPushButton(title)
    b.setObjectName(role)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if glyph:
        b.setIcon(icon(glyph, "#ffffff" if role in ("main", "dark") else INK))
        b.setIconSize(QSize(17, 17))
    b.clicked.connect(lambda checked=False: fn())
    return b


def box(vertical=True, role="", gap=10, pad=0):
    panel = QFrame()
    panel.setObjectName(role)
    layout = (QVBoxLayout if vertical else QHBoxLayout)(panel)
    layout.setSpacing(gap)
    layout.setContentsMargins(*((pad,) * 4 if isinstance(pad, int) else pad))
    return panel, layout


def row(*widgets, gap=10):
    w, layout = box(False, gap=gap)
    for obj in widgets:
        if obj is None:
            layout.addStretch(1)
        elif isinstance(obj, tuple):
            layout.addWidget(*obj)
        else:
            layout.addWidget(obj)
    return w


def line():
    sep = QFrame()
    sep.setObjectName("line")
    sep.setFixedHeight(1)
    return sep


def dropped_path(urls):
    """Reject remote URLs and Windows shares before asking the filesystem anything."""
    if len(urls) != 1 or not urls[0].isLocalFile() or urls[0].host():
        return None
    value = urls[0].toLocalFile()
    return value if value and not value.startswith(("//", "\\\\")) else None


class FolderBox(QPushButton):
    dropped = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("folder")
        self.setMinimumHeight(77)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Choose a source folder")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 8, 18, 8)
        badge = QLabel()
        badge.setPixmap(icon("folder", "#d64218").pixmap(26, 26))
        panel, content = box(gap=2)
        self.name = text("Choose a folder", "strong")
        self.hint = text("Or drop one here", "muted")
        content.addWidget(self.name)
        content.addWidget(self.hint)
        layout.addWidget(badge)
        layout.addSpacing(5)
        layout.addWidget(panel, 1)
        layout.addWidget(text("Browse", "action"))
        for item in self.findChildren(QWidget):
            item.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def dragEnterEvent(self, event):
        if dropped_path(event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = dropped_path(event.mimeData().urls())
        if path:
            self.dropped.emit(path)
            event.acceptProposedAction()


STYLE = """
QMainWindow,QWidget#base,QDialog {background:#f6f6f2;}
QWidget {color:#20221f;font-size:14px;}
QLabel {background:transparent;border:none;}
QLabel#brand {font-size:20px;font-weight:750;letter-spacing:-0.75px;}
QLabel#title {font-size:34px;letter-spacing:-1.2px;font-weight:700;}
QLabel#number {font-size:26px;letter-spacing:-0.8px;font-weight:700;}
QLabel#section {font-weight:650;font-size:17px;letter-spacing:-0.3px;}
QLabel#strong {font-weight:600;}
QLabel#tiny {font-size:12px;color:#636661;}
QLabel#eyebrow {font-size:11px;font-weight:700;color:#646963;letter-spacing:1.3px;}
QLabel#muted {font-size:13px;color:#636761;}
QLabel#action {font-size:13px;font-weight:650;color:#bc3a13;}
QLabel#success {color:#116b50;font-weight:600;}
QLabel#notice {color:#843a21;background:#fff0e9;border-radius:9px;padding:10px 14px;font-size:13px;}
QLabel#pill {color:#9d310f;background:#ffe8dc;padding:5px 10px;border-radius:10px;font-weight:600;font-size:12px;}
QFrame#nav {background:#fff;border-bottom:1px solid #e2e4df;}
QFrame#updateBanner {background:#fff3ea;border-bottom:1px solid #f1d9c8;}
QFrame#line {background:#e2e4df;}
QFrame#panel {background:#fff;border:1px solid #dfe1dc;border-radius:17px;}
QFrame#art {background:#edeee7;border-radius:17px;}
QFrame#subtle {background:#f2f3ee;border-radius:11px;}
QPushButton {font-weight:600;border:1px solid transparent;background:transparent;border-radius:9px;padding:9px 15px;}
QPushButton#outline {border:1px solid #d7d9d4;background:white;}
QPushButton#outline:hover,QPushButton#ghost:hover,QPushButton#tab:hover,QPushButton#mini:hover {background:#eeefeb;}
QPushButton#tab {color:#535750;padding:9px 16px;}
QPushButton#tab:checked,QPushButton#dark {background:#232520;color:#fff;}
QPushButton#dark:hover {background:#40443b;}
QPushButton#mini {padding:6px 9px;font-size:13px;}
QPushButton#main {background:#c73d12;color:white;padding:12px 22px;font-size:15px;font-weight:650;}
QPushButton#main:hover {background:#ab310b;}
QPushButton#folder {background:#fffaf7;border:1px dashed #d68364;border-radius:11px;}
QPushButton#folder:hover {background:#ffede3;}
QPushButton:pressed {background:#e3e4de;}
QPushButton:disabled, QPushButton#main:disabled {background:#ebede7;color:#858882;}
QPushButton:focus,QCheckBox:focus {border:2px solid #ad431e;}
QCheckBox {spacing:9px;border:2px solid transparent;}
QCheckBox::indicator {width:17px;height:17px;border:1px solid #a2a6a0;border-radius:5px;background:white;}
QCheckBox::indicator:checked {background:#c73d12;image:url(CHECKMARK);}
QCheckBox:disabled {color:#74766e;}
QDoubleSpinBox, QLineEdit {background:white;border:1px solid #d6d9d2;border-radius:9px;padding:8px 12px;selection-background-color:#a63c17;}
QDoubleSpinBox {font-size:22px;font-weight:650;}
QDoubleSpinBox:focus,QLineEdit:focus {border:1px solid #d24b1a;}
QProgressBar {border:0;background:#e9ebe6;border-radius:3px;min-height:6px;max-height:6px;}
QProgressBar::chunk {background:#ff6033;border-radius:3px;}
QProgressBar#drive::chunk {background:#555953;}
QTableView {background:#fff;border:1px solid #dde0d8;border-radius:8px;gridline-color:#eee;selection-background-color:#ffe5d7;selection-color:#242521;outline:none;}
QTableView::item {padding:4px 8px;border-bottom:1px solid #eeefeb;}
QHeaderView::section {text-align:left;background:#f1f2ed;font-weight:600;font-size:12px;color:#535852;padding:10px;border:0;}
QScrollArea,QScrollArea>QWidget>QWidget {background:transparent;border:0;}
QScrollBar:vertical {background:transparent;width:9px;}
QScrollBar::handle:vertical{background:#c4c6bf;border-radius:4px;min-height:25px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0px;}
QToolTip{background:#21241f;color:white;padding:5px;border:0;}
""".replace("CHECKMARK", (ASSETS / "check.svg").as_posix())
