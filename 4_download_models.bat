@echo off
setlocal
set M=D:\ComfyUI\ComfyUI_windows_portable\ComfyUI\models
if not exist "%M%\checkpoints" ( echo Run 3_install_comfyui.bat first & pause & exit /b 1 )
echo Downloads resume if interrupted. Total about 28 GB.

echo [1/3] LTX-Video 0.9.5 2B (5.9 GB)
curl.exe -L -C - -o "%M%\checkpoints\ltx-video-2b-v0.9.5.safetensors" https://huggingface.co/Lightricks/LTX-Video/resolve/main/ltx-video-2b-v0.9.5.safetensors
echo [2/3] T5-XXL fp8 (4.9 GB)
curl.exe -L -C - -o "%M%\text_encoders\t5xxl_fp8_e4m3fn.safetensors" https://huggingface.co/comfyanonymous/flux_text_encoders/resolve/main/t5xxl_fp8_e4m3fn.safetensors
echo [3/3] FLUX.1 schnell fp8 (17.2 GB)
curl.exe -L -C - -o "%M%\checkpoints\flux1-schnell-fp8.safetensors" https://huggingface.co/Comfy-Org/flux1-schnell/resolve/main/flux1-schnell-fp8.safetensors
echo.
dir "%M%\checkpoints" "%M%\text_encoders"
pause
