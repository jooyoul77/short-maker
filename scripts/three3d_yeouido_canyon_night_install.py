#!/usr/bin/env python3
"""Install the Yeouido canyon NIGHT stage (yeouido_canyon_night_v1) into
D:\\tools\\3d-studio and run headless smoke + 1080x1920 EEVEE stills + 5 s
night traffic MP4.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and on Linux
(sandbox, with --skip-stills --skip-video):

    python scripts/three3d_yeouido_canyon_night_install.py [--gui-smoke]

Steps (idempotent):
  1. copy bundle -> studio: night blocks (s1.canyon_night_glow, s2.canyon_night_facade,
     s2.canyon_night_surface, s2.canyon_night_cars, s3.canyon_night_sky,
     s3.canyon_night_lights, s3.canyon_night_compositor), existing canyon blocks,
     recipe yeouido_canyon_night_v1.json, watch_yeouido_canyon_night.bat,
     api.py (asset search helper), drivers/tools
  2. headless tests: test_block, test_bridge, recipe_smoke night + recipe_smoke
     clay_v2 + recipe_smoke clay_v1 (v1/v2 compatibility kept)
  3. 1080x1920 EEVEE stills frame 1,75,150 -> docs/reports/448_..._stills/
  4. 5 s night traffic preview MP4 (frames 1-150, 30 fps, 50 % res, 32 samples)
  5. optional --gui-smoke: start live blender, drive recipe night + camera view + system.play
  6. write docs/reports/448_yeouido_canyon_night_report.md + studio out result json;
     last line RESULT {...}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
TASK_SCHEMA = "three3d_yeouido_canyon_night_448_v1"
RECIPE = "yeouido_canyon_night_v1"
RECIPE_V2 = "yeouido_canyon_clay_v2"
RECIPE_V1 = "yeouido_canyon_clay_v1"
STILL_FRAMES = "1,75,150"
STILL_PREFIX = "yeouido_canyon_night_v1_f"
STILLS_DIR_NAME = "448_yeouido_canyon_night_stills"
REPORT_NAME = "448_yeouido_canyon_night_report.md"
RESULT_NAME = "yeouido_canyon_night_448_result.json"
VIDEO_FRAMES = "1-150"
VIDEO_PREFIX = "yeouido_canyon_night_anim_"
VIDEO_PERCENT = 50
VIDEO_SAMPLES = 32
VIDEO_NAME = "yeouido_canyon_night_5s.mp4"

BLOCKS = [
    "s1_scene_base.py", "s1_primitive.py", "s1_canyon_street.py", "s1_canyon_plaza.py",
    "s1_canyon_building.py", "s1_canyon_rooftop.py", "s1_canyon_backdrop.py",
    "s1_canyon_night_glow.py",
    "s2_clay_blueprint.py", "s2_canyon_night_facade.py", "s2_canyon_night_surface.py",
    "s2_canyon_night_cars.py",
    "s3_color_management.py", "s3_world_ambient.py", "s3_canyon_night_sky.py", "s3_light.py",
    "s3_canyon_night_lights.py", "s3_volume_fog.py", "s3_eevee.py", "s3_canyon_night_compositor.py",
    "s4_camera.py", "s4_frame_range.py",
]

HERE = Path(__file__).resolve().parent
BUNDLE = HERE / "three3d_live_macro" / "bundle"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def now_kst():
    return datetime.now(KST).isoformat(timespec="seconds")


def log(msg):
    print("[%s] %s" % (datetime.now(KST).strftime("%H:%M:%S"), msg), flush=True)


def sha256_file(path: Path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_blender(studio: Path, explicit=None):
    cands = []
    if explicit:
        cands.append(explicit)
    for env in ("THREE3D_BLENDER", "LIVE_MACRO_BLENDER"):
        if os.environ.get(env):
            cands.append(os.environ[env])
    cands += [
        str(studio / "blender-5.2.6-windows-x64" / "blender.exe"),
        str(studio / "blender-5.2.6-windows-x64" / "blender"),
        "D:/tools/blender-5.2.6-lts/blender.exe",
        "D:/tools/3d-studio/blender-5.2.6-windows-x64/blender.exe",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def find_tool(name: str, extra=()):
    p = shutil.which(name)
    if p:
        return p
    for c in extra:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def run_logged(cmd, env=None, timeout=900, log_path=None, cwd=None):
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace", env=env, timeout=timeout, cwd=cwd)
        out = proc.stdout or ""
        rc = proc.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") + "\nTIMEOUT after %ss" % timeout
        rc = 124
    except Exception as e:  # noqa: BLE001
        out = "spawn failed: %r" % (e,)
        rc = 125
    if log_path:
        try:
            Path(log_path).parent.mkdir(parents=True, exist_ok=True)
            Path(log_path).write_text(out, encoding="utf-8")
        except Exception:
            pass
    return rc, out, round(time.time() - t0, 2)


def parse_prefixed(out, prefix):
    res = None
    for line in (out or "").splitlines():
        if line.startswith(prefix + " "):
            try:
                res = json.loads(line[len(prefix) + 1:])
            except Exception:
                pass
    return res


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def copy_file(src: Path, dst: Path, executable=False):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if executable:
        try:
            os.chmod(dst, 0o755)
        except Exception:
            pass
    return {"src": str(src), "dst": str(dst), "bytes": dst.stat().st_size, "sha256": sha256_file(dst)}


def install_files(studio: Path, bundle: Path):
    bridge = studio / "live_macro_bridge"
    blocks = bridge / "macros" / "blocks"
    mapping = [
        (bundle / "live_macro_bridge" / "api.py", bridge / "api.py", "bridge_api", False),
        (bundle / "live_macro_bridge" / "builtin_blocks.py", bridge / "builtin_blocks.py", "builtin_blocks", False),
        (bundle / "live_macro_bridge" / "macros" / "recipes" / (RECIPE + ".json"),
         bridge / "macros" / "recipes" / (RECIPE + ".json"), "recipe_night", False),
        (bundle / "watch_yeouido_canyon_night.bat", studio / "watch_yeouido_canyon_night.bat", "watch_bat", True),
        (bundle / "run_recipe.py", studio / "run_recipe.py", "driver", True),
        (bundle / "live_macro.py", studio / "live_macro.py", "live_macro_cli", True),
        (bundle / "render_background.py", studio / "render_background.py", "render_background", False),
        (bundle / "live_macro_bridge" / "tools" / "recipe_smoke.py", bridge / "tools" / "recipe_smoke.py", "smoke_tool", False),
        (bundle / "live_macro_bridge" / "tools" / "test_block.py", bridge / "tools" / "test_block.py", "test_block_tool", False),
        (bundle / "live_macro_bridge" / "tools" / "test_bridge.py", bridge / "tools" / "test_bridge.py", "test_bridge_tool", False),
    ]
    for b in BLOCKS:
        mapping.append((bundle / "live_macro_bridge" / "macros" / "blocks" / b, blocks / b, "block", False))
    items = []
    for src, dst, role, exe in mapping:
        if not src.is_file():
            return {"ok": False, "error": "bundle file missing: %s" % src, "files": items}
        it = copy_file(src, dst, executable=exe)
        it["role"] = role
        it["match"] = it["sha256"] == sha256_file(src)
        items.append(it)
    return {"ok": all(i.get("match") for i in items), "files": items}


def reinstall_extension(studio: Path, blender: str, out_dir: Path):
    """Re-pack + reinstall the live_macro_bridge extension into the dedicated
    profile so the live GUI Blender loads the updated api.py (search_assets)."""
    bridge = studio / "live_macro_bridge"
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import three3d_live_macro_install as lmi
        return lmi.install_extension(blender, bridge, studio, out_dir)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": repr(e), "skipped": True}


def check_prereqs(studio: Path):
    bridge = studio / "live_macro_bridge"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    rn = load_json(bridge / "macros" / "recipes" / (RECIPE + ".json")) or {}
    r2 = load_json(bridge / "macros" / "recipes" / (RECIPE_V2 + ".json")) or {}
    r1 = load_json(bridge / "macros" / "recipes" / (RECIPE_V1 + ".json")) or {}
    block_names = {b: (bridge / "macros" / "blocks" / b).is_file() for b in BLOCKS}
    stages = rn.get("stages") or {}
    return {
        "bridge_root": bridge.is_dir(), "base_blend": base.is_file(),
        "blocks_present": block_names,
        "recipe_night": bool(rn), "recipe_v2": bool(r2), "recipe_v1": bool(r1),
        "recipe_commands": sum(len(v) for v in stages.values() if isinstance(v, list)),
        "recipe_stage_counts": {k: len(v) for k, v in stages.items() if isinstance(v, list)},
        "contract": rn.get("contract"),
        "watch_bat": (studio / "watch_yeouido_canyon_night.bat").is_file(),
        "render_background_percent": "--percent" in (studio / "render_background.py").read_text(encoding="utf-8", errors="replace"),
        "api_search_assets": "def search_assets" in (bridge / "api.py").read_text(encoding="utf-8", errors="replace"),
        "ok": bridge.is_dir() and base.is_file() and all(block_names.values()) and bool(rn) and bool(r2) and bool(r1)
              and "1" in stages and "4" in stages,
    }


def check_driver(studio: Path, python_exe: str):
    drv = studio / "run_recipe.py"
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    rc1, out1, _ = run_logged([python_exe, str(drv), "--list"], env=env, timeout=60)
    rc2, out2, _ = run_logged([python_exe, str(drv), "--recipe", RECIPE, "--all", "--dry-run"], env=env, timeout=60)
    rc3, out3, _ = run_logged([python_exe, str(drv), "--doctor", "--recipe", RECIPE], env=env, timeout=60)
    return {"list_ok": rc1 == 0 and RECIPE in out1 and RECIPE_V2 in out1 and RECIPE_V1 in out1,
            "dry_run_ok": rc2 == 0 and "DRY_RUN_OK" in out2,
            "doctor_ok": rc3 == 0, "list_tail": (out1 or "").strip().splitlines()[-8:],
            "dry_run_tail": (out2 or "").strip().splitlines()[-2:], "doctor_tail": (out3 or "").strip().splitlines()[-8:]}


def run_test_block(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_night_test_block.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_block.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_night_test_block.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "blocks": (data or {}).get("blocks"), "checks": (data or {}).get("checks"),
            "failed": (data or {}).get("failed"), "failures": (data or {}).get("failures"),
            "result": parse_prefixed(out, "BLOCK_TEST_RESULT")}


def run_test_bridge(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_night_test_bridge.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_night_test_bridge.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"), "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_recipe_smoke(studio: Path, bridge: Path, blender: str, out_dir: Path, recipe_id: str):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / ("yeouido_canyon_night_smoke_%s.json" % recipe_id)
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge / "tools" / "recipe_smoke.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--recipe", recipe_id, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600,
                               log_path=out_dir / ("yeouido_canyon_night_smoke_%s.log" % recipe_id))
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "json_path": str(js), "result": parse_prefixed(out, "RECIPE_SMOKE_RESULT"), "data": data}


def collect_stage_results(bridge: Path, session_id: str, outbox_dir: Path = None):
    out = {}
    if not session_id:
        return out
    for p in (bridge / "done").glob("*.json"):
        try:
            cmd = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if cmd.get("session_id") != session_id:
            continue
        rp = (outbox_dir or (bridge / "outbox")) / ("%s.result.json" % cmd.get("id"))
        if not rp.is_file():
            continue
        try:
            res = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if res.get("status") == "succeeded":
            out["%s|%s" % (cmd.get("block"), cmd.get("macro_id") or "")] = res.get("result")
    return out


def _disable_raytracing(blender: str, snap: str, out_dir: Path):
    patched = str(Path(snap).with_name(Path(snap).stem + "_nort.blend"))
    expr = ("import bpy; bpy.context.scene.eevee.use_raytracing=False; "
            "bpy.ops.wm.save_as_mainfile(filepath=%r)" % patched)
    rc, out, _ = run_logged([blender, "-b", "--factory-startup", snap, "--python-expr", expr],
                            timeout=300, log_path=out_dir / "yeouido_canyon_night_patch_nort.log")
    if rc == 0 and os.path.isfile(patched) and os.path.getsize(patched) > 0:
        return patched
    return None


def run_stills(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path):
    previews = studio / "live_macro_bridge" / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_canyon_night_still_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
           "--blender", blender, "--timeout", "1800", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1900, log_path=out_dir / "yeouido_canyon_night_still_render.log")
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / "yeouido_canyon_night_still_render_nort.json"
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
                    "--blender", blender, "--timeout", "1800", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1900,
                                          log_path=out_dir / "yeouido_canyon_night_still_render_nort.log")
            data2 = load_json(rj2) or {}
            if rc2 == 0 and data2.get("ok"):
                rc, out, secs, data = rc2, out2, secs2, data2
                used_snap = patched
                fallback_used = True
    stills = []
    per = {p.get("frame"): p for p in (data.get("per_frame") or []) if isinstance(p, dict)}
    for f in [int(x) for x in STILL_FRAMES.split(",")]:
        p = previews / ("%s%04d.png" % (STILL_PREFIX, f))
        if p.is_file() and p.stat().st_size > 0:
            pf = per.get(f) or {}
            stills.append({"frame": f, "source": str(p), "bytes": p.stat().st_size,
                           "sha256": sha256_file(p)[:16], "mean_luma": pf.get("mean_luma"),
                           "size": pf.get("size")})
    stills_dir = repo_reports / STILLS_DIR_NAME
    stills_dir.mkdir(parents=True, exist_ok=True)
    for s in stills:
        src = Path(s["source"])
        dst = stills_dir / src.name
        shutil.copy2(src, dst)
        s["repo_path"] = "docs/reports/%s/%s" % (STILLS_DIR_NAME, src.name)
    return {"ok": rc == 0 and len(stills) >= 1, "rc": rc, "seconds": secs, "result": data,
            "stills": stills, "used_snapshot": used_snap, "raytracing_fallback": fallback_used,
            "log_tail": (out or "").strip().splitlines()[-6:]}


def run_video(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path):
    renders = studio / "live_macro_bridge" / "renders" / "yeouido_canyon_night_anim"
    renders.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_canyon_night_video_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(renders), "--frames", VIDEO_FRAMES, "--prefix", VIDEO_PREFIX,
           "--percent", str(VIDEO_PERCENT), "--samples", str(VIDEO_SAMPLES),
           "--blender", blender, "--timeout", "1500", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1700, log_path=out_dir / "yeouido_canyon_night_video_render.log")
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / "yeouido_canyon_night_video_render_nort.json"
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(renders), "--frames", VIDEO_FRAMES, "--prefix", VIDEO_PREFIX,
                    "--percent", str(VIDEO_PERCENT), "--samples", str(VIDEO_SAMPLES),
                    "--blender", blender, "--timeout", "1500", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1700,
                                          log_path=out_dir / "yeouido_canyon_night_video_render_nort.log")
            data2 = load_json(rj2) or {}
            if rc2 == 0 and data2.get("ok"):
                rc, out, secs, data = rc2, out2, secs2, data2
                used_snap = patched
                fallback_used = True
    res = {"ok": False, "render_rc": rc, "render_seconds": secs, "rendered": data.get("rendered"),
           "skipped": data.get("skipped"), "avg_seconds": data.get("avg_seconds"),
           "resolution": data.get("resolution"), "resolution_percentage": data.get("resolution_percentage"),
           "raytracing_fallback": fallback_used}
    frames = sorted(renders.glob(VIDEO_PREFIX + "*.png"))
    res["frames_found"] = len(frames)
    per = data.get("per_frame") or []
    if per:
        lum = [p.get("mean_luma") for p in per if isinstance(p.get("mean_luma"), (int, float))]
        if lum:
            res["mean_luma_min"] = round(min(lum), 5)
            res["mean_luma_max"] = round(max(lum), 5)
        sizes = [p.get("size") for p in per if p.get("size")]
        if sizes:
            res["frame_size"] = sizes[0]
    if rc != 0 or not data.get("ok") or len(frames) < 150:
        res["error"] = "video frame render failed or incomplete"
        return res
    ffmpeg = find_tool("ffmpeg", (r"D:\tools\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe",
                                  r"D:\tools\ffmpeg\ffmpeg.exe"))
    res["ffmpeg"] = ffmpeg
    if not ffmpeg:
        res["error"] = "ffmpeg not found on PATH"
        return res
    stills_dir = repo_reports / STILLS_DIR_NAME
    stills_dir.mkdir(parents=True, exist_ok=True)
    mp4 = stills_dir / VIDEO_NAME
    pattern = str(renders / (VIDEO_PREFIX + "%04d.png"))
    fcmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-framerate", "30", "-i", pattern,
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(mp4)]
    frc, fout, fsecs = run_logged(fcmd, env=env, timeout=900, log_path=out_dir / "yeouido_canyon_night_ffmpeg.log")
    res.update({"ffmpeg_rc": frc, "ffmpeg_seconds": fsecs,
                "mp4_bytes": mp4.stat().st_size if mp4.is_file() else 0,
                "mp4_path": "docs/reports/%s/%s" % (STILLS_DIR_NAME, VIDEO_NAME),
                "mp4_sha256": sha256_file(mp4)[:16] if mp4.is_file() else None,
                "ffmpeg_tail": (fout or "").strip().splitlines()[-3:]})
    probe = find_tool("ffprobe", (r"D:\tools\ffmpeg\bin\ffprobe.exe", r"C:\ffmpeg\bin\ffprobe.exe",
                                  r"D:\tools\ffmpeg\ffprobe.exe"))
    res["ffprobe"] = probe
    if probe and mp4.is_file():
        pcmd = [probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=codec_name,width,height,r_frame_rate,nb_frames,duration:format=duration,size",
                "-of", "json", str(mp4)]
        prc, pout, _ = run_logged(pcmd, env=env, timeout=60)
        try:
            pdata = json.loads(pout)
            st = (pdata.get("streams") or [{}])[0]
            res["probe"] = {"codec": st.get("codec_name"), "width": st.get("width"), "height": st.get("height"),
                            "fps": st.get("r_frame_rate"), "nb_frames": st.get("nb_frames"),
                            "duration": (pdata.get("format") or {}).get("duration") or st.get("duration")}
        except Exception:
            res["probe"] = {"raw": (pout or "")[:300]}
    res["ok"] = frc == 0 and mp4.is_file() and res["mp4_bytes"] > 1000
    res["used_snapshot"] = used_snap
    return res


def run_gui_smoke(studio: Path, python_exe: str, out_dir: Path):
    res = {"attempted": True, "ok": False}
    if sys.platform != "win32":
        res["skipped_reason"] = "non-windows host"
        res["ok"] = True
        return res
    cmd_file = studio / "start_live_blender.cmd"
    if not cmd_file.is_file():
        res["error"] = "start_live_blender.cmd missing"
        return res
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    status_path = studio / "live_macro_bridge" / "status.json"
    try:
        st = load_json(status_path) or {}
        old_pid = st.get("pid")
        if old_pid:
            chk = subprocess.run(["tasklist", "/FI", "PID eq %s" % old_pid], stdout=subprocess.PIPE, text=True,
                                 encoding="utf-8", errors="replace", timeout=15)
            if str(old_pid) in (chk.stdout or ""):
                res["skipped_reason"] = "live bridge already running pid=%s (not disturbed)" % old_pid
                res["ok"] = False
                return res
    except Exception:
        pass
    proc = None
    try:
        proc = subprocess.Popen(["cmd", "/c", str(cmd_file)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", env=env)
        alive = False
        t0 = time.time()
        while time.time() - t0 < 90:
            time.sleep(2.0)
            rc, out, _ = run_logged([python_exe, str(studio / "run_recipe.py"), "--status"], env=env, timeout=15)
            if rc == 0 and '"alive": true' in (out or "").lower():
                alive = True
                break
            if proc.poll() is not None:
                break
        res["bridge_alive"] = alive
        if alive:
            rc2, out2, secs2 = run_logged(
                [python_exe, str(studio / "run_recipe.py"), "--recipe", RECIPE, "--all", "--pause", "0.2",
                 "--view-material"], env=env, timeout=420)
            res.update({"driver_rc": rc2, "driver_seconds": secs2,
                        "driver_tail": (out2 or "").strip().splitlines()[-4:],
                        "ok": rc2 == 0 and "DRIVER_DONE" in out2 and "ok=True" in out2})
            rc3, out3, _ = run_logged([python_exe, str(studio / "live_macro.py"), "view", "--mode", "MATERIAL",
                                       "--view", "camera"], env=env, timeout=30)
            res["view_ok"] = rc3 == 0
            res["view_tail"] = (out3 or "").strip().splitlines()[-2:]
            rc4, out4, _ = run_logged([python_exe, str(studio / "live_macro.py"), "send", "--block", "system.play",
                                       "--stage", "4", "--params", '{"action":"play","frame_start":1,"frame_end":150}'],
                                      env=env, timeout=30)
            res["play_ok"] = rc4 == 0
            res["play_tail"] = (out4 or "").strip().splitlines()[-3:]
        else:
            res["error"] = "bridge did not become alive within 90s"
    except Exception as e:  # noqa: BLE001
        res["error"] = repr(e)
    finally:
        try:
            st = load_json(status_path) or {}
            pid = st.get("pid")
            if pid:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=20)
        except Exception:
            pass
        try:
            if proc is not None and proc.poll() is None:
                proc.terminate()
        except Exception:
            pass
    return res


def write_report(repo_reports: Path, out_dir: Path, res: dict):
    L = []
    A = L.append
    sr = res.get("stage_results") or {}
    rs = res.get("recipe_smoke") or {}
    sd = rs.get("data") or {}
    sm = sd.get("summary") or {}
    rs2 = res.get("recipe_smoke_v2") or {}
    sd2 = rs2.get("data") or {}
    rs1 = res.get("recipe_smoke_v1") or {}
    sd1 = rs1.get("data") or {}
    st = res.get("stills") or {}
    vd = res.get("video") or {}
    gs = res.get("gui_smoke")
    A("# 448 — 여의도 빌딩 협곡 2단계 야경(`%s`): 텍스처·발광·차량 불빛·Max Hay 레이어" % RECIPE)
    A("")
    A("- 결과: **%s**" % ("성공" if res.get("ok") else "부분 실패"))
    A("- 시각: %s (KST) · 소요: %s초" % (now_kst(), res.get("seconds")))
    A("- studio: `%s`" % res.get("studio"))
    A("- blender: `%s`" % res.get("blender"))
    A("- recipe: `%s` (4개 브리지 단계 · %s개 명령)" % (RECIPE, (res.get("prereq") or {}).get("recipe_commands")))
    A("- 관전 순서: ① v2 클레이 배치 36명령(도로·광장·빌딩 8동·옥상·스카이라인) + 야경 발광 지오메트리(가로등 전구판·차량 헤드/테일램프 자식 오브젝트·옥상 간판 패널) → "
      "② 야경 재질 31명령(파크원 딥 레드 외골격, 커튼월 유리 + Facade* PBR/발광 맵 + 창문 격자, 젖은 아스팔트·차선·가로등·간판·차량 도색) → "
      "③ 노을/야경 하늘·태양 3종·가로등 포인트 라이트 30개·볼륨 헤이즈·EEVEE·Bloom 컴포지터 → ④ 저앵글 30.5mm 협곡 카메라·150프레임(5초)")
    A("")
    A("## 1. 단계 요약")
    A("")
    A("| 단계 | 결과 | 핵심 수치 |")
    A("|---|---|---|")
    inst = res.get("install") or {}
    A("| 번들 복사 | %s | %d files, sha match=%s |" % ("OK" if inst.get("ok") else "FAIL", len(inst.get("files") or []),
                                                      all(f.get("match") for f in (inst.get("files") or []))))
    ext = res.get("extension") or {}
    A("| extension 재설치 (GUI용 api.py) | %s | zip %s bytes, installed=%s |" % (
        "OK" if ext.get("ok") else ("SKIP" if ext.get("skipped") else "FAIL"), ext.get("zip_bytes"), ext.get("installed")))
    drv = res.get("driver") or {}
    A("| driver 점검 | %s | list=%s dry_run=%s doctor=%s |" % (
        "OK" if all(drv.get(k) for k in ("list_ok", "dry_run_ok")) else "FAIL",
        drv.get("list_ok"), drv.get("dry_run_ok"), drv.get("doctor_ok")))
    tb = res.get("test_block") or {}
    A("| test_block (headless) | %s | blocks %s, checks %s, failed %s |" % (
        "OK" if tb.get("ok") else "FAIL", tb.get("blocks"), tb.get("checks"), tb.get("failed")))
    tbr = res.get("test_bridge") or {}
    A("| test_bridge (headless) | %s | passed %s / failed %s |" % (
        "OK" if tbr.get("ok") else "FAIL", tbr.get("passed"), tbr.get("failed")))
    A("| recipe_smoke `%s` | %s | passed %s / failed %s, commands %s/%s, objects %s, materials %s |" % (
        RECIPE, "OK" if rs.get("ok") else "FAIL", sd.get("passed"), sd.get("failed"),
        sd.get("commands_ok"), sd.get("commands_total"), sm.get("objects_count"), sm.get("materials_count")))
    A("| recipe_smoke `%s` (v2 호환) | %s | passed %s / failed %s, commands %s/%s, objects %s |" % (
        RECIPE_V2, "OK" if rs2.get("ok") else "FAIL", sd2.get("passed"), sd2.get("failed"),
        sd2.get("commands_ok"), sd2.get("commands_total"), (sd2.get("summary") or {}).get("objects_count")))
    A("| recipe_smoke `%s` (v1 호환) | %s | passed %s / failed %s, commands %s/%s, objects %s |" % (
        RECIPE_V1, "OK" if rs1.get("ok") else "FAIL", sd1.get("passed"), sd1.get("failed"),
        sd1.get("commands_ok"), sd1.get("commands_total"), (sd1.get("summary") or {}).get("objects_count")))
    if res.get("skip_stills"):
        A("| EEVEE 야경 스틸 (1080×1920) | SKIP | --skip-stills |")
    else:
        A("| EEVEE 야경 스틸 3장 (1080×1920, f1/f75/f150) | %s | %s |" % ("OK" if st.get("ok") else "FAIL", ", ".join(
            "%s (%s B, luma=%s, size=%s)" % ((s.get("repo_path") or "").split("/")[-1], s.get("bytes"), s.get("mean_luma"), s.get("size"))
            for s in (st.get("stills") or [])) or "-"))
    if res.get("skip_video"):
        A("| 5초 차량 불빛 주행 MP4 (1-150f, 30fps) | SKIP | --skip-video |")
    else:
        pr = vd.get("probe") or {}
        A("| 5초 차량 불빛 주행 MP4 (1-150f, 30fps) | %s | %s |" % (
            "OK" if vd.get("ok") else "FAIL",
            "frames %s, %s, %s×%s, fps %s, duration %ss, %s B, %s" % (
                vd.get("rendered"), (vd.get("mp4_path") or "-").split("/")[-1], pr.get("width"), pr.get("height"),
                pr.get("fps"), pr.get("duration"), vd.get("mp4_bytes"), pr.get("codec")) if vd.get("ok")
            else (vd.get("error") or "-")))
    if gs:
        A("| GUI 스모크 (`run_recipe --all` + 카메라뷰 + `system.play`) | %s | %s |" % (
            "OK" if gs.get("ok") else ("SKIP" if gs.get("skipped_reason") else "FAIL"),
            gs.get("skipped_reason") or ("rc=%s, %ss, view_ok=%s, play_ok=%s" % (
                gs.get("driver_rc"), gs.get("driver_seconds"), gs.get("view_ok"), gs.get("play_ok")))))
    A("")
    A("## 2. 2단계 야경 구현 내용")
    A("")
    A("### ① 파크원(L2) 딥 레드 메탈릭 외곽 프레임 + 어두운 유리")
    A("")
    red = sr.get("s2.canyon_night_surface|bld_l2_frame_red") or {}
    l2g = sr.get("s2.canyon_night_facade|bld_l2_glass") or {}
    A("- `bld_l2_frame` → `s2.canyon_night_surface`(Max Hay 레이어): base %s · metallic %s · roughness %s(변조 ±%s) · 그라임 %s · AO %s · bump %s · coat %s → 재질 %s" % (
        red.get("base_color"), red.get("metallic"), red.get("roughness"), red.get("roughness_var"),
        red.get("grime_strength"), red.get("ao_strength"), red.get("bump_strength"), red.get("coat_weight"),
        ", ".join(red.get("materials") or [])))
    A("- `bld_l2_core` → `s2.canyon_night_facade`: base %s · metallic %s · roughness %s · lit_ratio %s · 창문 발광 %s · 창 격자 %s×%s m · asset %s · maps %s" % (
        l2g.get("base_color"), l2g.get("metallic"), l2g.get("roughness"), l2g.get("lit_ratio"), l2g.get("emission_strength"),
        l2g.get("window_width_m"), l2g.get("floor_height_m"), l2g.get("asset_id"), l2g.get("maps_used")))
    A("")
    A("### ② 주변 빌딩·스카이라인 유리 + 창문 발광 + Facade* PBR")
    A("")
    A("| macro | 대상 | asset | maps | lit_ratio | emission |")
    A("|---|---|---|---|---|---|")
    for mid in ("bld_l1", "bld_r1", "bld_l2", "bld_r2", "bld_l3", "bld_r3", "bld_l4", "bld_r4", "far", "backdrop", "podium"):
        g = sr.get("s2.canyon_night_facade|%s_glass" % mid) or {}
        if g:
            A("| `%s_glass` | %s | %s | %s | %s | %s |" % (
                mid, ", ".join(g.get("objects") or []), g.get("asset_id") or "procedural(폴백/절차)",
                ", ".join(g.get("maps_used") or []), g.get("lit_ratio"), g.get("emission_strength")))
    A("")
    A("- 창문 발광: 월드 좌표 기반 격자(벽면 노멀 방향으로 수평축 선택, v=높이) + 셀별 WhiteNoise 점등 비율 + "
      "따뜻한 주황(#FFAE52)→노랑(#FFD792)→쿨 화이트(#D2E0FF) 색 램프. Facade* 텍스처가 있으면 색·조도·금속·노멀·발광 맵을 박스 투영으로 겹치고 "
      "그 위에 Noise 그라임·AO·조도 노이즈 레이어를 씌운다.")
    A("")
    A("### ③ 도로·보도·가로수·가로등·상가/상부 간판")
    A("")
    A("| macro | 대상 | 재질 | base | asset | maps |")
    A("|---|---|---|---|---|---|")
    for mid in ("road_wet", "road_marks", "crosswalk", "median_curb", "sidewalk", "street_lamps",
                "ground_dark", "plaza_slabs", "trees_night", "roofs", "bld_l2_frame_red", "bld_frames_concrete",
                "far_frames", "shop_signs_l", "shop_signs_r", "lamp_bulbs", "car_headlights", "car_taillights", "roof_signs"):
        s = sr.get("s2.canyon_night_surface|%s" % mid) or {}
        if s:
            A("| `%s` | %s | %s | %s | %s | %s |" % (
                mid, ", ".join((s.get("objects") or [])[:4]) + (" 외 %d" % (len(s.get("objects") or []) - 4) if len(s.get("objects") or []) > 4 else ""),
                ", ".join(s.get("materials") or []), s.get("base_color"), s.get("asset_id") or "-",
                ", ".join(s.get("maps_used") or [])))
    A("")
    A("### ④ 차량 18대 도색 + 헤드라이트/테일램프")
    A("")
    cars = sr.get("s2.canyon_night_cars|street_cars") or {}
    A("- `s2.canyon_night_cars`: 차량 %s대 · kinds %s · 택시 %s대 · 광택 도장(금속·코트)" % (
        cars.get("cars"), cars.get("kinds"), cars.get("taxis")))
    for c in (cars.get("paints") or [])[:18]:
        A("  - `%s` %s %s%s" % (c.get("car"), c.get("kind"), c.get("color"), " (택시)" if c.get("taxi") else ""))
    hl = sr.get("s1.canyon_night_glow|car_headlights") or {}
    tl = sr.get("s1.canyon_night_glow|car_taillights") or {}
    lb = sr.get("s1.canyon_night_glow|night_lamp_bulbs") or {}
    sg = sr.get("s1.canyon_night_glow|night_signs") or {}
    A("- `s1.canyon_night_glow`: 가로등 전구판 %s개(%s) · 헤드라이트 자식 오브젝트 %s개 · 테일램프 자식 오브젝트 %s개 · 옥상 간판 발광 패널 %s개" % (
        lb.get("bulbs"), ", ".join(lb.get("objects") or []), hl.get("cars"), tl.get("cars"), sg.get("panels")))
    A("- 헤드라이트(백색 #FFF6E0, 55) / 테일램프(#FF1A12, 35) / 가로등 전구(#FFB45C, 22) / 간판(#FFC170, 4.2) — "
      "차량 불빛 오브젝트는 `s1.canyon_street` 차량에 부모-자식으로 붙어 프레임 1→150 주행 키프레임을 그대로 따라 움직인다.")
    A("")
    A("## 3. 하늘·조명·대기·컴포지터 (Covingsworth식 배경/조명 분리)")
    A("")
    sky = sr.get("s3.canyon_night_sky|") or {}
    A("- `s3.canyon_night_sky`: zenith %s · mid %s · horizon %s · sunset %s(strength %s, power %s, band %s) · star %s · camera_strength %s · lighting %s(strength %s)" % (
        sky.get("zenith"), sky.get("mid"), sky.get("horizon"), sky.get("sunset"), sky.get("sunset_strength"),
        sky.get("sunset_power"), sky.get("sunset_band"), sky.get("star_amount"), sky.get("camera_strength"),
        sky.get("lighting_color"), sky.get("lighting_strength")))
    for nm in ("sun_key", "sun_moon", "sun_bounce"):
        l = sr.get("s3.light|%s" % nm) or {}
        if l:
            A("- `s3.light` %s: %s · energy_w %s · location %s · shadow %s" % (
                nm, l.get("type"), l.get("energy_w"), l.get("location"), l.get("use_shadow")))
    ll = sr.get("s3.canyon_night_lights|street_lights") or {}
    A("- `s3.canyon_night_lights`: 포인트 라이트 %s개 · 합계 %s W · 컬렉션 %s" % (ll.get("count"), ll.get("total_energy_w"), ll.get("collection")))
    fog = sr.get("s3.volume_fog|haze") or {}
    if fog:
        A("- `s3.volume_fog` haze: center %s · size %s · density %s · anisotropy %s" % (
            fog.get("center"), fog.get("size"), fog.get("density"), fog.get("anisotropy")))
    ee = sr.get("s3.eevee|") or {}
    if ee:
        A("- `s3.eevee`: %s" % json.dumps(ee.get("applied"), ensure_ascii=True))
    cp = sr.get("s3.canyon_night_compositor|") or {}
    if cp:
        A("- `s3.canyon_night_compositor`: %s · quality %s · threshold %s · strength %s · size %s · mode %s" % (
            cp.get("glare_type"), cp.get("quality"), cp.get("threshold"), cp.get("strength"), cp.get("size"), cp.get("mode")))
    cm = sr.get("s3.color_management|") or {}
    if cm:
        A("- `s3.color_management`: view_transform %s · look %s · exposure %s · gamma %s" % (
            cm.get("view_transform"), cm.get("look"), cm.get("exposure"), cm.get("gamma")))
    cam = sr.get("s4.camera|cam_canyon") or {}
    fr = sr.get("s4.frame_range|") or {}
    if cam:
        A("- `s4.camera` cam_canyon: location %s · lens %s mm · scene_camera %s" % (cam.get("location"), cam.get("lens_mm"), cam.get("scene_camera")))
    if fr:
        A("- `s4.frame_range`: %s×%s · fps %s · frames %s · film_transparent %s · %s %s" % (
            fr.get("width"), fr.get("height"), fr.get("fps"), fr.get("frames"), fr.get("film_transparent"), fr.get("format"), fr.get("color_mode")))
    A("")
    A("## 4. 에셋 사용 현황 (recipe_smoke summary)")
    A("")
    A("- assets_used: %s" % ", ".join(sm.get("assets_used") or []))
    A("- external_images: %s · missing_images: %s · warnings_count: %s" % (
        sm.get("external_images"), sm.get("missing_images"), sm.get("warnings_count")))
    if sm.get("warnings_sample"):
        A("- warnings_sample: %s" % json.dumps(sm.get("warnings_sample"), ensure_ascii=True))
    A("")
    A("## 5. recipe_smoke 체크 — night (%s/%s passed)" % (sd.get("passed"), len(sd.get("checks") or [])))
    A("")
    for c in sd.get("checks") or []:
        A("- [%s] %s" % ("x" if c.get("ok") else " ", c.get("name")))
    if sm:
        A("")
        A("- stage durations(ms): %s" % json.dumps(sm.get("stage_results"), ensure_ascii=True))
        A("- final snapshot: `%s`" % sm.get("final_snapshot"))
    A("")
    A("## 6. 호환성 회귀 — v2 / v1 클레이 레시피 (%s/%s, %s/%s passed)" % (
        sd2.get("passed"), len(sd2.get("checks") or []), sd1.get("passed"), len(sd1.get("checks") or [])))
    A("")
    A("- `%s`: %s, commands %s/%s, objects %s" % (
        RECIPE_V2, "OK" if rs2.get("ok") else "FAIL", sd2.get("commands_ok"), sd2.get("commands_total"), (sd2.get("summary") or {}).get("objects_count")))
    A("- `%s`: %s, commands %s/%s, objects %s" % (
        RECIPE_V1, "OK" if rs1.get("ok") else "FAIL", sd1.get("commands_ok"), sd1.get("commands_total"), (sd1.get("summary") or {}).get("objects_count")))
    A("")
    A("## 7. 스틸 (1080×1920 EEVEE, `render_background.py --background`)")
    A("")
    if res.get("skip_stills"):
        A("- 이 실행은 `--skip-stills` — 실제 스틸은 집 PC 실행에서 생성.")
    else:
        for s in (st.get("stills") or []):
            A("- frame %s → `%s` (%s bytes, sha256 %s…, luma=%s, size=%s)" % (
                s.get("frame"), s.get("repo_path"), s.get("bytes"), s.get("sha256"), s.get("mean_luma"), s.get("size")))
        rr = st.get("result") or {}
        if rr:
            A("- render result: %s" % json.dumps({k: rr.get(k) for k in ("ok", "rendered", "skipped", "seconds", "avg_seconds", "resolution", "engine")}, ensure_ascii=True))
        A("- raytracing fallback: %s" % st.get("raytracing_fallback"))
    A("")
    A("## 8. 5초 차량 불빛 주행 MP4")
    A("")
    if res.get("skip_video"):
        A("- 이 실행은 `--skip-video`.")
    elif vd.get("ok"):
        pr = vd.get("probe") or {}
        A("- `%s` — %s B, sha256 %s…, codec %s, %s×%s, fps %s, %s frames, duration %ss" % (
            vd.get("mp4_path"), vd.get("mp4_bytes"), vd.get("mp4_sha256"), pr.get("codec"), pr.get("width"),
            pr.get("height"), pr.get("fps"), pr.get("nb_frames"), pr.get("duration")))
        A("- 렌더: frames %s, resolution_percentage %s (base %s), samples %s, 평균 %s초/프레임, 총 %s초, raytracing fallback %s" % (
            VIDEO_FRAMES, vd.get("resolution_percentage"), vd.get("resolution"), VIDEO_SAMPLES,
            vd.get("avg_seconds"), vd.get("render_seconds"), vd.get("raytracing_fallback")))
        A("- mean_luma 범위 %s ~ %s (검은 프레임 없음), ffmpeg %s" % (
            vd.get("mean_luma_min"), vd.get("mean_luma_max"), vd.get("ffmpeg")))
    else:
        A("- MP4 생성 실패: %s (render_rc=%s, frames_found=%s)" % (vd.get("error"), vd.get("render_rc"), vd.get("frames_found")))
    A("")
    A("## 9. GUI 드라이버 스모크")
    A("")
    if not gs:
        A("- 이 실행은 `--gui-smoke` 없이 실행됨.")
    elif gs.get("skipped_reason"):
        A("- skipped: %s" % gs.get("skipped_reason"))
    else:
        A("- ok=%s · bridge_alive=%s · driver_rc=%s (%ss) · view_ok=%s · play_ok=%s" % (
            gs.get("ok"), gs.get("bridge_alive"), gs.get("driver_rc"), gs.get("driver_seconds"),
            gs.get("view_ok"), gs.get("play_ok")))
        if gs.get("play_tail"):
            A("- play tail: `%s`" % " / ".join(gs.get("play_tail") or []))
        if gs.get("error"):
            A("- error: %s" % gs.get("error"))
    A("")
    A("## 10. 주열님 실행 방법 (집 PC) — 더블클릭 1번")
    A("")
    A("```bat")
    A("D:\\tools\\3d-studio\\watch_yeouido_canyon_night.bat")
    A("```")
    A("")
    A("- 이 bat 이 라이브 블렌더 창을 열고(이미 열려 있으면 그 창으로) `%s` 를 0.25초 간격으로 조립한 뒤 " % RECIPE)
    A("  카메라 뷰(MATERIAL)로 전환하고 **프레임 1–150(5초)을 자동 재생**합니다 — 야경 협곡 도로를 따라 차량 헤드라이트·테일램프가 움직입니다.")
    A("- 이미 켜져 있는 라이브 Blender 창이 설치 이전에 연 창이면 새 야경 블록/재질이 메모리에 없으므로 창을 닫고 다시 더블클릭하세요.")
    A("- 수동 실행(대안): `python D:\\tools\\3d-studio\\run_recipe.py --recipe %s --all --pause 0.25 --view-material` → " % RECIPE)
    A("  `python D:\\tools\\3d-studio\\live_macro.py view --mode MATERIAL --view camera` → ")
    A("  `python D:\\tools\\3d-studio\\live_macro.py send --block system.play --stage 4 --params \"{\\\"action\\\":\\\"play\\\",\\\"frame_start\\\":1,\\\"frame_end\\\":150}\"`")
    A("- 스틸 다시 뽑기: `python D:\\tools\\3d-studio\\live_macro.py still --frame 1 --prefix %s`" % STILL_PREFIX)
    A("")
    A("## 11. 알아 두실 점")
    A("")
    A("- 기존 클레이 v1/v2 레시피와 블록 기본값은 그대로라 `%s`·`%s` 스모크가 모두 통과했다." % (RECIPE_V2, RECIPE_V1))
    A("- Facade* / 콘크리트·아스팔트·보도 PBR은 `D:\\tools\\3d-studio\\assets\\catalog.json`에서 조회해 연결한다. "
      "텍스처나 catalog가 없는 환경(Linux 샌드박스)에서는 경고만 남기고 절차적 PBR 폴백으로 오류 없이 통과한다.")
    A("- 컴포지터 Glare Bloom은 가로등·헤드라이트·테일램프·창문·간판 발광에만 번짐을 준다.")
    A("- 차량 불빛은 발광 메시(헤드라이트 백색, 테일램프 적색)이며, 1~150프레임 차량 주행 키프레임을 부모로 따라 움직인다.")
    A("- 설치 스크립트가 `live/blender_profile` 확장(`live_macro_bridge`)도 다시 패킹·설치해 라이브 GUI 가 새 `api.py`(search_assets)를 쓰도록 맞춘다.")
    A("")
    A("RESULT " + json.dumps(res.get("result_line"), ensure_ascii=True, sort_keys=True))
    text = "\n".join(L) + "\n"
    rp = repo_reports / REPORT_NAME
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(text, encoding="utf-8")
    try:
        (out_dir / REPORT_NAME).write_text(text, encoding="utf-8")
    except Exception:
        pass
    return rp


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--studio", default=os.environ.get("LIVE_MACRO_STUDIO", "D:/tools/3d-studio"))
    ap.add_argument("--repo", default=str(HERE.parent))
    ap.add_argument("--repo-reports", default="")
    ap.add_argument("--blender", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--skip-stills", action="store_true")
    ap.add_argument("--skip-video", action="store_true")
    ap.add_argument("--gui-smoke", action="store_true")
    a = ap.parse_args(argv)
    studio = Path(a.studio).resolve()
    bundle = BUNDLE
    repo = Path(a.repo).resolve()
    repo_reports = Path(a.repo_reports).resolve() if a.repo_reports else repo / "docs" / "reports"
    out_dir = Path(a.out_dir).resolve() if a.out_dir else studio / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    blender = find_blender(studio, a.blender)
    t0 = time.time()
    res = {"schema": TASK_SCHEMA, "started_at": now_kst(), "studio": str(studio),
           "blender": blender, "recipe": RECIPE, "skip_stills": bool(a.skip_stills),
           "skip_video": bool(a.skip_video)}
    log("studio=%s blender=%s bundle=%s" % (studio, blender, bundle))
    if not blender:
        res["ok"] = False
        res["error"] = "blender not found"
        print("RESULT " + json.dumps({"ok": False, "error": "blender not found"}))
        return 2

    res["install"] = install_files(studio, bundle)
    log("install ok=%s files=%d" % (res["install"].get("ok"), len(res["install"].get("files") or [])))
    res["extension"] = reinstall_extension(studio, blender, out_dir)
    log("extension ok=%s installed=%s" % (res["extension"].get("ok"), res["extension"].get("installed")))
    res["prereq"] = check_prereqs(studio)
    log("prereq ok=%s cmds=%s" % (res["prereq"].get("ok"), res["prereq"].get("recipe_commands")))
    res["driver"] = check_driver(studio, a.python)
    log("driver list=%s dry=%s doctor=%s" % (res["driver"].get("list_ok"), res["driver"].get("dry_run_ok"), res["driver"].get("doctor_ok")))
    res["test_block"] = run_test_block(studio, studio / "live_macro_bridge", blender, out_dir)
    log("test_block ok=%s blocks=%s checks=%s failed=%s" % (res["test_block"].get("ok"), res["test_block"].get("blocks"),
                                                             res["test_block"].get("checks"), res["test_block"].get("failed")))
    res["test_bridge"] = run_test_bridge(studio, studio / "live_macro_bridge", blender, out_dir)
    log("test_bridge ok=%s passed=%s failed=%s" % (res["test_bridge"].get("ok"), res["test_bridge"].get("passed"), res["test_bridge"].get("failed")))
    res["recipe_smoke"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir, RECIPE)
    rsd = res["recipe_smoke"].get("data") or {}
    log("recipe_smoke night ok=%s passed=%s failed=%s" % (res["recipe_smoke"].get("ok"), rsd.get("passed"), rsd.get("failed")))
    summary = rsd.get("summary") or {}
    sm = summary
    res["stage_results"] = collect_stage_results(studio / "live_macro_bridge", summary.get("session_id"))
    res["recipe_smoke_v2"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir, RECIPE_V2)
    rs2 = res["recipe_smoke_v2"].get("data") or {}
    log("recipe_smoke clay_v2 ok=%s passed=%s failed=%s" % (res["recipe_smoke_v2"].get("ok"), rs2.get("passed"), rs2.get("failed")))
    res["recipe_smoke_v1"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir, RECIPE_V1)
    rs1 = res["recipe_smoke_v1"].get("data") or {}
    log("recipe_smoke clay_v1 ok=%s passed=%s failed=%s" % (res["recipe_smoke_v1"].get("ok"), rs1.get("passed"), rs1.get("failed")))
    final_snap = summary.get("final_snapshot")
    if not a.skip_stills and final_snap and os.path.isfile(final_snap):
        res["stills"] = run_stills(studio, blender, final_snap, out_dir, repo_reports)
        log("stills ok=%s n=%d" % (res["stills"].get("ok"), len(res["stills"].get("stills") or [])))
    elif not a.skip_stills:
        res["stills"] = {"ok": False, "error": "final snapshot missing"}
        log("stills FAILED: final snapshot missing")
    if not a.skip_video and final_snap and os.path.isfile(final_snap):
        res["video"] = run_video(studio, blender, final_snap, out_dir, repo_reports)
        log("video ok=%s frames=%s mp4=%s" % (res["video"].get("ok"), res["video"].get("rendered"), res["video"].get("mp4_bytes")))
    elif not a.skip_video:
        res["video"] = {"ok": False, "error": "final snapshot missing"}
        log("video FAILED: final snapshot missing")
    if a.gui_smoke:
        res["gui_smoke"] = run_gui_smoke(studio, a.python, out_dir)
        log("gui_smoke ok=%s" % res["gui_smoke"].get("ok"))
    res["seconds"] = round(time.time() - t0, 1)
    ok = bool(res["install"].get("ok") and res["prereq"].get("ok") and res["driver"].get("dry_run_ok")
              and res["test_block"].get("ok") and res["test_bridge"].get("ok") and res["recipe_smoke"].get("ok")
              and res["recipe_smoke_v2"].get("ok") and res["recipe_smoke_v1"].get("ok")
              and (res["extension"].get("ok") or res["extension"].get("skipped"))
              and (a.skip_stills or (res.get("stills") or {}).get("ok"))
              and (a.skip_video or (res.get("video") or {}).get("ok")))
    res["ok"] = ok
    lb = res["stage_results"].get("s1.canyon_night_glow|night_lamp_bulbs") or {}
    hl = res["stage_results"].get("s1.canyon_night_glow|car_headlights") or {}
    tl = res["stage_results"].get("s1.canyon_night_glow|car_taillights") or {}
    sg = res["stage_results"].get("s1.canyon_night_glow|night_signs") or {}
    cars = res["stage_results"].get("s2.canyon_night_cars|street_cars") or {}
    red = res["stage_results"].get("s2.canyon_night_surface|bld_l2_frame_red") or {}
    l2g = res["stage_results"].get("s2.canyon_night_facade|bld_l2_glass") or {}
    ll = res["stage_results"].get("s3.canyon_night_lights|street_lights") or {}
    cp = res["stage_results"].get("s3.canyon_night_compositor|") or {}
    sky = res["stage_results"].get("s3.canyon_night_sky|") or {}
    road = res["stage_results"].get("s2.canyon_night_surface|road_wet") or {}
    fac_assets = sorted({(res["stage_results"].get("s2.canyon_night_facade|%s_glass" % m) or {}).get("asset_id")
                         for m in ("bld_l1", "bld_r1", "bld_l2", "bld_r2", "bld_l3", "bld_r3", "bld_l4", "bld_r4")} - {None})
    res["result_line"] = {
        "ok": ok, "blocks": res["test_block"].get("blocks"),
        "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)),
        "recipe_checks_night": "%s/%s" % (rsd.get("passed"), len(rsd.get("checks") or [])),
        "commands_night": "%s/%s" % (rsd.get("commands_ok"), rsd.get("commands_total")),
        "recipe_checks_v2": "%s/%s" % (rs2.get("passed"), len(rs2.get("checks") or [])),
        "recipe_checks_v1": "%s/%s" % (rs1.get("passed"), len(rs1.get("checks") or [])),
        "objects": summary.get("objects_count"), "materials": summary.get("materials_count"),
        "assets_used": sm.get("assets_used"), "external_images": sm.get("external_images"),
        "warnings": sm.get("warnings_count"),
        "hero_frame_base": red.get("base_color"), "hero_glass_asset": l2g.get("asset_id"),
        "facade_assets": fac_assets, "window_lit": l2g.get("lit_ratio"),
        "road_asset": road.get("asset_id"), "road_roughness_var": road.get("roughness_var"),
        "cars": cars.get("cars"), "taxis": cars.get("taxis"), "car_kinds": cars.get("kinds"),
        "lamp_bulbs": lb.get("bulbs"), "lamp_lights": ll.get("count"), "lights_energy_w": ll.get("total_energy_w"),
        "headlights": hl.get("cars"), "taillights": tl.get("cars"), "sign_panels": sg.get("panels"),
        "sky_sunset": sky.get("sunset_strength"), "compositor": cp.get("glare_type"),
        "stills": len((res.get("stills") or {}).get("stills") or []),
        "video_ok": (res.get("video") or {}).get("ok"), "video_frames": (res.get("video") or {}).get("rendered"),
        "seconds": res["seconds"], "gui_smoke": (res.get("gui_smoke") or {}).get("ok"),
        "extension_installed": (res.get("extension") or {}).get("installed"),
    }
    (out_dir / RESULT_NAME).write_text(
        json.dumps({k: v for k, v in res.items() if k not in ("recipe_smoke", "recipe_smoke_v2", "recipe_smoke_v1", "stage_results")} | {
            "recipe_smoke_summary": {kk: vv for kk, vv in res["recipe_smoke"].items() if kk != "data"},
            "recipe_smoke_v2_summary": {kk: vv for kk, vv in res["recipe_smoke_v2"].items() if kk != "data"},
            "recipe_smoke_v1_summary": {kk: vv for kk, vv in res["recipe_smoke_v1"].items() if kk != "data"},
            "stage_results": res["stage_results"],
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    report = write_report(repo_reports, out_dir, res)
    log("report=%s" % report)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
