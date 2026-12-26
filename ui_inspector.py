"""Linked inspection of lines, crossings, soundings and profiles."""

import csv

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSizePolicy,
)

import diagnostics
import engine
import inspection
import journal
import profiles
import relief
import source_rules
from ui_common import (
    AMBER,
    INK,
    RED,
    TEAL,
    Rows,
    box,
    btn,
    check,
    clear,
    combo,
    fmt,
    grid,
    icon,
    label,
    populate,
    row,
    rule,
)
from ui_view import Section

TABS = ["Crossings & TVU", "Soundings", "Samples", "History", "Profile"]
MORE = ["Lines", "Time & shifts", "Summary", "References", "Field notes", "Diagnostics"]


class Inspection:
    def inspector(self):
        self.panel, l = box(True, 0)
        bar, v = box(gap=1)
        bar.setFixedHeight(34)
        bar.setAutoFillBackground(True)
        v.setContentsMargins(5, 0, 5, 0)
        self.tabs = []
        for i, t in enumerate(TABS):
            b = btn(t, lambda i=i: self.tab(i), style="nav")
            b.setCheckable(True)
            b.setFixedHeight(34)
            b.setStyleSheet("font-size:12px")
            v.addWidget(b)
            self.tabs.append(b)
        self.more = btn("", None, "dots", "More tables", "flat")
        menu = QMenu(self.more)
        for j, t in enumerate(MORE):
            menu.addAction(t, lambda j=j: self.tab(j + len(TABS)))
        self.more.setMenu(menu)
        self.more.setFixedWidth(40)
        v.addWidget(self.more)
        v.addStretch()
        self.count = label("", "font-size:11px;color:#527083")
        v.addWidget(self.count)
        self.flt = combo(
            [
                "All",
                "Above",
                "Within",
                "Unassessed",
                "Disagreement",
                "Manual",
                "Unreviewed",
            ],
            change=lambda _: self.fill(),
        )
        self.flt.setFixedWidth(118)
        v.addWidget(self.flt)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find ID / line")
        self.search.setFixedWidth(115)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.fill)
        self.search.textChanged.connect(lambda _: self.search_timer.start(180))
        v.addWidget(self.search)
        self.observations = check("Observations", True, self.obs_toggle)
        v.addWidget(self.observations)
        self.chart_buttons = []
        for symbol, t, fn in [
            ("plus", "Zoom in", lambda: self.chart.zoom(0.68)),
            ("minus", "Zoom out", lambda: self.chart.zoom(1 / 0.68)),
            ("fit", "Reset profile", lambda: self.chart.reset()),
            ("file", "Copy as image", self.copy_chart),
        ]:
            b = btn("", fn, symbol, t, "flat")
            v.addWidget(b)
            self.chart_buttons.append(b)
        self.export_table = btn(
            "", self.save_table, "export", "Export table to CSV", "flat"
        )
        v.addWidget(self.export_table)
        v.addWidget(btn("", self.enlarge, "expand", "Resize inspector", "flat"))
        self.collapse = btn("", self.toggle_table, "down", "Toggle inspector", "flat")
        v.addWidget(self.collapse)
        self.tabsbar = bar
        self.table = grid()
        self.table.clicked.connect(lambda ix: self.row_click(ix.row(), False))
        self.table.doubleClicked.connect(lambda ix: self.row_click(ix.row(), True))
        self.chart = Section(self)
        self.chart.setToolTip(
            "Scroll to zoom. Ctrl + scroll for depth, Shift + scroll for distance. Drag to pan."
        )
        l.addWidget(self.table)
        l.addWidget(self.chart)
        self.table_open = False
        self.tabid = 0
        self.big = False

    def copy_chart(self):
        if not self.chart.data:
            return
        img = profiles.plot(
            self.chart.data,
            [p.s["channel"] for p in self.ps],
            self.profile_title,
            1600,
            850,
            self.chart.show_obs,
            self.chart.limits,
        )[0]
        from ui_view import rgb

        QApplication.clipboard().setImage(rgb(img))
        self.status.setText("Profile copied to clipboard.")

    def obs_toggle(self, on):
        self.chart.show_obs = on
        self.chart.reset()

    def enlarge(self):
        self.big = not self.big if self.table_open else True
        self.tab(self.tabid, True, True)

    def toggle_table(self):
        self.tab(self.tabid, not self.table_open, True)

    def tab(self, j, opened=True, resize=False):
        was_open = self.table_open
        self.table_open = opened
        self.tabid = j
        self.below.setMaximumHeight(16777215 if opened else 34)
        self.panel.setVisible(opened)
        for i, b in enumerate(self.tabs):
            b.setChecked(i == j and opened)
        self.table.setVisible(opened and j != 4)
        self.chart.setVisible(opened and j == 4)
        for b in [self.flt, self.search]:
            b.setVisible(opened and j == 0)
        for b in [self.observations, *self.chart_buttons]:
            b.setVisible(opened and j == 4)
        self.collapse.setIcon(icon("down" if opened else "up"))
        self.export_table.setVisible(opened and j != 4)
        if not opened:
            self.vertical.setSizes([max(150, self.vertical.height() - 34), 34])
        if opened and (not was_open or resize):
            h = self.vertical.height()
            size = max(138, int(h * (0.5 if self.big else 0.29)))
            self.vertical.setSizes([max(180, h - size - 34), size + 34])
        self.fill()

    def fill(self):
        if not self.ps:
            return
        if not self.table_open:
            self.count.setText("")
            return
        p = self.p
        r = self.crossing()
        j = self.tabid
        selected = None
        self.filtered = []
        if j == 4:
            self.count.setText(self.profile_title[:36])
            self.chart.update()
            return
        title = (TABS + MORE)[j]
        widths = []
        render = lambda i, v: v
        if j == 0:
            f = self.flt.currentText()
            s = self.search.text().strip().lstrip("#").lower()
            rows = []
            for v in p.rows:
                if self.time_settings and not self.matches_time(p, v):
                    continue
                if s and not any(
                    s in str(y).lower()
                    for y in [v[0], *v[1:3], p.lookup[v[1]][1], p.lookup[v[2]][1]]
                ):
                    continue
                if f in ("Above", "Within") and engine.STATES[v[-1]] != f:
                    continue
                if f == "Unassessed" and v[10] != None:
                    continue
                if f == "Manual" and journal.origin(p, v) != "Manual":
                    continue
                if f == "Unreviewed" and (
                    v[-1] != "CHECK" or journal.state(p, v)[0] != "Unreviewed"
                ):
                    continue
                if f == "Disagreement" and not journal.extra(p, v)[12]:
                    continue
                if v is r:
                    selected = len(rows)
                rows.append(v)
            self.filtered = rows
            head = [
                "ID",
                "Main",
                "Cross",
                "ΔZ (m)",
                "95% CI (m)",
                "TVU max (m)",
                "CI screen",
                "ΔZ check",
                "Main Z",
                "Cross Z",
                "Main date",
                "Main time",
                "Cross date",
                "Cross time",
                "Main day",
                "Cross day",
                "nM",
                "nC",
                "Easting",
                "Northing",
                "Angle °",
                "Radius",
                "Review",
                "Origin",
                "Notes",
                "Main shift",
                "Cross shift",
            ]
            widths = [
                71,
                118,
                118,
                85,
                97,
                107,
                91,
                90,
                86,
                86,
                114,
                116,
                114,
                116,
                86,
                86,
                55,
                55,
                127,
                127,
            ]

            def render(i, v):
                x = journal.extra(p, v)
                return [
                    f"#{v[0]}",
                    *[p.lookup[k][1].split("/")[-1] for k in v[1:3]],
                    v[10],
                    x[10] if v[10] != None else None,
                    v[11],
                    engine.STATES[v[-1]],
                    x[11],
                    *v[8:10],
                    x[1],
                    x[2],
                    x[4],
                    x[5],
                    x[0],
                    x[3],
                    *v[6:8],
                    *v[3:6],
                    x[18],
                    x[14],
                    x[13],
                    x[15],
                    x[16],
                    x[17],
                ]

            title = (
                "Time   " if self.time_settings else ""
            ) + f"{len(rows):,} / {len(p.rows):,}"
        elif j == 1:
            l = p.lookup.get(self.line, p.lines[0])
            key = l[0]
            d = engine.detail(p, l)
            rows = range(len(l[7]))
            title = l[1].split("/")[-1]
            if self.point and self.point[0] == key:
                selected = self.point[1]
            head = [
                "Record",
                "Date",
                "Time",
                "Z (m)",
                "D1 (m)",
                "D2 (m)",
                "Source",
                "Class",
                "Reason",
                "Easting",
                "Northing",
                "Day",
                "Row",
                "Angle °",
                "Plan offset",
                "Track",
            ]
            widths = [85, 110, 115, 87, 87, 87, 115, 95, 155, 120, 120]

            def render(i, v):
                tm = journal.stamp(p, key, i)
                ch = p.s["channel"]
                return [
                    int(d.get("source_row", d["row"])[i]),
                    tm[1],
                    tm[2],
                    d["z"][i],
                    d["d1"][i],
                    d["d2"][i],
                    ("D" + str(3 - ch) + " fallback" if l[9][i] & 8 else "D" + str(ch))
                    if np.isfinite(d["z"][i])
                    else "–",
                    engine.LAYERS[l[13][i]],
                    engine.reason(l, i),
                    *d["xy"][i],
                    tm[0],
                    int(d["row"][i]),
                    d["angle"][i],
                    d["dist"][i],
                    l[2],
                ]
        elif j == 2:
            head = [
                "Track",
                "Line ID",
                "Row",
                "Day",
                "Date",
                "Time",
                "Depth (m)",
                "Residual",
                "Residual²",
                "Offset ± m",
                "Channel",
                "Easting",
                "Northing",
                "Status",
            ]
            rows = list(inspection.samples(p, r)) if r else []
            widths = [85, 97, 79, 67, 113, 119, 102, 92, 98, 105, 88, 121, 121, 130]
            title = f"#{r[0]}    {len(rows)} samples" if r else "Select a crossing"
        elif j == 3:
            head = ["Edit time", "Action", "Change", "Lines", "Excluded"]
            rows = [
                [h.get(k) for k in ["time", "action", "delta", "tracks", "total"]]
                for h in reversed(p.history)
            ]
            widths = [235, 300, 100, 88]
        elif j == 5:
            head = [
                "ID",
                "Source",
                "Role",
                "Rows",
                "Crossings",
                "Rated",
                "Above",
                "Open",
                "Bias",
                "SD",
                "RMSE",
                "Indicator",
                "Start day",
                "Date",
                "Time",
                "End day",
                "Date",
                "Time",
            ]
            rows = diagnostics.quality(p)[0]
            widths = [
                100,
                213,
                93,
                76,
                84,
                75,
                75,
                75,
                83,
                83,
                83,
                117,
                95,
                115,
                115,
                95,
                115,
                115,
            ]
        elif j == 6:
            head = inspection.temporal
            rows = list(journal.groups(p, p.rows))
            widths = [90, 70, 120, 80, 134]
        elif j == 7:
            head = ["Metric", "Automatic", "Edited", "Change"]
            rows = list(journal.changes(p))
            widths = [250, 150, 160]
        elif j == 8:
            head = [
                "Main",
                "Cross",
                "Easting",
                "Northing",
                "Radius",
                "Main acquired",
                "Cross acquired",
                "95% CI",
                "TVU max",
                "Created",
            ]
            rows = p.extra["refs"]
            widths = [94, 94, 125, 125, 85, 234, 234, 93, 93, 216]
        elif j == 9:
            head = ["Start", "End", "Shift", "Condition", "Remarks"]
            rows = p.extra["notes"]
            widths = [190, 190, 110, 210]
        else:
            head = [
                "Line",
                "Index (0-based)",
                "Value",
                "Reference",
                "Difference",
                "Threshold",
                "Day",
                "Date",
                "Time",
            ]
            rows = [[*v, *journal.stamp(p, v[0], v[1])] for v in self.scans[self.ch]]
            widths = [105, 140, 110, 110, 110, 110, 75, 112, 119]
        self.count.setToolTip(title)
        self.count.setMaximumWidth(170)
        self.count.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.count.setMinimumWidth(0)
        self.count.setText(title[:25])
        populate(self.table, Rows(head, rows, render), widths)
        if selected is None:
            self.table.scrollToTop()
        if selected is not None and selected < len(rows):
            self.table.selectRow(selected)
            self.table.scrollTo(
                self.table.model().index(selected, 0),
                QAbstractItemView.PositionAtCenter,
            )

    def row_click(self, i, dbl):
        model = self.table.model()
        item = model.rows[i]
        j = self.tabid
        if j == 0:
            self.choose(item, dbl, True)
        elif j == 1:
            self.pick(self.line, i, False, dbl)
        elif j == 2:
            key = item[1]
            ix = int(np.searchsorted(self.p.clock[key][0], item[2]))
            if dbl:
                self.pick(key, ix, True, True)
            else:
                self.pin = tuple(item[11:13])
                self.status.setText(f"{key}    Row {item[2]}    Z {item[6]:.4f} m")
                for m in self.maps:
                    m.update()
        elif j == 5:
            self.select_file(item[0])
        elif j == 8:
            self.center(item[2:4], item[4] * 6)
        elif j == 10:
            self.pick(*item[:2], True, True)

    def save_table(self):
        model = self.table.model()
        if not model:
            return
        file = QFileDialog.getSaveFileName(
            self, "Export displayed rows", "", "CSV (*.csv)"
        )[0]
        if not file:
            return
        head, rows, render = model.head, model.rows, model.render

        def run(meter):
            with open(file, "w", newline="", encoding="utf-8-sig") as f:
                out = csv.writer(f)
                out.writerow(head)
                for i, item in enumerate(rows):
                    if i % 2000 == 0:
                        meter(i * 100 / len(rows), "Writing table")
                    out.writerow(render(i, item))
            return file

        self.task("Export table", run, lambda v: self.status.setText("Saved " + v))

    def details(self):
        if not self.ps:
            return
        clear(self.detailbox)
        v = self.detailbox
        p = self.p
        r = self.crossing()

        def text(t, css=""):
            v.addWidget(label(t, css, True))

        def obj(t, s):
            text(t, "font-size:17px;font-weight:600")
            text(s, "color:#577181;font-size:12px")

        def group(t):
            v.addSpacing(5)
            v.addWidget(rule())
            v.addSpacing(3)
            text(
                t.upper(),
                "color:#4a6578;font-weight:600;font-size:11px;letter-spacing:1px",
            )

        def pair(k, value, col=INK):
            b = row(
                label(k, "font-size:12px;color:#566f7f"),
                None,
                label(value, "font-size:12px;font-weight:500;color:" + col),
            )
            v.addWidget(b)

        def action(t, fn, sym=None, primary=False):
            v.addWidget(btn(t, fn, sym, style="primary" if primary else ""))

        if self.selection:
            count = sum(map(len, self.selection.values()))
            obj(
                "Selected points",
                f"Depth {p.s['channel']}   /   {len(self.selection)} lines",
            )
            group("Visible selection")
            pair("Soundings", f"{count:,}")
            counts = np.bincount(
                np.concatenate(
                    [p.lookup[k][13][ids] for k, ids in self.selection.items()]
                ),
                minlength=10,
            )
            for n, c in enumerate(counts):
                if c:
                    pair(engine.LAYERS[n], f"{c:,}", engine.COLORS[n])
            group("Edit selection")
            if count > counts[9]:
                action("Exclude", lambda: self.apply("Delete"), "trash", True)
            if counts[9]:
                action("Restore deleted", lambda: self.apply("Restore"), "undo")
            if counts[2] and p.mode == "Survey lines":
                action("Accept review", lambda: self.apply("Accept review"), "check")
            action("Clear selection", self.clear_selection)
        elif self.page in (3, 4):
            obj(
                "Depth surface" if self.page == 3 else "Profile",
                "Depth " + str(p.s["channel"]) + "   /   " + self.title,
            )
            s = self.surface
            if s:
                group("Surface")
                pair("Source grid", f"{s.base:.2f} m")
                pair("Output cell", f"{s.cell:g} m")
                pair("Method", s.method)
                text(source_rules.describe(p), "font-size:12px;color:#546b78")
            action("Raster settings", lambda: self.raster_settings(), "gear")
            if self.page == 3:
                group("Appearance")
                v.addWidget(
                    combo(
                        relief.PALETTES,
                        self.appearance_settings["palette"],
                        lambda i: self.appearance("palette", list(relief.PALETTES)[i]),
                    )
                )
                v.addWidget(
                    check(
                        "Hillshade",
                        self.appearance_settings["shade"],
                        lambda b: self.appearance("shade", b),
                    )
                )
                if self.three:
                    levels = [1, 2, 3, 5, 10, 20, 25, 50, 100, 200, 500]
                    v.addWidget(
                        row(
                            label("Vertical scale"),
                            None,
                            combo(
                                ["× " + str(k) for k in levels],
                                "× " + str(self.ve),
                                lambda i: self.vertical_scale(levels[i]),
                            ),
                        )
                    )
                action("Draw profile", lambda: self.go(4), "profile")
                if self.cell_text:
                    group("Cell inspection")
                    text(self.cell_text.split("Source centre")[0], "font-size:12px")
                    action(
                        "View evidence",
                        lambda: QMessageBox.information(
                            self, "Cell evidence", self.cell_text
                        ),
                    )
                    action("Locate in survey", self.locate_cell)
            else:
                group("Transect")
                action("Draw line", lambda: self.tool_mode("Line"), "profile")
                action("Draw polyline", lambda: self.tool_mode("Polyline"), "poly")
                if p.mode == "Survey lines":
                    action("Along selected line", self.along)
                action("Saved profiles", self.saved_routes)
                if self.chart.data:
                    s, _, vals, _, extra = self.chart.data
                    pair("Length", f"{s[-1]:,.2f} m")
                    text(
                        profiles.stats(
                            s,
                            vals[self.ch],
                            extra[self.ch][1]["seg"] if extra else None,
                        ),
                        "font-size:12px",
                    )
        elif r and (self.page == 2 or not self.point):
            obj(
                "Crossing #" + str(r[0]),
                f"Depth {p.s['channel']}   /   "
                + " × ".join(p.lookup[k][1].split("/")[-1] for k in r[1:3]),
            )
            group("Vertical check")
            x = journal.extra(p, r)
            pair("95% CI", fmt(x[10]) + " m")
            pair("TVU max", fmt(r[11]) + " m")
            pair(
                "CI screen",
                engine.STATES[r[-1]],
                TEAL if r[-1] == "IN" else RED if r[-1] == "CHECK" else AMBER,
            )
            pair("ΔZ check", x[11], AMBER if x[11] == "Above" else INK)
            if x[12]:
                text(
                    "Review the offset. The two checks disagree.",
                    "font-size:12px;color:#a45306",
                )
            group("Depth samples")
            pair(f"Main ({r[6]})", fmt(r[8]) + " m")
            pair(f"Cross ({r[7]})", fmt(r[9]) + " m")
            pair("ΔZ", fmt(r[10]) + " m")
            pair("Radius", f"{x[18]:g} m")
            pair("IHO order", p.qo["order"])
            pair("Origin", x[13])
            action("View samples", lambda: self.tab(2), "grid")
            action("Review / notes", self.review)
            group("Acquisition")
            for k, tm in zip(("Main", "Cross"), journal.times(p, r)):
                text(k + "    " + " ".join(tm), "font-size:12px")
                for note in journal.notes(p, tm):
                    text("  ".join(note[2:]), "font-size:12px;color:#7a5218")
            pair("Review", x[14])
            text(x[15], "font-size:12px")
            group("Pooled statistics")
            pair("N", x[6])
            pair("Mean", fmt(x[7]))
            pair("SD", fmt(x[8]))
            pair("SE", fmt(x[9]))
        elif self.point:
            k, i = self.point
            l = p.lookup[k]
            d = engine.detail(p, l)
            obj(l[1].split("/")[-1], f"{l[2]}   /   Row {int(d['row'][i])}")
            group("Sounding")
            pair("Status", engine.reason(l, i))
            pair("Depth 1", fmt(d["d1"][i]) + " m")
            pair("Depth 2", fmt(d["d2"][i]) + " m")
            pair("Z used", fmt(d["z"][i]) + " m")
            pair("Channel", "Fallback" if l[9][i] & 8 else "D" + str(p.s["channel"]))
            text(" ".join(journal.stamp(p, k, i)), "font-size:12px")
            action(
                "Details",
                lambda: QMessageBox.information(
                    self, "Sounding evidence", engine.evidence(p, l, i)
                ),
                "info",
            )
            if p.mode == "Survey lines":
                action("Along track", self.along, "profile")
            if self.page == 1:
                action("Edit point", lambda: self.select_points({k: np.array([i])}))
        else:
            obj(
                self.title,
                p.mode
                + "   /   "
                + ("Dual depth" if len(self.ps) == 2 else "Single depth"),
            )
            group("Source")
            pair("Files / groups", len(p.lines))
            pair("Records", f"{p.size:,}")
            pair("Model points", f"{p.model:,}")
            pair("Read errors", len(p.errors), RED if p.errors else INK)
            if p.errors:
                action(
                    "Read errors",
                    lambda: QMessageBox.information(
                        self, "Input errors", str(p.errors[:10])
                    ),
                )
            pair("EPSG", p.epsg)
            pair("Vertical datum", self.meta.get("Vertical datum", "Unknown")[:20])
            if p.mode == "Survey lines":
                group("Processing")
                pair("Preset", self.preset)
                pair("Main direction", p.s["main"])
                pair("IHO order", p.qo["order"])
                pair("Radius", f"{p.qo['radius']:g} m")
                group("Quality control")
                n, m, within, above, na, *_ = engine.summary(p.rows)
                pair("Crossings", n)
                pair("Within limit", within, TEAL)
                pair("Above limit", above, RED)
                pair("Unassessed", na)
                if n:
                    action("Inspect crossings", lambda: self.go(2), "cross")
            if self.page == 1:
                group("Cleaning")
                text(
                    "Select a sounding or draw a polygon. Press Enter to finish. Only visible points in the active depth can be edited.",
                    "font-size:12px;color:#536e80",
                )
            if self.page == 2 and not r:
                text("No matching crossing for the current selection.", "color:#a45e0b")
        v.addStretch()
