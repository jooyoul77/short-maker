"""Launch bootstrap run by start_live_blender.cmd:

    blender.exe <scene.blend> --python live_macro_bridge/bootstrap.py

The extension is installed in the dedicated profile (live/blender_profile) and
auto-registers at startup, but this script guarantees the bridge/timer is
running even if the profile lost the enabled flag: it enables the extension,
or falls back to loading the package straight from the studio tree.
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import sys
import traceback


def _log(msg):
    print("[LM bootstrap] %s" % msg, flush=True)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    os.environ.setdefault("LIVE_MACRO_ROOT", here)
    os.environ.setdefault("LIVE_MACRO_STUDIO", os.path.dirname(here))

    import bpy  # noqa: F401
    mod = None
    name = "bl_ext.user_default.live_macro_bridge"
    try:
        mod = importlib.import_module(name)
    except Exception:
        mod = None
    if mod is None:
        try:
            import addon_utils
            addon_utils.enable(name, default_set=True, persistent=True)
            mod = importlib.import_module(name)
        except Exception as e:  # noqa: BLE001
            _log("enable extension failed: %r" % (e,))
            mod = None
    if mod is None:
        try:
            pkg_dir = here
            spec = importlib.util.spec_from_file_location(
                "live_macro_bridge", os.path.join(pkg_dir, "__init__.py"),
                submodule_search_locations=[pkg_dir])
            mod = importlib.util.module_from_spec(spec)
            sys.modules["live_macro_bridge"] = mod
            spec.loader.exec_module(mod)
            _log("loaded source package from %s" % pkg_dir)
        except Exception as e:  # noqa: BLE001
            _log("source fallback load failed: %r" % (e,))
            traceback.print_exc()
            mod = None
    if mod is not None and hasattr(mod, "ensure_bridge_running"):
        try:
            mod.ensure_bridge_running(source="bootstrap")
        except Exception as e:  # noqa: BLE001
            _log("ensure_bridge_running failed: %r" % (e,))
            traceback.print_exc()
    else:
        _log("bridge module unavailable")


if __name__ == "__main__":
    main()
