@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>&1
if errorlevel 1 (
  set "runner=python"
) else (
  set "runner=py -3"
)
%runner% -c "import sys,tkinter; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if errorlevel 1 (
  python -c "import sys,tkinter; sys.exit(sys.version_info < (3,10))" >nul 2>&1
  if errorlevel 1 (
    echo Install Python 3.10 or newer with Tcl/Tk support, then run this launcher again.
    pause
    exit /b 1
  )
  set "runner=python"
)
echo Installing the optional MX-1 input library in this folder only.
%runner% -m venv .mx1-venv
if errorlevel 1 goto failed
".mx1-venv\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary=:all: sounddevice==0.5.6
if errorlevel 1 goto failed
echo Ready. Use Start-Live.cmd and select the Rocket input after connecting USB.
pause
exit /b 0
:failed
echo Setup failed. Check your internet connection, Python installation and folder permissions.
pause
exit /b 1
