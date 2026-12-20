@echo off
setlocal
cd /d "%~dp0"
if not exist "runtime\python.exe" goto source
set "TCL_LIBRARY=%CD%\runtime\tcl\tcl8.6"
set "TK_LIBRARY=%CD%\runtime\tcl\tk8.6"
set "PROJ_DATA=%CD%\runtime\packages\pyproj\proj_dir\share\proj"
set "GDAL_DATA=%CD%\runtime\packages\rasterio\gdal_data"
set "PY=runtime\python.exe"
goto run
:source
set "PY=py -3.12"
py -3.12 -V >nul 2>&1 || set "PY=py -3"
%PY% -V >nul 2>&1 || set "PY=python"
%PY% -c "import tkinter" || goto err
%PY% -c "import numpy,scipy,contourpy,openpyxl,pyproj,shapefile,laspy,lazrs,shapely,rasterio,reportlab;from PIL import Image;Image.Resampling;shapely.intersects_xy" >nul 2>&1 || %PY% -m pip install --user -r requirements.txt || goto err
:run
if /i "%~1"=="check" goto check
%PY% -B desktop.py
if errorlevel 1 pause
exit /b
:check
%PY% -B selftest.py
pause
exit /b
:err
echo Please install Python 3.12 for Windows x64 with Tcl/Tk and pip, or use the portable ZIP.
pause
