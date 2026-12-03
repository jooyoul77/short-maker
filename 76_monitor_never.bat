@echo off
set LOG=%~dp0output\power_set.log
(
powercfg /change monitor-timeout-ac 0
echo --- after change
powercfg /q SCHEME_CURRENT SUB_VIDEO VIDEOIDLE
) > "%LOG%" 2>&1
echo done - see output\power_set.log
pause
