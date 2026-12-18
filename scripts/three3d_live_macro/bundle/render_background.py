#!/usr/bin/env python3
"""Background renderer for live macro snapshots (separate from the GUI window).

Dual mode:
  A) Host Python (no bpy): spawns
       blender -b --factory-startup <snapshot.blend> --python-exit-code 3 --python render_background.py -- ...
     and prints/writes the RENDER_RESULT json.

       python render_background.py --snapshot <SUCCESS.blend> --out <dir> --frames 1,57 \
              [--prefix frame_] [--resume] [--blender <blender.exe>] [--json <result.json>]

  B) Inside Blender (bpy available): renders the requested frames to PNG RGBA.
     The snapshot is read-only: the GUI session keeps running untouched.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time


def _parse_frames(spec):
    frames = []
    for part in str(spec).replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            a, b = int(a), int(b)
            lo, hi = (a, b) if a <= b else (b, a)
            frames.extend(range(lo, hi + 1))
        else:
            frames.append(int(part))
    return sorted(set(frames))


# --------------------------------------------------------------------------
# Mode B: inside Blender
# --------------------------------------------------------------------------
def _blender_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    a = {"out": None, "frames": None, "prefix": "frame_", "resume": False, "json": None, "samples": None, "percent": None}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k == "--out" and i + 1 < len(argv):
            a["out"] = argv[i + 1]; i += 2
        elif k == "--frames" and i + 1 < len(argv):
            a["frames"] = argv[i + 1]; i += 2
        elif k == "--prefix" and i + 1 < len(argv):
            a["prefix"] = argv[i + 1]; i += 2
        elif k == "--resume":
            a["resume"] = True; i += 1
        elif k == "--json" and i + 1 < len(argv):
            a["json"] = argv[i + 1]; i += 2
        elif k == "--samples" and i + 1 < len(argv):
            a["samples"] = int(argv[i + 1]); i += 2
        elif k == "--percent" and i + 1 < len(argv):
            a["percent"] = int(argv[i + 1]); i += 2
        else:
            i += 1
    return a


def _image_stats(path):
    """Mean luma / alpha coverage via the bundled numpy (quick black-frame QC)."""
    try:
        import numpy as np
        import bpy
        img = bpy.data.images.load(path, check_existing=False)
        try:
            w, h = img.size
            n = w * h * 4
            buf = np.empty(n, dtype=np.float32)
            img.pixels.foreach_get(buf)
            arr = buf.reshape(-1, 4)
            rgb = arr[:, :3]
            alpha = arr[:, 3]
            luma = float((0.2126 * rgb[:, 0] + 0.7152 * rgb[:, 1] + 0.0722 * rgb[:, 2]).mean())
            cov = float((alpha > 0.05).mean()) if arr.shape[0] else 0.0
            # premultiplied vs straight does not matter for the non-black check
            return {"mean_luma": round(luma, 5), "alpha_coverage": round(cov, 4),
                    "max_rgb": round(float(rgb.max()), 4), "size": [int(w), int(h)]}
        finally:
            try:
                bpy.data.images.remove(img)
            except Exception:
                pass
    except Exception as e:  # noqa: BLE001
        return {"error": repr(e)}


def _run_in_blender():
    import bpy
    a = _blender_args()
    if not a["out"] or not a["frames"]:
        raise SystemExit("render_background: --out and --frames are required")
    out_dir = os.path.abspath(a["out"])
    os.makedirs(out_dir, exist_ok=True)
    frames = _parse_frames(a["frames"])
    scene = bpy.context.scene
    r = scene.render
    if a["samples"]:
        try:
            scene.eevee.taa_render_samples = int(a["samples"])
        except Exception:
            pass
    if a["percent"]:
        r.resolution_percentage = int(a["percent"])
    try:
        r.image_settings.media_type = "IMAGE"
    except Exception:
        pass
    if r.image_settings.file_format != "PNG":
        r.image_settings.file_format = "PNG"
    if r.image_settings.color_mode not in ("RGBA", "RGB"):
        r.image_settings.color_mode = "RGBA"

    t_all = time.time()
    files = []
    per_frame = []
    rendered = 0
    skipped = 0
    failed = []
    for f in frames:
        path = os.path.join(out_dir, "%s%04d.png" % (a["prefix"], f))
        if a["resume"] and os.path.exists(path) and os.path.getsize(path) > 0:
            skipped += 1
            files.append(path)
            continue
        t0 = time.time()
        try:
            scene.frame_set(f)
            r.filepath = path
            bpy.ops.render.render(write_still=True)
            dt = time.time() - t0
            if not (os.path.exists(path) and os.path.getsize(path) > 0):
                failed.append({"frame": f, "error": "file not written"})
                continue
            stats = _image_stats(path)
            rendered += 1
            files.append(path)
            per_frame.append({"frame": f, "seconds": round(dt, 3), "bytes": os.path.getsize(path), **stats})
            print("RENDERED frame %d %.2fs %d bytes" % (f, dt, os.path.getsize(path)), flush=True)
        except Exception as e:  # noqa: BLE001
            failed.append({"frame": f, "error": repr(e)})
            print("FRAME_FAILED %d %r" % (f, e), flush=True)

    total = time.time() - t_all
    res = {
        "ok": len(failed) == 0 and rendered + skipped > 0,
        "mode": "blender",
        "snapshot": bpy.data.filepath,
        "out": out_dir,
        "prefix": a["prefix"],
        "frames": frames,
        "rendered": rendered,
        "skipped": skipped,
        "failed": failed,
        "files": files,
        "per_frame": per_frame,
        "seconds": round(total, 3),
        "avg_seconds": round(sum(p["seconds"] for p in per_frame) / rendered, 3) if rendered else None,
        "resolution": [int(r.resolution_x), int(r.resolution_y)],
        "resolution_percentage": int(r.resolution_percentage),
        "engine": r.engine,
        "film_transparent": bool(r.film_transparent),
        "scene_camera": scene.camera.name if scene.camera else None,
        "scene_frame_end": int(scene.frame_end),
    }
    if a["json"]:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(a["json"])), exist_ok=True)
            with open(a["json"], "w", encoding="utf-8") as fh:
                json.dump(res, fh, ensure_ascii=False, indent=2)
        except Exception as e:  # noqa: BLE001
            print("json write failed: %r" % (e,))
    print("RENDER_RESULT " + json.dumps(res, ensure_ascii=True, sort_keys=True), flush=True)
    if not res["ok"]:
        raise RuntimeError("render_background failed: %d frame(s) failed" % len(failed))


# --------------------------------------------------------------------------
# Mode A: host Python
# --------------------------------------------------------------------------
def _find_blender(studio, explicit=None):
    cands = []
    if explicit:
        cands.append(explicit)
    env = os.environ.get("THREE3D_BLENDER") or os.environ.get("LIVE_MACRO_BLENDER")
    if env:
        cands.append(env)
    cands += [
        os.path.join(studio, "blender-5.2.6-windows-x64", "blender.exe"),
        os.path.join(studio, "blender-5.2.6-windows-x64", "blender"),
        "D:/tools/blender-5.2.6-lts/blender.exe",
        "D:/tools/3d-studio/blender-5.2.6-windows-x64/blender.exe",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def _run_host(argv):
    a = {"snapshot": None, "out": None, "frames": None, "prefix": "frame_", "resume": False,
         "json": None, "samples": None, "blender": None, "timeout": 3600, "percent": None}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k in ("--snapshot", "--out", "--frames", "--prefix", "--json", "--samples", "--blender", "--timeout", "--percent") and i + 1 < len(argv):
            val = argv[i + 1]
            key = k[2:]
            a[key] = int(val) if key in ("samples", "timeout", "percent") else val
            i += 2
        elif k == "--resume":
            a["resume"] = True
            i += 1
        else:
            i += 1
    if not a["snapshot"] or not a["out"] or not a["frames"]:
        print("usage: render_background.py --snapshot X.blend --out DIR --frames 1,57 [--prefix frame_] [--resume] [--blender EXE] [--json FILE]")
        return 2
    if not os.path.exists(a["snapshot"]):
        print("snapshot not found: %s" % a["snapshot"])
        return 2
    studio = os.path.dirname(os.path.abspath(__file__))
    blender = _find_blender(studio, a.get("blender"))
    if not blender:
        print("blender executable not found (use --blender or THREE3D_BLENDER)")
        return 2
    cmd = [blender, "-b", "--factory-startup", os.path.abspath(a["snapshot"]),
           "--python-exit-code", "3", "--python", os.path.abspath(__file__), "--",
           "--out", os.path.abspath(a["out"]), "--frames", str(a["frames"]), "--prefix", str(a["prefix"])]
    if a["resume"]:
        cmd.append("--resume")
    if a["samples"]:
        cmd += ["--samples", str(a["samples"])]
    if a.get("percent"):
        cmd += ["--percent", str(a["percent"])]
    if a["json"]:
        cmd += ["--json", os.path.abspath(a["json"])]
    print("RUN", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", timeout=int(a["timeout"]))
    out = proc.stdout or ""
    result = None
    for line in out.splitlines():
        if line.startswith("RENDER_RESULT "):
            try:
                result = json.loads(line[len("RENDER_RESULT "):])
            except Exception:
                pass
    tail = "\n".join(out.splitlines()[-25:])
    print(tail, flush=True)
    if result is not None:
        print("RENDER_SUMMARY " + json.dumps({k: result.get(k) for k in ("ok", "rendered", "skipped", "seconds", "avg_seconds", "resolution", "engine", "out")}, ensure_ascii=True, sort_keys=True), flush=True)
    rc = proc.returncode
    if result is None and rc == 0:
        rc = 1
    return rc


def main():
    try:
        import bpy  # noqa: F401
        in_blender = True
    except Exception:
        in_blender = False
    if in_blender:
        _run_in_blender()
        return 0
    return _run_host(sys.argv[1:])


if __name__ == "__main__":
    rc = main()
    if rc:
        sys.exit(rc)
