@echo off
rem Start SeatRelay with the local PostgreSQL instance. Pass --verify to run tests.
setlocal
cd /d "%~dp0"
call prepare.cmd local
if errorlevel 1 goto :failed
"%PY%" -X utf8 src\local.py %*
if errorlevel 1 goto :failed
exit /b 0
:failed
if /i not "%~1"=="--verify" pause
exit /b 1
