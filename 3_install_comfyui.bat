@echo off
setlocal
set DEST=D:\ComfyUI
if not exist "%DEST%" mkdir "%DEST%"
cd /d "%DEST%"
if exist "%DEST%\ComfyUI_windows_portable\run_nvidia_gpu.bat" ( echo Already installed at %DEST%\ComfyUI_windows_portable & goto :end )

echo [1/2] downloading ComfyUI portable (about 2 GB)
curl.exe -L -C - -o comfyui_portable.7z https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_nvidia.7z
if errorlevel 1 ( echo DOWNLOAD FAILED & goto :end )

echo [2/2] extracting
if exist "C:\Program Files\7-Zip\7z.exe" (
  "C:\Program Files\7-Zip\7z.exe" x -y -o"%DEST%" comfyui_portable.7z
) else (
  tar -xf comfyui_portable.7z -C "%DEST%"
)
if not exist "%DEST%\ComfyUI_windows_portable\run_nvidia_gpu.bat" (
  echo EXTRACT FAILED. Install 7-Zip (7-zip.org) and run this again.
  goto :end
)
del comfyui_portable.7z
echo Installed: %DEST%\ComfyUI_windows_portable   (start it with 5_start_comfyui.bat)
:end
pause
