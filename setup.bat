@echo off
chcp 65001 >nul
cd /d "%~dp0"
call :main > setup.log 2>&1
exit /b

:main
echo [setup] start %date% %time%
echo [setup] folder: %cd%

echo [setup] --- 1. python check
where py
py -0p
python --version

echo [setup] --- 2. ffmpeg
where ffmpeg || winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements --silent
echo [setup] ffmpeg install exit=%errorlevel%

echo [setup] --- 3. python 3.12
py -3.12 --version 2>nul || winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements --silent
echo [setup] python3.12 install exit=%errorlevel%

echo [setup] --- 4. venv
if not exist venv ( py -3.12 -m venv venv )
if not exist venv\Scripts\python.exe (
  echo [setup] py launcher cannot find 3.12, try default location
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -m venv venv
)
venv\Scripts\python.exe --version

echo [setup] --- 5. pip packages
venv\Scripts\python.exe -m pip install -U pip
venv\Scripts\python.exe -m pip install edge-tts faster-whisper "av<16" pillow nvidia-cublas-cu12 nvidia-cudnn-cu12
echo [setup] pip exit=%errorlevel%

echo [setup] --- 6. nvidia-smi
nvidia-smi --query-gpu=name,driver_version --format=csv

echo [setup] DONE
exit /b
