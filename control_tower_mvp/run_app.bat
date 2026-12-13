@echo off
rem Survival signal screen. Binds to 127.0.0.1 only. Open http://127.0.0.1:8501
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [setup] creating .venv inside control_tower_mvp only
  python -m venv .venv || exit /b 1
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
)
set STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
".venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
