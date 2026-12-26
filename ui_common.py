"""Shared Qt controls. All coordinates in the map are working CRS metres."""

import json
import math
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableView,
    QVBoxLayout,
    QWidget,
)

ROOT = Path(__file__).resolve().parent
paths = json.loads((ROOT / "symbols.json").read_text())
TEAL = "#00797d"
INK = "#18364a"
RED = "#bc392b"
AMBER = "#a55905"
PURPLE = "#525dc4"
FONT = "Segoe UI" if __import__("os").name == "nt" else "DejaVu Sans"


def setup(app):
    app.setStyle("Fusion")
    app.setApplicationName("BATHYROOM")
    f = QFont(FONT)
    f.setPixelSize(13)
    app.setFont(f)
    pal = QPalette()
    for role, value in [
        ("Base", "#ffffff"),
        ("Window", "#ffffff"),
        ("WindowText", INK),
        ("Text", INK),
        ("ButtonText", INK),
        ("Button", "#f8fafb"),
        ("AlternateBase", "#f8fafb"),
        ("Highlight", TEAL),
        ("HighlightedText", "#ffffff"),
        ("ToolTipBase", "#18364a"),
        ("ToolTipText", "#ffffff"),
    ]:
        pal.setColor(getattr(QPalette.ColorRole, role), QColor(value))
    app.setPalette(pal)
    app.setStyleSheet("""
 QWidget{color:#20394a;font-size:13px}
 QToolTip{color:white;background:#19384a;border:0;padding:5px}
 QMenuBar,QMenu{background:white;padding:2px}QMenuBar{border-bottom:1px solid #d6dfe4}
 QMenu{border:1px solid #c8d5dd}QMenu::item{padding:6px 24px}
 QMenuBar::item{padding:4px 9px}QMenu::item:selected,QMenuBar::item:selected{background:#e5f2f3}
 QPushButton{background:white;border:1px solid #c5d2da;border-radius:3px;padding:5px 10px;min-height:16px}
 QPushButton#flat,QPushButton#nav{border:1px solid transparent;background:transparent;padding:4px 7px}
 QPushButton#nav{border:0;border-bottom:3px solid transparent;border-radius:0;font-weight:600;padding:5px 10px}
 QPushButton#nav:checked{color:#006568;background:white;border-bottom:3px solid #00838a;font-weight:600}
 QPushButton:checked,QPushButton#flat:checked{color:#00656b;background:#d7eeee;border:1px solid #a7d7d9}
 QPushButton:hover,QPushButton#flat:hover,QPushButton#nav:hover{background:#e4eff2}
 QPushButton:pressed{background:#c8e6e6}
 QPushButton#primary{color:white;background:#00777c;border-color:#00696e;font-weight:600}
 QPushButton#primary:hover{background:#005f66}
 QPushButton:disabled,QMenu::item:disabled{color:#93a3ad}
 QComboBox,QLineEdit,QSpinBox,QDoubleSpinBox{padding:4px 7px;background:white;border:1px solid #bdcdd6;border-radius:3px;min-height:17px}
 QComboBox:focus,QLineEdit:focus{border-color:#00848c}
 QAbstractItemView{outline:0;selection-background-color:#d9f0ef;selection-color:#102f45;alternate-background-color:#f8fafb}
 QTableView,QListWidget,QScrollArea{border:0;background:white}
 QTableView{font-size:12px;gridline-color:#e6ecef}
 QTableView::item{padding:0 6px;border-bottom:1px solid #e4ebee}
 QHeaderView::section{font-size:12px;color:#4c6577;background:#f5f8fa;border:0;border-right:1px solid #e0e6eb;border-bottom:1px solid #d8e2e6;padding:5px 7px}
 QSplitter::handle{background:#d6e0e5}QSplitter::handle:hover{background:#14858c}
 QGroupBox{font-weight:600;border:1px solid #dbe4e9;margin-top:12px;padding:10px 6px 4px}
 QGroupBox::title{subcontrol-origin:margin;left:9px;padding:0 3px}
 QTabWidget::pane{border:1px solid #d7e1e6}QTabBar::tab{padding:8px 11px;background:#f5f7f8;border-bottom:2px solid transparent}
 QTabBar::tab:selected{background:white;color:#007476;border-color:#00797d}
 QProgressBar{border:0;background:#deedef;min-height:8px} QProgressBar::chunk{background:#007c83}
 QScrollBar:vertical{width:11px;background:white}QScrollBar::handle:vertical{background:#becdd5;min-height:20px;border:2px solid white;border-radius:4px}
 QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
 QCheckBox{spacing:7px}QCheckBox::indicator{width:14px;height:14px}
 """)
    app.setWindowIcon(icon("brand"))


@lru_cache(160)
def icon(name, color=INK):
    if name == "brand":
        content = "".join(
            f'<path transform="translate(0 {j * 4}) scale(0.5)" d="M2 14 Q9 14 16 7 T32 5 Q39 8 46 3 L46 9 Q40 14 32 11 T16 13 Q9 20 2 20Z" fill="{v}"/>'
            for j, v in enumerate(["#0b5268", "#067d86", "#1ba7a3", "#66cabc"])
        )
    else:
        content = f'<path d="{paths[name]}" stroke="{color}" stroke-width="1.65" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
    svg = QSvgRenderer(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{content}</svg>'.encode()
    )
    pix = QPixmap(96, 96)
    pix.fill(Qt.transparent)
    draw = QPainter(pix)
    svg.render(draw)
    draw.end()
    return QIcon(pix)


def label(t="", style="", wrap=False):
    l = QLabel(str(t))
    l.setTextFormat(Qt.PlainText)
    l.setWordWrap(wrap)
    l.setStyleSheet(style)
    return l


def btn(text, action=None, symbol=None, tip="", style="", color=INK):
    b = QPushButton(text.replace("&", "&&"))
    b.setObjectName(style)
    b.setAutoDefault(False)
    b.setCursor(Qt.PointingHandCursor)
    if symbol:
        b.setIcon(icon(symbol, "#fff" if style == "primary" else color))
        b.setIconSize(QSize(17, 17))
    if not text:
        b.setFixedSize(29, 28)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if action:
        b.clicked.connect(lambda checked=False: action())
    return b


def combo(seq, selected=None, change=None):
    b = QComboBox()
    b.addItems([str(x) for x in seq])
    if selected != None:
        b.setCurrentText(str(selected))
    if change:
        b.currentIndexChanged.connect(change)
    return b


def check(t, v=False, fn=None):
    c = QCheckBox(t.replace("&", "&&"))
    c.setChecked(bool(v))
    if fn:
        c.toggled.connect(fn)
    return c


def box(vertical=False, gap=4, margin=0):
    w = QWidget()
    l = (QVBoxLayout if vertical else QHBoxLayout)(w)
    l.setSpacing(gap)
    l.setContentsMargins(margin, margin, margin, margin)
    return w, l


def row(*items, gap=5):
    w, l = box(gap=gap)
    for i in items:
        if i == None:
            l.addStretch()
        else:
            l.addWidget(i)
    return w


def scroll(w):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(w)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return s


def rule(vertical=False):
    w = QFrame()
    w.setStyleSheet("background:#d9e3e8")
    if vertical:
        w.setFixedSize(1, 19)
    else:
        w.setFixedHeight(1)
    return w


def clear(l):
    while l.count():
        v = l.takeAt(0).widget()
        if v:
            v.hide()
            v.deleteLater()


def fmt(x, n=4):
    if x is None:
        return "–"
    if isinstance(x, float):
        return f"{x:.{n}f}" if math.isfinite(x) else "–"
    return str(x)


def error(parent, e):
    QMessageBox.warning(parent, "BATHYROOM", str(e))


def confirm(parent, t):
    return (
        QMessageBox.question(
            parent, "BATHYROOM", t, QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        == QMessageBox.Yes
    )


class Form(QDialog):
    def __init__(self, parent, title, width=490):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(14, 12, 14, 12)
        self.content, self.v = box(True, 7, 3)
        self.body = scroll(self.content)
        self.outer.addWidget(self.body)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.fields = {}

    def group(self, title=""):
        g = QGroupBox(title) if title else QWidget()
        self.form = QFormLayout(g)
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.v.addWidget(g)
        return self.form

    def field(self, key, t, v, options=None):
        c = (
            combo(options, v)
            if options != None
            else check("", v)
            if isinstance(v, bool)
            else QLineEdit(str(v) if v is not None else "")
        )
        self.fields[key] = c
        self.form.addRow(t, c)
        return c

    def values(self):
        return {
            k: v.currentText()
            if isinstance(v, QComboBox)
            else v.isChecked()
            if isinstance(v, QCheckBox)
            else v.text().strip()
            for k, v in self.fields.items()
        }

    def buttons(self, text="Apply", fn=None):
        self.outer.addWidget(
            row(
                None,
                btn("Cancel", self.reject),
                btn(text, fn or self.accept, style="primary"),
            )
        )

    def showEvent(self, event):
        super().showEvent(event)
        area = self.screen().availableGeometry()
        self.resize(
            min(
                area.width() - 32,
                max(self.minimumWidth(), self.content.sizeHint().width() + 55),
            ),
            min(area.height() - 68, max(190, self.content.sizeHint().height() + 84)),
        )
        rect = self.frameGeometry()
        rect.moveCenter(area.center())
        self.move(rect.topLeft())

    def note(self, t):
        self.v.addWidget(label(t, "font-size:12px;color:#566f7e", True))


class Rows(QAbstractTableModel):
    """Lazy table. Keep row objects and format only the viewport."""

    def __init__(self, head, data, render=lambda i, v: v):
        super().__init__()
        self.head = head
        self.rows = data
        self.render = render
        self.item = lru_cache(256)(lambda i: render(i, data[i]))

    def rowCount(self, parent=QModelIndex()):
        return len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.head)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.head[section]

    def data(self, i, role):
        if not i.isValid():
            return
        if role not in (
            Qt.DisplayRole,
            Qt.TextAlignmentRole,
            Qt.ForegroundRole,
            Qt.ToolTipRole,
        ):
            return
        v = self.item(i.row())[i.column()]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return fmt(v)
        if role == Qt.TextAlignmentRole:
            return int(
                Qt.AlignVCenter
                | (Qt.AlignRight if isinstance(v, (int, float)) else Qt.AlignLeft)
            )
        if role == Qt.ForegroundRole:
            c = {
                "Above": RED,
                "Disagreement": AMBER,
                "Within": TEAL,
                "Review": AMBER,
                "Deleted": "#a0268e",
                "Z anomaly": RED,
                "Recovered": "#137839",
            }.get(str(v))
            if c:
                return QColor(c)


def grid():
    t = QTableView()
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(27)
    t.horizontalHeader().setStretchLastSection(True)
    t.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    t.setMinimumHeight(48)
    return t


def populate(t, model, widths=()):
    t.model_ref = model
    t.setModel(model)
    for i, k in enumerate(model.head):
        t.setColumnWidth(i, widths[i] if i < len(widths) else max(86, 14 + len(k) * 8))
