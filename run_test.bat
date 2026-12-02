@echo off
chcp 65001 >nul
cd /d "%~dp0"
call :main > test.log 2>&1
exit /b

:main
echo [test] start %date% %time%
set FF=
for /f "delims=" %%i in ('where ffmpeg 2^>nul') do set FF=%%i
if "%FF%"=="" (
  for /f "delims=" %%i in ('dir /s /b "%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg.exe" 2^>nul') do set FF=%%i
)
echo [test] ffmpeg=%FF%
for %%d in ("%FF%") do set PATH=%%~dpd;%PATH%

echo [test] --- make sample media
if not exist input mkdir input
if not exist bgm mkdir bgm
if not exist output mkdir output
if not exist input\01_flow.mp4 ffmpeg -y -loglevel error -f lavfi -i testsrc2=size=1280x720:rate=24:duration=6 -pix_fmt yuv420p input\01_flow.mp4
if not exist input\02_flow.mp4 ffmpeg -y -loglevel error -f lavfi -i testsrc=size=720x1280:rate=30:duration=4 -pix_fmt yuv420p input\02_flow.mp4
if not exist input\03_photo.jpg ffmpeg -y -loglevel error -f lavfi -i color=c=0xC87832:size=1600x1200 -frames:v 1 input\03_photo.jpg
if not exist input\04_photo.jpg ffmpeg -y -loglevel error -f lavfi -i color=c=0x3C8CC8:size=1600x1200 -frames:v 1 input\04_photo.jpg
if not exist bgm\bgm.mp3 ffmpeg -y -loglevel error -f lavfi -i "sine=frequency=220:duration=40" -c:a libmp3lame bgm\bgm.mp3

echo [test] --- run make_shorts
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
venv\Scripts\python.exe -u make_shorts.py --keep
echo [test] exit=%errorlevel%

echo [test] --- result
dir output
echo [test] DONE
exit /b
