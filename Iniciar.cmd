@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONPATH=%~dp0src"
set "PY=python"
if exist "%~dp0.venv\Scripts\python.exe" (
    set "PY=%~dp0.venv\Scripts\python.exe"
) else if exist "%LOCALAPPDATA%\miniconda3\envs\py313\python.exe" (
    set "PY=%LOCALAPPDATA%\miniconda3\envs\py313\python.exe"
    set "PATH=%LOCALAPPDATA%\miniconda3\envs\py313\Library\bin;%PATH%"
)
"%PY%" -m prospectus2d
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
