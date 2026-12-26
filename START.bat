@echo off
setlocal
cd /d "%~dp0" || goto error
set "PYTHONHOME="
set "PYTHONPATH="
set "BR_ENV="
echo BATHYROOM 2.0.1 - Checking Windows Python...
for %%V in (3.12 3.13 3.14 3.11 3.15 3.10) do (
  if not defined BR_ENV call :probe %%V py -%%V
  if not defined BR_ENV call :probe %%V python
)
if not defined BR_ENV goto missing
set "PY=%BR_ENV%\Scripts\python.exe"
echo Environment: %BR_ENV%
if exist "%PY%" goto checkenv
echo Preparing a local environment...
%BR_BASE% -m venv "%BR_ENV%" || goto error
:checkenv
"%PY%" -B -c "import sys,tkinter;print(sys.version);assert sys.version_info[:2]==tuple(map(int,'%BR_VER%'.split('.'))) and sys.maxsize>2**32" || goto error
call :imports >nul 2>&1
if not errorlevel 1 goto run
echo Installing dependencies. Keep this window open.
"%PY%" -m pip --disable-pip-version-check install --only-binary=:all: -r requirements.txt > "install.log" 2>&1
if errorlevel 1 goto installerror
call :imports || goto error
:run
if /i "%~1"=="check" goto check
"%PY%" -B bathyroom.py %*
if errorlevel 1 goto error
exit /b 0
:probe
%2 %3 -c "import tkinter,sys,venv;sys.exit(0 if sys.version_info[:2]==tuple(map(int,'%1'.split('.'))) and sys.maxsize>2**32 and sys.implementation.name=='cpython' else 1)" >nul 2>&1
if errorlevel 1 exit /b 1
set "BR_BASE=%2 %3"
set "BR_VER=%1"
set "BR_ENV=.venv-%1"
exit /b 0
:imports
"%PY%" -B -c "import PySide6;from PySide6.QtWidgets import QApplication;from PySide6.QtSvg import QSvgRenderer;import numpy,scipy,contourpy,openpyxl,pyproj,shapefile,laspy,lazrs,shapely,rasterio,reportlab;from PIL import Image;Image.Resampling;shapely.intersects_xy;print('PySide6',PySide6.__version__)"
exit /b %errorlevel%
:check
"%PY%" -B verify20.py
if errorlevel 1 goto error
pause
exit /b 0
:installerror
type "install.log"
echo Dependency installation failed with Python %BR_VER%. See install.log.
goto error
:missing
echo No compatible 64-bit CPython with Tcl/Tk was found via py or python.
:error
echo For best compatibility install Python 3.12 x64 with Tcl/Tk and pip.
echo Extract the ZIP to a writable directory. Internet is needed on first setup.
pause
exit /b 1
