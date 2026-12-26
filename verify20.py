"""Headless checks for the shipped GUI, synthetic surveys and the 1.x engine."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

import bathyroom as br
import exporter
import ingest
import projects
import ui_dialogs as dialogs
import workflow


def test():
    app = QApplication.instance() or QApplication([])
    br.setup(app)
    failures = []

    def record(*args):
        traceback.print_exception(*args)
        failures.append(str(args[1]))

    def warning(w, t, msg, *args):
        failures.append(str(msg))
        print("WARNING:", msg, flush=True)
        return QMessageBox.Ok

    def settle():
        t = time.monotonic()
        while True:
            app.processEvents()
            if failures:
                raise RuntimeError(failures)
            duration = time.monotonic() - t
            if duration > 90:
                raise TimeoutError("UI did not settle")
            if duration > 0.12 and not (
                w.busy
                or any(m.busy or m.timer.isActive() for m in w.maps)
                or w.search_timer.isActive()
            ):
                break
            time.sleep(0.005)
        app.processEvents()
        assert not failures, failures

    def cancel():
        QTimer.singleShot(50, lambda: app.activeModalWidget().reject())

    with (
        tempfile.TemporaryDirectory() as td,
        patch.object(sys, "excepthook", record),
        patch.object(QMessageBox, "warning", warning),
        patch.object(projects, "RECENT", Path(td) / "recent.json"),
        patch.object(br, "confirm", return_value=True),
    ):
        w = br.Window()
        w.resize(1366, 760)
        w.show()
        w.dest = Path(td)
        settle()
        try:
            assert not w.ps
            w.open_file(br.SAMPLE)
            settle()
            assert len(w.ps) == 2 and len(w.p.rows) == 125 and w.surface
            assert w.maps[0].cached and w.vertical.sizes()[1] <= 35
            for proc, args in [
                (dialogs.new_survey, ()),
                (dialogs.mapping, (br.ROOT / "Examples" / "Tracks.csv",)),
                (dialogs.configure, (br.ROOT / "Synthetic_EDT.zip",)),
                (dialogs.raster_options, ()),
                (dialogs.settings, ()),
                (dialogs.export_survey, ()),
            ]:
                cancel()
                proc(w, *args)
            print("Start, imports and settings dialogs OK")
            w.nav[2].click()
            settle()
            assert w.split and w.linked
            w.search.setFocus()
            QTest.keyClicks(w.search, "#63")
            settle()
            assert w.page == 2 and w.search.text() == "#63" and len(w.filtered) == 1
            w.row_click(0, True)
            settle()
            assert (
                w.crossing()[0] == 63
                and w.tabid == 2
                and w.table.model().rowCount() > 0
            )
            first = w.table.model().item(0)
            w.table.selectRow(3)
            assert abs(w.crossing()[10] - 0.6715) < 1e-6
            assert br.journal.extra(w.p, w.crossing())[12] == "Disagreement"
            samples = Path(td) / "samples.csv"
            with patch.object(
                QFileDialog, "getSaveFileName", return_value=(str(samples), "CSV")
            ):
                w.save_table()
                settle()
            assert samples.read_text(encoding="utf-8-sig").startswith("Track,Line ID")
            w.maps[1].chip.click()
            settle()
            assert w.ch == 1 and w.tabid == 2 and w.crossing()[0] == 63
            assert w.table.model().item(0)[10] != first[10]
            assert w.table.currentIndex().row() == 3
            c = w.maps[1]
            xy = c.area
            QTest.mousePress(c, Qt.LeftButton, pos=QPoint(110, 120))
            QTest.mouseMove(c, QPoint(164, 145))
            QTest.mouseRelease(c, Qt.LeftButton, pos=QPoint(164, 145))
            settle()
            assert (
                c.area != xy
                and c.area == w.maps[0].area
                and w.tabid == 2
                and w.crossing()[0] == 63
            )
            for j in (0, 1, 2, 3, 5, 6, 7, 8, 9, 10):
                w.tab(j)
                settle()
                model = w.table.model()
                if model.rowCount():
                    assert len(model.item(0)) == model.columnCount(), (
                        j,
                        len(model.item(0)),
                        model.columnCount(),
                    )
            w.tab(2)
            w.archive = Path(td) / "saved.bathyroom"
            w.save()
            settle()
            assert w.archive.exists()
            w.home()
            w.open_file(w.archive)
            settle()
            assert w.tabid == 2 and w.ch == 1 and w.crossing()[0] == 63 and w.split
            assert w.search.text() == "#63"
            QTimer.singleShot(80, lambda: app.activeModalWidget().accept())
            w.add_cross(w.crossing()[3:5], w.maps[1])
            settle()
            assert br.journal.origin(w.p, w.crossing()) == "Manual"
            print("Linked inspection, navigation and portable project OK")
            w.go(1)
            w.fit()
            settle()
            w.tool_mode("Polygon")
            l = w.p.lines[0]
            x, y = map(float, l[7][55])
            w.vertices = [
                (x - 1, y - 2),
                (x + 1, y - 2),
                (x + 1, y + 2),
                (x - 1, y + 2),
            ]
            w.finish()
            assert w.selection
            before = w.p.model
            other = w.ps[0].model
            w.apply("Delete")
            settle()
            assert w.p.model < before and w.ps[0].model == other
            w.apply("Undo")
            settle()
            assert w.p.model == before
            w.apply("Redo")
            settle()
            assert w.p.model < before
            w.apply("Restore all")
            settle()
            assert w.p.model == before
            review = next(l for l in w.p.lines if l[2] == "REVIEW")
            w.select_file(review[0])
            w.tool_mode("Polygon")
            x, y = review[7][50]
            w.vertices = [
                (x - 4, y - 3),
                (x + 4, y - 3),
                (x + 4, y + 3),
                (x - 4, y + 3),
            ]
            w.finish()
            assert review[0] in w.selection
            with patch.object(br.QInputDialog, "getItem", return_value=("MAIN", True)):
                w.apply("Accept review")
            settle()
            assert w.p.model > before
            w.apply("Undo")
            settle()
            assert w.p.model == before
            w.go(3)
            settle()
            assert w.maps[0].cached and w.maps[0].cached[2]
            w.scene(False, True)
            settle()
            assert not w.three
            w.go(4)
            settle()
            w.section([(400080, 9200116), (400160, 9200004)])
            settle()
            assert w.tabid == 4 and w.chart.data and len(w.route) >= 2
            w.chart.zoom(1.2)
            w.copy_chart()
            assert not app.clipboard().image().isNull()
            app.clipboard().clear()
            w.along()
            settle()
            assert w.chart.data[4]
            print("Polygon, independent channels, undo, redo, 3D and profiles OK")
            ctx = dict(
                meta=w.meta,
                style=w.appearance_settings,
                ve=w.ve,
                projects=w.ps,
                surface=w.surface,
                options=w.options,
                hit=w.hit,
                output_epsg=w.p.epsg,
            )
            exported = exporter.batch(
                [w.p],
                w.dest,
                {0, 1, 4},
                {"csv", "shp"},
                True,
                {"tvu", "txt", "xlsx", "tif", "pdf"},
                w.line,
                lambda *a: None,
                ctx,
            )
            for ext in ["csv", "shp", "txt", "tif", "xlsx", "pdf"]:
                assert any(Path(exported).rglob("*." + ext)), ext
            w.dirty = False
            w.home()
            w.open_file(br.ROOT / "Examples" / "Training.bathyroom")
            settle()
            assert w.ps
            print("Export and legacy project OK")
            path = br.ROOT / "Examples" / "Points.xyz"
            options = ingest.initial(path)
            options.update(
                mode=ingest.MODES[0],
                source="32749",
                work="32749",
                datum="Local",
                mapping=ingest.guess(ingest.rows(path, options)[0]),
            )
            bundle = ingest.prepare(path, options)
            ps = ingest.process(
                bundle,
                w.dest,
                workflow.preset("Low relief"),
                "NS",
                "1a",
                2,
                lambda *a: None,
            )
            w.install(ps, path, "Low relief")
            settle()
            assert len(w.ps) == 1 and not w.split
            w.go(2)
            settle()
            assert not w.split
            w.go(3)
            settle()
            assert w.maps[0].cached
            print("Single-channel XYZ OK")
        finally:
            w.dirty = False
            w.close()
            app.processEvents()


if __name__ == "__main__":
    os.chdir(br.ROOT)
    test()
    if "--gui" not in sys.argv:
        import selftest
        import verify12

        selftest.test()
        verify12.test()
    print("BATHYROOM 2.0.1 checks passed.")
