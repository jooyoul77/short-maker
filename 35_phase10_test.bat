@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase10 test === > phase10.log
%PY% -m pip install -q yt-dlp >> phase10.log 2>&1
%PY% -c "import yt_dlp;print('yt_dlp',yt_dlp.version.__version__)" >> phase10.log 2>&1
%PY% -m compileall -q studio tools >> phase10.log 2>&1
echo compile rc=%ERRORLEVEL% >> phase10.log
%PY% -m studio.remake --selftest >> phase10.log 2>&1
%PY% -c "import yt_dlp;print('yt_dlp',yt_dlp.version.__version__)" >> phase10.log 2>&1
where ffmpeg >> phase10.log 2>&1
%PY% tools\test_remake_live.py >> phase10.log 2>&1
where node >> phase10.log 2>&1
node --check studio\web\radar.js >> phase10.log 2>&1
echo node radar rc=%ERRORLEVEL% >> phase10.log
node --check studio\web\app.js >> phase10.log 2>&1
echo node app rc=%ERRORLEVEL% >> phase10.log
netstat -ano | findstr ":8101" >> phase10.log 2>&1
echo === done === >> phase10.log
