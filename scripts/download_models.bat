@echo off
rem shorts-maker model downloader (Phase 41). Double-click to run.
rem Token-free: downloads Apache-2.0 models (Wan 2.2 5B / FLUX.2 klein 4B / Z-Image Turbo)
rem into ComfyUI\models. Logic lives in download_models.ps1 (UTF-8 Korean messages).
rem Test without downloading:  scripts\download_models.bat -Pick 4 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_models.ps1" %*
echo.
pause
