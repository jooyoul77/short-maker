@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PY=studio\.venv\Scripts\python.exe
echo === phase20 start %DATE% %TIME% === > phase20.log
echo --- queue processing --- >> phase20.log
for /d %%D in (G:\*) do if exist "%%D\shorts-queue\processing" (echo [%%D\shorts-queue\processing] >> phase20.log & dir /b "%%D\shorts-queue\processing" >> phase20.log 2>&1)
echo --- queue orders --- >> phase20.log
for /d %%D in (G:\*) do if exist "%%D\shorts-queue\orders" (echo [%%D\shorts-queue\orders] >> phase20.log & dir /b "%%D\shorts-queue\orders" >> phase20.log 2>&1)
echo --- nvidia-smi %TIME% --- >> phase20.log
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader >> phase20.log 2>&1
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader >> phase20.log 2>&1
echo --- git pull --- >> phase20.log
git pull --rebase --autostash origin main >> phase20.log 2>&1
echo pull rc=%ERRORLEVEL% >> phase20.log
echo --- selftest --- >> phase20.log
%PY% tools\selftest_phase20.py >> phase20.log 2>&1
if errorlevel 1 goto fail
%PY% tools\selftest_phase19.py >> phase20.log 2>&1
if errorlevel 1 goto fail
echo --- ab run --- >> phase20.log
%PY% tools\ab_i2v.py --mode cfg --values 3.0,5.0 --shift-candidate 3.0 --kit ramen_bowl --scene s03 --width 576 --height 1024 --frames 97 --seed 12345 >> phase20.log 2>&1
echo ab rc=%ERRORLEVEL% >> phase20.log
goto end
:fail
echo FAIL selftest >> phase20.log
:end
echo done
timeout /t 5 >nul
