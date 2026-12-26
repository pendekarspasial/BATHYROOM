# BATHYROOM 2.0.1

Inspect single-beam echo sounder (SBES) data in a desktop workspace. Compare two depth channels, check the soundings behind each crossing, and review edits alongside the seabed model.

[Windows setup](#run-on-windows) · [Panduan cepat Indonesia](QUICK_START_ID.txt) · [Sample survey](#inspect-the-sample-survey) · [Seabed examples](#try-a-seabed-preset) · [Verification](#verification)

**For research and training.** The crossing screen does not certify survey order. Synthetic examples must never be used for navigation.

![BATHYROOM 2.0.1 overview of the synthetic North Channel survey](docs/overview.png)

## Run on Windows

1. Install **Python 3.12 x64** with Tcl/Tk and pip. Extract the complete repository ZIP into a writable folder or clone the repository. If upgrading, use a fresh folder and keep your existing projects separately.
2. Double-click **START.bat**. The launcher creates a local environment such as .venv-3.12 and installs the dependencies through pip. Keep the terminal open. Internet access is needed for the initial installation.
3. Click **North Channel** on the start screen for a synthetic, two-channel survey. The [earlier test project](Examples/Training.bathyroom) also opens from **Open project**.

For a manual installation, run these commands in PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe bathyroom.py
```

This is the Windows source edition. Python is required. The launcher prefers Python 3.12 and creates separate environments for different Python versions. Version 2.0.1 supports PySide6-Essentials 6.12.x. If installation fails, check the terminal message and the local `install.log` file. Remove personal paths before sharing logs.

## Inspect the sample survey

Open **QC**, type **63** into the search box and double-click the crossing. Switch depth channels while keeping the Samples table open. The two linked maps show the selected location and the observations inside the search radius. **Split** and **Link views** work independently. Drag panel edges to resize the workspace.

![Linked depth maps with a single selected crossing and the contributing samples](docs/inspection.png)

At crossing **#63** in Depth 1, both checks use the displayed limit of **0.5085 m**.

| Check | Value | Screen result |
| --- | ---: | --- |
| 95% half-width from the pooled samples | 0.2024 m | Within |
| Cross mean minus Main mean (ΔZ) | +0.6715 m | Above |

The first check uses 1.96 times the standard error of the combined samples. The second compares the absolute difference of the two line means with the limit. A small standard error can coexist with an offset between lines. Examine the sample rows and acquisition times before accepting a crossing. These checks do not constitute a full uncertainty budget.

## Workspaces

| Workspace | What to do |
| --- | --- |
| Overview | Explore files, turn layers on and off and inspect project metadata. |
| Cleaning | Inspect a point or mark a polygon, then confirm the affected classes and active channel. |
| QC | Review crossings, inspect individual samples, add manual intersections and link field notes. |
| [Model](docs/model.png) | Switch between plan and 3D views and check raster sources, colour scale and hillshade. |
| [Profile](docs/profile.png) | Draw a line or polyline or follow a survey track. Scroll to zoom. Use Ctrl for depth and Shift for distance. |

Keys 1–5 change workspace. F fits the survey. F6, F7 and F8 toggle Project Explorer, Properties and the inspector. F11 focuses the map. Ctrl+Shift+S saves a portable copy. Keep original projects and raw inputs separately. Use **Save project as** to preserve a previous version.

## Try a seabed preset

Choose **New project → Survey file** and select one survey ZIP inside [Seabed Examples](Seabed%20Examples). Keep the individual survey ZIP compressed. Choose a separate output folder and select the matching preset. To reproduce the example results, use NS, order 1a and a 2 m radius, then click **Process survey**.

| Preset | Surveys | Main line spacing |
| --- | --- | ---: |
| Low relief | L1 Inner shelf, L2 Open shelf, L3 Oblique shelf | 40 m |
| Reef & rock | R1 Fine grooves, R2 Broad spurs, R3 Oblique grooves | 5 m |
| Mobile sand | S1 Coastal waves, S2 Offshore waves, S3 Compound waves | 30 m |
| Steep slopes | W1 Gentle wall, W2 Incised wall, W3 Narrow canyon | 15 m |
| Shallow channels | C1 Straight channel, C2 Bend, C3 Alternating thalweg | 10 m |

The 15 synthetic surveys contain 282 EDT files with 203,142 dual-channel records. Each third scenario includes a deliberate +0.65 m bias on C03.EDT. Inspect the cross-line differences even when individual points pass the spike filter.

- [Injected events by survey ID](Seabed%20Examples/Methods/Events.csv) — filter the ID column to match your example.
- [Illustrated seabed atlas](Seabed%20Examples/Seabed%20Atlas.pdf)
- [Exercise guide in Indonesian](Seabed%20Examples/README_ID.txt)
- [Design assumptions and literature](Seabed%20Examples/Methods/Dasar_dan_referensi.txt)
- [Preset parameters](Seabed%20Examples/Presets.csv) and [results by depth channel](Seabed%20Examples/Results.csv)

Preset thresholds were calibrated on synthetic profiles. Check line spacing, sampling interval, noise and terrain before applying them to field data. On the five third scenarios the filter detected 1,015 injected spikes and flagged nine additional observations on the steepest wall. These are internal tests with reused terrain designs.

## Processing and inspection

- Import EDT surveys, delimited XYZ/CSV, point data and raster inputs as described in the [1.x technical notes](README.txt). For current controls use the [2.0.1 walkthrough](QUICK_START_ID.txt).
- Inspect timestamps, crossing samples and field notes. Review polygon edits, undo changes and add manual crossings.
- Explore 2D and 3D terrain, hillshade, profiles and contours. Export selected soundings, QC records and GeoTIFF surfaces.
- Keep real surveys and project outputs outside this repository. Review staged files before publishing.

See the [ArcMap label guide](Panduan_ArcMap.pdf), [Indonesian quick start](QUICK_START_ID.txt), [change log](CHANGES.txt) and [dependency notices](THIRD_PARTY.txt).

## Verification

Run **VERIFY.bat** on Windows or use the first command below with dependencies installed. The offscreen Qt tests exercise inspection, the two maps, point edits, profile generation, project persistence, export, legacy opening and one-channel input. The same command runs the original engine tests. Use the second command on a disposable copy to regenerate the preset results.

```bash
python verify20.py
python "Seabed Examples/Methods/build.py" validate
```

The second command processes all 15 surveys and refreshes the results and preset CSVs. The optional atlas script also needs matplotlib.


## Source layout and scope

The desktop entry point is `bathyroom.py`. The interface is split across `ui_common.py`, `ui_dialogs.py`, `ui_view.py` and `ui_inspector.py`. Processing still uses the earlier workflow, engine, QC, import and raster modules. Legacy Tk modules remain as dependencies and for running the earlier UI through `python desktop.py`. Tk is needed even when launching Qt. The old runtime launcher source is optional and is not a build of this application.

The GUI tests use Qt offscreen. Launch the application on the target machine to check display scaling and navigation with your own data. Store working projects, logs and survey exports outside the repository. Check staged files before publishing. The ignore rules do not cover arbitrary raw CSV or GIS files.
