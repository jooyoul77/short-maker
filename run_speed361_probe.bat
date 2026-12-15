@echo off
chcp 65001 >nul
cd /d %~dp0
set PY=studio\.venv\Scripts\python.exe
%PY% -m studio.fusion.render --probe
%PY% -c "from studio import gemini_text as g,mini_assistant as ma;print(g.ollama_models(), g.pick_ollama_model(prefer_coding=True), ma.engine_values())"
pause
