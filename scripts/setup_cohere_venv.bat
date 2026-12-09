@echo off
chcp 65001 >nul
REM #156 Cohere Transcribe 2 전용 가상환경 (.venv-cohere). 기존 venv 는 건드리지 않는다.
REM 중단 조건: Python 3.11 미만 / torch.cuda.is_available() False / 디스크 12GB 미만
cd /d "%~dp0\.."
if exist .venv-cohere\Scripts\python.exe goto :install
py -3.12 -m venv .venv-cohere 2>nul
if exist .venv-cohere\Scripts\python.exe goto :install
py -3.11 -m venv .venv-cohere 2>nul
if exist .venv-cohere\Scripts\python.exe goto :install
uv venv --python=3.11 .venv-cohere
if not exist .venv-cohere\Scripts\python.exe (
  echo [중단] Python 3.11 이상을 찾지 못했습니다.
  exit /b 2
)
:install
echo [안내] 디스크 여유 12GB 이상 필요(torch+모델).
.venv-cohere\Scripts\python.exe -m pip install -U pip wheel || exit /b 2
.venv-cohere\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu128 torch torchaudio || exit /b 2
.venv-cohere\Scripts\python.exe -m pip install "transformers[audio] @ git+https://github.com/huggingface/transformers" || exit /b 2
REM 모델 로드에 accelerate(device_map)·triton 이 필요하다 (Windows 는 triton-windows)
.venv-cohere\Scripts\python.exe -m pip install accelerate triton-windows || exit /b 2
.venv-cohere\Scripts\python.exe -c "import torch,sys;print('cuda',torch.cuda.is_available());sys.exit(0 if torch.cuda.is_available() else 3)" || (
  echo [중단] torch.cuda.is_available() 가 False 입니다.
  exit /b 3
)
.venv-cohere\Scripts\pip.exe freeze > requirements-cohere.txt
echo 완료.
