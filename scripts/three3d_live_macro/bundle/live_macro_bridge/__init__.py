"""Live Macro Bridge — Blender extension entry (Blender 5.2.6 LTS).

Registers a persistent 0.15 s timer that drains the file queue
(live_macro_bridge/inbox -> processing -> done/failed) on the main thread.
No code strings are executed: only BLOCK ids registered in registry.py run.
"""
from __future__ import annotations

import bpy
from bpy.app.handlers import persistent

from . import bridge as bridge_mod
from .util import log, log_exception

bl_info = {
    "name": "Live Macro Bridge",
    "author": "ohjuyeol",
    "version": (0, 1, 0),
    "blender": (5, 2, 0),
    "category": "3D View",
    "description": "File-queue bpy macro bridge for the 3D studio live viewport",
}


@persistent
def lm_load_post(_dummy):
    try:
        bridge_mod.reset_for_new_file()
    except BaseException as e:  # noqa: BLE001
        log_exception(e, "load_post")


@persistent
def lm_drain():
    # Must never raise: an exception escaping a timer callback unregisters it.
    try:
        b = bridge_mod.get_bridge()
        if b is None:
            b = bridge_mod.start_live(source="timer")
        if b is not None:
            b.tick()
    except BaseException as e:  # noqa: BLE001
        log_exception(e, "timer")
    return 0.15


def _register_timer():
    try:
        if not bpy.app.timers.is_registered(lm_drain):
            bpy.app.timers.register(lm_drain, first_interval=0.15, persistent=True)
    except Exception as e:  # noqa: BLE001
        log_exception(e, "register_timer")


def ensure_bridge_running(source="bootstrap"):
    """Called from bootstrap.py after the .blend file is loaded."""
    if bpy.app.background:
        log("background mode: timer bridge not started (headless harness drives the queue directly)")
        return None
    b = bridge_mod.get_bridge()
    if b is None:
        b = bridge_mod.start_live(source=source)
    if lm_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(lm_load_post)
    _register_timer()
    return b


def register():
    if bpy.app.background:
        return
    if lm_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(lm_load_post)
    _register_timer()


def unregister():
    try:
        if bpy.app.timers.is_registered(lm_drain):
            bpy.app.timers.unregister(lm_drain)
    except Exception:
        pass
    try:
        if lm_load_post in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(lm_load_post)
    except Exception:
        pass
    try:
        bpy.context.workspace.status_text_set(None)
    except Exception:
        pass
    bridge_mod.stop_live()
