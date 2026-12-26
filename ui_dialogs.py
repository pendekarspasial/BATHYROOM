"""Survey setup, import validation and product selection."""

import itertools
import json

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QSizePolicy,
    QTabWidget,
    QWidget,
)

import exporter
import ingest
import qc
import relief
import source_rules
import surface
import workflow
from ui_common import (
    Form,
    Path,
    Rows,
    box,
    btn,
    check,
    combo,
    confirm,
    error,
    grid,
    label,
    populate,
    row,
)


def number(x, name, lo=0, hi=1e8):
    try:
        v = float(x)
    except ValueError:
        raise ValueError(f"Enter a number for {name}.") from None
    if not lo <= v <= hi:
        raise ValueError(f"{name} must be between {lo:g} and {hi:g}.")
    return v


def new_survey(app):
    f = Form(app, "New project   /   Import", 585)
    f.group()
    source = f.field("source", "Survey file or folder", "")
    output = f.field("output", "Output folder", app.dest)

    def browse(folder=False, out=False):
        name = (
            QFileDialog.getExistingDirectory(f, "Select folder")
            if folder
            else QFileDialog.getOpenFileName(
                f,
                "Select survey",
                "",
                "Supported surveys (*.zip *.edt *.EDT *.csv *.xyz *.txt *.dat *.tsv *.xlsx *.shp *.gpkg *.tif *.tiff *.las *.laz);;All files (*)",
            )[0]
        )
        if name:
            (output if out else source).setText(name)

    f.v.addWidget(
        row(
            btn("Survey file", lambda: browse(), "file"),
            btn("Survey folder", lambda: browse(True), "folder"),
            None,
            btn("Output folder", lambda: browse(True, True), "folder"),
        )
    )
    f.note(
        "Use a single EDT survey ZIP, ordered survey lines, scattered points or one GeoTIFF. Each run creates a separate folder."
    )
    f.buttons("Continue")
    while f.exec():
        path = Path(source.text()).expanduser()
        if not source.text() or not path.exists() or not output.text():
            error(f, "Choose an existing input and an output folder.")
            continue
        app.dest = Path(output.text()).expanduser()
        edt = path.suffix.lower() in (".edt", ".zip") or (
            path.is_dir() and any(x.suffix.lower() == ".edt" for x in path.rglob("*"))
        )
        if edt:
            return configure(app, path)
        o = mapping(app, path)
        if o:
            app.task(
                "Validate input",
                lambda meter: ingest.prepare(path, o, meter),
                lambda data: configure(app, path, data),
            )
        return


def mapping(app, path):
    o = ingest.initial(path)
    raster = o["mode"] == ingest.MODES[2]
    f = Form(app, "Import   /   " + path.name, 700)
    tabs = QTabWidget()
    f.v.addWidget(tabs)

    def sheet(t):
        w, v = box(True, 7, 8)
        tabs.addTab(w, t)
        f.form = QFormLayout()
        v.addLayout(f.form)
        f.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        return v

    v = sheet("Coordinates and depth")
    f.field("mode", "Data type", o["mode"], [o["mode"]] if raster else ingest.MODES[:2])
    if o["layers"]:
        f.field("layer", "Sheet, layer or band", o["layer"], o["layers"])
    for k, t in [
        ("source", "Source EPSG"),
        ("work", "Working EPSG (metres)"),
        ("datum", "Vertical datum"),
        ("offset", "Add offset (m)"),
        ("nodata", "NoData value"),
    ]:
        f.field(k, t, o[k])
    f.field(
        "sign", "Vertical convention", o["sign"], ["Depth (+ down)", "Elevation (+ up)"]
    )
    f.field("unit", "Depth units", o["unit"], ["m", "ft"])
    v.addStretch()
    mapping = {}
    if not raster:
        v = sheet("Columns and validation")
        f.field("delimiter", "Delimiter", o["delimiter"], ingest.DELIMS)
        f.field("header", "First row has field names", o["header"])
        f.field("decimal", "Decimal separator", o["decimal"], [".", ","])
        f.field("skip", "Lines to skip", 0)
        f.field("reject", "Rejected codes", o["reject"])
        g = QGridLayout()
        v.addLayout(g)
        for j, k in enumerate(ingest.FIELDS):
            c = mapping[k] = combo([])
            c.setMinimumWidth(72)
            c.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            g.addWidget(label(k), j // 3, j % 3 * 2)
            g.addWidget(c, j // 3, j % 3 * 2 + 1)
        preview = grid()
        preview.setMaximumHeight(128)
        v.addWidget(preview)

        def refresh(m=None):
            try:
                cols, it = ingest.rows(path, {**o, **f.values()})
                defaults = m or ingest.guess(cols)
                for k, c in mapping.items():
                    c.clear()
                    c.addItems(["Skip", *cols])
                    c.setCurrentIndex(defaults.get(k, -1) + 1)
                rows = [
                    list(x) + [""] * max(0, len(cols) - len(x))
                    for x in itertools.islice(it, 6)
                ]
                populate(preview, Rows(cols, rows))
            except Exception as exc:
                error(f, exc)

        def store():
            file = QFileDialog.getSaveFileName(f, "Save mapping", "", "JSON (*.json)")[
                0
            ]
            if file:
                Path(file).write_text(json.dumps(values(), indent=2))

        def load():
            file = QFileDialog.getOpenFileName(f, "Load mapping", "", "JSON (*.json)")[
                0
            ]
            if not file:
                return
            try:
                data = json.loads(Path(file).read_text())
                for k, c in f.fields.items():
                    if k not in data:
                        continue
                    if isinstance(c, QComboBox):
                        c.setCurrentText(str(data[k]))
                    elif isinstance(c, QCheckBox):
                        c.setChecked(bool(data[k]))
                    else:
                        c.setText(str(data[k]))
                refresh(data.get("mapping"))
            except Exception as exc:
                error(f, exc)

        v.addWidget(
            row(
                btn("Refresh fields", refresh),
                None,
                btn("Load template", load),
                btn("Save template", store),
            )
        )
        v = sheet("Line breaks")
        for k, t in [
            ("gap", "Position gap (m)"),
            ("seconds", "Time gap (s)"),
            ("turn", "Turn angle (°)"),
        ]:
            f.field(k, t, o[k])
        v.addStretch()
        refresh()
        for k in ("delimiter", "layer", "header", "skip"):
            c = f.fields.get(k)
            if isinstance(c, QComboBox):
                c.activated.connect(lambda i: refresh())
            elif isinstance(c, QCheckBox):
                c.clicked.connect(lambda v: refresh())
            elif c:
                c.editingFinished.connect(refresh)

    def values():
        return dict(
            o,
            **f.values(),
            mapping={k: c.currentIndex() - 1 for k, c in mapping.items()},
        )

    f.note(
        "Confirm the source and working CRS. For crossing checks choose Survey lines and verify the line IDs, roles and order of acquisition."
    )
    f.buttons("Validate")
    while f.exec():
        try:
            data = values()
            ingest.epsg(data["source"])
            ingest.metric(data["work"])
            number(data["offset"], "Offset", -1e6)
            return data
        except Exception as e:
            error(app, e)


parameters = {
    "corridor": "Corridor ± m",
    "angle": "Track angle °",
    "window": "Half window (m)",
    "gap": "Position gap (m)",
    "seconds": "Time gap (s)",
    "minrun": "Min. segment (m)",
    "end": "End tolerance (m)",
    "continuity": "Continuity",
    "bend": "Recovery angle °",
    "extend": "End extension (m)",
    "recover": "Recover long runs",
    "long": "Minimum length (m)",
    "trim": "Trim overlap",
    "sep": "Lateral gap (m)",
    "over": "Min. overlap (m)",
    "detect": "Detect anomalies",
    "vertical": "Z threshold (m)",
    "terrain_guard": "Terrain guard",
}


def configure(app, path, bundle=None):
    survey = not bundle or bundle["options"]["mode"] == "Survey lines"
    f = Form(app, "New project   /   Settings and review", 650)
    f.v.addWidget(label(path.name, "font-weight:600;font-size:16px"))
    tabs = QTabWidget()
    f.v.addWidget(tabs)
    if bundle:
        w, v = box(True, 4, 10)
        tabs.addTab(w, "Validation")
        rows = list(bundle["stats"].items()) + [
            (str(i + 1), s) for i, s in enumerate(bundle["preview"])
        ]
        t = grid()
        populate(t, Rows(["Check", "Result"], rows), [255, 290])
        v.addWidget(t)
        if survey:
            w, v = box(True, 4, 10)
            tabs.addTab(w, "Survey lines")
            tracks = grid()
            v.addWidget(tracks)
            groups = bundle["groups"]

            def show():
                populate(
                    tracks,
                    Rows(
                        ["Line", "Role", "Rows", "Length (m)", "Azimuth (°)"],
                        groups,
                        lambda i, g: [
                            g["name"],
                            g["role"],
                            len(g["data"]),
                            round(g["length"], 1),
                            round(g["az"], 1),
                        ],
                    ),
                    [196, 120],
                )

            def role():
                j = tracks.currentIndex().row()
                if j < 0:
                    return
                item, ok = QInputDialog.getItem(
                    f,
                    "Assign role",
                    groups[j]["name"],
                    ["AUTO", "MAIN", "CROSS", "REVIEW", "SKIP"],
                    0,
                    False,
                )
                if ok:
                    groups[j]["role"] = item
                    show()
                    tracks.selectRow(j)

            show()
            v.addWidget(btn("Assign selected line", role))
    if survey:
        w, v = box(True, 7, 12)
        tabs.addTab(w, "Settings")
        preset = combo(workflow.PRESETS)
        info = label("", "color:#566e7f", True)
        advanced = QWidget()
        g = QGridLayout(advanced)
        controls = {}
        for i, (k, t) in enumerate(parameters.items()):
            c = controls[k] = (
                check("")
                if isinstance(workflow.DEFAULT.get(k, False), bool)
                else QLineEdit()
            )
            g.addWidget(label(t), i % 9, (i // 9) * 2)
            g.addWidget(c, i % 9, (i // 9) * 2 + 1)
            if bundle and k not in ["vertical", "detect"]:
                c.setEnabled(False)

        def load():
            name = preset.currentText()
            cfg = workflow.preset(name)
            info.setText(
                workflow.PRESETS[name][0]
                if not bundle
                else "Imported lines use validated track divisions. Only the local spike check applies to these lines."
            )
            for k, c in controls.items():
                if isinstance(c, QCheckBox):
                    c.setChecked(bool(cfg.get(k, False)))
                else:
                    c.setText(str(cfg[k]))

        preset.currentIndexChanged.connect(load)
        load()
        v.addWidget(
            row(
                label("Seabed preset"),
                preset,
                None,
                check("Advanced settings", False, advanced.setVisible),
            )
        )
        v.addWidget(info)
        v.addWidget(advanced)
        advanced.hide()
        v.addStretch()
        w, v = box(True, 6, 12)
        tabs.addTab(w, "TVU")
        f.form = QFormLayout()
        v.addLayout(f.form)
        v.addStretch()
        f.field("main", "Main direction", "NS", ["NS", "EW"])
        f.field("order", "IHO order", "1a", qc.ORDERS)
        f.field("radius", "Radius (m)", 2)
    f.note(
        "Check the input and settings before processing. Each run uses a new working directory."
    )
    f.buttons("Process survey")
    while f.exec():
        try:
            app.dest.mkdir(parents=True, exist_ok=True)
            opt = f.values()
            cfg = workflow.DEFAULT.copy()
            if survey:
                opt["radius"] = number(opt["radius"], "Radius", 0.1, 10)
                for k, c in controls.items():
                    cfg[k] = (
                        c.isChecked()
                        if isinstance(c, QCheckBox)
                        else number(
                            c.text(),
                            parameters[k],
                            0 if k in ("end", "extend") else 0.001,
                            90 if k in ("angle", "bend") else 1e8,
                        )
                    )
                name = preset.currentText()
            else:
                opt = dict(main="NS", order="1a", radius=2.0)
                name = "—"
            if bundle and survey:
                keep = [g for g in groups if g["role"] != "SKIP"]
                if not keep:
                    raise ValueError("Select at least one line.")
                kinds = [ingest.classify(g, opt["main"]) for g in keep]
                if not confirm(
                    f,
                    "Confirm these track roles in acquisition order?\n"
                    + "   ".join(
                        k.title() + " " + str(kinds.count(k))
                        for k in ["MAIN", "CROSS", "REVIEW"]
                    ),
                ):
                    continue
                bundle["groups"] = keep

            def run(meter):
                args = app.dest, cfg, opt["main"], opt["order"], opt["radius"]
                if bundle:
                    return ingest.process(bundle, *args, meter)
                return workflow.process(path, *args, lambda s: None, meter)

            app.task("Process survey", run, lambda ps: app.install(ps, path, name))
            break
        except Exception as exc:
            error(app, exc)


def settings(app):
    p = app.p
    f = Form(app, "Survey settings")
    f.group("Crossings")
    f.field("order", "IHO order", p.qo["order"], qc.ORDERS)
    f.field("radius", "Radius (m)", p.qo["radius"])
    f.note(
        "Applies to both depths. Manually assigned radii are preserved. Start a new run to change the acquisition direction or cleaning parameters."
    )
    f.group("Processed survey")
    f.form.addRow("Main direction", label(p.s.get("main", "—")))
    f.form.addRow("Preset", label(app.preset))
    tx = QPlainTextEdit()
    tx.setReadOnly(True)
    tx.setMaximumHeight(139)
    tx.setPlainText(
        "\n".join(
            t + "     " + str((p.s if k in workflow.clean.DEFAULT else p.o).get(k, "—"))
            for k, t in parameters.items()
        )
    )
    f.v.addWidget(tx)
    f.buttons()
    if f.exec():
        app.set_tvu(
            f.values()["order"], number(f.values()["radius"], "Radius", 0.1, 10)
        )


def raster_options(a):
    f = Form(a, "Raster and display", 585)
    tabs = QTabWidget()
    f.v.addWidget(tabs)

    def panel(t):
        w, v = box(True, 8, 9)
        tabs.addTab(w, t)
        f.form = QFormLayout()
        f.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        v.addLayout(f.form)
        v.addStretch()

    panel("Grid")
    method, base, resample, cell = a.options
    f.field("interpolation", "Interpolation", method, surface.METHODS).setEnabled(
        not a.p.s.get("grid")
    )
    f.field("base", "Source cell (m, blank for auto)", base).setEnabled(
        not a.p.s.get("grid")
    )
    en = f.field("resample", "Resample", bool(cell))
    for c in (
        f.field("cell", "Output cell (m)", cell),
        f.field("kernel", "Resampling method", resample, surface.FILTERS),
    ):
        c.setEnabled(bool(cell))
        en.toggled.connect(c.setEnabled)
    f.field("interval", "Contour interval (m)", a.interval)
    f.field("width", "Profile half-width (m)", a.width_m)
    panel("Sources")
    r = {**source_rules.defaults, **a.p.rules}
    cls = [check(k, k in r["classes"]) for k in source_rules.names]
    f.form.addRow(row(*cls[:4]))
    f.form.addRow(row(*cls[4:]))
    f.form.addRow(
        label(
            "Flagged and manually deleted points are always excluded.",
            "font-size:12px;color:#607388",
        )
    )
    f.field("method", "Aggregation", r["method"], ["Mean", "Median", "Shallowest"])
    for k, t in [
        ("minimum", "Minimum observations per cell"),
        ("distance", "Search radius (m, 0 for auto)"),
        ("smooth", "Smoothing σ (cells)"),
    ]:
        f.field(k, t, r[k])
    bound = [r["boundary"]]
    b = label("Clipped" if bound[0] else "Full extent")

    def clip():
        path = QFileDialog.getOpenFileName(
            f, "Polygon in working CRS", "", "Shapefile (*.shp)"
        )[0]
        if path:
            bound[0] = source_rules.boundary(Path(path), a.p.epsg)
            b.setText("Clipped")

    f.form.addRow(
        row(
            b,
            None,
            btn("Boundary", clip),
            btn(
                "Clear",
                lambda: (bound.clear(), bound.append(None), b.setText("Full extent")),
            ),
        )
    )
    panel("Appearance")
    for k, t in [
        ("palette", "Palette"),
        ("reverse", "Reverse colours"),
        ("steps", "Colour steps (0 for continuous)"),
        ("low", "Minimum depth (auto if blank)"),
        ("high", "Maximum depth (auto if blank)"),
        ("shade", "Hillshade"),
        ("azimuth", "Light azimuth °"),
        ("altitude", "Light altitude °"),
        ("strength", "Strength (0–1)"),
        ("factor", "Relief factor"),
    ]:
        f.field(
            k, t, a.appearance_settings[k], relief.PALETTES if k == "palette" else None
        )
    f.buttons("Build surface")
    while f.exec():
        try:
            d = f.values()
            num = lambda k, lo=0, hi=1e5: number(d[k], k, lo, hi)
            style = dict(
                a.appearance_settings,
                palette=d["palette"],
                reverse=d["reverse"],
                steps=int(num("steps", 0, 512)),
                shade=d["shade"],
                azimuth=num("azimuth", 0, 360),
                altitude=num("altitude", 0, 90),
                strength=num("strength", 0, 1),
                factor=num("factor"),
            )
            for k in ["low", "high"]:
                style[k] = num(k, -1e5) if d[k] else None
            if style["steps"] == 1 or (
                style["low"] != None
                and style["high"] != None
                and style["low"] >= style["high"]
            ):
                raise ValueError("Check the colour range and step count.")
            rules = dict(
                classes=[c.text() for c in cls if c.isChecked()],
                method=d["method"],
                minimum=int(num("minimum", 1)),
                distance=num("distance"),
                smooth=num("smooth", 0, 20),
                boundary=bound[0],
            )
            if not set(rules["classes"]) - {"Fallback"}:
                raise ValueError("Choose a sounding class.")
            opts = (
                d["interpolation"],
                num("base", 0.01) if d["base"] else None,
                d["kernel"],
                num("cell", 0.01) if d["resample"] else None,
            )
            a.build((opts, rules, style, num("interval", 0.001), num("width", 0.01)))
            return
        except Exception as e:
            error(f, e)


def export_survey(a):
    f = Form(a, "Export survey", 560)

    def group(name, items, selected=(), cols=3):
        g = QGroupBox(name)
        v = QGridLayout(g)
        f.v.addWidget(g)
        out = {}
        for j, (k, t) in enumerate(items.items()):
            c = out[k] = check(t, k in selected)
            v.addWidget(c, j // cols, j % cols)
        return out

    depths = group(
        "Depth channels",
        {i: "Depth " + str(p.s["channel"]) for i, p in enumerate(a.ps)},
        [a.ch],
    )
    fm = group("Sounding formats", dict(csv="CSV", xyz="XYZ", shp="SHP"), ["csv"])
    cls = group(
        "Clean soundings",
        {
            0: "Main / points",
            1: "Cross",
            4: "Recovered",
            "fallback": "Include fallback",
        },
        [0, 1, 4, "fallback"],
        4,
    )
    cls.update(
        group(
            "Separate QC files",
            {2: "Review", 3: "Flag", 5: "Overlap", 6: "Z anomaly", 9: "Deleted"},
        )
    )
    ext = group(
        "Independent products",
        dict(
            tif="Depth raster (GeoTIFF)",
            labels="Scale labels (SHP)",
            plan="Planned lines (SHP)",
            tvu="Crossings (CSV)",
            pdf="Survey report (PDF)",
            txt="Statistics (TXT)",
            xlsx="QC workbook (XLSX)",
            edt="Selected line (CSV)",
        ),
        cols=2,
    )
    ext["plan"].setEnabled(any(len(l[6]) for l in a.p.lines))
    ext["edt"].setEnabled(bool(a.line))
    for k in ["xlsx", "tvu"]:
        ext[k].setEnabled(bool(a.p.rows))
    f.note(
        "The raster uses Raster sources. Map visibility does not change exports. XYZ skips missing depths. Each export creates a new folder."
    )
    f.group()
    f.field("epsg", "Output EPSG", a.p.epsg)
    path = QLineEdit(str(a.dest))

    def browse():
        dest = QFileDialog.getExistingDirectory(f, "Export folder", path.text())
        if dest:
            path.setText(dest)

    f.form.addRow("Folder", row(path, btn("", browse, "folder", "Browse")))
    f.buttons("Export selected")

    def chosen(o):
        return {k for k, c in o.items() if c.isChecked()}

    while f.exec():
        try:
            ps = [a.ps[i] for i in sorted(chosen(depths))]
            extra = chosen(ext)
            formats = chosen(fm)
            kinds = chosen(cls) - {"fallback"}
            if not ps or not (extra or (formats and kinds)):
                raise ValueError("Select a depth and at least one output.")
            if "xlsx" in extra and any(not p.rows for p in ps):
                raise ValueError("No crossing in one channel. Deselect its workbook.")
            if "edt" in extra and any(a.line not in p.lookup for p in ps):
                raise ValueError("Selected line unavailable for both depths.")
            if not path.text().strip():
                raise ValueError("Select an output folder.")
            dst = Path(path.text())
            dst.mkdir(exist_ok=True, parents=True)
            ctx = dict(
                meta=a.meta,
                style=a.appearance_settings,
                ve=a.ve,
                projects=a.ps,
                surface=a.surface,
                options=a.options,
                hit=a.hit,
                output_epsg=ingest.epsg(f.values()["epsg"]),
            )
            fallback = cls["fallback"].isChecked()
            a.task(
                "Export",
                lambda meter: exporter.batch(
                    ps, dst, kinds, formats, fallback, extra, a.line, meter, ctx
                ),
                lambda dest: QMessageBox.information(a, "Export complete", str(dest)),
            )
            return
        except Exception as e:
            error(f, e)
