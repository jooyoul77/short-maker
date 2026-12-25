#!/bin/sh
# 격리 실행: 사용자 Blender 설정을 건드리지 않는다
H=D:/shorts-maker/Test/blender_game_stack/mpfb2
MSYS_NO_PATHCONV=1 BLENDER_USER_RESOURCES="$H/iso" MP_OUT="$H/out" MP_PNG="${MP_PNG:-D:/shorts_preview/blender_game_stack/mpfb2_char.png}" \
 "D:/tools/3d-studio/blender-5.2.6-windows-x64/blender.exe" -b --factory-startup --python "$H/${1:-make_char.py}" 2>&1
