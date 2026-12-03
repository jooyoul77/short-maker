@echo off
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set HF_HOME=D:\ai-cache\hf
set PY=studio\.venv\Scripts\python.exe
echo === diag3 === > diag_worker_start.log
%PY% -c "from studio import worker; print('lock acquirable:', worker.acquire_lock())" >> diag_worker_start.log 2>&1
powershell -NoProfile -Command "$p=Start-Process -FilePath '%PY%' -ArgumentList '-m','studio.worker','--bridge' -RedirectStandardOutput diag_w_out.log -RedirectStandardError diag_w_err.log -PassThru -WindowStyle Hidden; Start-Sleep 25; if($p.HasExited){'EXITED code '+$p.ExitCode}else{'RUNNING pid '+$p.Id+' (left running)'}" >> diag_worker_start.log 2>&1
echo --- stdout --- >> diag_worker_start.log
type diag_w_out.log >> diag_worker_start.log 2>&1
echo --- stderr --- >> diag_worker_start.log
type diag_w_err.log >> diag_worker_start.log 2>&1
