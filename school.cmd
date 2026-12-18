@echo off
setlocal
cd /d "%~dp0"
call prepare.cmd school
if errorlevel 1 goto :failed
"%PY%" -X utf8 src\school.py %*
if errorlevel 1 goto :failed
exit /b 0
:failed
if /i not "%~1"=="--verify" pause
exit /b 1
