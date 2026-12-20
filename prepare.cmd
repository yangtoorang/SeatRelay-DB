@echo off
rem Both launchers use this environment. Only start.cmd needs the local PostgreSQL package.
if not defined SEATRELAY_HOME set "SEATRELAY_HOME=%LOCALAPPDATA%\SeatRelay"
set "VENV=%SEATRELAY_HOME%\venv"
set "PY=%VENV%\Scripts\python.exe"
set "EXTRA="
set "IMPORTS=flask, psycopg, tzdata"
if /i "%~1"=="local" (
  set "EXTRA=pgserver==0.1.4"
  set "IMPORTS=flask, psycopg, tzdata, pgserver"
)
if exist "%PY%" (
  "%PY%" -X utf8 -c "import %IMPORTS%" >nul 2>&1
  if not errorlevel 1 exit /b 0
)
where uv >nul 2>&1
if errorlevel 1 goto :standard
if not exist "%PY%" (
  uv venv --python 3.12 "%VENV%"
  if errorlevel 1 exit /b 1
)
uv pip install --python "%PY%" -r src\requirements.txt %EXTRA%
exit /b %ERRORLEVEL%
:standard
if exist "%PY%" goto :install
py -3.12 -c "import venv" >nul 2>&1
if errorlevel 1 goto :direct
py -3.12 -m venv "%VENV%"
if errorlevel 1 exit /b 1
goto :install
:direct
python -c "import sys, venv; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if errorlevel 1 (
  echo Install uv or Python 3.12 x64, then reopen the launcher. See README.md.
  exit /b 1
)
python -m venv "%VENV%"
if errorlevel 1 exit /b 1
:install
"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
  "%PY%" -m ensurepip --upgrade
  if errorlevel 1 exit /b 1
)
"%PY%" -m pip install -r src\requirements.txt %EXTRA%
exit /b %ERRORLEVEL%
