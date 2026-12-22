@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
title Prospectus2D - Windows x64
echo Prospectus2D - Nuitka e Inno Setup
if /I "%~1"=="--check" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\windows\build.ps1" -PreflightOnly
) else if "%~1"=="" (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\windows\build.ps1"
) else (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0packaging\windows\build.ps1" -Python "%~1"
)
set "rc=%errorlevel%"
if not "%rc%"=="0" echo Falha. Confira as mensagens acima e packaging\windows\README.md.
if /i not "%~2"=="--no-pause" pause
exit /b %rc%
