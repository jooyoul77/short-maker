@echo off
rem ============================================================================
rem  LIVE MACRO BLENDER  -  double-click to open the live studio window.
rem  Uses the dedicated profile (live\blender_profile) and the live macro bridge
rem  (live_macro_bridge\bootstrap.py). Your normal Blender settings are NOT touched.
rem  Optional argument: path to a snapshot .blend (undo/resume) instead of stage0.
rem ============================================================================
setlocal EnableExtensions
set "STUDIO=%~dp0"
if "%STUDIO:~-1%"=="\" set "STUDIO=%STUDIO:~0,-1%"
set "BRIDGE=%STUDIO%\live_macro_bridge"
set "PROFILE=%STUDIO%\live\blender_profile"
set "BASE=%STUDIO%\live\base\live_base_stage0.blend"

set "LIVE_MACRO_ROOT=%BRIDGE%"
set "LIVE_MACRO_STUDIO=%STUDIO%"
set "BLENDER_USER_RESOURCES=%PROFILE%"
set "PYTHONUTF8=1"

if not exist "%PROFILE%" mkdir "%PROFILE%"
if not exist "%BRIDGE%\inbox" mkdir "%BRIDGE%\inbox"
if not exist "%BRIDGE%\processing" mkdir "%BRIDGE%\processing"
if not exist "%BRIDGE%\done" mkdir "%BRIDGE%\done"
if not exist "%BRIDGE%\failed" mkdir "%BRIDGE%\failed"
if not exist "%BRIDGE%\outbox" mkdir "%BRIDGE%\outbox"
if not exist "%BRIDGE%\snapshots" mkdir "%BRIDGE%\snapshots"
if not exist "%BRIDGE%\previews" mkdir "%BRIDGE%\previews"
if not exist "%BRIDGE%\renders" mkdir "%BRIDGE%\renders"
if not exist "%BRIDGE%\audit" mkdir "%BRIDGE%\audit"

set "SCENE=%~1"
if "%SCENE%"=="" set "SCENE=%BASE%"
if not exist "%SCENE%" (
  echo [LIVE] scene file not found: %SCENE%
  exit /b 1
)

set "BLENDER="
if defined THREE3D_BLENDER if exist "%THREE3D_BLENDER%" set "BLENDER=%THREE3D_BLENDER%"
if not defined BLENDER if exist "%STUDIO%\blender-5.2.6-windows-x64\blender.exe" set "BLENDER=%STUDIO%\blender-5.2.6-windows-x64\blender.exe"
if not defined BLENDER if exist "D:\tools\blender-5.2.6-lts\blender.exe" set "BLENDER=D:\tools\blender-5.2.6-lts\blender.exe"
if not defined BLENDER if exist "D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe" set "BLENDER=D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
if not defined BLENDER (
  echo [LIVE] Blender 5.2.6 not found. Set THREE3D_BLENDER to blender.exe.
  exit /b 1
)

echo [LIVE] STUDIO  = %STUDIO%
echo [LIVE] BRIDGE  = %BRIDGE%
echo [LIVE] PROFILE = %PROFILE%
echo [LIVE] SCENE   = %SCENE%
echo [LIVE] BLENDER = %BLENDER%
echo [LIVE] Opening live Blender window. Keep this console for logs; close Blender to exit.
"%BLENDER%" "%SCENE%" --python "%BRIDGE%\bootstrap.py"
echo [LIVE] Blender exited with code %ERRORLEVEL%.
endlocal
