@echo off
cd /d "%~dp0"
if not "%~1"=="" (
  "studio\.venv\Scripts\python.exe" -m studio.publish_all %*
  goto :eof
)
start "" "studio\.venv\Scripts\pythonw.exe" -m studio.mini_assistant_app
