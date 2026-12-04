@echo off
rem shorts-maker audio/anime model downloader (Phase 55). Double-click to run.
rem Token-free: Qwen3-TTS / CosyVoice2 / YuE (v1 KR, YuE2 optional) / Anima Turbo from public HuggingFace repos.
rem Phase 59: 7 = Illustrious-XL v2.0 (SDXL checkpoint -> ComfyUI models\checkpoints), 8 = v0.1 (compare only).
rem Logic lives in download_audio_anima.ps1 (UTF-8 Korean messages, pinned revisions, sha256 check).
rem Test without downloading:  scripts\download_audio_anima.bat -Pick 5 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_audio_anima.ps1" %*
echo.
pause
