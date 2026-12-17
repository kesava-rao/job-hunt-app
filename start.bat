@echo off
rem Job Hunt - local job board. Keep this window open while you use the site.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setting up for the first time...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
)
start "" http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn jobhunt.app:create_app --factory --app-dir src --host 127.0.0.1 --port 8000
pause
