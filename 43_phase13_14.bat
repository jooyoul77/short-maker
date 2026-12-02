@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
set PYW=studio\.venv\Scripts\pythonw.exe
echo === phase13_14 test === > phase13_14.log
echo --- diag_claude_auth --- >> phase13_14.log
%PY% tools\diag_claude_auth.py after_fix >> phase13_14.log 2>&1
echo --- compileall --- >> phase13_14.log
%PY% -m compileall -q studio tools >> phase13_14.log 2>&1
echo compile rc=%ERRORLEVEL% >> phase13_14.log
echo --- radar_batch selftest --- >> phase13_14.log
%PY% -m studio.radar_batch --selftest >> phase13_14.log 2>&1
echo --- radar_batch list --- >> phase13_14.log
%PY% -m studio.radar_batch --list >> phase13_14.log 2>&1
echo --- pythonw dry-run --- >> phase13_14.log
%PYW% -m studio.radar_batch --dry-run
timeout /t 4 /nobreak >nul
%PY% -c "import pathlib;t=pathlib.Path('output/radar/batch.log').read_text(encoding='utf-8').splitlines();print('\n'.join(t[-6:]))" >> phase13_14.log 2>&1
echo --- selftest_upscale_chain --- >> phase13_14.log
%PY% tools\selftest_upscale_chain.py >> phase13_14.log 2>&1
echo chain rc=%ERRORLEVEL% >> phase13_14.log
echo --- mock comfy esrgan --- >> phase13_14.log
%PY% tools\selftest_upscale_mock_comfy.py >> phase13_14.log 2>&1
echo mock rc=%ERRORLEVEL% >> phase13_14.log
echo --- node --check --- >> phase13_14.log
node --check studio\web\radar.js >> phase13_14.log 2>&1
echo node rc=%ERRORLEVEL% >> phase13_14.log
echo === done === >> phase13_14.log
