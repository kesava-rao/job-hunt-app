@echo off
rem Job Hunt - local job board. Keep this window open while you use the site.
cd /d "%~dp0"
if "%PORT%"=="" set PORT=8000
rem Pick the newest Python 3.11+: the "py" launcher knows every installed version; plain "python" may be older.
set PY=
for %%v in (3.13 3.12 3.11) do if not defined PY py -%%v -c "" >nul 2>nul && set "PY=py -%%v"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=python"
if not defined PY (echo Python 3.11 or newer is needed: https://www.python.org/downloads/ & pause & exit /b 1)
if not exist ".venv\Scripts\python.exe" (
  echo Setting up for the first time with %PY%, this takes a minute...
  %PY% -m venv .venv || (echo Could not create .venv & pause & exit /b 1)
)
rem Install when requirements.txt is new or changed since the last successful install (also after an update).
fc /b requirements.txt ".venv\installed-requirements.txt" >nul 2>nul || (
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || (echo Installing packages failed. Check your internet connection and run start.bat again. & pause & exit /b 1)
  copy /y requirements.txt ".venv\installed-requirements.txt" >nul
)
if not defined JOBHUNT_NO_BROWSER start "" /b cmd /c "timeout /t 3 /nobreak >nul & start "" http://127.0.0.1:%PORT%"
".venv\Scripts\python.exe" -m uvicorn jobhunt.app:create_app --factory --app-dir src --host 127.0.0.1 --port %PORT%
pause
