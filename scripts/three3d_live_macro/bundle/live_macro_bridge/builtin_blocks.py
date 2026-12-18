"""Bridge built-in blocks (reserved ids): system.snapshot, system.set_view,
system.purge_owned. debug.exec is intentionally NOT registered (the queue can
never execute code strings).
"""
from __future__ import annotations

import math

import bpy

from .util import BridgeError, log


def _snap(api, params, ctx):
    label = params.get("label")
    stage = ctx.get("stage") or 0
    if not label:
        label = ("S%d" % stage) if 1 <= int(stage or 0) <= 4 else "SNAP"
    return api.snapshot(label=label, note=params.get("note"))


SNAP_BLOCK = {
    "id": "system.snapshot",
    "stage": 0,
    "version": "1.0.0",
    "summary": "현재 장면을 snapshots/<session>/<seq>_<label>_SUCCESS.blend 로 저장하고 세션 인덱스에 기록",
    "params_schema": {
        "type": "object",
        "properties": {
            "label": {"type": "string", "pattern": "^[A-Za-z0-9_]{1,16}$"},
            "note": {"type": ["string", "null"], "maxLength": 200},
        },
        "additionalProperties": False,
    },
    "mutates": False,
    "requires_macro_id": False,
    "timeout_sec": 60,
}


def _set_view(api, params, ctx):
    mode = params["viewport_mode"]
    view = params.get("view") or "orbit"
    applied = 0
    warnings = []
    try:
        wm = getattr(bpy.context, "window_manager", None)
        windows = list(wm.windows) if wm is not None else []
    except Exception:
        windows = []
    for win in windows:
        screen = getattr(win, "screen", None)
        if screen is None:
            continue
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type != "VIEW_3D":
                    continue
                try:
                    space.shading.type = mode
                    r3d = getattr(space, "region_3d", None)
                    if r3d is not None:
                        if view == "camera":
                            r3d.view_perspective = "CAMERA"
                        else:
                            r3d.view_perspective = "PERSP"
                            if params.get("azimuth_deg") is not None:
                                r3d.view_rotation = _orbit_quat(params.get("azimuth_deg", 0.0),
                                                               params.get("elevation_deg", 20.0))
                            if params.get("distance") is not None:
                                r3d.view_distance = float(params["distance"])
                    area.tag_redraw()
                    applied += 1
                except Exception as e:  # noqa: BLE001
                    warnings.append("view3d set failed: %r" % (e,))
    if not windows:
        warnings.append("headless: no viewport window; viewport_mode recorded only")
    api.bridge.viewport_mode = mode
    return {"viewport_mode": mode, "view": view, "areas_updated": applied, "warnings": warnings}


def _orbit_quat(az_deg, el_deg):
    from mathutils import Euler
    # Blender's view rotation: looking from an orbit position toward the origin.
    el = math.radians(float(el_deg))
    az = math.radians(float(az_deg))
    return Euler((math.pi / 2.0 - el, 0.0, az), "XYZ").to_quaternion()


SET_VIEW_BLOCK = {
    "id": "system.set_view",
    "stage": 0,
    "version": "1.0.0",
    "summary": "라이브 뷰포트 표시 모드(SOLID|MATERIAL)와 시점(카메라|오비트) 설정. RENDERED는 금지",
    "params_schema": {
        "type": "object",
        "properties": {
            "viewport_mode": {"type": "string", "enum": ["SOLID", "MATERIAL"]},
            "view": {"type": "string", "enum": ["camera", "orbit"], "default": "orbit"},
            "azimuth_deg": {"type": "number", "minimum": -360, "maximum": 360},
            "elevation_deg": {"type": "number", "minimum": -89, "maximum": 89},
            "distance": {"type": "number", "minimum": 0.1, "maximum": 200},
        },
        "required": ["viewport_mode"],
        "additionalProperties": False,
    },
    "mutates": False,
    "requires_macro_id": False,
    "timeout_sec": 15,
}


def _purge(api, params, ctx):
    res = api.purge_owned_session()
    return {"purged": res, "objects_count": len(bpy.context.scene.objects) if bpy.context.scene else 0}


PURGE_BLOCK = {
    "id": "system.purge_owned",
    "stage": 0,
    "version": "1.0.0",
    "summary": "현재 세션이 소유한 오브젝트·재질·월드·이미지 정리(세션 소유분만)",
    "params_schema": {
        "type": "object",
        "properties": {"note": {"type": ["string", "null"], "maxLength": 200}},
        "additionalProperties": False,
    },
    "mutates": True,
    "requires_macro_id": False,
    "timeout_sec": 20,
}

def _play(api, params, ctx):
    scene = bpy.context.scene
    action = params.get("action", "play")
    if params.get("frame_start") is not None:
        scene.frame_start = int(params["frame_start"])
    if params.get("frame_end") is not None:
        scene.frame_end = int(params["frame_end"])
    if params.get("frame") is not None:
        scene.frame_set(int(params["frame"]))
    applied = False
    warnings = []
    wm = getattr(bpy.context, "window_manager", None)
    windows = list(wm.windows) if wm is not None else []
    if not windows:
        warnings.append("headless: no window to play")
    for win in windows:
        screen = getattr(win, "screen", None)
        if screen is None:
            continue
        area = None
        for a in screen.areas:
            if a.type == "VIEW_3D":
                area = a
                break
        override = {"window": win, "screen": screen}
        if area is not None:
            override["area"] = area
        try:
            with bpy.context.temp_override(**override):
                if action in ("play", "toggle"):
                    bpy.ops.screen.animation_play()
                    applied = True
                elif action == "stop":
                    bpy.ops.screen.animation_cancel(restore_frame=False)
                    applied = True
                elif action == "frame":
                    applied = True
        except Exception as e:  # noqa: BLE001
            warnings.append("play failed: %r" % (e,))
    return {"action": action, "applied": applied, "frame_start": int(scene.frame_start),
            "frame_end": int(scene.frame_end), "current_frame": int(scene.frame_current),
            "warnings": warnings}


PLAY_BLOCK = {
    "id": "system.play",
    "stage": 0,
    "version": "1.0.0",
    "summary": "라이브 뷰포트에서 타임라인 재생·정지(play/stop/toggle)와 프레임 범위 지정. 헤드리스에서는 기록만",
    "params_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["play", "stop", "toggle", "frame"], "default": "play"},
            "frame_start": {"type": ["integer", "null"], "minimum": 1, "maximum": 100000},
            "frame_end": {"type": ["integer", "null"], "minimum": 1, "maximum": 100000},
            "frame": {"type": ["integer", "null"], "minimum": 1, "maximum": 100000},
        },
        "additionalProperties": False,
    },
    "mutates": False,
    "requires_macro_id": False,
    "timeout_sec": 10,
}

BUILTIN_BLOCKS = [
    (SNAP_BLOCK, _snap),
    (SET_VIEW_BLOCK, _set_view),
    (PURGE_BLOCK, _purge),
    (PLAY_BLOCK, _play),
]
