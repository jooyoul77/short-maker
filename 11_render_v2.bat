@echo off
setlocal
cd /d "%~dp0"
set HF_HOME=D:\ai-cache\hf
set LOG=%~dp0render_v2.log
set PY=studio\.venv\Scripts\python.exe
echo ===== render v2 %DATE% %TIME% ===== > "%LOG%"
%PY% -m studio.cli validate --kit mop >> "%LOG%" 2>&1
%PY% -m studio.cli build --kit mop >> "%LOG%" 2>&1
if errorlevel 1 ( echo build FAILED, see render_v2.log & pause & exit /b 1 )
%PY% -m studio.cli render --kit mop >> "%LOG%" 2>&1
if errorlevel 1 ( echo render FAILED, see render_v2.log & pause & exit /b 1 )
echo Done. see render_v2.log
pause
