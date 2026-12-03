@echo off
set LOG=%~dp0output\power_check.log
(
powercfg /getactivescheme
echo ---VIDEO_IDLE
powercfg /q SCHEME_CURRENT SUB_VIDEO VIDEOIDLE
echo ---SLEEP_IDLE
powercfg /q SCHEME_CURRENT SUB_SLEEP STANDBYIDLE
echo ---HIBERNATE_IDLE
powercfg /q SCHEME_CURRENT SUB_SLEEP HIBERNATEIDLE
) > "%LOG%" 2>&1
echo done - see output\power_check.log
pause
