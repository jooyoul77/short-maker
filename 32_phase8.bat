@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase8 === > phase8.log
%PY% -m studio.env --import >> phase8.log 2>&1
%PY% -m studio.radar_db init >> phase8.log 2>&1
%PY% -m studio.radar_db --selftest >> phase8.log 2>&1
echo selftest rc=%ERRORLEVEL% >> phase8.log
%PY% -m studio.radar_db stats >> phase8.log 2>&1
%PY% -c "from studio.env import load_env,get,mask; load_env(); print('YT',bool(get('YOUTUBE_API_KEY')), mask(get('YOUTUBE_API_KEY'))); print('GEMINI',bool(get('GEMINI_API_KEY')), mask(get('GEMINI_API_KEY')))" >> phase8.log 2>&1
%PY% -m studio.radar_db backup >> phase8.log 2>&1
%PY% -m compileall -q studio >> phase8.log 2>&1
git check-ignore -v studio/.env >> phase8.log 2>&1
git add -A >> phase8.log 2>&1
git reset -q kits >> phase8.log 2>&1
echo --- staged --- >> phase8.log
git diff --cached --name-only >> phase8.log 2>&1
echo --- end staged --- >> phase8.log
git commit -q -F msg8.txt >> phase8.log 2>&1
git log -1 --format=%%h >> phase8.log
git push origin main >> phase8.log 2>&1
echo === done push rc=%ERRORLEVEL% === >> phase8.log
