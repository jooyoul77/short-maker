@echo off
setlocal
cd /d "%~dp0"
set HF_HOME=D:\ai-cache\hf
set PIP_CACHE_DIR=D:\ai-cache\pip
set LOG=%~dp0phase1_run.log
echo ===== Phase 1 run %DATE% %TIME% ===== > "%LOG%"

if not exist studio\.venv\Scripts\python.exe (
  echo [setup] creating studio\.venv on %~dp0
  py -3.12 -m venv studio\.venv >> "%LOG%" 2>&1
  if errorlevel 1 ( echo Python 3.12 not found. Install it from python.org with "Add to PATH" checked. & pause & exit /b 1 )
  studio\.venv\Scripts\python.exe -m pip install -U pip wheel >> "%LOG%" 2>&1
)
echo [setup] installing requirements (first time takes a few minutes)
studio\.venv\Scripts\python.exe -m pip install -r studio\requirements.txt >> "%LOG%" 2>&1

echo [1/3] doctor
studio\.venv\Scripts\python.exe -m studio.cli doctor >> "%LOG%" 2>&1
studio\.venv\Scripts\python.exe -m studio.cli doctor

if not exist kits\mop\project.json (
  echo [2/3] init
  studio\.venv\Scripts\python.exe -m studio.cli init --kit mop --from script.json --scenes 7 >> "%LOG%" 2>&1
)
studio\.venv\Scripts\python.exe -m studio.cli validate --kit mop >> "%LOG%" 2>&1

echo [3/3] all (tts, align, proxy, build, render)
studio\.venv\Scripts\python.exe -m studio.cli all --kit mop >> "%LOG%" 2>&1
type "%LOG%" | findstr /i /c:"align" /c:"OK " /c:"NG " /c:"proportional" /c:"[Error]" /c:"[오류]"
echo.
echo Done. Result: %~dp0output\mop\final.mp4   Log: %LOG%
pause
