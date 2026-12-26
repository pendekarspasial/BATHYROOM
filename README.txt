ARCHIVED 1.x NOTES
For version 2.0 start with README.md and QUICK_START_ID.txt. Menu locations,
packaging and interface descriptions below refer to the previous version.

BATHYROOM 1.2.1    |    Windows quick start

Extract the full archive. Open BATHYROOM.exe in the x64 edition or
START.bat in the source edition. The latter uses Python 3.12, Tcl/Tk
and pip and may install dependencies from requirements.txt.
VERIFY.bat checks bundled samples and GUI startup. QUICK_START_ID.txt
provides an Indonesian walkthrough. See CHANGES.txt for new features.

New import workflow
EDT files keep their embedded plans. For other data, select a file or
one folder of matching delimited tables, preview the fields, set source
and metric working CRS, units, sign and datum, then validate.
Choose Survey lines for records in acquisition order with reliable track
boundaries. Confirm every candidate before processing. Use Scattered
points when order or track IDs cannot be established. Existing raster
reads one selected GeoTIFF band and retains NoData on the source grid.
These last two modes do not infer track crossings. Templates are JSON.
Source record numbers count data rows after skipped lines and headers.
Group-local indices start at one and can change on split or reversal.
The Details action shows the original source record for imported tables.

Examples/Training.bathyroom opens directly through Open project.
Examples/Tracks.csv uses 32749 for both CRS fields, with NS main direction
and two depth channels. At order 1a and radius 2 m expect 56 crossings.
The bundled Points.xyz and Grid.tif also use EPSG 32749. These coordinates
are for the examples only. Select the actual CRS for each new dataset.

Quick test
Select Synthetic_EDT.zip as input and use the standard preset, NS, 1a and
2 m. In Model > Raster, set Source cell to 10 m for this small test area. This artificial survey has 20 tracks, 8,020 rows, invalid depths, spikes
and a biased cross track. Expect 75 crossings per depth. These data are synthetic.

Portable projects
File > Project properties sets report metadata. Fill in the vertical datum
from the survey documentation. File > Save project (Ctrl+S) writes a single
.bathyroom file with all processed depths, active TVU settings, applied
cleaning parameters, model style and parameters, map scale and layers,
profile paths, manual edits, undo/redo history and review decisions.
File > Save project as creates a separate copy. File > Recent projects
keeps up to eight local paths. The editable survey is opened in temporary
storage. Save before leaving the project to retain changes. Keep original
EDTs separately for reprocessing. Pending cleaning changes require a new run.
Open legacy .sbes6 and .sbes files through File > Open project.
A fresh run starts a new history. Use the History tab in the inspector
to undo or redo edits and Restore original to revert all manual deletions
in the selected depth. This never promotes excluded QC classes to clean.
Above-limit crossings have a Mark reviewed action in Samples. The review
applies to that depth, crossing, TVU settings and specific sample list.
Changing one of them can return the crossing to the review queue.
A review records a check without changing the numerical result.

Linked inspection
Click a raster cell in 2D or on the 3D surface to zoom both maps to its
source footprint. Orange outlines and gold points show the relevant area
and clean observations in each channel. Large selections draw up to 3,000
markers for speed. Right-click without dragging for full counts and evidence.
The inspector shows the nearest clean observation in the selected source
cell. If it is empty, check interpolation support before using the depth.
Highlights describe the source cell, not the complete resampling kernel.
Click a sounding or crossing to pin the location in the model. Profile clicks
locate the station or open the recorded row for along-track sections.
Window > Saved profiles reopens sections using the current model.
Model > Style controls colour, optional steps, depth range and illumination.
Model > View offers fixed viewpoints and copies a larger model image to
the Windows clipboard. The depth values exported to GIS are independent
of lighting, palette, camera and vertical exaggeration.

GIS and reports
Choose Export, one or both depths and check the required products.
Depth raster (GeoTIFF) writes depth.tif, one Float32 band, positive down
in metres, NoData -9999. Export defaults to the metric working CRS.
Changing Output EPSG reprojects the exported coordinates and warps the
raster with nearest neighbour. Output units then follow the chosen CRS.
Reports, distances and print layouts keep the working CRS. Raster sources
are configured independently under Tools > Raster sources. Keep sufficient disk space for 4 bytes per output cell.
Scale labels (SHP) writes labels.shp for selected clean sounding classes.
The shallowest selected point in each nested 500, 100 and 25 m bin is
ranked LBL_LEVEL 1, 2 or 3. model.shp additionally includes level 4 for
the remaining points. LABEL_M is text rounded to one decimal for display.
See Panduan_ArcMap.pdf for zoom-dependent labels and contour generation.
Survey report (PDF) writes a two-page summary per depth. Survey report
(TXT) writes numeric results. Statistics contain counts, without crossing
IDs. The separate crossings CSV remains available for individual results.

Already have results? Select Open project, then survey.sbes6.
Use a writable project folder for manual edits. Keep the D1 and D2 folders.

1  Choose a ZIP, EDT file or folder and an output directory. Click Continue.
2  Select a seabed preset under Settings. Adjust Advanced settings as needed.
3  Under TVU choose the main direction, survey order and radius in metres.
4  Click Process survey. The windows tile automatically. Use Window > Tile
   windows to restore closed views. To change the input, select Input.
   Changes to direction and cleaning require another run. Order and radius
   update the open survey in memory. Processing can take several minutes.
   Leave the application open until the results appear.

Windows
01  Upper left      Settings, TVU and Model
04  Upper right     Data inspector and summary
02  Lower left      Depth 1, or Depth across both columns for one channel
03  Lower right     Depth 2, only for surveys with two channels

The detector scans original corrected numeric depths with flags 0 or 1.
An available channel has at least one valid reading anywhere in the survey.
A valid zero counts. Identical valid columns count as two channels. Only
use original inputs, since a previously filled file may appear dual-channel.
One active channel may be D1 or D2. Each result uses the selected channel
first and falls back to the other if required. Verify that substitution
is appropriate for your instruments. The two views are not independent
where a channel was filled. Source and fallback are shown in Soundings.
Flag means the track passed geometry checks but neither depth was usable.
Z anomaly marks a possible local spike or disagreement with parallel tracks.
Anomalies remain in crossing checks. They are excluded from model point
exports and from the default raster.

Pan and zoom in either map. Layer visibility is independent. Recovered
highlights restored samples. Turn it off for the standard line colours.
Click a point for its depth and source. Details shows the reference depth,
local median, nearest crossing and thresholds when available. Previous and
Next page through long EDT files. Export EDT includes every positioned row.
The map uses centimetre precision and a reduced sample at wide extents.
Calculations and exports use the original positions.

Double-click a crossing for its sample list and radius. Main samples are
circles, cross samples squares. Gray indicates unassessed candidates.
Signed distance is horizontal distance to the crossing. Negative values
precede the crossing in acquisition order. Double-click a sample for its EDT.
The inspector's first card counts filtered rows / total crossings. Other
metrics describe all crossings in the selected depth.

Presets are exploratory starting points. They do not classify the seabed.
Version 1.2.1 changes the five EDT presets. Read Seabed Examples/README_ID.txt
for spacing assumptions, calibration and limitations. Start with one ZIP
inside the matching numbered folder. Do not combine the example surveys.
No automatic tide or sound speed processing.
Use at least two samples per track bracketing the actual intersection, angle >=45 degrees and radius 0.1 to 10 m. Compare 1.96 times pooled sample SD / sqrt(n) against the order limit at the mean of all observations (strict <). Delta Z remains a diagnostic. This is a local screen only.

File handling
The supported EDT layout is FTP ALL 2 with WGS 84 / UTM, one LIN,
at least two PTS records, zero or blank heave and approximately NS/EW lines.
Single-channel detection applies within this format. Other layouts and
projections require conversion. Review inventory.csv for rejected files.
Each run creates a new folder. Open survey.sbes6 to restore all depths.
Keep this index and its D1/D2 subfolders together. Open a single .sbes
from v5, v6 or v7 for a single view. File > Save active depth as stores the
active depth and current TVU parameters. Use the selector in window 01
or 04 to change the export depth. Export supports XYZ, CSV, SHP and TXT.
Export TVU in the inspector respects the current filter. The CSVs written
during processing retain the initial settings. Export again after TVU edits.

Window controls
The progress bar in Survey shows estimated progress by phase and EDT count.
It can pause while processing a large file or finding crossings. Completion
means the results have loaded. ETA is estimated from phase progress and may fluctuate.
Tile uses the Windows work area and includes the title bar and menu in each
window's outer size. Minimize any of the four survey windows to minimize the
visible group. Restore one to bring the group back. The close button on a
map or inspector still hides just that view. Tile can reopen hidden views.

Export survey
Click Export in window 01. Choose one or both depths, one or more formats,
and the categories you need. Check the counts before clicking Export selected.
Each export creates a new Export_... directory with D1 and/or D2 inside.
A .partial directory indicates an incomplete export. Use completed folders.
Open an existing survey.sbes6 to export again without running cleaning.
Export uses the last processed geometry and active TVU results. Map visibility
does not filter exports. If only additional files are needed, clear all
sounding formats. Each depth includes tracks.csv and manifest.json for audit.

Model
Keep Main, Cross, Recovered and Include fallback depths checked for the standard
model selection. Main and Cross select ordinary accepted samples. Recovered
adds accepted restored samples of BOTH roles. Clear Recovered if only ordinary
samples are wanted. To isolate a role including its recovered points, filter
ROLE in CSV or SHP. Clear Include fallback depths to require the original
channel in all sounding categories. Sounding exports retain the observed values.

Separate QC files
A positioned row belongs to one map class per depth. Overlap and Z anomaly
take priority over Review, then Flag, then Recovered and ordinary samples.
Review contains rejected geometry. Some Review rows may also lack depth.
Flag means geometry passed and neither corrected channel was usable.
Review, Flag, Overlap and Z anomaly each have a separate file when selected.
They never enter model.*. A model sample can be near an above-limit crossing.
The TVU comparison does not automatically reject individual soundings.

Formats
XYZ      Space-delimited X Y Z with metric depth, no header. Missing depths are
         skipped and counted. Flag requires CSV or SHP.
CSV      Coordinates, corrected depths, role, class, EDT name and row.
SHP      2D point geometry and DBF attributes. Read Z from DEPTH. Keep
         .shp, .shx, .dbf and .prj together. Use NO_Z=1 to identify missing
         depths even in software that displays blank numeric fields as zero.
DEPTH1 and DEPTH2 retain the separate corrected channels before substitution.
Z_SRC is the actual depth source. FILLED=1 identifies substitution.
LINE_ID links to the original filename in tracks.csv. ROW_EDT starts at 1.

Independent files
Planned lines SHP exports all available EDT header PTS vertices in order,
one polyline per successfully loaded EDT. Repeated plans are retained.
Coordinates follow Output EPSG. Use one depth folder for the shared plan.
All crossings CSV includes every status for that depth and the TVU settings.
Report TXT describes the entire processed depth, regardless of export filters.
All rows of selected EDT CSV includes every positioned sample of that EDT,
including QC categories. Select a sounding before opening Export to enable it.
The inspector shortcuts still export the filtered TVU table or the full EDT.

Inspecting depth channels
Use any depth selector in Survey, Model or Data inspector. The active tab
is preserved. Samples uses the same pair of source EDT paths and crossing
coordinates rounded to 0.01 m. If the counterpart is absent, No match is
shown instead of reusing an unrelated crossing number. Switch back to see
the original samples. The TVU and Data buttons still open their own tabs.

Map inspection and editing
Hover over the map to preview a nearby visible sounding. A ring marks the
same position in both maps. A click opens the inspection. Drag to pan both
maps, even while in an editing mode. The wheel zooms around the pointer.
Auto gives visible crossings priority within 7 pixels. Choose Sounding or
Crossing to restrict inspection. The maximum snap radius is 12 screen pixels.
Zoom in before editing a dense area. Snap uses all matching positions even
when the overview draws only some points.

Use the floating icons in map 02 or 03. Hover for tool names. From left
to right, the icons inspect, delete a point, restore a point, delete a
polygon, restore a polygon, undo, redo and finish a polygon. A minus marks
deletion. A plus marks recovery. The filled background marks the active tool.

Click to place polygon corners. Drag to pan. Use Backspace to remove the
last corner. Right-click, press Enter, click the first corner or use the
check mark to finish. Review the count and active channel before confirming.
Esc cancels and returns to Inspect. Polygon edits apply to eligible rows in
the active EDT filter and visible layers, including points omitted from the
zoomed-out drawing for performance. Restore automatically shows deleted rows.

Choose Delete point and click a sounding. The change applies
to that channel alone. Shift-drag a box to select visible rows in that
area and confirm. The map Tools menu processes the entire selected file, including
hidden categories, after confirmation. Esc returns to Inspect.
Hide deleted checked       Deleted rows stay hidden.
Hide deleted unchecked     Deleted rows appear in magenta.
Restore                    Shows deleted rows and restores the clicked
                           row to its previous class, including QC flags.
Undo / Redo                Ctrl+Z / Ctrl+Y in the corresponding map.
                           Each channel has its own persistent history.

Edits leave original EDT files intact. For legacy surveys, each change writes a companion
.sbes.edits.json beside the active depth project. Keep this file with the
project. Reopening the survey reapplies the current deleted set. File >
Save active depth as embeds it in a new .sbes copy. A fresh processing run
creates a new project and starts with no manual exclusions.
Deleting a point removes it from the clean model and from existing TVU
sample lists. Intersections for edited tracks are rebuilt and IDs may change. The software checks
the remaining samples again. A crossing with too few becomes unassessed.
The original overlap and anomaly detectors do not rerun after a manual edit.
The model is rebuilt when its tab is visible. A changed surface clears the
open section. Export > Separate QC files > Deleted writes the removed rows
independently. Use CSV or SHP to retain their status and any missing depths.
Full EDT exports always include deleted rows with their current status.

Model   /   Surface and navigation
Open Model for the north-up 2D raster. Switch to 3D for an orthographic
view of the same raster. Drag to rotate in 3D or pan in 2D. Right-drag pans,
the wheel zooms and Reset returns to a fitted 2D view. Vertical scale affects
only 3D display. Use x1 for equal scale or x25 for the default relief view.
The outline represents the zero-depth plane. Positive depths extend down.
A lighter preview is displayed during navigation. Both depths share a
viewpoint and colour scale. White areas have no displayed estimate.

Select Raster... to set the surface method and source cell size in metres.
Defaults include Main, Cross, Recovered and fallback depths. The default
cell reducer uses mean Z and mean position. Tools > Raster sources can
change this selection, the reducer, the support and the final mask.
Only empty source cells are filled using nearby occupied cells. The source
grid uses square cells and is limited to 550,000 cells. Leave Source cell
blank for Auto, up to 405 cells along the longest side, minimum 0.05 m.

IDW                 Inverse squared distance to up to eight nearby centres.
Nearest neighbor    Nearest supported occupied cell.
TIN (linear)        Delaunay triangles with linear interpolation. Long
                    triangles and locations outside the hull are masked.
Spline (thin plate) A local thin-plate spline with up to 24 neighbours
                    inside the overall hull. Check extremes for overshoot.

Default support requires a centre within 0.72 source cells or at least two within
2.25 cells. Small gaps may be bridged. A clip mask is optional.
All methods are visual approximations and may smooth sharp relief. Compare
the model to actual soundings before interpreting apparent seabed features.

Check Resample to reveal Output cell (m). Type 1, 2, 5, 10 or a custom
positive value. Choose Nearest neighbor, Bilinear or Cubic convolution.
Cubic convolution uses a four-by-four kernel and falls back to bilinear
where the full stencil is unavailable. Cubic and spline can overshoot.
Output cells are evaluated on demand. A smaller output size adds no new
measurements. Source and output sizes are shown independently. Plan previews
sample the visible area. The 3D mesh is reduced for interactive display.
These controls do not change the original depths, TVU or model point export.

Model   /   Soundings and contours
Soundings displays one representative shallow clean observation per screen
area, rounded to a tenth of a metre. The tenths digit is lowered. These
labels follow a nautical visual style and are intended for inspection only.
Contours draws labelled depth lines from the surface. Set the interval in
Raster... (default 1 m, up to 250 levels). By default, short lines and
overlapping labels are skipped. Zoom in or enable Label every visible contour
for a denser view. The two overlays can be enabled together. Either returns
the view to 2D. Derive GIS contours from the exported depth GeoTIFF.

Model   /   Profiles
Open Profile... and choose Line, Polyline or Along track.
Line             Click the start and end in 2D.
Polyline         Click vertices and use Finish, Enter or double-click.
                 Backspace removes the last vertex. Esc clears the path.
Along track      Select an EDT or use Soundings > Profile to graph its
                 recorded depths in acquisition order. These are corrected
                 sounding depths. Raw echo intensities are unavailable.

The horizontal axis is cumulative plan distance in metres. Depth increases
downward. Move along the chart to trace the corresponding map location.
For drawn sections, lines show raster estimates and dots are nearby clean
measurements projected to the closest part of the path. Set Profile half-width
in Raster... (default 5 m on each side). Gaps in the model remain visible.
The plot samples the output grid at half-cell steps, up to 50,001 stations
plus vertices. Slope statistics describe successive valid chart samples
and are sensitive to the sampling step, cell size and noise.
Along-track lines show accepted measurements. Red dots mark anomalies.
Grey dots indicate excluded observations with depth. Hide observations
to focus on the clean curves. Channels can coincide after substitution.
PNG saves the chart. Saved profiles remain in the portable project.

Model inspection
Right-click a location in 2D without dragging to inspect the source cell
under the pointer and the output grid depth. The default reducer is the
arithmetic mean of eligible observations when occupied. Empty cells can
still display neighbouring interpolated values after deletion. The dialog
lists contributing EDT files and whole-track above-limit counts under the
current TVU settings. A failed crossing alone never removes a sounding.
3D shows UTM East and North and positive-down depth in metres with an
orthographic grid. The multiplier affects the vertical display only.

Profile viewer
Wheel or +/- zooms. Ctrl+wheel zooms depth only. Shift+wheel zooms distance
only. Drag to pan. Fit or double-click returns to the full profile.
Copy as image or Ctrl+C puts the displayed chart on the Windows clipboard.
PNG saves the visible chart.
The summary statistics below the plot apply to the full profile.
