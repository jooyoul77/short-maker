@echo off
setlocal
cd /d "%~dp0"
studio\.venv\Scripts\python.exe -m pip install -q yt-dlp > pip_ytdlp.log 2>&1
studio\.venv\Scripts\python.exe -c "import yt_dlp;print(yt_dlp.version.__version__)" >> pip_ytdlp.log 2>&1
call 35_phase10_test.bat
