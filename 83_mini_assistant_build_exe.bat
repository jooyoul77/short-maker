@echo off
cd /d "%~dp0"
rem PyInstaller 가 이미 있을 때만 빌드(설치 시도 안 함)
"studio\.venv\Scripts\python.exe" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
  echo PyInstaller 없음 - 빌드 건너뜀. 82_mini_assistant.bat 으로 실행하세요.
  exit /b 0
)
"studio\.venv\Scripts\python.exe" -m PyInstaller --noconsole --onefile --name MiniAssistant --distpath work\mini_dist --workpath work\mini_build --specpath work\mini_build studio\mini_assistant_app.py
