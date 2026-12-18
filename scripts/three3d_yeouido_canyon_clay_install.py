#!/usr/bin/env python3
"""Install the Yeouido canyon clay-blueprint track (yeouido_canyon_clay_v1) into
D:\\tools\\3d-studio and run headless smoke + one 1080x1920 EEVEE clay still.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and on Linux (sandbox,
with --skip-stills):

    python scripts/three3d_yeouido_canyon_clay_install.py [--gui-smoke]

Steps (idempotent):
  1. copy bundle -> studio: 7 new blocks (s1.canyon_street / plaza / building /
     rooftop / backdrop, s2.clay_blueprint, s3.world_ambient), recipe
     yeouido_canyon_clay_v1.json, watch_yeouido_canyon_clay.bat, drivers
  2. headless tests: test_block.py, test_bridge.py, recipe_smoke.py --recipe yeouido_canyon_clay_v1
  3. 1080x1920 EEVEE clay still (frame 1) via render_background.py
     -> docs/reports/443_yeouido_canyon_clay_stills/yeouido_canyon_clay_v0001.png
  4. optional --gui-smoke: start start_live_blender.cmd, drive the recipe + camera view
  5. write docs/reports/443_yeouido_canyon_clay_report.md + studio out/...result.json; last line RESULT {...}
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
TASK_SCHEMA = "three3d_yeouido_canyon_clay_443_v1"
RECIPE = "yeouido_canyon_clay_v1"
STILL_FRAMES = "1"
STILL_PREFIX = "yeouido_canyon_clay_v"
STILLS_DIR_NAME = "443_yeouido_canyon_clay_stills"
REPORT_NAME = "443_yeouido_canyon_clay_report.md"
RESULT_NAME = "yeouido_canyon_clay_443_result.json"

NEW_BLOCKS = ["s1_canyon_street.py", "s1_canyon_plaza.py", "s1_canyon_building.py",
              "s1_canyon_rooftop.py", "s1_canyon_backdrop.py",
              "s2_clay_blueprint.py", "s3_world_ambient.py"]
NEW_BLOCK_IDS = ["s1.canyon_street", "s1.canyon_plaza", "s1.canyon_building",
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
        (bundle / "live_macro_bridge" / "macros" / "recipes" / (RECIPE + ".json"),
         bridge / "macros" / "recipes" / (RECIPE + ".json"), "recipe", False),
        (bundle / "watch_yeouido_canyon_clay.bat", studio / "watch_yeouido_canyon_clay.bat", "watch_bat", True),
        (bundle / "run_recipe.py", studio / "run_recipe.py", "driver", True),
        (bundle / "live_macro.py", studio / "live_macro.py", "live_macro_cli", True),
        (bundle / "live_macro_bridge" / "tools" / "recipe_smoke.py", bridge / "tools" / "recipe_smoke.py", "smoke_tool", False),
    ]
    for b in NEW_BLOCKS:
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
    recipe = load_json(bridge / "macros" / "recipes" / (RECIPE + ".json")) or {}
    block_names = {}
    for b in NEW_BLOCKS:
        p = bridge / "macros" / "blocks" / b
        block_names[b] = p.is_file()
    stages = recipe.get("stages") or {}
    return {
        "bridge_root": bridge.is_dir(),
        "base_blend": base.is_file(),
        "catalog": (studio / "assets" / "catalog.json").is_file(),
        "blocks_present": block_names,
        "recipe_commands": sum(len(v) for v in stages.values() if isinstance(v, list)),
        "recipe_stage_counts": {k: len(v) for k, v in stages.items() if isinstance(v, list)},
        "watch_bat": (studio / "watch_yeouido_canyon_clay.bat").is_file(),
        "ok": bridge.is_dir() and base.is_file() and all(block_names.values()) and "1" in stages and "4" in stages,
    }


def check_driver(studio: Path, python_exe: str):
    drv = studio / "run_recipe.py"
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    rc1, out1, _ = run_logged([python_exe, str(drv), "--list"], env=env, timeout=60)
    rc2, out2, _ = run_logged([python_exe, str(drv), "--recipe", RECIPE, "--all", "--dry-run"], env=env, timeout=60)
    rc3, out3, _ = run_logged([python_exe, str(drv), "--doctor", "--recipe", RECIPE], env=env, timeout=60)
    return {"list_ok": rc1 == 0 and RECIPE in out1, "dry_run_ok": rc2 == 0 and "DRY_RUN_OK" in out2,
            "doctor_ok": rc3 == 0, "list_tail": (out1 or "").strip().splitlines()[-6:],
            "dry_run_tail": (out2 or "").strip().splitlines()[-2:], "doctor_tail": (out3 or "").strip().splitlines()[-8:]}


def run_test_block(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_test_block.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_block.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_test_block.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "blocks": (data or {}).get("blocks"), "checks": (data or {}).get("checks"),
            "failed": (data or {}).get("failed"), "failures": (data or {}).get("failures"),
            "result": parse_prefixed(out, "BLOCK_TEST_RESULT")}


def run_test_bridge(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_test_bridge.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_canyon_test_bridge.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"), "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_recipe_smoke(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_canyon_recipe_smoke.json"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge / "tools" / "recipe_smoke.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--recipe", RECIPE, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600, log_path=out_dir / "yeouido_canyon_recipe_smoke.log")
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
    """Fallback: save a copy of the snapshot with EEVEE raytracing off, return its path."""
    patched = str(Path(snap).with_name(Path(snap).stem + "_nort.blend"))
    expr = ("import bpy; bpy.context.scene.eevee.use_raytracing=False; "
            "bpy.ops.wm.save_as_mainfile(filepath=%r)" % patched)
    rc, out, _ = run_logged([blender, "-b", "--factory-startup", snap, "--python-expr", expr],
                            timeout=300, log_path=out_dir / "yeouido_canyon_patch_nort.log")
    if rc == 0 and os.path.isfile(patched) and os.path.getsize(patched) > 0:
        return patched
    return None


def run_stills(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path):
    previews = studio / "live_macro_bridge" / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_canyon_still_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
           "--blender", blender, "--timeout", "1800", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1900, log_path=out_dir / "yeouido_canyon_still_render.log")
    data = load_json(rj) or {}
    used_snap = final_snap
    fallback_used = False
    if rc != 0 or not data.get("ok"):
        patched = _disable_raytracing(blender, final_snap, out_dir)
        if patched:
            rj2 = out_dir / "yeouido_canyon_still_render_nort.json"
            cmd2 = [sys.executable, str(studio / "render_background.py"), "--snapshot", patched,
                    "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
                    "--blender", blender, "--timeout", "1800", "--json", str(rj2)]
            rc2, out2, secs2 = run_logged(cmd2, env=env, timeout=1900,
                                          log_path=out_dir / "yeouido_canyon_still_render_nort.log")
            data2 = load_json(rj2) or {}
            if rc2 == 0 and data2.get("ok"):
                rc, out, secs, data = rc2, out2, secs2, data2
                used_snap = patched
                fallback_used = True
    stills = []
    for f in [int(x) for x in STILL_FRAMES.split(",")]:
        p = previews / ("%s%04d.png" % (STILL_PREFIX, f))
        if p.is_file() and p.stat().st_size > 0:
            stills.append({"frame": f, "source": str(p), "bytes": p.stat().st_size})
    stills_dir = repo_reports / STILLS_DIR_NAME
    stills_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for st in stills:
        src = Path(st["source"])
        dst = stills_dir / src.name
        shutil.copy2(src, dst)
        copied.append({"frame": st["frame"], "repo_path": "docs/reports/%s/%s" % (STILLS_DIR_NAME, src.name),
                       "bytes": dst.stat().st_size, "sha256": sha256_file(dst)[:16]})
    return {"ok": rc == 0 and len(stills) >= 1, "rc": rc, "seconds": secs, "result": data,
            "stills": copied, "used_snapshot": used_snap, "raytracing_fallback": fallback_used,
            "log_tail": (out or "").strip().splitlines()[-6:]}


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
    A("# 443 — 여의도 빌딩 협곡 회색 클레이 청사진(`%s`): 라이브 조립 5단계 · 1080×1920 스틸 1컷" % RECIPE)
    A("")
    A("- 결과: **%s**" % ("성공" if res.get("ok") else "부분 실패"))
    A("- 시각: %s (KST) · 소요: %s초" % (now_kst(), res.get("seconds")))
    A("- studio: `%s`" % res.get("studio"))
    A("- blender: `%s`" % res.get("blender"))
    A("- recipe: `%s` (4개 브리지 단계 · %s개 명령)" % (RECIPE, (res.get("prereq") or {}).get("recipe_commands")))
    A("- 관전 5단계 매핑: ① 도로·중앙분리대·횡단보도·보도·가로등·차량 → ② 광장·포디움(좌/우) → "
      "③ 빌딩 8동 1동씩(코어+멀리언·스팬드럴·피어, diagrid/mega/stepped) → ④ 옥상 8동(파라펫·기계실·HVAC·물탱크·헬리패드 H)+배경 매스 "
      "→ (이상 브리지 stage 1) → ⑤-a `s2.clay_blueprint` 회색 클레이 1종 → ⑤-b `s3.color_management`·`s3.world_ambient`·`s3.light` 사선 태양·`s3.eevee` → "
      "⑤-c `s4.camera` 9:16 협곡 카메라·`s4.frame_range`")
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
    st = res.get("stills") or {}
    if res.get("skip_stills"):
        A("| EEVEE 클레이 스틸 1장 (1080×1920) | SKIP | --skip-stills |")
    else:
        A("| EEVEE 클레이 스틸 1장 (1080×1920) | %s | %s |" % ("OK" if st.get("ok") else "FAIL", ", ".join(
            "%s (%s B, luma=%s, size=%s)" % (s.get("repo_path", "").split("/")[-1], s.get("bytes"), s.get("luma"), s.get("size"))
            for s in (st.get("stills") or [])) or "-"))
    gs = res.get("gui_smoke")
    if gs:
        A("| GUI 스모크 (`run_recipe --all` + 카메라뷰) | %s | %s |" % (
            "OK" if gs.get("ok") else ("SKIP" if gs.get("skipped_reason") else "FAIL"),
            gs.get("skipped_reason") or ("rc=%s, %ss, view_ok=%s" % (gs.get("driver_rc"), gs.get("driver_seconds"), gs.get("view_ok")))))
    A("")
    A("## 2. 라이브 조립 순서 (recipe stage 1 — %s개 명령)" % ((res.get("prereq") or {}).get("recipe_stage_counts") or {}).get("1"))
    A("")
    A("- ① 거리: `street_road`(왕복 8차선+차선·정지선) → `street_median`(중앙분리대·가로수) → `street_crosswalk`(횡단보도 3곳) → "
      "`street_sidewalk`(보도·가로수) → `street_lamps`(가로등) → `street_cars`(클레이 차량)")
    A("- ② 광장·포디움: `plaza_l` → `plaza_r` (단차 광장·계단·화단·가로수·2~3층 아케이드 포디움·옥상 정원)")
    A("- ③ 빌딩 1동씩(8동, 좌우 번갈아): " + ", ".join("`bld_%s`" % n for n in ("l1", "r1", "l2", "r2", "l3", "r3", "l4", "r4")))
    A("- ④ 옥상 1동씩(8동): " + ", ".join("`roof_%s`" % n for n in ("l1", "r1", "l2", "r2", "l3", "r3", "l4", "r4")) +
      " + 먼 거리 배경 매스 `backdrop_l` → `backdrop_r`")
    A("")
    A("### 빌딩 8동 (stage_results 실측)")
    A("")
    A("| macro | 스타일 | z_top (m) | 층수 | 스팬드럴 밴드 | 멀리언 | 대각 브레이스 | top_size |")
    A("|---|---|---|---|---|---|---|---|")
    for name in ("l1", "r1", "l2", "r2", "l3", "r3", "l4", "r4"):
        b = sr.get("s1.canyon_building|bld_%s" % name) or {}
        if b:
            A("| `bld_%s` | %s | %s | %s | %s | %s | %s | %s |" % (
                name, b.get("style"), b.get("top_z"), b.get("floors"), b.get("bands"), b.get("mullions"),
                b.get("bars"), b.get("top_size")))
    A("")
    A("### 옥상 8동 (stage_results 실측)")
    A("")
    A("| macro | 옥상 z (m) | HVAC | 기계실 | 물탱크 | 헬리패드(H) | 패드 중심 |")
    A("|---|---|---|---|---|---|---|")
    for name in ("l1", "r1", "l2", "r2", "l3", "r3", "l4", "r4"):
        r = sr.get("s1.canyon_rooftop|roof_%s" % name) or {}
        if r:
            A("| `roof_%s` | %s | %s | %s | %s | %s | %s |" % (
                name, r.get("roof_z"), r.get("hvacs"), r.get("bulkheads"), r.get("tanks"),
                "예" if r.get("helipad") else "-", r.get("pad_center") if r.get("helipad") else "-"))
    A("")
    for part in ("street_road", "street_median", "street_crosswalk", "street_sidewalk", "street_lamps", "street_cars"):
        s = sr.get("s1.canyon_street|%s" % part) or {}
        if s:
            A("- `s1.canyon_street` %s: part=%s · faces=%s · objects=%s" % (
                part, s.get("part"), s.get("faces"), ", ".join(s.get("objects") or [])))
    for side in ("l", "r"):
        p = sr.get("s1.canyon_plaza|plaza_%s" % side) or {}
        if p:
            A("- `s1.canyon_plaza` plaza_%s: side=%s · 슬롯 %s · faces(plaza,trees,podium)=%s · podium_top=%s" % (
                side, p.get("side"), p.get("slots"), p.get("faces"), p.get("podium_top")))
    for side in ("l", "r"):
        b = sr.get("s1.canyon_backdrop|backdrop_%s" % side) or {}
        if b:
            A("- `s1.canyon_backdrop` backdrop_%s: blocks=%s · faces=%s · y_end=%s · 높이 %s m" % (
                side, b.get("blocks"), b.get("faces"), b.get("y_end"), b.get("height_range")))
    A("")
    A("## 3. 클레이 재질 · 사선 태양 · 9:16 카메라 (stage 2~4)")
    A("")
    clay = sr.get("s2.clay_blueprint|clay") or {}
    if clay:
        A("- `s2.clay_blueprint`: 대상 **%s개 오브젝트** · linear RGB %s · Roughness %s · Metallic %s · Specular %s · material `%s`" % (
            clay.get("objects"), clay.get("rgb_linear"), clay.get("roughness"), clay.get("metallic"),
            clay.get("specular"), ", ".join(clay.get("materials") or [])))
    cm = sr.get("s3.color_management|") or {}
    if cm:
        A("- `s3.color_management`: view_transform %s · look %s · exposure %s · gamma %s" % (
            cm.get("view_transform"), cm.get("look"), cm.get("exposure"), cm.get("gamma")))
    wa = sr.get("s3.world_ambient|ambient") or {}
    if wa:
        A("- `s3.world_ambient`: color %s · strength %s" % (wa.get("color"), wa.get("strength")))
    sun = sr.get("s3.light|sun_key") or {}
    if sun:
        A("- `s3.light` sun_key: type %s · energy_w %s · location %s · color_temp_k %s · use_shadow %s" % (
            sun.get("type"), sun.get("energy_w"), sun.get("location"), sun.get("color_temp_k"), sun.get("use_shadow")))
    ee = sr.get("s3.eevee|") or {}
    if ee:
        A("- `s3.eevee`: %s" % json.dumps(ee.get("applied"), ensure_ascii=True))
    cam = sr.get("s4.camera|cam_canyon") or {}
    if cam:
        A("- `s4.camera` cam_canyon: location %s · lens_mm %s · scene_camera %s" % (
            cam.get("location"), cam.get("lens_mm"), cam.get("scene_camera")))
    fr = sr.get("s4.frame_range|") or {}
    if fr:
        A("- `s4.frame_range`: %s×%s · fps %s · frames %s · film_transparent %s · %s %s" % (
            fr.get("width"), fr.get("height"), fr.get("fps"), fr.get("frames"), fr.get("film_transparent"),
            fr.get("format"), fr.get("color_mode")))
    A("")
    A("## 4. recipe_smoke 체크 (%s/%s passed)" % (sd.get("passed"), len(sd.get("checks") or [])))
    A("")
    for c in sd.get("checks") or []:
        A("- [%s] %s" % ("x" if c.get("ok") else " ", c.get("name")))
    if sm:
        A("")
        A("- stage durations(ms): %s" % json.dumps(sm.get("stage_results"), ensure_ascii=True))
        A("- final snapshot: `%s`" % sm.get("final_snapshot"))
    A("")
    A("## 5. 스틸 (1080×1920 EEVEE, `render_background.py --background`)")
    A("")
    if res.get("skip_stills"):
        A("- 이 실행은 `--skip-stills` (샌드박스) — 실제 스틸은 집 PC 실행에서 생성.")
    else:
        for s in (st.get("stills") or []):
            A("- frame %s → `%s` (%s bytes, sha256 %s…) luma=%s size=%s" % (
                s.get("frame"), s.get("repo_path"), s.get("bytes"), s.get("sha256"), s.get("luma"), s.get("size")))
        rr = st.get("result") or {}
        if rr:
            A("- render result: %s" % json.dumps({k: rr.get(k) for k in ("ok", "rendered", "skipped", "seconds", "avg_seconds", "resolution", "engine")}, ensure_ascii=True))
        A("- raytracing fallback: %s" % st.get("raytracing_fallback"))
        A("- 원본(스튜디오): `<studio>/live_macro_bridge/previews/%s0001.png`" % STILL_PREFIX)
    A("")
    A("## 6. 주열님 실행 방법 (집 PC) — 더블클릭 1번")
    A("")
    A("```bat")
    A("D:\\tools\\3d-studio\\watch_yeouido_canyon_clay.bat")
    A("```")
    A("")
    A("- 이 bat 이 라이브 블렌더 창을 열고(이미 열려 있으면 그 창으로) `%s` 를 0.35초 간격으로 조립한 뒤 "
      "카메라 뷰(9:16)·MATERIAL 음영으로 전환해 둡니다." % RECIPE)
    A("- 이미 켜져 있는 라이브 Blender 창이 설치 이전에 연 창이면 새 블록(`s1.canyon_*` 등)이 메모리에 없으므로 창을 닫고 다시 더블클릭하세요.")
    A("- 수동 실행(대안): `python D:\\tools\\3d-studio\\run_recipe.py --recipe %s --all --pause 0.35 --view-material` 후 "
      "`python D:\\tools\\3d-studio\\live_macro.py view --mode MATERIAL --view camera`" % RECIPE)
    A("- 스틸 다시 뽑기: `python D:\\tools\\3d-studio\\live_macro.py still --frame 1 --prefix %s`" % STILL_PREFIX)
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
           "blender": blender, "recipe": RECIPE, "skip_stills": bool(a.skip_stills)}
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
    res["recipe_smoke"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir)
    rsd = res["recipe_smoke"].get("data") or {}
    log("recipe_smoke ok=%s passed=%s failed=%s" % (res["recipe_smoke"].get("ok"), rsd.get("passed"), rsd.get("failed")))
    summary = rsd.get("summary") or {}
    res["stage_results"] = collect_stage_results(studio / "live_macro_bridge", summary.get("session_id"))
    final_snap = summary.get("final_snapshot")
    if not a.skip_stills and final_snap and os.path.isfile(final_snap):
        res["stills"] = run_stills(studio, blender, final_snap, out_dir, repo_reports)
        rr = res["stills"].get("result") or {}
        by_name = {}
        for fr in rr.get("per_frame") or []:
            if isinstance(fr, dict):
                by_name[fr.get("frame")] = fr
        for s in res["stills"].get("stills") or []:
            fr = by_name.get(s.get("frame")) or {}
            for k in ("mean_luma", "size"):
                if k in fr:
                    s[k] = fr[k]
        log("stills ok=%s n=%d" % (res["stills"].get("ok"), len(res["stills"].get("stills") or [])))
    elif not a.skip_stills:
        res["stills"] = {"ok": False, "error": "final snapshot missing"}
        log("stills FAILED: final snapshot missing")
    if a.gui_smoke:
        res["gui_smoke"] = run_gui_smoke(studio, a.python, out_dir)
        log("gui_smoke ok=%s" % res["gui_smoke"].get("ok"))
    res["seconds"] = round(time.time() - t0, 1)
    ok = bool(res["install"].get("ok") and res["prereq"].get("ok") and res["driver"].get("dry_run_ok")
              and res["test_block"].get("ok") and res["test_bridge"].get("ok") and res["recipe_smoke"].get("ok")
              and (a.skip_stills or (res.get("stills") or {}).get("ok")))
    res["ok"] = ok
    rb = res["stage_results"].get("s1.canyon_building|bld_l1") or {}
    rt = res["stage_results"].get("s1.canyon_rooftop|roof_r3") or {}
    clay = res["stage_results"].get("s2.clay_blueprint|clay") or {}
    res["result_line"] = {
        "ok": ok, "blocks": res["test_block"].get("blocks"),
        "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)),
        "recipe_checks": "%s/%s" % (rsd.get("passed"), len(rsd.get("checks") or [])),
        "recipe_commands": "%s/%s" % (rsd.get("commands_ok"), rsd.get("commands_total")),
        "objects": summary.get("objects_count"), "materials": summary.get("materials_count"),
        "clay_objects": clay.get("objects"), "l1_style": rb.get("style"), "r3_helipad": rt.get("helipad"),
        "stills": len((res.get("stills") or {}).get("stills") or []),
        "raytracing_fallback": (res.get("stills") or {}).get("raytracing_fallback"),
        "seconds": res["seconds"], "gui_smoke": (res.get("gui_smoke") or {}).get("ok"),
    }
    (out_dir / RESULT_NAME).write_text(
        json.dumps({k: v for k, v in res.items() if k != "recipe_smoke"} | {
            "recipe_smoke_summary": {kk: vv for kk, vv in res["recipe_smoke"].items() if kk != "data"}},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    report = write_report(repo_reports, out_dir, res)
    log("report=%s" % report)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
