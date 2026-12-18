#!/usr/bin/env python3
"""Install the Yeouido canyon DAY PBR stage (#451, neutral light, zero emission) (yeouido_canyon_day_pbr_v1) into
D:\\tools\\3d-studio and run headless smoke + 1080x1920 EEVEE stills + 5 s
night traffic MP4.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and on Linux
(sandbox, with --skip-stills --skip-video):

    python scripts/three3d_yeouido_canyon_day_pbr_install.py [--gui-smoke]

Steps (idempotent):
  1. copy bundle -> studio: night blocks (s1.canyon_night_glow, s2.canyon_night_facade,
     s2.canyon_night_surface, s2.canyon_night_cars, s3.canyon_night_sky,
     s3.canyon_night_lights, s3.canyon_night_compositor), existing canyon blocks,
     recipe yeouido_canyon_day_pbr_v1.json, watch_yeouido_canyon_day_pbr.bat,
     api.py (asset search helper), drivers/tools
  2. headless tests: test_block, test_bridge, recipe_smoke night + recipe_smoke
     clay_v2 + recipe_smoke clay_v1 (v1/v2 compatibility kept)
  3. 1080x1920 EEVEE stills frame 1,75,150 -> docs/reports/448_..._stills/
  4. 5 s night traffic preview MP4 (frames 1-150, 30 fps, 50 % res, 32 samples)
  5. optional --gui-smoke: start live blender, drive recipe night + camera view + system.play
  6. write docs/reports/451_yeouido_canyon_day_pbr_report.md + studio out result json;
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
TASK_SCHEMA = "three3d_yeouido_canyon_day_pbr_451_v1"
RECIPE = "yeouido_canyon_day_pbr_v1"
RECIPE_NIGHT = "yeouido_canyon_night_v1"
RECIPE_V2 = "yeouido_canyon_clay_v2"
RECIPE_V1 = "yeouido_canyon_clay_v1"
STILL_FRAMES = "1,75,150"
STILL_PREFIX = "yeouido_canyon_day_pbr_v1_f"
STILLS_DIR_NAME = "451_yeouido_canyon_day_pbr_stills"
REPORT_NAME = "451_yeouido_canyon_day_pbr_report.md"
RESULT_NAME = "yeouido_canyon_day_pbr_451_result.json"
VIDEO_FRAMES = "1-150"
VIDEO_PREFIX = "yeouido_canyon_day_pbr_anim_"
VIDEO_PERCENT = 50
VIDEO_SAMPLES = 96
CAMS = ("cam_low", "cam_reverse")
CAM_FRAMES = "1-90"
CAM_STILL_FRAME = "45"
VIDEO_NAME = "yeouido_canyon_day_pbr_5s.mp4"

BLOCKS = [
    "s1_scene_base.py", "s1_primitive.py", "s1_canyon_street.py", "s1_canyon_plaza.py",
    "s1_canyon_building.py", "s1_canyon_rooftop.py", "s1_canyon_backdrop.py",
    "s1_canyon_night_glow.py",
    "s2_clay_blueprint.py", "s2_canyon_night_facade.py", "s2_canyon_night_surface.py",
    "s2_canyon_night_cars.py", "s2_canyon_day_facade.py", "s2_canyon_day_street.py",
    "s1_canyon_day_details.py", "s3_canyon_day_eevee.py",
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
        (bundle / "watch_yeouido_canyon_day_pbr.bat", studio / "watch_yeouido_canyon_day_pbr.bat", "watch_bat", True),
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
        "watch_bat": (studio / "watch_yeouido_canyon_day_pbr.bat").is_file(),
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
    js = out_dir / "yeouido_canyon_day_pbr_test_block.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_block.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_day_pbr_test_block.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "blocks": (data or {}).get("blocks"), "checks": (data or {}).get("checks"),
            "failed": (data or {}).get("failed"), "failures": (data or {}).get("failures"),
            "result": parse_prefixed(out, "BLOCK_TEST_RESULT")}


def run_test_bridge(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_day_pbr_test_bridge.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_day_pbr_test_bridge.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"), "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_recipe_smoke(studio: Path, bridge: Path, blender: str, out_dir: Path, recipe_id: str):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / ("yeouido_canyon_day_pbr_smoke_%s.json" % recipe_id)
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge / "tools" / "recipe_smoke.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--recipe", recipe_id, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600,
                               log_path=out_dir / ("yeouido_canyon_day_pbr_smoke_%s.log" % recipe_id))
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
                            timeout=300, log_path=out_dir / "yeouido_canyon_day_pbr_patch_nort.log")
    if rc == 0 and os.path.isfile(patched) and os.path.getsize(patched) > 0:
        return patched
    return None


def run_stills(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path,
               frames=None, prefix=None):
    STILL_FRAMES_ = frames or STILL_FRAMES
    STILL_PREFIX_ = prefix or STILL_PREFIX
    previews = studio / "live_macro_bridge" / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_canyon_day_pbr_still_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", STILL_FRAMES_, "--prefix", STILL_PREFIX_,
           "--blender", blender, "--timeout", "1800", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1900, log_path=out_dir / "yeouido_canyon_day_pbr_still_render.log")
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / "yeouido_canyon_day_pbr_still_render_nort.json"
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(previews), "--frames", STILL_FRAMES_, "--prefix", STILL_PREFIX_,
                    "--blender", blender, "--timeout", "1800", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1900,
                                          log_path=out_dir / "yeouido_canyon_day_pbr_still_render_nort.log")
            data2 = load_json(rj2) or {}
            if rc2 == 0 and data2.get("ok"):
                rc, out, secs, data = rc2, out2, secs2, data2
                used_snap = patched
                fallback_used = True
    stills = []
    per = {p.get("frame"): p for p in (data.get("per_frame") or []) if isinstance(p, dict)}
    for f in [int(x) for x in STILL_FRAMES_.split(",")]:
        p = previews / ("%s%04d.png" % (STILL_PREFIX_, f))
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


def run_video(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path,
              tag="", frames_spec=None, n_frames=150, mp4_name=None):
    VIDEO_FRAMES_ = frames_spec or VIDEO_FRAMES
    VIDEO_PREFIX_ = VIDEO_PREFIX if not tag else "yeouido_canyon_day_pbr_%s_" % tag
    VIDEO_NAME_ = mp4_name or VIDEO_NAME
    renders = studio / "live_macro_bridge" / "renders" / ("yeouido_canyon_day_pbr_anim" + ("_" + tag if tag else ""))
    renders.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / ("yeouido_canyon_day_pbr_video%s_render.json" % tag)
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(renders), "--frames", VIDEO_FRAMES_, "--prefix", VIDEO_PREFIX_,
           "--percent", str(VIDEO_PERCENT), "--samples", str(VIDEO_SAMPLES),
           "--blender", blender, "--timeout", "1500", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1700, log_path=out_dir / ("yeouido_canyon_day_pbr_video%s_render.log" % tag))
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / ("yeouido_canyon_day_pbr_video%s_render_nort.json" % tag)
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(renders), "--frames", VIDEO_FRAMES_, "--prefix", VIDEO_PREFIX_,
                    "--percent", str(VIDEO_PERCENT), "--samples", str(VIDEO_SAMPLES),
                    "--blender", blender, "--timeout", "1500", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1700,
                                          log_path=out_dir / ("yeouido_canyon_day_pbr_video%s_render_nort.log" % tag))
            data2 = load_json(rj2) or {}
            if rc2 == 0 and data2.get("ok"):
                rc, out, secs, data = rc2, out2, secs2, data2
                used_snap = patched
                fallback_used = True
    res = {"ok": False, "render_rc": rc, "render_seconds": secs, "rendered": data.get("rendered"),
           "skipped": data.get("skipped"), "avg_seconds": data.get("avg_seconds"),
           "resolution": data.get("resolution"), "resolution_percentage": data.get("resolution_percentage"),
           "raytracing_fallback": fallback_used}
    frames = sorted(renders.glob(VIDEO_PREFIX_ + "*.png"))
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
    if rc != 0 or not data.get("ok") or len(frames) < n_frames:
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
    mp4 = stills_dir / VIDEO_NAME_
    pattern = str(renders / (VIDEO_PREFIX_ + "%04d.png"))
    fcmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-framerate", "30", "-i", pattern,
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(mp4)]
    frc, fout, fsecs = run_logged(fcmd, env=env, timeout=900, log_path=out_dir / "yeouido_canyon_day_pbr_ffmpeg.log")
    res.update({"ffmpeg_rc": frc, "ffmpeg_seconds": fsecs,
                "mp4_bytes": mp4.stat().st_size if mp4.is_file() else 0,
                "mp4_path": "docs/reports/%s/%s" % (STILLS_DIR_NAME, VIDEO_NAME_),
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


def make_cam_snap(blender: str, snap: str, cam: str, out_dir: Path):
    patched = str(Path(snap).with_name(Path(snap).stem + "_%s.blend" % cam))
    expr = ("import bpy; o=bpy.data.objects.get(%r); assert o is not None, 'camera missing'; "
            "bpy.context.scene.camera=o; bpy.ops.wm.save_as_mainfile(filepath=%r)" % (cam, patched))
    rc, out, _ = run_logged([blender, "-b", "--factory-startup", snap, "--python-expr", expr],
                            timeout=300, log_path=out_dir / ("yeouido_canyon_day_pbr_patch_%s.log" % cam))
    if rc == 0 and os.path.isfile(patched) and os.path.getsize(patched) > 0:
        return patched
    return None


def run_cams(studio: Path, blender: str, snap: str, out_dir: Path, repo_reports: Path, no_video=False):
    res = {}
    for cam in CAMS:
        r = {"ok": False}
        csnap = make_cam_snap(blender, snap, cam, out_dir)
        if not csnap:
            r["error"] = "camera snapshot failed"
            res[cam] = r
            continue
        r["still"] = run_stills(studio, blender, csnap, out_dir, repo_reports,
                                frames=CAM_STILL_FRAME, prefix="yeouido_canyon_day_pbr_%s_f" % cam)
        ok = bool(r["still"].get("ok"))
        if not no_video:
            r["video"] = run_video(studio, blender, csnap, out_dir, repo_reports, tag=cam,
                                   frames_spec=CAM_FRAMES, n_frames=90, mp4_name="yeouido_canyon_day_pbr_%s_3s.mp4" % cam)
            ok = ok and bool(r["video"].get("ok"))
        r["ok"] = ok
        res[cam] = r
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
    sr = res.get("stage_results") or {}
    def smoke(key):
        r = res.get(key) or {}
        d = r.get("data") or {}
        return r, d
    rs, sd = smoke("recipe_smoke")
    sm = sd.get("summary") or {}
    st = res.get("stills") or {}
    vd = res.get("video") or {}
    L = []
    A = L.append
    A("# 451 - 여의도 룩데브 1단계 `%s` (중립광 / 발광 0 / 건물별 실사 PBR)" % RECIPE)
    A("")
    A("- 실행: %s · 소요 %s s · 전체 %s" % (res.get("started_at"), res.get("seconds"), "OK" if res.get("ok") else "FAIL"))
    A("- 분석표: `docs/reports/451_yeouido_building_textures.md`")
    A("- 조명: 월드 `#F4F6FA` strength 1.0 + 중립 흰 태양 1개(1.2 W/m2, 각도 1.5도, 그림자 ON). 창 발광·가로등·네온·노을·Bloom·헤이즈 없음. AgX / look None / exposure 0.0.")
    A("")
    A("## 검증")
    A("")
    A("| 항목 | 결과 | 비고 |")
    A("|---|---|---|")
    A("| 파일 설치 | %s | %d files |" % ("OK" if (res.get("install") or {}).get("ok") else "FAIL", len((res.get("install") or {}).get("files") or [])))
    tb = res.get("test_block") or {}
    A("| test_block | %s | blocks %s, checks %s, failed %s |" % ("OK" if tb.get("ok") else "FAIL", tb.get("blocks"), tb.get("checks"), tb.get("failed")))
    tbr = res.get("test_bridge") or {}
    A("| test_bridge | %s | passed %s / failed %s |" % ("OK" if tbr.get("ok") else "FAIL", tbr.get("passed"), tbr.get("failed")))
    for key, name in (("recipe_smoke", RECIPE), ("recipe_smoke_night", RECIPE_NIGHT), ("recipe_smoke_v2", RECIPE_V2), ("recipe_smoke_v1", RECIPE_V1)):
        r, d = smoke(key)
        A("| recipe_smoke `%s` | %s | passed %s / failed %s, commands %s/%s, objects %s |" % (
            name, "OK" if r.get("ok") else "FAIL", d.get("passed"), d.get("failed"),
            d.get("commands_ok"), d.get("commands_total"), (d.get("summary") or {}).get("objects_count")))
    if res.get("skip_stills"):
        A("| 스틸 | SKIP | |")
    else:
        A("| EEVEE 스틸 3장 (f1/f75/f150, 1080x1920) | %s | %s |" % ("OK" if st.get("ok") else "FAIL", ", ".join(
            "%s (%s B, luma=%s)" % ((s_.get("repo_path") or "").split("/")[-1], s_.get("bytes"), s_.get("mean_luma"))
            for s_ in (st.get("stills") or [])) or "-"))
    if res.get("skip_video"):
        A("| MP4 | SKIP | |")
    else:
        pr = vd.get("probe") or {}
        A("| 5초 MP4 (1-150f) | %s | frames %s, %sx%s, fps %s, %s B, %s |" % (
            "OK" if vd.get("ok") else "FAIL", vd.get("rendered"), pr.get("width"), pr.get("height"), pr.get("fps"),
            vd.get("mp4_bytes"), pr.get("codec")))
    for cam, cv in (res.get("cams") or {}).items():
        A("| 카메라 `%s` 스틸+3초 클립 | %s | stills %s, mp4 %s B, %s |" % (
            cam, "OK" if cv.get("ok") else "FAIL",
            ", ".join((x_.get("repo_path") or "").split("/")[-1] for x_ in ((cv.get("still") or {}).get("stills") or [])) or "-",
            (cv.get("video") or {}).get("mp4_bytes"), ((cv.get("video") or {}).get("probe") or {}).get("width")))
    A("")
    A("## #455 보정 요약")
    A("")
    A("- 건물(#456): 파크원 프레임 딥레드 `#6B1420`(metallic 0.8, roughness 0.35) + 청록 유리 `#1B3E5E~#2C6B8F`. 신축 커튼월 유리 `#13242E~#1E2C3A`(roughness 0.04, metallic 0.35, Raytraced Transmission 0.4, 패널 톤 변화 0.85) + 무광 알루미늄 `#9AA4AE`. 구축 오피스 stone 베이지/회색 화강암 `#9C9482`/`#8C8A84` + 어두운 창 `#0A1420` reveal. Facade facade_mix 0.4·normal 0.9·회청 tint. 가로수 전부 은행잎 재질(`*trees*` 와일드카드), 배경 매스 좌 청록유리/우 따뜻한 벽돌.\n")
    A("- EEVEE(s3.canyon_day_eevee): Raytracing ON, Fast GI = GLOBAL_ILLUMINATION(ray 4 / step 12), TAA 128 samples, Shadow Rays 2 / Steps 8, 유리 `use_raytrace_refraction` ON.")
    A("- 도로(s1.canyon_day_details): 황색 중앙선·흰 점선(3m/5m)·가장자리선·정지선·방향 화살표·사선, 4구 신호등+보행자 신호, 가로등 LED 헤드(발광 0), 은행나무 수관 높이 ~9m, 연석 `#9A9C9E`.")
    A("")
    A("## 건물별 재질 (s2.canyon_day_facade)")
    A("")
    A("| macro | mode | 벽색 | 유리색 | 벽 rough/metal | 유리 rough/metal/IOR | 텍스처 | maps |")
    A("|---|---|---|---|---|---|---|---|")
    for k in sorted(sr):
        if not k.startswith("s2.canyon_day_facade|"):
            continue
        v = sr[k] or {}
        A("| %s | %s | %s | %s | %s/%s | %s/%s/%s | %s | %s |" % (
            k.split("|", 1)[1], v.get("mode"), v.get("wall_color"), v.get("glass_color"),
            v.get("wall_roughness"), v.get("wall_metallic"), v.get("glass_roughness"), v.get("glass_metallic"),
            v.get("glass_ior"), v.get("asset_id") or "procedural", ",".join(v.get("maps_used") or [])))
    A("")
    A("- 발광 노드는 만들지 않았고 Emission Strength 는 0 이다(블록 코드 기준).")
    A("- warnings: %s · 외부 이미지: %s" % (sm.get("warnings_count"), sm.get("external_images")))
    A("")
    p = repo_reports / REPORT_NAME
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return str(p)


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
    res["recipe_smoke_night"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir, RECIPE_NIGHT)
    rsn = res["recipe_smoke_night"].get("data") or {}
    log("recipe_smoke night_v1 ok=%s passed=%s failed=%s" % (res["recipe_smoke_night"].get("ok"), rsn.get("passed"), rsn.get("failed")))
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
    if not a.skip_stills and final_snap and os.path.isfile(final_snap):
        base_snap = (res.get("stills") or {}).get("used_snapshot") or final_snap
        res["cams"] = run_cams(studio, blender, base_snap, out_dir, repo_reports, no_video=a.skip_video)
        for _c, _r in res["cams"].items():
            log("cam %s ok=%s still=%s clip=%s" % (_c, _r.get("ok"), (_r.get("still") or {}).get("ok"), (_r.get("video") or {}).get("ok")))
    if a.gui_smoke:
        res["gui_smoke"] = run_gui_smoke(studio, a.python, out_dir)
        log("gui_smoke ok=%s" % res["gui_smoke"].get("ok"))
    res["seconds"] = round(time.time() - t0, 1)
    ok = bool(res["install"].get("ok") and res["prereq"].get("ok") and res["driver"].get("dry_run_ok")
              and res["test_block"].get("ok") and res["test_bridge"].get("ok") and res["recipe_smoke"].get("ok")
              and res["recipe_smoke_v2"].get("ok") and res["recipe_smoke_v1"].get("ok") and res["recipe_smoke_night"].get("ok")
              and (res["extension"].get("ok") or res["extension"].get("skipped"))
              and (a.skip_stills or (res.get("stills") or {}).get("ok"))
              and (a.skip_video or (res.get("video") or {}).get("ok"))
              and (a.skip_stills or all(v.get("ok") for v in (res.get("cams") or {"x": {"ok": False}}).values())))
    res["ok"] = ok
    sr = res["stage_results"]
    fk = [k for k in sr if k.startswith("s2.canyon_day_facade|")]
    res["result_line"] = {
        "ok": ok, "blocks": res["test_block"].get("blocks"),
        "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)),
        "recipe_checks_day": "%s/%s" % (rsd.get("passed"), len(rsd.get("checks") or [])),
        "commands_day": "%s/%s" % (rsd.get("commands_ok"), rsd.get("commands_total")),
        "recipe_checks_night": "%s/%s" % (rsn.get("passed"), len(rsn.get("checks") or [])),
        "recipe_checks_v2": "%s/%s" % (rs2.get("passed"), len(rs2.get("checks") or [])),
        "recipe_checks_v1": "%s/%s" % (rs1.get("passed"), len(rs1.get("checks") or [])),
        "objects": summary.get("objects_count"), "materials": summary.get("materials_count"),
        "assets_used": sm.get("assets_used"), "external_images": sm.get("external_images"),
        "warnings": sm.get("warnings_count"),
        "facade_macros": len(fk),
        "facade_assets": sorted({(sr[k] or {}).get("asset_id") for k in fk} - {None}),
        "stills": len((res.get("stills") or {}).get("stills") or []),
        "video_ok": (res.get("video") or {}).get("ok"), "video_frames": (res.get("video") or {}).get("rendered"),
        "mp4_bytes": (res.get("video") or {}).get("mp4_bytes"),
        "cams": {c: bool(v.get("ok")) for c, v in (res.get("cams") or {}).items()},
        "cam_mp4_bytes": {c: (v.get("video") or {}).get("mp4_bytes") for c, v in (res.get("cams") or {}).items()},
        "seconds": res["seconds"], "gui_smoke": (res.get("gui_smoke") or {}).get("ok"),
        "extension_installed": (res.get("extension") or {}).get("installed"),
    }
    (out_dir / RESULT_NAME).write_text(
        json.dumps({k: v for k, v in res.items() if k not in ("recipe_smoke", "recipe_smoke_v2", "recipe_smoke_v1", "recipe_smoke_night", "stage_results")} | {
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
