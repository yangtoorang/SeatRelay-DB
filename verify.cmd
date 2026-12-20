@echo off
rem Run the local checks and keep the result in verification-local.txt.
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
echo Running local PostgreSQL tests. Please wait...
call start.cmd --verify > verification-local.txt 2>&1
set "RC=%ERRORLEVEL%"
type verification-local.txt
echo.
echo Log: verification-local.txt
pause
exit /b %RC%
