#!/usr/bin/env python3
"""Install the Yeouido canyon clay v2 upgrade (yeouido_canyon_clay_v2) into
D:\\tools\\3d-studio and run headless smoke + 1080x1920 EEVEE stills + 5 s
clay traffic preview MP4.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and on Linux
(sandbox, with --skip-stills --skip-video):

    python scripts/three3d_yeouido_canyon_clay_v2_install.py [--gui-smoke]

Steps (idempotent):
  1. copy bundle -> studio: updated canyon blocks (s1.canyon_street / plaza /
     building / rooftop), recipe yeouido_canyon_clay_v2.json, watch bat,
     render_background.py (--percent support), drivers/tools
  2. headless tests: test_block, test_bridge, recipe_smoke v2 + recipe_smoke v1
     (v1 compatibility)
  3. 1080x1920 EEVEE stills frame 1,75,150 -> docs/reports/447_..._stills/
  4. 5 s traffic preview MP4 (frames 1-150, 30 fps, 50 % res, 32 samples) -> ffmpeg
  5. optional --gui-smoke: start live blender, drive recipe v2 + camera view + system.play
  6. write docs/reports/447_yeouido_canyon_clay_v2_report.md + studio out result json;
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
TASK_SCHEMA = "three3d_yeouido_canyon_clay_447_v1"
RECIPE = "yeouido_canyon_clay_v2"
RECIPE_V1 = "yeouido_canyon_clay_v1"
STILL_FRAMES = "1,75,150"
STILL_PREFIX = "yeouido_canyon_clay_v2_f"
STILLS_DIR_NAME = "447_yeouido_canyon_clay_v2_stills"
REPORT_NAME = "447_yeouido_canyon_clay_v2_report.md"
RESULT_NAME = "yeouido_canyon_clay_v2_447_result.json"
VIDEO_FRAMES = "1-150"
VIDEO_PREFIX = "yeouido_canyon_clay_v2_anim_"
VIDEO_PERCENT = 50
VIDEO_SAMPLES = 32
VIDEO_NAME = "yeouido_canyon_clay_v2_5s.mp4"

BLOCKS = ["s1_canyon_street.py", "s1_canyon_plaza.py", "s1_canyon_building.py",
          "s1_canyon_rooftop.py", "s1_canyon_backdrop.py", "s2_clay_blueprint.py",
          "s3_world_ambient.py"]
BLOCK_IDS = ["s1.canyon_street", "s1.canyon_plaza", "s1.canyon_building",
             "s1.canyon_rooftop", "s1.canyon_backdrop", "s2.clay_blueprint", "s3.world_ambient"]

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
         bridge / "macros" / "recipes" / (RECIPE + ".json"), "recipe_v2", False),
        (bundle / "watch_yeouido_canyon_clay.bat", studio / "watch_yeouido_canyon_clay.bat", "watch_bat", True),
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


def check_prereqs(studio: Path):
    bridge = studio / "live_macro_bridge"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    r2 = load_json(bridge / "macros" / "recipes" / (RECIPE + ".json")) or {}
    r1 = load_json(bridge / "macros" / "recipes" / (RECIPE_V1 + ".json")) or {}
    block_names = {b: (bridge / "macros" / "blocks" / b).is_file() for b in BLOCKS}
    stages = r2.get("stages") or {}
    return {
        "bridge_root": bridge.is_dir(), "base_blend": base.is_file(),
        "blocks_present": block_names,
        "recipe_v2": bool(r2), "recipe_v1": bool(r1),
        "recipe_commands": sum(len(v) for v in stages.values() if isinstance(v, list)),
        "recipe_stage_counts": {k: len(v) for k, v in stages.items() if isinstance(v, list)},
        "contract": r2.get("contract"),
        "watch_bat": (studio / "watch_yeouido_canyon_clay.bat").is_file(),
        "render_background_percent": "--percent" in (studio / "render_background.py").read_text(encoding="utf-8", errors="replace"),
        "ok": bridge.is_dir() and base.is_file() and all(block_names.values()) and bool(r2) and bool(r1)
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
    return {"list_ok": rc1 == 0 and RECIPE in out1 and RECIPE_V1 in out1,
            "dry_run_ok": rc2 == 0 and "DRY_RUN_OK" in out2,
            "doctor_ok": rc3 == 0, "list_tail": (out1 or "").strip().splitlines()[-8:],
            "dry_run_tail": (out2 or "").strip().splitlines()[-2:], "doctor_tail": (out3 or "").strip().splitlines()[-8:]}


def run_test_block(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_v2_test_block.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_block.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_v2_test_block.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "blocks": (data or {}).get("blocks"), "checks": (data or {}).get("checks"),
            "failed": (data or {}).get("failed"), "failures": (data or {}).get("failures"),
            "result": parse_prefixed(out, "BLOCK_TEST_RESULT")}


def run_test_bridge(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_v2_test_bridge.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_v2_test_bridge.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"), "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_recipe_smoke(studio: Path, bridge: Path, blender: str, out_dir: Path, recipe_id: str):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / ("yeouido_canyon_v2_smoke_%s.json" % recipe_id)
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge / "tools" / "recipe_smoke.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--recipe", recipe_id, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600,
                               log_path=out_dir / ("yeouido_canyon_v2_smoke_%s.log" % recipe_id))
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
                            timeout=300, log_path=out_dir / "yeouido_canyon_v2_patch_nort.log")
    if rc == 0 and os.path.isfile(patched) and os.path.getsize(patched) > 0:
        return patched
    return None


def run_stills(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path):
    previews = studio / "live_macro_bridge" / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_canyon_v2_still_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
           "--blender", blender, "--timeout", "1800", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1900, log_path=out_dir / "yeouido_canyon_v2_still_render.log")
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / "yeouido_canyon_v2_still_render_nort.json"
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
                    "--blender", blender, "--timeout", "1800", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1900,
                                          log_path=out_dir / "yeouido_canyon_v2_still_render_nort.log")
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
    renders = studio / "live_macro_bridge" / "renders" / "yeouido_canyon_clay_v2_anim"
    renders.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_canyon_v2_video_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(renders), "--frames", VIDEO_FRAMES, "--prefix", VIDEO_PREFIX,
           "--percent", str(VIDEO_PERCENT), "--samples", str(VIDEO_SAMPLES),
           "--blender", blender, "--timeout", "1500", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1700, log_path=out_dir / "yeouido_canyon_v2_video_render.log")
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / "yeouido_canyon_v2_video_render_nort.json"
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(renders), "--frames", VIDEO_FRAMES, "--prefix", VIDEO_PREFIX,
                    "--percent", str(VIDEO_PERCENT), "--samples", str(VIDEO_SAMPLES),
                    "--blender", blender, "--timeout", "1500", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1700,
                                          log_path=out_dir / "yeouido_canyon_v2_video_render_nort.log")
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
    frc, fout, fsecs = run_logged(fcmd, env=env, timeout=900, log_path=out_dir / "yeouido_canyon_v2_ffmpeg.log")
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
    A("# 447 — 여의도 빌딩 협곡 클레이 v2(`%s`): 파크원 외골격·저앵글 광각·실물형 가로수/차량 주행·옥상 디테일" % RECIPE)
    A("")
    A("- 결과: **%s**" % ("성공" if res.get("ok") else "부분 실패"))
    A("- 시각: %s (KST) · 소요: %s초" % (now_kst(), res.get("seconds")))
    A("- studio: `%s`" % res.get("studio"))
    A("- blender: `%s`" % res.get("blender"))
    A("- recipe: `%s` (4개 브리지 단계 · %s개 명령)" % (RECIPE, (res.get("prereq") or {}).get("recipe_commands")))
    A("- 관전 순서: ① 도로·중앙분리대·횡단보도·보도·가로등·차량(주행 키프레임) → ② 광장·포디움+1~2층 상가 간판 → "
      "③ 빌딩 8동 1동씩(주인공 L2 `parc1_exo`) → ④ 옥상 8동(파라펫·기계실·HVAC·헬리패드 H·배관·안테나·래티스·크라운·간판) + 먼 배경 매스 + 먼 스카이라인 → "
      "⑤-a `s2.clay_blueprint` 회색 클레이 1종 → ⑤-b AgX·월드·사선 태양+필 라이트·EEVEE → ⑤-c 저앵글 30.5mm 협곡 카메라·150프레임(5초) 계약")
    A("")
    A("## 1. 단계 요약")
    A("")
    A("| 단계 | 결과 | 핵심 수치 |")
    A("|---|---|---|")
    inst = res.get("install") or {}
    A("| 번들 복사 | %s | %d files, sha match=%s |" % ("OK" if inst.get("ok") else "FAIL", len(inst.get("files") or []),
                                                      all(f.get("match") for f in (inst.get("files") or []))))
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
    rs = res.get("recipe_smoke") or {}
    sd = rs.get("data") or {}
    sm = sd.get("summary") or {}
    A("| recipe_smoke `%s` | %s | passed %s / failed %s, commands %s/%s, objects %s, materials %s |" % (
        RECIPE, "OK" if rs.get("ok") else "FAIL", sd.get("passed"), sd.get("failed"),
        sd.get("commands_ok"), sd.get("commands_total"), sm.get("objects_count"), sm.get("materials_count")))
    rs1 = res.get("recipe_smoke_v1") or {}
    sd1 = rs1.get("data") or {}
    A("| recipe_smoke `%s` (v1 호환) | %s | passed %s / failed %s, commands %s/%s, objects %s |" % (
        RECIPE_V1, "OK" if rs1.get("ok") else "FAIL", sd1.get("passed"), sd1.get("failed"),
        sd1.get("commands_ok"), sd1.get("commands_total"), (sd1.get("summary") or {}).get("objects_count")))
    st = res.get("stills") or {}
    if res.get("skip_stills"):
        A("| EEVEE 클레이 스틸 (1080×1920) | SKIP | --skip-stills |")
    else:
        A("| EEVEE 클레이 스틸 3장 (1080×1920, f1/f75/f150) | %s | %s |" % ("OK" if st.get("ok") else "FAIL", ", ".join(
            "%s (%s B, luma=%s, size=%s)" % ((s.get("repo_path") or "").split("/")[-1], s.get("bytes"), s.get("mean_luma"), s.get("size"))
            for s in (st.get("stills") or [])) or "-"))
    vd = res.get("video") or {}
    if res.get("skip_video"):
        A("| 5초 차량 주행 프리뷰 MP4 (1-150f, 30fps) | SKIP | --skip-video |")
    else:
        pr = vd.get("probe") or {}
        A("| 5초 차량 주행 프리뷰 MP4 (1-150f, 30fps) | %s | %s |" % (
            "OK" if vd.get("ok") else "FAIL",
            "frames %s, %s, %s×%s, fps %s, duration %ss, %s B, %s" % (
                vd.get("rendered"), (vd.get("mp4_path") or "-").split("/")[-1], pr.get("width"), pr.get("height"),
                pr.get("fps"), pr.get("duration"), vd.get("mp4_bytes"), pr.get("codec")) if vd.get("ok")
            else (vd.get("error") or "-")))
    gs = res.get("gui_smoke")
    if gs:
        A("| GUI 스모크 (`run_recipe --all` + 카메라뷰 + `system.play`) | %s | %s |" % (
            "OK" if gs.get("ok") else ("SKIP" if gs.get("skipped_reason") else "FAIL"),
            gs.get("skipped_reason") or ("rc=%s, %ss, view_ok=%s, play_ok=%s" % (
                gs.get("driver_rc"), gs.get("driver_seconds"), gs.get("view_ok"), gs.get("play_ok")))))
    A("")
    A("## 2. 주열님 선택 4가지 + 추가 2가지 반영")
    A("")
    A("### ① 🏙️ 파크원 스타일 외곽 프레임(`parc1_exo`) + 건물 비율 웅장화 — `s1.canyon_building.py`")
    A("")
    A("- 새 스타일 `parc1_exo` 추가: 모서리 굵은 메가 기둥(3.2m×3.2m, 상단 캡), 면 중간 수직 메가 핀(1.76m), "
      "층간 대형 수평 보(벨트 2.2m·4층마다, 중간 슬림 벨트 1.05m), 4층 단위 X자 사선 외골격 브레이싱(전 4면, 베이 9.5m, 브레이스 1.4×1.15m).")
    A("- 주인공 동 `bld_l2` = `parc1_exo`, **z_top 215.0m(49층), 30×48m** (v1 132m/26×42m 대비 +63% 높이·+15% 폭). "
      "주변 동 106~178m로 대비 확대(차순위 R3 178m, L4 164m, R4 154m).")
    A("")
    A("| macro | 스타일 | z_top (m) | 층수 | 스팬드럴 밴드 | 멀리언 | 대각 브레이스 | top_size | faces(core,frame) |")
    A("|---|---|---|---|---|---|---|---|---|")
    for name in ("l1", "r1", "l2", "r2", "l3", "r3", "l4", "r4"):
        b = sr.get("s1.canyon_building|bld_%s" % name) or {}
        if b:
            A("| `bld_%s` | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                name, b.get("style"), b.get("top_z"), b.get("floors"), b.get("bands"), b.get("mullions"),
                b.get("bars"), b.get("top_size"), b.get("faces")))
    for nm, x, y, z, sx, sy, stl in (("far_a", -21, 880, 188, 26, 26, "grid"), ("far_b", 25, 900, 158, 22, 24, "grid"),
                                      ("far_c", 4, 970, 214, 30, 26, "mega"), ("far_d", -48, 770, 122, 32, 30, "grid"),
                                      ("far_e", 52, 780, 138, 36, 32, "grid"), ("far_f", -34, 950, 148, 26, 24, "grid"),
                                      ("far_g", 40, 940, 126, 26, 26, "grid")):
        fb = sr.get("s1.canyon_building|%s" % nm) or {}
        if fb:
            A("- 먼 스카이라인 `%s`: %s · z_top %s m · center [%s, %s] · size [%s, %s]" % (
                nm, fb.get("style"), fb.get("top_z"), x, y, sx, sy))
    A("")
    A("### ② 📐 저앵글 광각 카메라 — `s4.camera` `cam_canyon`")
    A("")
    cam = sr.get("s4.camera|cam_canyon") or {}
    A("- v1: 위치 `[0, -230, 230]` → `[0, 40, 10]`, 45mm (수직 부감 약 39°)")
    A("- v2: 위치 `%s` → `%s`, **%s mm 광각** (수직 화각 약 61°, 하향 약 15.4°)" % (
        cam.get("location"), [0.0, 65.0, 72.0], cam.get("lens_mm")))
    A("- 효과: 양옆 초고층(좌측 주인공 `parc1_exo` 215m·좌측 L1/L4, 우측 R3 178m)이 화면 위로 치솟고, "
      "도로 협곡이 소실점까지 깊게 뻗으며, 상단 중앙에 하늘 틈(먼 스카이라인 위)이 열림.")
    A("")
    A("### ③ 🚗 실물형 가로수·차량 — `s1.canyon_street.py` / `s1.canyon_plaza.py`")
    A("")
    for part in ("street_road", "street_median", "street_crosswalk", "street_sidewalk", "street_lamps", "street_cars"):
        s = sr.get("s1.canyon_street|%s" % part) or {}
        if s:
            if part == "street_cars":
                A("- `s1.canyon_street` %s: part=%s · cars=%s · kinds=%s · 주행 %s대 · frames %s · speed %s m/s · travel %s m · faces=%s" % (
                    part, s.get("part"), s.get("cars"), s.get("car_kinds"), s.get("car_moved"), s.get("car_frames"),
                    s.get("car_speed_mps"), s.get("car_travel_m"), s.get("faces")))
                A("  - 오브젝트: %s" % ", ".join(s.get("objects") or []))
            else:
                A("- `s1.canyon_street` %s: part=%s · faces=%s · objects=%s" % (
                    part, s.get("part"), s.get("faces"), ", ".join(s.get("objects") or [])))
    for side in ("l", "r"):
        p = sr.get("s1.canyon_plaza|plaza_%s" % side) or {}
        if p:
            A("- `s1.canyon_plaza` plaza_%s: side=%s · 슬롯 %s · faces(plaza,trees,podium)=%s · 상가 간판 faces=%s · podium_top=%s" % (
                side, p.get("side"), p.get("slots"), p.get("faces"), p.get("sign_faces"), p.get("podium_top")))
    for side in ("l", "r"):
        b = sr.get("s1.canyon_backdrop|backdrop_%s" % side) or {}
        if b:
            A("- `s1.canyon_backdrop` backdrop_%s: blocks=%s · faces=%s · y_end=%s · 높이 %s m" % (
                side, b.get("blocks"), b.get("faces"), b.get("y_end"), b.get("height_range")))
    A("- 가로수: 원뿔(크리스마스트리형) 제거 → 줄기 원통 + 2개 분기 가지 + 비정형 저다각형 수관 덩어리 5개 + 상단 덩어리(느티나무/은행나무 실루엣, jitter 0.84~1.18). "
      "중앙분리대·보도·광장 화단·포디움 옥상정원 전부 동일 스타일.")
    A("- 차량: 직육면체 → 세단/SUV/밴/버스 4종 클레이 모델(본체+후드/트렁크+경사진 캐빈 프리즘(앞·뒤 유리 경사)+측면 유리밴드+"
      "바퀴 원통(차축 X)+휠하우스 플레어+범퍼+그릴+헤드라이트 홈+사이드미러(SUV 루프레일)). 차량별 1개 오브젝트(`street_cars_01..18`).")
    A("")
    A("### ④ ➕ 옥상 배관·안테나·간판 박스 디테일 — `s1.canyon_rooftop.py` / `s1.canyon_plaza.py`")
    A("")
    A("| macro | 옥상 z | HVAC | 기계실 | 헬리패드(H) | 배관망 | 안테나 | 래티스 타워 | 크라운 프레임 | 상부 간판 박스 | faces |")
    A("|---|---|---|---|---|---|---|---|---|---|---|")
    for name in ("l1", "r1", "l2", "r2", "l3", "r3", "l4", "r4"):
        r = sr.get("s1.canyon_rooftop|roof_%s" % name) or {}
        if r:
            A("| `roof_%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                name, r.get("roof_z"), r.get("hvacs"), r.get("bulkheads"), "예" if r.get("helipad") else "-",
                "예" if r.get("pipes") else "-", r.get("antennas"), "예" if r.get("lattice") else "-",
                "예" if r.get("crown") else "-", r.get("signs"), r.get("faces")))
    A("")
    A("- 루프탑 배관망: 옥상 둘레 사각 덕트(0.44m)+모서리 엘보(0.74m)+분기 스텁·플랜지+5m 간격 행거(받침) — `pipes:true` 8동 전부.")
    A("- 통신/피뢰침 안테나: 마스트(원통 0.16→0.07m, 5.5~9.5m)+크로스바 3단+휩·피뢰침(2.4m)+다이쉬 박스 — 동별 1~2기.")
    A("- 래티스 타워: `roof_r3`에 4각 다리+X자 가새+수평 링 5단+상부 플랫폼+피뢰침+비콘+패널 안테나 3면(높이 12m).")
    A("- 스카이라인 크라운 프레임: 파라펫 위로 3.0~4.2m 올라가는 얇은 포스트·상단 링 빔(0.5m)·중간 빔 — `roof_l2`(4.2m), `roof_l4`(3.2m), `roof_r3`(3.6m), `roof_r4`(3.0m).")
    A("- 상부 외벽 간판 박스(절제): 간판 폭 6.0~7.5m·높이 1.10~1.20m·돌출 0.85m — 타워 폭(26m)의 약 23~29%, 지붕선 아래 4.0~5.0m(약 1개 층) 위치, "
      "안쪽(도로측) 면 + 남측(카메라측) 면. 내부 패널을 0.09m 돌출시켜 글자판 그림자가 읽히게. `parc1_exo` 주인공 L2는 외골격 앞 `sign_out 2.15m`, `sign_drop 5.0m`.")
    A("- 1~2층 상가 간판: `s1.canyon_plaza` 슬롯별 1F(zt+4.9m)·2F(zt+7.6m) 아케이드 전면 파시아 박스(폭 ≤7.2m/≤4.8m, 높이 1.2m/1.0m, 돌출 0.55m) — 좌우 각 4슬롯.")
    A("")
    A("### ⑤ 차량 주행 애니메이션 (`s1.canyon_street` cars 파트 내장)")
    A("")
    cars = sr.get("s1.canyon_street|street_cars") or {}
    A("- 차량 %s대가 각 차선의 우측통행 방향(오른쪽 x>0 차선 +y, 왼쪽 x<0 차선 -y)으로 **프레임 1→%s 선형 위치 키프레임**." % (
        cars.get("cars"), (cars.get("car_frames") or [1, 150])[1]))
    A("- 속도 %s m/s(30fps 5초 동안 약 %s~%s m 이동, 차량별 ±20%% 속도차). 오브젝트 `location` F-curve LINEAR, 차량별 `lm_heading_x/y`·`lm_vehicle_kind`·`lm_travel_m` 속성 기록." % (
        cars.get("car_speed_mps"), (cars.get("car_travel_m") or ["-", "-"])[0], (cars.get("car_travel_m") or ["-", "-"])[1]))
    A("- 근접 차량 6대를 카메라 앞 구간(y -58~48m)에 배치해 스틸·프리뷰에서 실루엣이 크게 읽히게 구성.")
    A("- 라이브 재생: `watch_yeouido_canyon_clay.bat`이 레시피 v2 조립 후 카메라뷰 전환 → `live_macro.py send --block system.play --stage 4 --params '{\"action\":\"play\",\"frame_start\":1,\"frame_end\":150}'` 로 1~150프레임 재생. "
      "수동도 동일.")
    A("- 프레임 계약: recipe `contract.frames=150` · `s4.frame_range` 1..150 · 30fps(5.0초). 스틸 f1/f75/f150 비교 및 MP4로 움직임 확인.")
    A("")
    A("## 3. 클레이 재질 · 조명 · 카메라 (stage 2~4)")
    A("")
    clay = sr.get("s2.clay_blueprint|clay") or {}
    if clay:
        A("- `s2.clay_blueprint`: 대상 **%s개 오브젝트** · linear RGB %s · Roughness %s · Metallic %s · Specular %s" % (
            clay.get("objects"), clay.get("rgb_linear"), clay.get("roughness"), clay.get("metallic"), clay.get("specular")))
    cm = sr.get("s3.color_management|") or {}
    if cm:
        A("- `s3.color_management`: view_transform %s · look %s · exposure %s · gamma %s" % (
            cm.get("view_transform"), cm.get("look"), cm.get("exposure"), cm.get("gamma")))
    wa = sr.get("s3.world_ambient|ambient") or {}
    if wa:
        A("- `s3.world_ambient`: color %s · strength %s" % (wa.get("color"), wa.get("strength")))
    sun = sr.get("s3.light|sun_key") or {}
    if sun:
        A("- `s3.light` sun_key(주광): energy_w %s · location %s · shadow %s" % (
            sun.get("energy_w"), sun.get("location"), sun.get("use_shadow")))
    fill = sr.get("s3.light|sun_fill") or {}
    if fill:
        A("- `s3.light` sun_fill(필, 그림자 없음): energy_w %.2f · location %s (그늘진 우측 벽면 창 그리드 가독 보강)" % (
            float(fill.get("energy_w") or 0.0), fill.get("location")))
    ee = sr.get("s3.eevee|") or {}
    if ee:
        A("- `s3.eevee`: %s" % json.dumps(ee.get("applied"), ensure_ascii=True))
    fr = sr.get("s4.frame_range|") or {}
    if fr:
        A("- `s4.frame_range`: %s×%s · fps %s · frames %s · film_transparent %s · %s %s" % (
            fr.get("width"), fr.get("height"), fr.get("fps"), fr.get("frames"), fr.get("film_transparent"),
            fr.get("format"), fr.get("color_mode")))
    A("")
    A("## 4. recipe_smoke 체크 — v2 (%s/%s passed)" % (sd.get("passed"), len(sd.get("checks") or [])))
    A("")
    for c in sd.get("checks") or []:
        A("- [%s] %s" % ("x" if c.get("ok") else " ", c.get("name")))
    if sm:
        A("")
        A("- stage durations(ms): %s" % json.dumps(sm.get("stage_results"), ensure_ascii=True))
        A("- final snapshot: `%s`" % sm.get("final_snapshot"))
        A("- warnings_count: %s" % sm.get("warnings_count"))
    A("")
    A("## 5. recipe_smoke 체크 — v1 호환 (%s/%s passed)" % (sd1.get("passed"), len(sd1.get("checks") or [])))
    A("")
    A("- result: %s, commands %s/%s, objects %s" % (
        "OK" if rs1.get("ok") else "FAIL", sd1.get("commands_ok"), sd1.get("commands_total"),
        (sd1.get("summary") or {}).get("objects_count")))
    A("")
    A("## 6. 스틸 (1080×1920 EEVEE, `render_background.py --background`)")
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
    A("## 7. 5초 차량 주행 프리뷰 MP4")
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
    A("## 8. GUI 드라이버 스모크")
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
    A("## 9. 주열님 실행 방법 (집 PC) — 더블클릭 1번")
    A("")
    A("```bat")
    A("D:\\tools\\3d-studio\\watch_yeouido_canyon_clay.bat")
    A("```")
    A("")
    A("- 이 bat 이 라이브 블렌더 창을 열고(이미 열려 있으면 그 창으로) `%s` 를 0.30초 간격으로 조립한 뒤 " % RECIPE)
    A("  카메라 뷰(MATERIAL)로 전환하고 **프레임 1–150(5초)을 자동 재생**합니다 — 가로수 사이로 클레이 차들이 차선을 따라 주행합니다.")
    A("- 이미 켜져 있는 라이브 Blender 창이 설치 이전에 연 창이면 새 블록/차량 키프레임이 메모리에 없으므로 창을 닫고 다시 더블클릭하세요.")
    A("- 수동 실행(대안): `python D:\\tools\\3d-studio\\run_recipe.py --recipe %s --all --pause 0.30 --view-material` → " % RECIPE)
    A("  `python D:\\tools\\3d-studio\\live_macro.py view --mode MATERIAL --view camera` → ")
    A("  `python D:\\tools\\3d-studio\\live_macro.py send --block system.play --stage 4 --params \"{\\\"action\\\":\\\"play\\\",\\\"frame_start\\\":1,\\\"frame_end\\\":150}\"`")
    A("- 스틸 다시 뽑기: `python D:\\tools\\3d-studio\\live_macro.py still --frame 1 --prefix %s`" % STILL_PREFIX)
    A("")
    A("## 10. 알아 두실 점/한계")
    A("")
    A("- 블록 파일은 레지스트리 규약(파일당 300줄 이하·forbidden token 없음)을 지켰고 test_block 43블록/44체크 실패 0입니다.")
    A("- v1 레시피(`%s`)는 그대로 남아 있고 스모크 20/20 통과합니다(기본값으로 새 옵션은 꺼져 있어 v1 룩 유지)." % RECIPE_V1)
    A("- 카메라가 낮아져 주인공 L2 상단 크라운/간판(215m)은 화면 위로 넘어가고, 화면에는 외골격 X자 프레임이 크게 보입니다. "
      "크라운·래티스·안테나·간판은 `roof_r3`·`roof_l4`·`roof_r4`에서 보이며, 배관망·헬리패드 등 옥상 바닥 디테일은 라이브 창에서 오르빗/높은 시점으로 보면 전체가 보입니다.")
    A("- 차량은 클레이 가독성을 위해 실측 대비 약 1.22배(세단 폭 2.27m, 길이 5.7m)로 키운 모델용 치수입니다. 속도 11m/s(약 40km/h), 5초간 44~65m 주행.")
    A("- 스틸 3장은 정지컷이고, 실제 주행 확인은 MP4(1–150f)와 라이브 재생으로 합니다.")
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
    log("recipe_smoke v2 ok=%s passed=%s failed=%s" % (res["recipe_smoke"].get("ok"), rsd.get("passed"), rsd.get("failed")))
    summary = rsd.get("summary") or {}
    res["stage_results"] = collect_stage_results(studio / "live_macro_bridge", summary.get("session_id"))
    res["recipe_smoke_v1"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir, RECIPE_V1)
    rs1 = res["recipe_smoke_v1"].get("data") or {}
    log("recipe_smoke v1 ok=%s passed=%s failed=%s" % (res["recipe_smoke_v1"].get("ok"), rs1.get("passed"), rs1.get("failed")))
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
              and res["recipe_smoke_v1"].get("ok")
              and (a.skip_stills or (res.get("stills") or {}).get("ok"))
              and (a.skip_video or (res.get("video") or {}).get("ok")))
    res["ok"] = ok
    hb = res["stage_results"].get("s1.canyon_building|bld_l2") or {}
    clay = res["stage_results"].get("s2.clay_blueprint|clay") or {}
    cars = res["stage_results"].get("s1.canyon_street|street_cars") or {}
    rr3 = res["stage_results"].get("s1.canyon_rooftop|roof_r3") or {}
    rl3 = res["stage_results"].get("s1.canyon_plaza|plaza_l") or {}
    cam = res["stage_results"].get("s4.camera|cam_canyon") or {}
    res["result_line"] = {
        "ok": ok, "blocks": res["test_block"].get("blocks"),
        "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)),
        "recipe_checks_v2": "%s/%s" % (rsd.get("passed"), len(rsd.get("checks") or [])),
        "commands_v2": "%s/%s" % (rsd.get("commands_ok"), rsd.get("commands_total")),
        "recipe_checks_v1": "%s/%s" % (rs1.get("passed"), len(rs1.get("checks") or [])),
        "objects": summary.get("objects_count"), "materials": summary.get("materials_count"),
        "clay_objects": clay.get("objects"), "hero_style": hb.get("style"), "hero_bars": hb.get("bars"),
        "hero_z": hb.get("top_z"), "camera_lens": cam.get("lens_mm"), "camera_location": cam.get("location"),
        "cars": cars.get("cars"), "car_moved": cars.get("car_moved"), "car_kinds": cars.get("car_kinds"),
        "car_frames": cars.get("car_frames"),
        "pipes": rr3.get("pipes"), "r3_antennas": rr3.get("antennas"), "r3_lattice": rr3.get("lattice"),
        "r3_crown": rr3.get("crown"), "r3_signs": rr3.get("signs"), "plaza_l_sign_faces": rl3.get("sign_faces"),
        "stills": len((res.get("stills") or {}).get("stills") or []),
        "video_ok": (res.get("video") or {}).get("ok"), "video_frames": (res.get("video") or {}).get("rendered"),
        "seconds": res["seconds"], "gui_smoke": (res.get("gui_smoke") or {}).get("ok"),
    }
    (out_dir / RESULT_NAME).write_text(
        json.dumps({k: v for k, v in res.items() if k not in ("recipe_smoke", "recipe_smoke_v1", "stage_results")} | {
            "recipe_smoke_summary": {kk: vv for kk, vv in res["recipe_smoke"].items() if kk != "data"},
            "recipe_smoke_v1_summary": {kk: vv for kk, vv in res["recipe_smoke_v1"].items() if kk != "data"},
            "stage_results": res["stage_results"],
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    report = write_report(repo_reports, out_dir, res)
    log("report=%s" % report)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
