"""Cached, north-up survey views with independent or linked navigation."""

import math
import traceback
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QMessageBox, QWidget

import engine
import graphics
import journal
import profiles
import relief
from ui_common import AMBER, INK, PURPLE, RED, TEAL, btn, fmt


def rgb(image):
    a = np.ascontiguousarray(image, dtype="uint8")
    return QImage(
        a.data, a.shape[1], a.shape[0], a.strides[0], QImage.Format_RGB888
    ).copy()


def frame(p, s, ch, area, w, h, on, only, interval, style, scene, quick):
    if scene:
        return rgb(graphics.scene(s, ch, w, h, *scene, quick, style))
    cx, cy, k = area
    base = None
    if s and any(on[10:]):
        zoom = k / min(max(20, w - 105) / s.span[0], max(20, h - 24) / s.span[1])
        dx = (s.center[0] - cx) * k + 27.5
        dy = (cy - s.center[1]) * k
        base = np.array(
            graphics.plan(
                s,
                ch,
                w,
                h,
                zoom,
                dx,
                dy,
                interval if on[11] else 0,
                on[12],
                style=style,
                decorate=False,
                paint_grid=on[10],
            )
        )
    # For dense surveys the worker rasterises the circles once per frame.
    markers = getattr(p, "screen_markers", None) if on[8] else None
    if any(on[:7]) or on[9] or markers is not None:
        data = p.raster(cx, cy, w, h, k, on[:10], only, markers)
        overlay = np.frombuffer(
            data, dtype=np.uint8, offset=len(data) - w * h * 3
        ).reshape(h, w, 3)
        if base is None:
            base = overlay
        else:
            keep = overlay[:, :, 0] < 255
            base[keep] = overlay[keep]
    return rgb(base) if base is not None else QImage()


def nearest(p, point, radius, only, layers):
    best = None
    threshold = radius**2
    for j, start in p.visible(*point, 2 * radius, 2 * radius, 1, only):
        l = p.lines[j]
        sl = slice(start, start + 512)
        xy = l[7][sl]
        ok = np.asarray(layers, bool)[p.layer(l, sl, layers)]
        if not ok.any():
            continue
        d = np.sum((xy - point) ** 2, axis=1)
        d[~ok] = np.inf
        i = d.argmin()
        if d[i] <= threshold:
            best = (l[0], int(i + start))
            threshold = d[i]
    return best


def pen(col, width=1, dashed=False):
    q = QPen(QColor(col))
    q.setWidthF(width)
    if dashed:
        q.setStyle(Qt.DashLine)
    return q


def caption(g, x, y, t, col=INK, sz=11, bold=False):
    font = g.font()
    font.setPixelSize(sz)
    font.setBold(bold)
    g.setFont(font)
    rect = QRectF(x - 90, y - 11, 180, 22)
    for dx, dy in [(1, 0), (0, 1), (-1, 0), (0, -1), (0, 0)]:
        g.setPen(QColor("white" if dx or dy else col))
        g.drawText(rect.translated(dx, dy), Qt.AlignCenter, str(t))


def mark(g, pt, r, col, square=False):
    g.setPen(pen("white", 1))
    g.setBrush(QColor(col))
    b = QRectF(pt.x() - r, pt.y() - r, r * 2, r * 2)
    if square:
        g.drawRect(b)
    else:
        g.drawEllipse(b)


pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="map")


class Canvas(QWidget):
    ready = Signal(object)

    def __init__(self, a, i):
        super().__init__()
        self.a = a
        self.i = i
        self.area = (0, 0, 1)
        self.cached = None
        self.generation = 0
        self.pending = None
        self.busy = False
        self.setMinimumSize(115, 85)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.request)
        self.ready.connect(self.complete)
        self.start = None
        self.drag = False
        self.pointer = None
        self.hover = None
        self.chip = btn("", lambda: a.select_depth(self.i))
        self.chip.setMinimumSize(98, 28)
        self.chip.setMaximumWidth(102)
        self.chip.move(12, 12)
        self.zooms = []
        for j, (sym, tip) in enumerate(
            [("plus", "Zoom in"), ("minus", "Zoom out"), ("fit", "Fit survey")]
        ):
            self.zooms.append(
                btn(
                    "",
                    lambda j=j: self.zoom([1.35, 1 / 1.35][j]) if j < 2 else a.fit(),
                    sym,
                    tip,
                )
            )
            self.zooms[-1].setParent(self)
        self.chip.setParent(self)
        self.tools = []
        for sym, title, fn in [
            ("mouse", "Inspect", lambda: a.tool_mode("Inspect")),
            ("poly", "Select polygon", lambda: a.tool_mode("Polygon")),
            ("trash", "Exclude selected", lambda: a.apply("Delete")),
            ("undo", "Restore selected", lambda: a.apply("Restore")),
            (
                "check",
                "Accept eligible Review points",
                lambda: a.apply("Accept review"),
            ),
        ]:
            b = btn("", fn, sym, title, color=RED if sym == "trash" else INK)
            b.setParent(self)
            self.tools.append(b)

    @property
    def ch(self):
        return self.i if self.a.split else self.a.ch

    def sync(self, erase=False):
        a = self.a
        if self.ch >= len(a.ps) or (self.i and not a.split):
            self.cached = None
            self.pending = None
            self.generation += 1
            return
        if erase:
            self.cached = None
        self.chip.setVisible(a.split)
        self.place_controls()
        self.chip.setText(
            "Depth "
            + str(a.ps[self.ch].s["channel"])
            + ("   ✓" if a.ch == self.ch else "")
        )
        self.chip.setCheckable(True)
        self.chip.setChecked(a.ch == self.ch)
        for j, b in enumerate(self.tools):
            b.move(12, (50 if a.split else 12) + j * 29)
            b.setVisible(a.page == 1)
            b.setCheckable(j < 2)
            if j < 2:
                b.setChecked(a.tool == ("Inspect", "Polygon")[j])
        self.setCursor(
            Qt.CrossCursor
            if a.tool not in ("Pan", "Inspect")
            else Qt.OpenHandCursor
            if a.tool == "Pan" or a.three
            else Qt.ArrowCursor
        )
        self.hover = None
        self.schedule(0)

    def schedule(self, delay=54):
        self.generation += 1
        self.update()
        self.timer.start(delay)

    def place_controls(self):
        y = self.height() - 100 if getattr(self.a, "three", False) else 12
        for j, b in enumerate(self.zooms):
            b.move(self.width() - 41, y + j * 29)

    def resizeEvent(self, e):
        self.place_controls()
        self.schedule()

    def request(self, quick=False):
        a = self.a
        if not self.isVisible() or self.ch >= len(a.ps) or (a.three and not a.surface):
            return
        if self.busy:
            self.pending = quick
            return
        self.busy = True
        self.pending = None
        camera = tuple(a.camera) if a.three else None
        pad = 0 if camera else min(120, self.width() // 5)
        w, h = self.width() + 2 * pad, self.height() + 2 * pad
        params = (
            a.ps[self.ch],
            a.surface,
            self.ch,
            self.area,
            w,
            h,
            tuple(a.layers[self.ch]),
            a.only,
            a.interval,
            a.appearance_settings.copy(),
            camera,
            quick,
        )
        ticket = self.generation

        def render():
            try:
                out = frame(*params)
            except Exception as e:
                traceback.print_exc()
                out = str(e)
            try:
                self.ready.emit((ticket, out, params[3], camera, quick))
            except RuntimeError:
                pass

        pool.submit(render)

    def complete(self, result):
        ticket, out, area, camera, quick = result
        self.busy = False
        if ticket == self.generation or (quick and self.a.three and self.drag):
            if isinstance(out, str):
                self.a.status.setText(out)
            else:
                self.cached = (out, area, camera)
                self.update()
        if self.pending is not None:
            self.request(self.pending)

    def pos(self, x, y):
        cx, cy, k = self.area
        return QPointF(
            self.width() / 2 + (x - cx) * k, self.height() / 2 + (cy - y) * k
        )

    def geo(self, point):
        cx, cy, k = self.area
        return (
            cx + (point.x() - self.width() / 2) / k,
            cy - (point.y() - self.height() / 2) / k,
        )

    def move_view(self, area):
        self.area = tuple(float(v) for v in area)
        self.schedule()
        if self.a.split and self.a.linked:
            other = self.a.maps[1 - self.i]
            other.area = self.area
            other.schedule()

    def zoom(self, factor, point=None):
        if self.a.three:
            c = self.a.camera
            c[2] = max(0.25, min(35, c[2] * factor))
            self.schedule(140)
            self.request(True)
            return
        point = point or QPointF(self.width() / 2, self.height() / 2)
        x, y = self.geo(point)
        cx, cy, k = self.area
        n = max(0.00002, min(900, k * factor))
        self.move_view((x + (cx - x) * k / n, y + (cy - y) * k / n, n))

    def wheelEvent(self, e):
        self.zoom(1.19 ** (e.angleDelta().y() / 120), e.position())
        e.accept()

    def mousePressEvent(self, e):
        self.start = self.prev = e.position()
        self.drag = False
        self.setFocus()
        self.hover = None

    def mouseMoveEvent(self, e):
        a = self.a
        self.pointer = e.position()
        if not a.ps:
            return
        xy = self.geo(self.pointer)
        if not a.three:
            a.coords.setText(f"E {xy[0]:,.2f}    N {xy[1]:,.2f} m")
        if self.start is not None:
            if not self.drag and (e.position() - self.start).manhattanLength() < 4:
                return
            self.drag = True
            self.setCursor(Qt.ClosedHandCursor)
            d = e.position() - self.prev
            self.prev = e.position()
            if a.three:
                c = a.camera
                if e.buttons() & Qt.RightButton:
                    c[4] += d.x()
                    c[5] += d.y()
                else:
                    c[0] = (c[0] + 0.5 * d.x()) % 360
                    c[1] = max(3, min(89, c[1] - 0.4 * d.y()))
                self.schedule(120)
                self.request(True)
            else:
                x, y, k = self.area
                self.move_view((x - d.x() / k, y + d.y() / k, k))
        elif a.vertices:
            self.update()
        elif a.tool == "Inspect" and not a.three and self.area[2] > 1.5 and a.page < 3:
            p = a.ps[self.ch]
            hit = nearest(p, xy, 11 / self.area[2], a.only, a.layers[self.ch])
            self.hover = p.lookup[hit[0]][7][hit[1]] if hit else None
            self.update()

    def leaveEvent(self, e):
        self.pointer = self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        a = self.a
        self.start = None
        if self.drag:
            self.drag = False
            self.setCursor(
                Qt.OpenHandCursor
                if a.tool == "Pan" or a.three
                else Qt.ArrowCursor
                if a.tool == "Inspect"
                else Qt.CrossCursor
            )
            self.schedule(0)
            return
        if e.button() == Qt.RightButton:
            if a.vertices:
                a.finish()
            elif a.cell_text:
                QMessageBox.information(a, "Cell evidence", a.cell_text)
            return
        if a.tool == "Pan" or e.button() != Qt.LeftButton:
            return
        xy = self.geo(e.position())
        if a.three:
            if a.surface is None:
                return
            xy = relief.pick(
                a.surface,
                self.ch,
                self.width(),
                self.height(),
                *a.camera,
                e.position().x(),
                e.position().y(),
            )
            if xy is None:
                return
        a.map_click(self, tuple(map(float, xy)))

    def paintEvent(self, e):
        g = QPainter(self)
        try:
            self.draw(g)
        finally:
            g.end()

    def draw(self, g):
        a = self.a
        w, h = self.width(), self.height()
        g.fillRect(self.rect(), QColor("#f9fbfc"))
        if self.ch >= len(a.ps):
            return
        p = a.ps[self.ch]
        cx, cy, k = self.area
        on = a.layers[self.ch]
        if self.cached:
            img, (x, y, z), camera = self.cached
            if camera and a.three:
                g.drawImage(self.rect(), img)
            if not camera and not a.three:
                center = self.pos(x, y)
                r = img.width() * k / (2 * z)
                v = img.height() * k / (2 * z)
                g.drawImage(QRectF(center.x() - r, center.y() - v, r * 2, v * 2), img)
        if a.three:
            if not self.cached:
                caption(g, w / 2, h / 2, "Rendering surface…")
            return
        g.setRenderHint(QPainter.Antialiasing)
        if on[7]:
            g.setPen(pen("#8753b1", 1, True))
            for j, l in enumerate(p.lines):
                if len(l[6]) > 1 and a.only in (None, j):
                    g.drawPolyline(QPolygonF([self.pos(*xy[:2]) for xy in l[6]]))
        if on[8] and p.screen_markers is None:
            for r in p.rows:
                x, y = r[3:5]
                if abs(x - cx) * k > w / 2 + 4 or abs(y - cy) * k > h / 2 + 4:
                    continue
                if a.only is not None and p.lines[a.only][0] not in r[1:3]:
                    continue
                mark(
                    g,
                    self.pos(x, y),
                    4 if r[-1] == "CHECK" else 3,
                    {"IN": "#104865", "CHECK": RED}.get(r[-1], "#82959f"),
                )
        if a.hit and on[8]:
            r = a.lookup[self.ch].get(a.hit)
            if r:
                center = self.pos(*r[3:5])
                rad = journal.radius(p, r) * k
                if rad > 9:
                    g.setBrush(Qt.NoBrush)
                    g.setPen(pen("#51798c", 1.3, True))
                    g.drawEllipse(center, rad, rad)
                    caption(
                        g,
                        center.x() + 45,
                        center.y() - rad - 13,
                        f"#{r[0]}    {journal.radius(p, r):g} m",
                        INK,
                        11,
                        True,
                    )
                    labels = []
                    for role, key, n, off, z, src, x, y, status in engine.samples_for(
                        p, r
                    ):
                        q = self.pos(x, y)
                        cross = role == "Cross"
                        col = PURPLE if cross else TEAL
                        mark(g, q, 5, col, cross)
                        if rad > 58:
                            px = q.x() + (0 if cross else 26)
                            py = q.y() + (-15 if cross else 0)
                            if all(
                                abs(px - lx) > 40 or abs(py - ly) > 14
                                for lx, ly in labels
                            ):
                                caption(g, px, py, fmt(z, 2), col)
                                labels.append((px, py))
                mark(g, center, 6, "#df721e")
                mark(g, center, 2.6, INK)
        if a.pin is not None:
            q = self.pos(*a.pin)
            g.setBrush(Qt.NoBrush)
            g.setPen(pen("#e5771a", 2))
            g.drawEllipse(q, 9, 9)
        if self.hover is not None:
            g.setBrush(Qt.NoBrush)
            g.setPen(pen(TEAL, 1.3))
            g.drawEllipse(self.pos(*self.hover), 6, 6)
        if len(a.route) > 1 and a.page == 4:
            path = QPolygonF(
                [self.pos(*xy) for xy in a.route[:: max(1, len(a.route) // 4000)]]
            )
            g.setPen(pen("#ffffff", 4))
            g.drawPolyline(path)
            g.setPen(pen("#a42961", 2))
            g.drawPolyline(path)
            for q, t in [(path[0], "A"), (self.pos(*a.route[-1]), "B")]:
                mark(g, q, 10, "#902755")
                g.setPen(Qt.white)
                g.drawText(QRectF(q.x() - 10, q.y() - 10, 20, 20), Qt.AlignCenter, t)
        if a.vertices:
            points = [self.pos(*xy) for xy in a.vertices]
            g.setPen(pen(AMBER, 1.5))
            g.setBrush(QColor("#23d99325"))
            if a.tool == "Polygon" and len(points) > 2:
                g.drawPolygon(QPolygonF(points))
            else:
                g.drawPolyline(QPolygonF(points))
            if self.pointer and not a.selection:
                g.setPen(pen(AMBER, 1, True))
                g.drawLine(points[-1], self.pointer)
            for pt in points:
                mark(g, pt, 4, AMBER)
        if a.selection and a.ch == self.ch:
            for key, ids in a.selection.items():
                pts = p.lookup[key][7][ids]
                pts = pts[
                    (abs(pts[:, 0] - cx) * k < w / 2)
                    & (abs(pts[:, 1] - cy) * k < h / 2)
                ]
                for x, y in pts[:: max(1, len(pts) // 1500)]:
                    mark(g, self.pos(x, y), 3.8, "#e69418")
        g.setBrush(QColor(INK))
        g.setPen(Qt.NoPen)
        if a.page != 1:
            sy = 70 if a.split else 37
            caption(g, 25, sy - 13, "N", INK, 11, True)
            g.setPen(Qt.NoPen)
            g.drawPolygon(
                QPolygonF(
                    [
                        QPointF(25, sy - 4),
                        QPointF(20, sy + 14),
                        QPointF(25, sy + 10),
                        QPointF(30, sy + 14),
                    ]
                )
            )
        length = 10 ** math.floor(math.log10(min(w / 3, 115) / k))
        length *= max(
            i for i in (1, 2, 5) if i * length * k <= min(w / 3, 115) + 0.0001
        )
        x = w - 16 - length * k
        g.setPen(pen("white", 4))
        g.drawLine(QPointF(x, h - 16), QPointF(w - 16, h - 16))
        g.setPen(pen(INK, 2))
        g.drawLine(QPointF(x, h - 16), QPointF(w - 16, h - 16))
        caption(g, (x + w - 16) / 2, h - 29, f"{length:g} m")
        if on[10] and a.surface and w > 315:
            colors, lo, hi = relief.colors(a.surface, a.appearance_settings)
            g.fillRect(12, h - 69, 165, 57, QColor("#f5ffffff"))
            grad = QLinearGradient(22, 0, 167, 0)
            for j in range(0, 512, 7):
                grad.setColorAt(j / 511, QColor(*colors[j].tolist()))
            g.fillRect(22, h - 46, 145, 9, grad)
            caption(g, 57, h - 57, "Depth (m)", INK, 11, True)
            caption(g, 37, h - 25, fmt(float(lo), 1))
            caption(g, 150, h - 25, fmt(float(hi), 1))


class Section(QWidget):
    def __init__(self, a):
        super().__init__()
        self.a = a
        self.setMinimumHeight(98)
        self.data = None
        self.show_obs = True
        self.press = None
        self.hover = None

    def set_data(self, data):
        self.data = data
        self.reset()

    def reset(self):
        if self.data:
            self.full = self.limits = profiles.full_view(self.data, self.show_obs)
        self.update()

    def zoom(self, by, x=0.5, y=0.5, xzoom=True, yzoom=True):
        if self.data:
            self.limits = profiles.scale_view(
                self.full, self.limits, x, y, by if xzoom else 1, by if yzoom else 1
            )
            self.update()

    def wheelEvent(self, e):
        x, y = self.fraction(e.position())
        self.zoom(
            0.74 if e.angleDelta().y() > 0 else 1 / 0.74,
            x,
            y,
            not e.modifiers() & Qt.ControlModifier,
            not e.modifiers() & Qt.ShiftModifier,
        )

    def fraction(self, p):
        return np.clip(
            [
                (p.x() - 55) / max(1, self.width() - 90),
                (p.y() - 30) / max(1, self.height() - 59),
            ],
            0,
            1,
        )

    def mousePressEvent(self, e):
        self.press = e.position()

    def mouseMoveEvent(self, e):
        if self.press is None or not self.data:
            return
        u, v = self.fraction(e.position())
        x, y = self.fraction(self.press)
        self.limits = profiles.scale_view(self.full, self.limits, 0, 0, 1, 1)
        out = []
        for j, d in [(0, x - u), (2, y - v)]:
            low, hi = self.full[j : j + 2]
            l, r = self.limits[j : j + 2]
            a = min(hi - (r - l), max(low, l + d * (r - l)))
            out.extend((a, a + r - l))
        self.limits = tuple(out)
        self.press = e.position()
        self.update()

    def mouseReleaseEvent(self, e):
        self.press = None
        if not self.data:
            return
        x, _ = self.fraction(e.position())
        lo, hi = self.limits[:2]
        s, xy, vals, _, extra = self.data
        i = int(abs(s - (lo + x * (hi - lo))).argmin())
        self.a.pin = tuple(xy[i])
        self.hover = i
        if extra:
            self.a.point = (extra[self.a.ch][0][0], i)
        self.a.status.setText(
            f"Station {s[i]:.2f} m    "
            + "     ".join(
                f"D{p.s['channel']}   {fmt(float(z[i]), 3)} m"
                for p, z in zip(self.a.ps, vals)
            )
        )
        self.update()
        for m in self.a.maps:
            m.update()

    def paintEvent(self, e):
        g = QPainter(self)
        try:
            self.draw(g)
        finally:
            g.end()

    def draw(self, g):
        g.fillRect(self.rect(), Qt.white)
        w, h = self.width(), self.height()
        if not self.data:
            caption(g, w / 2, h / 2, "Draw a section on the map")
            return
        s, _, vals, obs, extra = self.data
        low, high, lo, hi = self.limits
        X = lambda x: 55 + (w - 90) * (x - low) / (high - low)
        Y = lambda y: 30 + (h - 59) * (y - lo) / (hi - lo)
        for i in np.linspace(lo, hi, 5):
            g.setPen(pen("#dce6ea"))
            g.drawLine(QPointF(55, Y(i)), QPointF(w - 35, Y(i)))
            caption(g, 26, Y(i), fmt(float(i), 2))
        for i in np.linspace(low, high, min(9, max(2, w // 145))):
            g.setPen(pen("#e6ebef"))
            g.drawLine(QPointF(X(i), 30), QPointF(X(i), h - 29))
            caption(g, X(i), h - 14, f"{i:.1f}")
        g.setRenderHint(QPainter.Antialiasing)
        caption(g, w - 98, 14, "Distance along profile (m)")
        caption(g, 35, 14, "Z (m)")
        for ch, z in enumerate(vals):
            col = profiles.COLORS[ch]
            caption(
                g,
                120 + ch * 90,
                14,
                "Depth " + str(self.a.ps[ch].s["channel"]),
                col,
                12,
                True,
            )
            g.save()
            g.setClipRect(QRectF(55, 30, w - 90, h - 59))
            if self.show_obs and len(obs[ch]):
                o = obs[ch]
                o = o[(o[:, 0] >= low) & (o[:, 0] <= high)]
                g.setPen(pen(col, 2))
                g.drawPoints(
                    QPolygonF(
                        [
                            QPointF(x, y)
                            for x, y in zip(
                                X(o[:: max(1, len(o) // 3000), 0]),
                                Y(o[:: max(1, len(o) // 3000), 1]),
                            )
                        ]
                    )
                )
            ix = np.flatnonzero((s >= low) & (s <= high) & np.isfinite(z))
            if len(ix):
                gaps = np.diff(ix) > 1
                if extra:
                    gaps |= np.diff(extra[ch][1]["seg"][ix]) != 0
                g.setPen(pen(col, 1.8))
                for indices in np.split(ix, np.flatnonzero(gaps) + 1):
                    ids = indices[:: max(1, len(indices) // 5000)]
                    poly = QPolygonF(
                        [QPointF(x, y) for x, y in zip(X(s[ids]), Y(z[ids]))]
                    )
                    g.drawPolyline(poly) if len(ids) > 1 else g.drawPoints(poly)
            if self.hover is not None and self.hover < len(s):
                x = X(s[self.hover])
                g.setPen(pen(AMBER, 1, True))
                g.drawLine(QPointF(x, 30), QPointF(x, h - 29))
            g.restore()
