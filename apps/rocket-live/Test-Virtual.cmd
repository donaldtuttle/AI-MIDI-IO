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
%runner% -B -m unittest -v test_live test_ears
set "result=%errorlevel%"
pause
exit /b %result%
