@echo off
setlocal
cd /d "%~dp0"

rem Use the existing environment if there is one; scripts\bootstrap.py repairs it if needed.
if exist ".venv\Scripts\python.exe" (
  set "LC_PY=.venv\Scripts\python.exe"
  goto bootstrap
)

rem New install: prefer Python 3.12, then 3.11 (via the Python launcher), then python on PATH.
py -3.12 -c "" >nul 2>&1
if not errorlevel 1 (
  set "LC_PY=py -3.12"
  goto bootstrap
)
py -3.11 -c "" >nul 2>&1
if not errorlevel 1 (
  set "LC_PY=py -3.11"
  goto bootstrap
)
python -c "" >nul 2>&1
if not errorlevel 1 (
  set "LC_PY=python"
  goto bootstrap
)
echo Python 3.12 or 3.11 was not found. Install it from python.org with the Python launcher enabled.
goto fail

:bootstrap
%LC_PY% scripts\bootstrap.py
if errorlevel 1 goto fail

.venv\Scripts\python.exe app.py %*
if errorlevel 1 goto fail
exit /b 0

:fail
echo Startup failed. See README.md, "If startup fails".
pause
exit /b 1
