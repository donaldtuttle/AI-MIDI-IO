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
if exist ".mx1-venv\Scripts\python.exe" set "runner=.mx1-venv\Scripts\python.exe"
%runner% -B live.py
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
