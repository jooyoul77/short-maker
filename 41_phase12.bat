@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase12 === > phase12.log
%PY% -m compileall -q studio tools >> phase12.log 2>&1
echo compile rc=%ERRORLEVEL% >> phase12.log
%PY% -m studio.remake --selftest >> phase12.log 2>&1
%PY% tools\selftest_polish.py >> phase12.log 2>&1
%PY% -m studio.radar_batch --list >> phase12.log 2>&1
node --check studio\web\radar.js >> phase12.log 2>&1
echo node rc=%ERRORLEVEL% >> phase12.log
git add studio tools presets 40_radar_batch.bat >> phase12.log 2>&1
git commit -q -F msg12.txt >> phase12.log 2>&1
git log -1 --format=%%h >> phase12.log
git push origin main >> phase12.log 2>&1
echo === done rc=%ERRORLEVEL% === >> phase12.log
