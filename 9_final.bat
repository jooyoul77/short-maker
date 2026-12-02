@echo off
setlocal
cd /d "%~dp0"
set HF_HOME=D:\ai-cache\hf
set LOG=%~dp0phase1_final.log
set PY=studio\.venv\Scripts\python.exe
echo ===== final run %DATE% %TIME% ===== > "%LOG%"
%PY% -m studio.cli doctor >> "%LOG%" 2>&1
%PY% -m studio.cli validate --kit mop >> "%LOG%" 2>&1
for %%S in (s02 s04 s06) do (
  echo [clip] %%S
  %PY% -m studio.cli clip --kit mop --scene %%S >> "%LOG%" 2>&1
  if errorlevel 1 ( echo clip %%S FAILED, see phase1_final.log & pause & exit /b 1 )
)
%PY% -m studio.cli all --kit mop --force >> "%LOG%" 2>&1
if errorlevel 1 ( echo all FAILED, see phase1_final.log & pause & exit /b 1 )
ffmpeg -y -loglevel error -ss 3 -i output\mop\final.mp4 -frames:v 1 output\mop\check_t002.png >> "%LOG%" 2>&1
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,pix_fmt -show_entries format=duration -of default=nw=1 output\mop\final.mp4 >> "%LOG%" 2>&1
echo Done. see phase1_final.log
pause
