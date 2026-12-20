# BATHYROOM 1.2.1

A Python desktop application for inspecting single-beam echo sounder (SBES) surveys. Explore linked depth maps, check Main and Cross observations, inspect timestamps and field notes, and review bathymetric surfaces.

**For research and training.** The crossing screen does not certify survey order. Synthetic examples must never be used for navigation.

## Run on Windows

1. Download and extract the repository, or clone it. Install Python 3.12 x64 with Tcl/Tk and pip.
2. Double-click **START.bat**. The launcher can install missing Python dependencies through pip. Internet access is needed for the initial installation.
3. Choose **Open project** and select [Training.bathyroom](Examples/Training.bathyroom) for a ready-to-view synthetic survey.

For an isolated installation, run these commands in PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe desktop.py
```

This repository contains the source edition. It does not bundle a Windows executable or Python runtime.

## Try a seabed preset

Choose **Input** and select one survey ZIP inside [Seabed Examples](Seabed%20Examples). Keep the individual survey ZIP compressed. Choose a separate output folder and select the matching preset. To reproduce the example results, use NS, order 1a and a 2 m radius, then click **Process survey**.

| Preset | Surveys | Main line spacing |
| --- | --- | ---: |
| Low relief | L1 Inner shelf, L2 Open shelf, L3 Oblique shelf | 40 m |
| Reef & rock | R1 Fine grooves, R2 Broad spurs, R3 Oblique grooves | 5 m |
| Mobile sand | S1 Coastal waves, S2 Offshore waves, S3 Compound waves | 30 m |
| Steep slopes | W1 Gentle wall, W2 Incised wall, W3 Narrow canyon | 15 m |
| Shallow channels | C1 Straight channel, C2 Bend, C3 Alternating thalweg | 10 m |

The 15 synthetic surveys contain 282 EDT files with 203,142 dual-channel records. Each third scenario includes a deliberate +0.65 m bias on C03.EDT. Inspect the cross-line differences even when individual points pass the spike filter.

- [Illustrated seabed atlas](Seabed%20Examples/Seabed%20Atlas.pdf)
- [Exercise guide in Indonesian](Seabed%20Examples/README_ID.txt)
- [Design assumptions and literature](Seabed%20Examples/Methods/Dasar_dan_referensi.txt)
- [Preset parameters](Seabed%20Examples/Presets.csv) and [results by depth channel](Seabed%20Examples/Results.csv)

Preset thresholds were calibrated on synthetic profiles. Check line spacing, sampling interval, noise and terrain before applying them to field data. On the five third scenarios the filter detected 1,015 injected spikes and flagged nine additional observations on the steepest wall. These are internal tests with reused terrain designs.

## Processing and inspection

- Import EDT surveys, delimited XYZ/CSV, point data and raster inputs as described in the [technical guide](README.txt).
- Inspect timestamps, crossing samples and field notes. Review polygon edits, undo changes and add manual crossings.
- Explore 2D and 3D terrain, hillshade, profiles and contours. Export selected soundings, QC records and GeoTIFF surfaces.
- Keep real surveys and project outputs outside this repository. Review staged files before publishing.

See the [Indonesian quick start](QUICK_START_ID.txt), [change log](CHANGES.txt) and [dependency notices](THIRD_PARTY.txt).

## Verification

Run **VERIFY.bat** on a Windows desktop for synthetic checks and a GUI startup test. For non-GUI checks in an environment with the dependencies and Tk installed, run the following commands.

```bash
python -c "import selftest, verify12; selftest.test(); verify12.test()"
python "Seabed Examples/Methods/build.py" validate
```

The second command processes all 15 surveys and refreshes the results and preset CSVs. The optional atlas script also needs matplotlib.
