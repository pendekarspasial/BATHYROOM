"""BATHYROOM 2.0.1 desktop entry point. See README.md for workflow and conventions."""

import copy
import math
import sys
import threading
import traceback
from datetime import date

import numpy as np
from pyproj import CRS
from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QDesktopServices,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QWidget,
)

import cellinfo
import desktop
import diagnostics
import drawing
import edits
import engine
import journal
import manual
import profiles
import projects
import relief
import sheets
import surface
import ui_dialogs as dialogs
import workflow
from ui_common import (
    INK,
    ROOT,
    TEAL,
    Form,
    Path,
    box,
    btn,
    check,
    clear,
    combo,
    confirm,
    error,
    fmt,
    icon,
    label,
    row,
    rule,
    scroll,
    setup,
)
from ui_inspector import MORE, TABS, Inspection
from ui_view import Canvas, nearest, pool

MODES = ["Overview", "Cleaning", "QC", "Model", "Profile"]
SAMPLE = ROOT / "Examples" / "North Channel.bathyroom"


class Cover(QWidget):
    def __init__(self, a):
        super().__init__()
        self.art = QPixmap(str(ROOT / "coast.png"))
        self.page, lay = box(True, 9)
        self.page.setParent(self)
        brand = label()
        brand.setPixmap(icon("brand").pixmap(53, 53))
        lay.addWidget(
            row(
                brand,
                label(
                    "BATHYROOM",
                    "font-size:35px;letter-spacing:1.7px;font-weight:700;color:#11334b",
                ),
                None,
                gap=14,
            )
        )
        lay.addWidget(
            label(
                "Single-beam survey processing and quality control",
                "color:#526c80;font-size:15px",
                True,
            )
        )
        lay.addSpacing(21)
        one = btn("New project", a.new, "plus", style="primary")
        two = btn("Open project", a.open_file, "folder")
        for b in [one, two]:
            b.setFixedSize(149, 41)
        lay.addWidget(row(one, two, None, gap=9))
        lay.addSpacing(22)
        lay.addWidget(label("Recent projects", "font-weight:600;font-size:15px"))
        self.recents, self.rec = box(True, 1)
        lay.addWidget(self.recents)
        self.a = a

    def reload(self):
        clear(self.rec)
        files = [
            Path(p)
            for p in projects.recent()
            if Path(p).is_file() and Path(p) != SAMPLE
        ][:2]
        for path in files + [SAMPLE]:
            self.rec.addWidget(rule())
            text = (
                path.stem + "     /     Synthetic survey"
                if path == SAMPLE
                else path.name
            )
            b = btn(
                QFontMetrics(self.font()).elidedText(text, Qt.ElideMiddle, 315),
                lambda p=path: self.a.open_file(p),
                "map",
                str(path),
                "flat",
            )
            b.setStyleSheet("text-align:left;padding:10px;font-weight:500")
            b.setFixedHeight(48)
            self.rec.addWidget(b)
        self.rec.addWidget(rule())
        self.place()

    def place(self):
        self.page.setFixedWidth(min(445, int(self.width() * 0.40)))
        self.page.adjustSize()
        self.page.move(
            int(self.width() * 0.085),
            max(12, (self.height() - self.page.height()) // 2),
        )

    def resizeEvent(self, e):
        self.place()

    def paintEvent(self, e):
        g = QPainter(self)
        g.setRenderHint(QPainter.SmoothPixmapTransform)
        g.fillRect(self.rect(), Qt.white)
        g.drawPixmap(
            int(self.width() * 0.37),
            0,
            int(self.width() * 0.63) + 1,
            self.height(),
            self.art,
        )
        g.end()


class Window(QMainWindow, Inspection):
    done = Signal(object)
    progress = Signal(float, str)

    def __init__(self):
        super().__init__()
        self.ps = []
        self.split = False
        self.ch = 0
        self.busy = False
        self.dirty = False
        self.dest = Path.home() / "Bathyroom Projects"
        self.setMinimumSize(980, 600)
        self.resize(1440, 900)
        self.done.connect(self.completed)
        self.progress.connect(self.meter)
        body, b = box(True, 0)
        self.setCentralWidget(body)
        self.pages = QStackedWidget()
        b.addWidget(self.pages, 1)
        self.cover = Cover(self)
        self.pages.addWidget(self.cover)
        desk, l = box(True, 0)
        self.pages.addWidget(desk)
        bar, h = box(gap=2)
        h.setContentsMargins(9, 0, 9, 0)
        bar.setFixedHeight(43)
        bar.setObjectName("toolbar")
        bar.setStyleSheet(
            "#toolbar{background:#f5f8f9;border-bottom:1px solid #d8e1e5}"
        )
        l.addWidget(bar)
        self.commands = {}
        for sym, txt, tip, fn in [
            ("home", "", "Start screen", self.home),
            ("folder", "", "Open project", self.open_file),
            ("save", "", "Save project", self.save),
            ("undo", "", "Undo edit", lambda: self.apply("Undo")),
            ("redo", "", "Redo edit", lambda: self.apply("Redo")),
            ("mouse", "", "Inspect", lambda: self.tool_mode("Inspect")),
            ("hand", "", "Pan", lambda: self.tool_mode("Pan")),
            ("fit", "", "Fit survey", self.fit),
            ("expand", "", "Focus map", self.focus_map),
            ("gear", "Settings", "TVU settings", lambda: dialogs.settings(self)),
            ("export", "Export", "Export survey", lambda: dialogs.export_survey(self)),
        ]:
            if sym in ("undo", "mouse", "gear"):
                h.addSpacing(4)
                h.addWidget(rule(True))
                h.addSpacing(4)
            c = btn(txt, fn, sym, tip, "flat")
            self.commands[sym] = c
            h.addWidget(c)
        for key in ("mouse", "hand"):
            self.commands[key].setCheckable(True)
        h.addStretch()
        self.nav = []
        for j, t in enumerate(MODES):
            c = btn(
                t, lambda j=j: self.go(j), tip=t + "  (" + str(j + 1) + ")", style="nav"
            )
            c.setCheckable(True)
            c.setFixedHeight(42)
            self.nav.append(c)
            h.addWidget(c)
        self.vertical = QSplitter(Qt.Vertical)
        self.horizontal = QSplitter()
        self.vertical.setHandleWidth(3)
        self.horizontal.setHandleWidth(3)
        for s in [self.vertical, self.horizontal]:
            s.setChildrenCollapsible(False)
        l.addWidget(self.vertical, 1)
        self.vertical.addWidget(self.horizontal)
        self.left, self.sidebox = self.pane("Project Explorer", 0)
        self.right, self.detailbox = self.pane("Properties", 1)
        self.horizontal.addWidget(self.left)
        center, v = box(True, 0)
        self.horizontal.addWidget(center)
        self.horizontal.addWidget(self.right)
        self.bar, self.tools = box(gap=5)
        self.tools.setContentsMargins(10, 0, 8, 0)
        self.bar.setFixedHeight(37)
        v.addWidget(self.bar)
        v.addWidget(rule())
        self.canvases = QSplitter()
        self.canvases.setHandleWidth(2)
        self.canvases.setChildrenCollapsible(False)
        v.addWidget(self.canvases, 1)
        self.maps = [Canvas(self, i) for i in range(2)]
        for c in self.maps:
            self.canvases.addWidget(c)
        self.horizontal.setStretchFactor(1, 1)
        self.inspector()
        self.below, v = box(True, 0)
        v.addWidget(self.tabsbar)
        v.addWidget(self.panel, 1)
        self.vertical.addWidget(self.below)
        self.vertical.setStretchFactor(0, 1)
        self.below.setMaximumHeight(34)
        self.status = label()
        self.status.setMinimumWidth(80)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.progressbar = QProgressBar()
        self.progressbar.setMaximumWidth(175)
        self.progressbar.setTextVisible(False)
        self.progressbar.hide()
        self.coords = label("", "font-size:12px")
        self.crs = label("", "font-size:12px")
        self.footer, h = box(gap=12, margin=6)
        self.footer.setFixedHeight(31)
        h.addWidget(self.status, 1)
        h.addWidget(self.progressbar)
        h.addWidget(self.coords)
        h.addWidget(rule(True))
        h.addWidget(self.crs)
        b.addWidget(rule())
        b.addWidget(self.footer)
        self.menus()
        self.home()

    @property
    def p(self):
        return self.ps[self.ch]

    def pane(self, t, j):
        side, v = box(True, 0)
        top = row(
            label(t, "font-weight:600"),
            None,
            btn("", lambda: self.toggle_side(j), "close", "Close panel", "flat"),
        )
        top.layout().setContentsMargins(12, 0, 4, 0)
        top.setFixedHeight(36)
        top.setObjectName("head")
        top.setStyleSheet("#head{background:#f4f7f8;border-bottom:1px solid #d7e1e6}")
        v.addWidget(top)
        content, l = box(True, 5 if j else 2, 12 if j else 8)
        content.setMinimumWidth(0)
        content.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v.addWidget(scroll(content), 1)
        side.setMinimumWidth(225 if j else 175)
        return side, l

    def menus(self):
        def add(title, items):
            menu = self.menuBar().addMenu(title)
            for item in items:
                if item is None:
                    menu.addSeparator()
                    continue
                text, fn, *key = item
                act = menu.addAction(text)
                act.triggered.connect(lambda checked=False, f=fn: f())
                if key:
                    act.setShortcut(QKeySequence(key[0]))

        add(
            "File",
            [
                ("New project…", self.new, "Ctrl+N"),
                ("Open project…", self.open_file, "Ctrl+O"),
                ("Save project", self.save, "Ctrl+S"),
                ("Save project as…", lambda: self.save(True), "Ctrl+Shift+S"),
                ("Project properties…", self.properties),
                None,
                ("Start screen", self.home),
                ("Exit", self.close),
            ],
        )
        add(
            "Edit",
            [
                ("Undo point edit", lambda: self.apply("Undo"), "Ctrl+Z"),
                ("Redo point edit", lambda: self.apply("Redo"), "Ctrl+Y"),
                ("Select polygon", lambda: self.tool_mode("Polygon")),
                ("Exclude selected", lambda: self.apply("Delete"), "Delete"),
                ("Restore selected", lambda: self.apply("Restore")),
                ("Accept review", lambda: self.apply("Accept review")),
                ("Restore all excluded", lambda: self.apply("Restore all")),
                ("Cancel tool", self.clear_selection, "Esc"),
            ],
        )
        add(
            "View",
            [
                ("Project Explorer", lambda: self.toggle_side(0), "F6"),
                ("Properties", lambda: self.toggle_side(1), "F7"),
                ("Inspector", self.toggle_table, "F8"),
                ("Focus map", self.focus_map, "F11"),
                ("Reset layout", self.layout_default),
                ("Fit survey", self.fit, "F"),
                (
                    "Copy map as image",
                    lambda: QApplication.clipboard().setPixmap(self.canvases.grab()),
                ),
                None,
            ]
            + [(t, lambda i=i: self.go(i), str(i + 1)) for i, t in enumerate(MODES)],
        )
        add(
            "Process",
            [
                ("Import survey…", self.new),
                ("TVU settings…", lambda: dialogs.settings(self)),
                ("Raster settings…", self.raster_settings),
                ("Outlier diagnostics…", self.scan),
                ("Add crossing…", lambda: self.tool_mode("Crossing")),
                ("Review crossing…", self.review),
            ],
        )
        add(
            "Tools",
            [
                ("Load field notes…", self.notes),
                ("Assign line date…", self.assign_date),
                ("Filter by time / shift…", self.time_filter),
                ("Along track", self.along),
                ("Saved profiles…", self.saved_routes),
                None,
            ]
            + [(t, lambda i=i: self.tab(i)) for i, t in enumerate(MORE, len(TABS))],
        )
        add(
            "Export",
            [
                ("Export survey…", lambda: dialogs.export_survey(self), "Ctrl+E"),
                ("Map sheet…", self.sheet),
                ("Copy profile as image", self.copy_chart),
            ],
        )
        add(
            "Help",
            [
                (
                    "Quick start",
                    lambda: QDesktopServices.openUrl(
                        QUrl.fromLocalFile(str(ROOT / "QUICK_START_ID.txt"))
                    ),
                ),
                (
                    "About BATHYROOM",
                    lambda: QMessageBox.about(
                        self,
                        "BATHYROOM 2.0.1",
                        "Single-beam survey inspection and bathymetry.\nResearch and training only. The crossing screen does not certify survey order.",
                    ),
                ),
            ],
        )
        controls = row(
            *[
                btn("", fn, sy, t, "flat")
                for sy, t, fn in [
                    ("left", "Project Explorer", lambda: self.toggle_side(0)),
                    ("bottom", "Inspector", self.toggle_table),
                    ("right", "Properties", lambda: self.toggle_side(1)),
                ]
            ]
        )
        self.menuBar().setCornerWidget(controls)

    def task(self, title, fn, success):
        if self.busy:
            return
        self.busy = True
        self.finish_task = success
        self.pages.setEnabled(False)
        self.menuBar().setEnabled(False)
        self.progressbar.show()
        self.meter(0, title)

        def run():
            try:
                v = fn(self.progress.emit)
                self.done.emit((v, None))
            except Exception as exc:
                traceback.print_exc()
                self.done.emit((None, str(exc) or type(exc).__name__))

        threading.Thread(target=run, daemon=True).start()

    def meter(self, n, t):
        self.status.setText(f"{int(n)}%    {t}")
        self.progressbar.setValue(int(n))

    def completed(self, result):
        value, issue = result
        self.busy = False
        self.pages.setEnabled(True)
        self.menuBar().setEnabled(True)
        self.progressbar.hide()
        self.status.setText("Ready" if not issue else "Operation stopped")
        fn = self.finish_task
        self.finish_task = None
        if issue:
            error(self, issue)
        else:
            fn(value)

    def leave(self):
        return not self.busy and (
            not self.dirty
            or confirm(self, "Leave without saving the changes to a portable project?")
        )

    def closeEvent(self, e):
        if not self.leave():
            e.ignore()
        else:
            e.accept()

    def home(self):
        if not self.leave():
            return
        self.pages.setCurrentIndex(0)
        self.menuBar().hide()
        self.ps = []
        self.surface = None
        self.dirty = False
        self.chart.set_data(None)
        self.table.setModel(None)
        self.table.model_ref = None
        self.filtered = []
        self.lookup = []
        for m in self.maps:
            m.sync()
        self.cover.reload()
        self.crs.setText("BATHYROOM   2.0.1")
        self.coords.clear()
        self.status.setText("Single-beam surveys    /    Research and training")
        self.setWindowTitle("BATHYROOM 2.0.1")

    def new(self):
        if self.leave():
            dialogs.new_survey(self)

    def open_file(self, path=None):
        if not self.leave():
            return
        path = (
            path
            or QFileDialog.getOpenFileName(
                self, "Open project", "", "BATHYROOM (*.bathyroom *.sbes6 *.sbes)"
            )[0]
        )
        if path:
            self.task(
                "Open project",
                lambda meter: projects.load(Path(path), meter),
                lambda ps: self.install(ps, Path(path)),
            )

    def state(self):
        return dict(
            meta=self.meta,
            options=self.options,
            rules=self.p.rules,
            history=self.routes,
            interval=self.interval,
            width=self.width_m,
            style=self.appearance_settings,
            active=self.ch,
            area=self.maps[0].area,
            layers=[v[:10] for v in self.layers],
            overlays=[self.layers[0][11], self.layers[0][12], False],
            preset=self.preset,
            workspace=dict(
                page=self.page,
                split=self.split,
                linked=self.linked,
                areas=[m.area for m in self.maps],
                layers=self.layers,
                camera=self.camera,
                three=self.three,
                tab=self.tabid,
                table=self.table_open,
                hit=self.hit,
                point=self.point,
                line=self.line,
                only=self.only,
                search=self.search.text(),
                status_filter=self.flt.currentText(),
                time_filter=self.time_settings,
                panels=self.horizontal.sizes(),
                height=self.vertical.sizes(),
            ),
        )

    def save(self, ask=False):
        if not self.ps:
            return
        path = None if ask else self.archive
        if not path:
            val = QFileDialog.getSaveFileName(
                self,
                "Save portable project",
                str(self.dest / (self.title + ".bathyroom")),
                "BATHYROOM (*.bathyroom)",
            )[0]
            if not val:
                return
            path = Path(val)
        if path.resolve().is_relative_to((ROOT / "Examples").resolve()):
            return error(self, "Save your work outside the bundled Examples folder.")
        self.task(
            "Save project", project_writer(path, self.ps, self.state()), self.saved
        )

    def saved(self, path):
        self.dirty = False
        self.archive = path
        projects.recent(path)
        self.status.setText("Saved    " + str(path))
        self.titlebar()

    def titlebar(self):
        self.setWindowTitle(
            f"{self.title}{' *' if self.dirty else ''}    /    BATHYROOM 2.0.1"
        )

    def changed(self):
        self.dirty = True
        self.titlebar()

    def properties(self):
        f = Form(self, "Project properties")
        f.group()
        for k in projects.FIELDS:
            f.field(k, k, self.meta.get(k, ""))
        f.buttons()
        if f.exec():
            self.meta = f.values()
            self.title = self.meta.get("Project") or self.title
            self.changed()
            self.side()
            self.details()

    def install(self, ps, path, name=None):
        self.ps = ps
        st = getattr(ps[0], "saved_state", {})
        ws = st.get("workspace", {})
        self.archive = getattr(ps[0], "archive", None)
        if name is None and path != SAMPLE:
            projects.recent(path)
        if self.archive and self.archive.resolve().parent == ROOT / "Examples":
            self.archive = None
        self.meta = st.get("meta", {}).copy()
        self.title = self.meta.get("Project") or path.stem
        self.meta["Project"] = self.title
        self.meta.setdefault("Vertical datum", ps[0].s.get("datum", "Unknown"))
        self.preset = st.get("preset", name or "Imported")
        self.ch = min(len(ps) - 1, max(0, int(st.get("active", 0))))
        self.options = tuple(st.get("options", ("IDW", None, "Bilinear", None)))
        self.interval = st.get("interval", 1.0) or 1.0
        self.width_m = st.get("width", 5.0)
        self.routes = list(st.get("history", []))
        self.appearance_settings = {**relief.defaults(), **st.get("style", {})}
        self.surface = None
        self.layers = []
        self.scans = [[] for p in ps]
        self.time_settings = None
        for i, p in enumerate(ps):
            p.rules = st.get("rules", {}).copy()
            on = list(
                st.get(
                    "layers",
                    [[True, True, False, False, False, False, False, False, True, True]]
                    * 2,
                )[i][:10]
            )
            self.layers.append(
                on + [True, *st.get("overlays", [False, False, False])[:2]]
            )
        self.line = next(iter(self.p.lookup))
        self.only = None
        self.pin = self.point = self.hit = None
        self.cell_text = ""
        self.route = []
        self.profile_title = ""
        self.chart.set_data(None)
        self.camera = ws.get("camera", [25.0, 35.0, 1.0, 3, 0.0, 0.0])
        self.ve = self.camera[3]
        self.selection = {}
        self.vertices = []
        self.linked = True
        self.page = -1
        self.split = False
        self.three = False
        self.tool = "Inspect"
        self.dirty = False
        self.titlebar()
        self.index_hits()
        self.search.clear()
        self.flt.setCurrentIndex(0)
        self.previous_layout = None
        self.menuBar().show()
        self.pages.setCurrentIndex(1)
        self.layout_default()
        self.coords.clear()
        self.crs.setText(
            f"{CRS.from_epsg(self.p.epsg).name}    /    EPSG {self.p.epsg}"
        )
        self.status.setText(
            f"{self.p.size:,} records    /    {self.p.model:,} model points"
        )
        self.populate_files()
        self.go(ws.get("page", 0), False)
        if ws:
            self.split = ws["split"] and len(ps) > 1
            self.linked = ws["linked"]
            self.three = ws["three"]
            self.layers = ws["layers"]
            if ws.get("line") in self.p.lookup:
                self.line = ws["line"]
            if isinstance(ws.get("only"), int) and 0 <= ws["only"] < len(self.p.lines):
                self.only = ws["only"]
            self.time_settings = ws.get("time_filter")
            self.search.setText(ws.get("search", ""))
            self.flt.setCurrentText(ws.get("status_filter", "All"))
            self.hit = tuple(ws["hit"]) if ws.get("hit") else None
            self.point = tuple(ws["point"]) if ws.get("point") else None
            if self.point and self.point[0] in self.p.lookup:
                self.line = self.point[0]
                self.pin = tuple(self.p.lookup[self.line][7][self.point[1]])
            self.refresh()
            self.tab(ws["tab"], ws["table"], True)
            if ws.get("panels"):
                self.left.setVisible(ws["panels"][0] > 0)
                self.right.setVisible(ws["panels"][2] > 0)
                self.horizontal.setSizes(ws["panels"])
                self.vertical.setSizes(ws["height"])

        def position():
            if self.ps is not ps:
                return
            if ws:
                for m, pos in zip(self.maps, ws["areas"]):
                    m.area = tuple(pos)
                    m.schedule(0)
            elif st.get("area"):
                for m in self.maps:
                    m.area = tuple(st["area"])
                    m.schedule(0)
            else:
                self.fit()
            if any(any(on[10:]) for on in self.layers) or self.page >= 3:
                self.build()

        QTimer.singleShot(0, position)

    def index_hits(self):
        self.lookup = [{desktop.ident(p, r): r for r in p.rows} for p in self.ps]
        for p in self.ps:
            p.screen_markers = None
            if len(p.rows) > 400:
                indices = {l[0]: i for i, l in enumerate(p.lines)}
                colors = {"CHECK": (188, 57, 43), "IN": (16, 72, 101)}
                p.screen_markers = (
                    np.array([r[3:5] for r in p.rows]),
                    np.array(
                        [colors.get(r[-1], (130, 149, 159)) for r in p.rows], dtype="u1"
                    ),
                    np.array([(indices[r[1]], indices[r[2]]) for r in p.rows]),
                )

    def crossing(self):
        return self.lookup[self.ch].get(self.hit)

    def layout_default(self):
        self.left.show()
        self.right.show()
        w = self.width()
        self.horizontal.setSizes([int(0.16 * w), int(0.65 * w), int(0.19 * w)])
        self.big = False

    def toggle_side(self, j):
        panel = [self.left, self.right][j]
        panel.setVisible(panel.isHidden())

    def focus_map(self):
        if getattr(self, "previous_layout", None):
            l, r, t = self.previous_layout
            self.previous_layout = None
            self.left.setVisible(l)
            self.right.setVisible(r)
            self.tab(self.tabid, t)
        else:
            self.previous_layout = (
                self.left.isVisible(),
                self.right.isVisible(),
                self.table_open,
            )
            self.left.hide()
            self.right.hide()
            self.tab(self.tabid, False)

    def populate_files(self):
        self.files = QListWidget()
        self.files.setMaximumHeight(184)
        self.files.setMinimumHeight(65)
        self.files.addItems(["All lines"] + [l[1].split("/")[-1] for l in self.p.lines])
        self.files.itemClicked.connect(
            lambda _: self.select_file(
                None
                if self.files.currentRow() == 0
                else self.p.lines[self.files.currentRow() - 1][0]
            )
        )
        self.files.hide()
        self.files_open = False

    def select_file(self, key):
        self.only = list(self.p.lookup).index(key) if key else None
        if key:
            self.line = key
        self.clear_selection()
        self.point = self.hit = self.pin = None
        if self.page >= 3:
            self.go(0)
        self.refresh()
        self.fit()
        if key:
            self.tab(1)

    def side(self):
        self.files.setParent(None)
        clear(self.sidebox)
        v = self.sidebox

        def header(t):
            v.addSpacing(4)
            v.addWidget(
                label(
                    t,
                    "font-size:11px;font-weight:600;letter-spacing:1px;color:#566f7e;padding:3px 6px",
                )
            )

        def item(sym, t, fn, tip=""):
            b = btn(
                QFontMetrics(self.font()).elidedText(
                    t, Qt.ElideMiddle, max(128, self.left.width() - 70)
                ),
                fn,
                sym,
                tip or t,
                "flat",
            )
            b.setStyleSheet("text-align:left;")
            v.addWidget(b)

        header("PROJECT")
        item("map", self.title, lambda: self.go(0))

        def files():
            self.files_open = not self.files_open
            self.files.setVisible(self.files_open)

        item("data", f"Survey files   ({len(self.p.lines)})", files)
        v.addWidget(self.files)
        self.files.setVisible(self.files_open)
        if self.only != None:
            item("close", "Clear line filter", lambda: self.select_file(None))
        item("cube", "Surface model", lambda: self.go(3))
        v.addWidget(rule())
        header("LAYERS")
        self.checks = {}
        for j in [0, 1, 8, 7, 10, 11, 12, 2, 3, 4, 5, 6, 9]:
            if j in (10, 2):
                v.addSpacing(4)
                v.addWidget(rule())
                v.addSpacing(3)
            name = (engine.LAYERS + ["Depth surface", "Contours", "Depth labels"])[j]
            if j == 8:
                name = "Crossings"
            if j == 7:
                name = "Planned lines"
            if j == 9:
                name = "Hide deleted"
            if self.p.mode != "Survey lines" and j in (1, 4, 5, 7, 8):
                continue
            if not j and self.p.mode != "Survey lines":
                name = "Points"
            c = check(
                name,
                self.layers[self.ch][j] ^ (j == 9),
                lambda b, j=j: self.layer(j, b ^ (j == 9)),
            )
            c.setStyleSheet("padding:2px 3px;font-size:12px")
            c.setFixedHeight(23)
            c.setEnabled(not self.three or j == 10)
            if self.three:
                c.setEnabled(False)
                c.setToolTip("Available in 2D")
            sw = label(
                "━" if j in (0, 1, 7, 11) else "●",
                "font-size:13px;color:" + (engine.COLORS + [TEAL, "#405a73", INK])[j],
            )
            n = (
                sum(l[2] == ("MAIN" if j == 0 else "CROSS") for l in self.p.lines)
                if j < 2
                else len(self.p.rows)
                if j == 8
                else ""
            )
            v.addWidget(
                row(c, sw, None, label(n, "font-size:11px;color:#62788a"), gap=2)
            )
            self.checks[j] = c
        v.addStretch()

    def layer(self, j, b):
        self.layers[self.ch][j] = b
        self.selection = {}
        self.vertices = []
        if j >= 10 and b and self.surface is None:
            self.build()
        self.details()
        for m in self.maps:
            if m.ch == self.ch:
                m.sync(True)

    def toolbar(self):
        clear(self.tools)
        t = self.tools
        t.addWidget(
            label(
                [
                    "Survey map",
                    "Cleaning",
                    "Crossing inspection",
                    "Seabed model",
                    "Profile",
                ][self.page],
                "font-weight:600;font-size:12px",
            )
        )
        if len(self.ps) > 1:
            names = ["Depth " + str(p.s["channel"]) for p in self.ps]
            t.addWidget(combo(names, names[self.ch], self.select_depth))
        else:
            t.addWidget(label("Depth", "font-size:12px;color:#607785"))
        t.addStretch()

        def action(name, fn, sym=None, on=None, tip=""):
            b = btn(name, fn, sym, tip, "flat")
            b.setStyleSheet("font-size:12px")
            if on is not None:
                b.setCheckable(True)
                b.setChecked(on)
            t.addWidget(b)

        if self.page == 3:
            action("2D", lambda: self.scene(False), on=not self.three)
            action("3D", lambda: self.scene(True), on=self.three)
            action("Reset", lambda: self.scene(False, True))
            action("Raster", self.raster_settings, "gear")
        elif self.page == 4:
            action("Line", lambda: self.tool_mode("Line"), on=self.tool == "Line")
            action(
                "Polyline",
                lambda: self.tool_mode("Polyline"),
                on=self.tool == "Polyline",
            )
            action("", self.finish, "check", tip="Finish polyline (Enter)")
        else:
            if self.page == 2 and self.p.mode == "Survey lines":
                action(
                    "",
                    lambda: self.tool_mode("Crossing"),
                    "cross",
                    self.tool == "Crossing",
                    "Add an actual crossing or a reference",
                )
            if self.page == 1 and self.tool == "Polygon":
                action("Finish", self.finish, "check", tip="Finish polygon (Enter)")
            if len(self.ps) > 1:
                action("Split", self.split_views, "split", self.split)
                if self.split:
                    action("Link views", self.link, "link", self.linked)
        self.commands["mouse"].setChecked(self.tool == "Inspect")
        self.commands["hand"].setChecked(self.tool == "Pan")
        for j, c in enumerate(self.nav):
            c.setChecked(j == self.page)
            c.setEnabled(j != 2 or self.p.mode == "Survey lines")

    def refresh(self):
        self.side()
        self.toolbar()
        self.details()
        self.fill()
        self.maps[1].setVisible(self.split)
        if self.split:
            self.canvases.setSizes([1, 1])
        for m in self.maps:
            m.sync(True)

    def go(self, j, prepare=True):
        if not self.ps or self.busy:
            return
        if j == 2 and self.p.mode != "Survey lines":
            return self.status.setText("Crossings require ordered survey lines.")
        if j == self.page:
            self.nav[j].setChecked(True)
            return
        self.page = j
        self.tool = "Inspect"
        self.selection = {}
        self.vertices = []
        self.three = j == 3
        self.split = j == 2 and len(self.ps) > 1
        self.linked = True
        self.pin = None
        self.point = None
        if j in (1, 3, 4):
            self.hit = None
        if j in (2, 3, 4):
            self.only = None
        if j == 2 and not self.crossing() and self.p.rows:
            r = next((r for r in self.p.rows if r[-1] == "CHECK"), None) or next(
                (r for r in self.p.rows if r[10] != None and abs(r[10]) > r[11]),
                self.p.rows[0],
            )
            self.hit = desktop.ident(self.p, r)
        for on in self.layers:
            on[0] = on[1] = j < 3
            on[8] = j in (0, 2)
            on[10] = j in (0, 3, 4)
            on[2] = j == 1
            if j in (1, 2):
                on[11] = on[12] = False
        self.big = False
        self.tab([0, 1, 0, 4, 4][j], j in [1, 2, 4], True)
        self.refresh()
        if not prepare:
            return
        if j in (0, 3, 4) and self.surface is None:
            self.build()
        elif j == 4 and not self.chart.data:
            self.initial_profile()
        if j == 2 and self.crossing():
            QTimer.singleShot(0, self.focus_cross)
        elif j != 1:
            QTimer.singleShot(0, self.fit)

    def select_depth(self, ch):
        if ch == self.ch or ch < 0:
            if self.split and ch == self.ch:
                self.maps[ch].chip.setChecked(True)
            return
        sample = None
        if self.tabid == 2 and self.table_open and self.table.currentIndex().isValid():
            sample = self.table.model().item(self.table.currentIndex().row())[:3]
        self.ch = ch
        self.selection = {}
        self.vertices = []
        if self.line not in self.p.lookup:
            self.line = next(iter(self.p.lookup))
            self.point = None
        if self.point and self.point[1] >= len(self.p.lookup[self.line][7]):
            self.point = self.pin = None
        self.cell_text = ""
        self.refresh()
        if sample is not None and self.crossing():
            for idx, record in enumerate(self.table.model().rows):
                if record[:3] == sample:
                    self.table.selectRow(idx)
                    break
        if self.hit and not self.crossing():
            self.status.setText("This crossing has no match in the selected channel.")

    def split_views(self):
        if self.split and self.ch == 1:
            self.maps[0].area = self.maps[1].area
        else:
            self.maps[1].area = self.maps[0].area
        self.split = not self.split
        self.refresh()

    def link(self):
        self.linked = not self.linked
        if self.linked:
            self.maps[1 - self.ch].area = self.maps[self.ch].area
        self.refresh()

    def center(self, xy, span):
        for m in self.maps:
            if self.split and not self.linked and m.i != self.ch:
                continue
            k = min(self.maps[0].width(), self.maps[0].height()) / max(0.1, span)
            m.area = (*map(float, xy), max(0.00002, min(k, 900)))
            m.schedule(0)

    def focus_cross(self):
        if not self.ps:
            return
        r = self.crossing()
        if r:
            self.center(r[3:5], journal.radius(self.p, r) * 3.1)

    def fit(self):
        if not self.ps:
            return
        if self.three:
            self.camera = [25.0, 35.0, 1.0, self.ve, 0.0, 0.0]
        x, y, u, v = self.p.extent
        if self.only != None and len(self.p.lines[self.only][7]):
            pts = self.p.lines[self.only][7]
            x, y = pts.min(0)
            u, v = pts.max(0)
        k = min(
            max(100, self.maps[0].width() - 75) / max(1, u - x),
            max(58, self.maps[0].height() - 90) / max(1, v - y),
        )
        for m in self.maps:
            m.area = (float((x + u) / 2), float((y + v) / 2), float(k))
            m.schedule(0)

    def scene(self, three, reset=False):
        self.three = three
        self.tool = "Inspect"
        self.refresh()
        if reset:
            self.fit()
        if self.surface is None:
            self.build()

    def appearance(self, k, v):
        self.appearance_settings[k] = v
        self.changed()
        for m in self.maps:
            m.schedule()

    def vertical_scale(self, v):
        self.ve = v
        self.camera[3] = v
        self.changed()
        self.maps[0].schedule()

    def raster_settings(self):
        dialogs.raster_options(self)

    def build(self, config=None, route=None):
        opts, rules, style, interval, width = config or (
            self.options,
            self.p.rules,
            self.appearance_settings,
            self.interval,
            self.width_m,
        )
        ps = [copy.copy(p) for p in self.ps]
        for p in ps:
            p.rules = rules.copy()

        def ready(s):
            self.options, self.appearance_settings, self.interval, self.width_m = (
                opts,
                style,
                interval,
                width,
            )
            for p in self.ps:
                p.rules = rules.copy()
            self.surface = s
            self.cell_text = ""
            if config:
                self.changed()
                self.chart.set_data(None)
                self.route = []
                self.layers[self.ch][10] = True
            self.status.setText(
                f"{self.p.model:,} model points     /     {s.method}     /     {s.cell:.2f} m cells"
            )
            self.refresh()
            if self.page == 4 and route is not None:
                self.section(route)
            elif self.page == 4 and not self.chart.data:
                self.initial_profile()

        self.task(
            "Build surface",
            lambda m: surface.build(ps, opts, lambda s: m(45, s), threading.Event()),
            ready,
        )

    def locate_cell(self):
        if self.pin is None:
            return
        xy = self.pin
        self.go(1)
        self.pin = xy
        self.center(xy, max(5, self.surface.base * 5))

    def clear_selection(self):
        if not self.ps:
            return
        self.vertices = []
        self.selection = {}
        self.tool = "Inspect"
        self.status.setText("Ready")
        self.refresh()

    def tool_mode(self, t):
        if t == "Polygon" and self.page != 1:
            self.go(1)
        if t == "Crossing" and self.page != 2:
            self.go(2)
        self.vertices = []
        self.selection = {}
        self.tool = t
        self.status.setText(
            {
                "Polygon": "Place vertices, then press Enter or right-click. Esc cancels.",
                "Line": "Choose two endpoints.",
                "Polyline": "Place vertices, then press Enter or right-click.",
                "Crossing": "Click near the intended Main and Cross intersection.",
            }.get(t, t)
        )
        self.toolbar()
        self.details()
        for m in self.maps:
            m.sync()

    def keyPressEvent(self, e):
        if self.ps and not self.busy and self.vertices:
            if e.key() in (Qt.Key_Return, Qt.Key_Enter):
                return self.finish()
            if e.key() == Qt.Key_Backspace:
                self.vertices.pop()
                self.selection = {}
                for m in self.maps:
                    m.update()
                return
        super().keyPressEvent(e)

    def map_click(self, m, xy):
        if self.busy:
            return
        if self.ch != m.ch and self.vertices:
            return self.status.setText(
                "Finish or cancel the drawing on the active depth first."
            )
        if self.ch != m.ch:
            self.select_depth(m.ch)
        if self.tool in ("Polygon", "Line", "Polyline"):
            if self.selection:
                self.vertices = []
                self.selection = {}
            if (
                len(self.vertices) >= 3
                and self.tool == "Polygon"
                and math.dist(xy, self.vertices[0]) * m.area[2] < 8
            ):
                return self.finish()
            if not self.vertices or self.vertices[-1] != xy:
                self.vertices.append(xy)
            if self.tool == "Line" and len(self.vertices) == 2:
                return self.finish()
            for v in self.maps:
                v.update()
            return
        if self.tool == "Crossing":
            return self.add_cross(xy, m)
        if self.page >= 3 and self.surface:
            self.pin = xy
            self.cell_text = cellinfo.describe(self.p, self.surface, self.ch, xy)
            self.status.setText(
                "    ".join(self.cell_text.splitlines()[1:3]) or "Outside surface"
            )
            self.details()
            m.update()
            return
        if self.layers[self.ch][8] and self.p.rows:
            visible = (
                r
                for r in self.p.rows
                if self.only is None or self.p.lines[self.only][0] in r[1:3]
            )
            r = min(visible, key=lambda r: math.dist(xy, r[3:5]), default=None)
            if r and math.dist(xy, r[3:5]) * m.area[2] < 9:
                return self.choose(r, True, True)
        pt = nearest(self.p, xy, 12 / m.area[2], self.only, self.layers[self.ch])
        if pt:
            self.pick(*pt, True, False)
        else:
            self.status.setText("No visible sounding within 12 pixels.")

    def choose(self, r, samples=False, zoom=True):
        self.hit = desktop.ident(self.p, r)
        self.line = r[1]
        self.point = self.pin = None
        self.vertices = []
        self.selection = {}
        for on in self.layers:
            on[8] = True
        if self.page >= 3:
            self.go(2, False)
            self.hit = desktop.ident(self.p, r)
        if samples:
            self.tab(2)
        self.details()
        if zoom:
            self.focus_cross()
        for m in self.maps:
            m.update()

    def pick(self, key, i, show=True, focus=False):
        if self.page >= 3:
            self.go(1, False)
        self.line = key
        self.hit = None
        self.point = (key, int(i))
        self.pin = tuple(self.p.lookup[key][7][i])
        self.selection = {}
        self.vertices = []
        if show:
            self.tab(1)
        self.details()
        if focus:
            self.center(self.pin, 25)
        for m in self.maps:
            m.update()

    def select_points(self, found):
        self.selection = found
        self.right.show()
        self.details()
        for m in self.maps:
            m.update()

    def finish(self):
        if self.tool == "Polygon":
            if (
                len(self.vertices) < 3
                or np.linalg.matrix_rank(np.diff(self.vertices, axis=0)) < 2
            ):
                return error(self, "Select at least three non-collinear points.")
            from shapely.geometry import Polygon

            if not Polygon(self.vertices).is_valid:
                return error(
                    self, "The polygon crosses itself. Remove a vertex with Backspace."
                )
            parts = [
                drawing.collect(
                    self.p, self.vertices, self.only, self.layers[self.ch], restore
                )
                for restore in (False, True)
            ]
            found = {
                k: np.union1d(parts[0].get(k, ()), parts[1].get(k, ())).astype(
                    np.intp, copy=False
                )
                for k in sorted(set().union(*parts))
            }
            if not found:
                return self.status.setText(
                    "No visible soundings in this polygon. Press Esc to cancel."
                )
            self.select_points(found)
            self.status.setText("Review selection in Properties, then choose an edit.")
        elif self.tool in ("Line", "Polyline") and len(self.vertices) >= 2:
            self.section(self.vertices.copy())

    def apply(self, action):
        p = self.p
        roles = {}
        poly = self.vertices.copy()
        found = self.selection or (
            {self.point[0]: np.array([self.point[1]])} if self.point else {}
        )
        if action in ("Undo", "Redo"):
            if not (p.undo if action == "Undo" else p.redo):
                return self.status.setText("No point edits to " + action.lower() + ".")
        else:
            if action == "Restore all":
                found = {k: np.array(list(ids)) for k, ids in p.excluded.items()}
                action = "Restore"
            elif self.page != 1:
                return error(self, "Select the points in Cleaning first.")
            if action == "Accept review":
                if p.mode != "Survey lines":
                    return error(self, "Review admission needs survey lines.")
                found = manual.eligible(p, found)
                for k in found:
                    if p.lookup[k][2] == "REVIEW":
                        role, ok = QInputDialog.getItem(
                            self,
                            "Confirm track role",
                            p.lookup[k][1],
                            ["MAIN", "CROSS"],
                            0,
                            False,
                        )
                        if not ok:
                            return
                        roles[k] = role
            else:
                found = {
                    k: v[(p.lookup[k][13][v] == 9) == (action == "Restore")]
                    for k, v in found.items()
                }
            n = sum(map(len, found.values()))
            if not n:
                return error(self, "No eligible soundings for this operation.")
            if not confirm(
                self,
                f"Depth {p.s['channel']} only    /    {action}\nApply this edit to {n:,} points and rebuild affected crossings?",
            ):
                return

        def work(meter):
            meter(30, "Updating affected lines")
            for k, role in roles.items():
                p.lookup[k][2] = role
                p.extra["roles"][k] = role
            try:
                return edits.commit(p, action, found, poly)
            except Exception:
                for k in roles:
                    p.lookup[k][2] = "REVIEW"
                    p.extra["roles"].pop(k, None)
                raise

        def done(n):
            self.surface = None
            self.chart.set_data(None)
            self.route = []
            self.cell_text = ""
            self.scans[self.ch] = []
            self.changed()
            self.index_hits()
            self.clear_selection()
            self.status.setText(
                f"{action}    /    {n:,} soundings    /    {p.model:,} model points"
            )
            if self.page >= 3 or any(any(v[10:]) for v in self.layers):
                self.build()

        self.task(action, work, done)

    def add_cross(self, xy, m):
        p = self.p
        dist = max(5, min(75, 24 / m.area[2]))
        mains, cross = manual.nearby(p, xy, dist + 5)
        if not mains or not cross:
            return error(
                self,
                "No clean Main / Cross pair nearby. Review the geometry or admit eligible Review points first.",
            )
        f = Form(self, "Add crossing")
        f.group()
        for k, ids in [("Main", mains), ("Cross", cross)]:
            f.field(k, k, None, [key + "   " + p.lookup[key][1] for key in ids])
        f.field("radius", "Radius (m)", p.qo["radius"])
        f.field("mode", "Use", None, ["Actual intersection", "Reference only"])
        f.note(
            "An existing intersection receives the new radius. A reference records a local check outside crossing statistics."
        )
        f.buttons("Preview")
        if not f.exec():
            return
        opt = f.values()
        rad = dialogs.number(opt["radius"], "Radius", 0.1, 10)
        a, b = [opt[k].split()[0] for k in ["Main", "Cross"]]
        if opt["mode"] == "Reference only":
            ref = manual.reference(p, a, b, xy, rad)
            if not confirm(
                self, f"CI95 {ref[7]} m    Limit {ref[8]} m\nSave a reference only?"
            ):
                return
            p.extra["refs"].append(ref)
            edits.log(p, "Reference " + a + " " + b)
            self.tab(8)
        else:
            h = manual.candidate(p, xy, [a], [b], dist)
            if not h:
                return error(
                    self,
                    "No clean intersection in this area. You can record a reference instead.",
                )
            v = engine.evaluate([h], dict(p.qo, radius=rad))[0]
            ci = workflow.qc.pooled(*h[-2:], dict(p.qo, radius=rad))[4]
            if not confirm(
                self,
                f"Main {v[6]}   Cross {v[7]}    Angle {v[5]:.1f}°\nCI95 {fmt(ci)} m   Limit {fmt(v[11])} m   {engine.STATES[v[-1]]}\nSave this intersection and its radius?",
            ):
                return
            r = manual.add(p, h, rad)
            self.index_hits()
            self.choose(r, True)
        self.changed()
        self.tool_mode("Inspect")

    def set_tvu(self, order, rad):
        for p in self.ps:
            p.qo.update(order=order, radius=rad)
            journal.recalc(p)
        self.index_hits()
        self.changed()
        self.refresh()

    def review(self):
        p = self.p
        r = self.crossing()
        if r is None:
            return error(self, "Choose a crossing first.")
        status, note = journal.state(p, r)
        f = Form(self, "Review crossing #" + str(r[0]))
        f.group()
        f.field(
            "status",
            "Review",
            status,
            ["Unreviewed", "Investigating", "Reviewed", "Resolved"],
        )
        f.field("note", "Notes", note)
        f.buttons()
        if f.exec():
            opt = f.values()
            key = engine.review_key(p, r)
            p.extra["cases"][key] = [opt["status"], opt["note"]]
            (
                p.reviews.add
                if opt["status"] in ["Reviewed", "Resolved"]
                else p.reviews.discard
            )(key)
            edits.log(p, f"#{r[0]} {opt['status']} {opt['note']}")
            self.changed()
            self.details()
            self.fill()

    def notes(self):
        name = QFileDialog.getOpenFileName(
            self, "Choose field notes", "", "Notes (*.csv *.xlsx)"
        )[0]
        if not name:
            return
        data = journal.loadnotes(name)
        if confirm(
            self,
            f"Use these {len(data)} field intervals on all channels? Check that the clocks agree.",
        ):
            for p in self.ps:
                p.extra["notes"] = data
                edits.log(p, "Import field notes")
            self.changed()
            self.tab(9)
            self.details()

    def assign_date(self):
        k = self.line
        value, ok = QInputDialog.getText(
            self,
            "Acquisition date",
            self.p.lookup[k][1] + "    YYYY-MM-DD, blank resets override",
        )
        if not ok:
            return
        if value:
            value = date.fromisoformat(value).isoformat()
        for p in self.ps:
            if value:
                p.extra["dates"][k] = value
            else:
                p.extra["dates"].pop(k, None)
            p.span = [journal.bounds(p, l) for l in p.lines]
            edits.log(p, "Date " + k + " " + value)
        self.changed()
        self.fill()
        self.details()

    def time_filter(self):
        from datetime import time

        f = Form(self, "Acquisition filter")
        f.group()
        d = self.time_settings or {}
        for k, t in [
            ("date", "Date YYYY-MM-DD"),
            ("start", "From HH:MM"),
            ("end", "Through HH:MM"),
            ("shift", "Shift"),
        ]:
            f.field(k, t, d.get(k, ""))
        f.field("track", "Track", d.get("track", "Either"), ["Either", "Main", "Cross"])
        f.note("Leave all fields blank to clear the time filter.")
        f.buttons()
        if f.exec():
            d = f.values()
            if d["date"]:
                date.fromisoformat(d["date"])
            for k in ("start", "end"):
                if d[k]:
                    d[k] = time.fromisoformat(d[k]).strftime("%H:%M")
            self.time_settings = (
                d if any(d[k] for k in ["date", "start", "end", "shift"]) else None
            )
            self.tab(0)

    def matches_time(self, p, v):
        d = self.time_settings
        for role, t in zip(["Main", "Cross"], journal.times(p, v)):
            if d["track"] not in (role, "Either") or d["date"] and t[1] != d["date"]:
                continue
            a, b = d["start"] or "00:00", d["end"] or "23:59"
            hh = t[2][:5]
            if (d["start"] or d["end"]) and (
                hh == "Unkno" or not (a <= hh <= b if a <= b else hh >= a or hh <= b)
            ):
                continue
            if d["shift"] and not any(
                s[2].casefold() == d["shift"].casefold() for s in journal.notes(p, t)
            ):
                continue
            return True
        return False

    def scan(self):
        f = Form(self, "Outlier diagnostics")
        f.group()
        f.field("method", "Check", None, diagnostics.METHODS)
        f.field("limit", "Threshold", 1)
        f.field("distance", "Search distance (m)", 10)
        f.note(
            "This independent review queue leaves all classifications unchanged. The table displays at most 10,000 findings."
        )
        f.buttons("Run check")
        if not f.exec():
            return
        d = f.values()

        def done(result):
            self.scans[self.ch], n = result
            self.tab(10)
            self.status.setText(f"{n:,} findings    /    " + d["method"])

        self.task(
            "Scan",
            lambda meter: diagnostics.scan(
                self.p, d["method"], float(d["limit"]), float(d["distance"]), meter
            ),
            done,
        )

    def initial_profile(self):
        if self.routes:
            return self.open_route(self.routes[-1])
        self.tool_mode("Line")

    def section(self, route):
        if not self.surface:
            return self.build()
        path = np.asarray(route, float)
        self.task(
            "Extract profile",
            lambda m: profiles.section(self.surface, path, self.width_m),
            lambda data: self.set_profile(data, path),
        )

    def along(self):
        if self.p.mode != "Survey lines":
            return error(self, "Along-track profiles need ordered survey lines.")
        line = self.p.lookup[self.line]
        data = profiles.along(self.ps, line)
        self.page = 4
        self.split = self.three = False
        self.layers[self.ch][0] = self.layers[self.ch][1] = True
        self.set_profile(data, data[1])
        self.fit()

    def set_profile(self, data, path):
        if data[4]:
            l = data[4][0][0]
            rec = {"track": l[0]}
            self.profile_title = "Along track   /   " + l[1].split("/")[-1]
        else:
            rec = {"route": path.tolist(), "width": self.width_m}
            self.profile_title = f"{'Line' if len(path) == 2 else 'Polyline'}    /    {data[0][-1]:.1f} m"
        if rec not in self.routes:
            self.routes.append(rec)
            self.changed()
        self.route = path.tolist()
        self.chart.hover = None
        self.chart.set_data(data)
        self.vertices = []
        self.tool = "Inspect"
        self.tab(4)
        self.refresh()

    def saved_routes(self):
        if not self.routes:
            return error(self, "Draw a line or polyline first.")
        choices = [
            f"{i + 1}    "
            + (
                self.p.lookup[d["track"]][1]
                if "track" in d
                else f"{len(d['route'])} vertices    /    {profiles.chain(np.array(d['route']))[-1]:.1f} m"
            )
            for i, d in enumerate(self.routes)
        ]
        name, ok = QInputDialog.getItem(
            self, "Saved profiles", "Section", choices, len(choices) - 1, False
        )
        if ok:
            self.go(4, False)
            self.open_route(self.routes[choices.index(name)])

    def open_route(self, d):
        if "track" in d:
            self.line = d["track"]
            self.along()
        else:
            self.width_m = d["width"]
            if self.surface:
                self.section(d["route"])
            else:
                self.build(route=d["route"])

    def sheet(self):
        if not self.surface:
            return error(self, "Build a surface in Model first.")
        dest = QFileDialog.getSaveFileName(
            self, "Export map sheet", "", "PDF (*.pdf);;PNG (*.png)"
        )[0]
        if not dest:
            return

        def run(meter):
            image = sheets.render(
                self.surface,
                self.ch,
                self.p,
                self.meta,
                self.appearance_settings,
                meter=meter,
                interval=self.interval if self.layers[self.ch][11] else 0,
            )
            sheets.save(image, Path(dest))
            return dest

        self.task("Map sheet", run, lambda path: self.status.setText("Saved " + path))


def project_writer(path, ps, state):
    def write(meter):
        return projects.pack(path, ps, state, meter)

    return write


def main():
    app = QApplication(sys.argv)
    setup(app)
    win = Window()

    def exception(typ, v, tb):
        traceback.print_exception(typ, v, tb)
        error(win, str(v) or typ.__name__)

    sys.excepthook = exception
    win.showMaximized()
    if len(sys.argv) > 1:
        win.open_file(Path(sys.argv[1]))
    result = app.exec()
    pool.shutdown(wait=True, cancel_futures=True)
    return result


if __name__ == "__main__":
    sys.exit(main())
