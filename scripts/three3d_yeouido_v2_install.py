#!/usr/bin/env python3
"""Install Yeouido cinematic v2 (day diagonal sun + OSM roads/vehicles + rooftop props +
day sky) into D:\\tools\\3d-studio and run headless smoke + 1080x1920 EEVEE stills.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and on Linux (sandbox,
with --skip-stills because the software-EGL sandbox cannot render full 1080x1920 EEVEE):

    python scripts/three3d_yeouido_v2_install.py [--gui-smoke]

Steps (all idempotent):
  1. copy bundle -> studio: api.py, builtin_blocks.py, blocks (street_detail, rooftop_detail,
     traffic_stream, world_sky, city_window_emissive, pbr_material, osm_city_block),
     recipe yeouido_cinematic_v2, OSM roads cache, watch_yeouido_v2.bat, driver tools
  2. re-pack + reinstall the live_macro_bridge extension into live/blender_profile
  3. headless tests: test_block.py, test_bridge.py, recipe_smoke.py --recipe yeouido_cinematic_v2
  4. 1080x1920 EEVEE stills via render_background.py (frames 1,120) -> docs/reports/435_yeouido_cinematic_v2_stills/
  5. optional --gui-smoke: start start_live_blender.cmd, drive the recipe + camera view + play
  6. write docs/reports/435_yeouido_cinematic_v2_report.md and studio out/yeouido_v2_435_result.json; last line RESULT {...}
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
TASK_SCHEMA = "three3d_yeouido_v2_435_v1"
RECIPE = "yeouido_cinematic_v2"
STILL_FRAMES = "1,120"
STILL_PREFIX = "yeouido_cinematic_v2_f"
STILLS_DIR_NAME = "435_yeouido_cinematic_v2_stills"
REPORT_NAME = "435_yeouido_cinematic_v2_report.md"
RESULT_NAME = "yeouido_v2_435_result.json"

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
        (bundle / "live_macro_bridge" / "builtin_blocks.py", bridge / "builtin_blocks.py", "builtin_blocks", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s1_osm_city_block.py", blocks / "s1_osm_city_block.py", "block_osm", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s1_street_detail.py", blocks / "s1_street_detail.py", "block_street", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s1_rooftop_detail.py", blocks / "s1_rooftop_detail.py", "block_rooftop", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s2_city_window_emissive.py", blocks / "s2_city_window_emissive.py", "block_windows", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s2_pbr_material.py", blocks / "s2_pbr_material.py", "block_pbr", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s3_world_sky.py", blocks / "s3_world_sky.py", "block_sky", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s4_traffic_stream.py", blocks / "s4_traffic_stream.py", "block_traffic", False),
        (bundle / "live_macro_bridge" / "macros" / "recipes" / (RECIPE + ".json"),
         bridge / "macros" / "recipes" / (RECIPE + ".json"), "recipe", False),
        (bundle / "assets" / "osm" / "yeouido_roads.json", studio / "assets" / "osm" / "yeouido_roads.json", "osm_roads", False),
        (bundle / "assets" / "osm" / "yeouido_buildings.json", studio / "assets" / "osm" / "yeouido_buildings.json", "osm_buildings", False),
        (bundle / "watch_yeouido_v2.bat", studio / "watch_yeouido_v2.bat", "watch_bat", True),
        (bundle / "run_recipe.py", studio / "run_recipe.py", "driver", True),
        (bundle / "live_macro.py", studio / "live_macro.py", "live_macro_cli", True),
        (bundle / "live_macro_bridge" / "tools" / "recipe_smoke.py", bridge / "tools" / "recipe_smoke.py", "smoke_tool", False),
    ]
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
    cat = load_json(studio / "assets" / "catalog.json") or {}
    by_id = {a.get("asset_id"): a for a in (cat.get("assets") or [])}
    recipe = load_json(bridge / "macros" / "recipes" / (RECIPE + ".json")) or {}
    wanted = recipe.get("assets_used") or []
    missing_assets = [a for a in wanted if a not in by_id]
    missing_files = []
    for a in wanted:
        ent = by_id.get(a)
        if ent and ent.get("path"):
            fp = studio / "assets" / ent["path"]
            if not fp.exists():
                missing_files.append(a)
    roads = load_json(studio / "assets" / "osm" / "yeouido_roads.json") or {}
    bld = load_json(studio / "assets" / "osm" / "yeouido_buildings.json") or {}
    block_names = {}
    for b in ("s1_street_detail", "s1_rooftop_detail", "s3_world_sky", "s4_traffic_stream"):
        p = bridge / "macros" / "blocks" / (b + ".py")
        block_names[b] = p.is_file()
    return {
        "bridge_root": bridge.is_dir(),
        "base_blend": base.is_file(),
        "catalog": (studio / "assets" / "catalog.json").is_file(),
        "catalog_assets": len(by_id),
        "required_assets_missing": missing_assets,
        "asset_files_missing": missing_files,
        "roads_cache": (studio / "assets" / "osm" / "yeouido_roads.json").is_file(),
        "roads_ways": (roads.get("counts") or {}).get("ways"),
        "roads_center_shift_m": roads.get("center_shift_m"),
        "buildings_cache": (studio / "assets" / "osm" / "yeouido_buildings.json").is_file(),
        "buildings_total": (bld.get("counts") or {}).get("total"),
        "blocks_present": block_names,
        "watch_bat": (studio / "watch_yeouido_v2.bat").is_file(),
        "recipe_commands": sum(len(v) for v in (recipe.get("stages") or {}).values() if isinstance(v, list)),
        "ok": bridge.is_dir() and base.is_file() and not missing_assets and not missing_files
              and bool(roads.get("roads")) and bool(bld.get("features")) and all(block_names.values()),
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


def reinstall_extension(studio: Path, blender: str, out_dir: Path):
    bridge = studio / "live_macro_bridge"
    try:
        import three3d_live_macro_install as lmi
        return lmi.install_extension(blender, bridge, studio, out_dir)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": repr(e), "skipped": True}


def run_test_block(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_v2_test_block.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_block.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_v2_test_block.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "blocks": (data or {}).get("blocks"), "checks": (data or {}).get("checks"),
            "failed": (data or {}).get("failed"), "failures": (data or {}).get("failures"),
            "result": parse_prefixed(out, "BLOCK_TEST_RESULT")}


def run_test_bridge(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_v2_test_bridge.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "yeouido_v2_test_bridge.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"), "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_recipe_smoke(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "yeouido_v2_recipe_smoke.json"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge / "tools" / "recipe_smoke.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--recipe", RECIPE, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600, log_path=out_dir / "yeouido_v2_recipe_smoke.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "json_path": str(js), "result": parse_prefixed(out, "RECIPE_SMOKE_RESULT"), "data": data}


def collect_stage_results(bridge: Path, session_id: str):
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
        rp = bridge / "outbox" / ("%s.result.json" % cmd.get("id"))
        if not rp.is_file():
            continue
        try:
            res = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if res.get("status") == "succeeded":
            out["%s|%s" % (cmd.get("block"), cmd.get("macro_id") or "")] = res.get("result")
    return out


def run_stills(studio: Path, blender: str, final_snap: str, out_dir: Path, repo_reports: Path):
    previews = studio / "live_macro_bridge" / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    rj = out_dir / "yeouido_v2_still_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
           "--blender", blender, "--timeout", "1800", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1900, log_path=out_dir / "yeouido_v2_still_render.log")
    data = load_json(rj) or {}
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
    return {"ok": rc == 0 and len(stills) >= 2, "rc": rc, "seconds": secs, "result": data,
            "stills": copied, "log_tail": (out or "").strip().splitlines()[-6:]}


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
    log_path = out_dir / "yeouido_v2_gui_smoke.log"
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
                [python_exe, str(studio / "run_recipe.py"), "--recipe", RECIPE, "--all", "--pause", "0.15"],
                env=env, timeout=360)
            res.update({"driver_rc": rc2, "driver_seconds": secs2,
                        "driver_tail": (out2 or "").strip().splitlines()[-4:],
                        "ok": rc2 == 0 and "DRIVER_DONE" in out2 and "ok=True" in out2})
            rc3, out3, _ = run_logged([python_exe, str(studio / "live_macro.py"), "view", "--mode", "MATERIAL",
                                       "--view", "camera"], env=env, timeout=30)
            res["view_ok"] = rc3 == 0
            rc4, out4, _ = run_logged([python_exe, str(studio / "live_macro.py"), "send", "--block", "system.play",
                                       "--stage", "4", "--params", '{"action":"play","frame_start":1,"frame_end":120}'],
                                      env=env, timeout=30)
            res["play_ok"] = rc4 == 0
            res["view_tail"] = (out3 or "").strip().splitlines()[-2:]
            res["play_tail"] = (out4 or "").strip().splitlines()[-2:]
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
        try:
            log_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    return res


def write_report(repo_reports: Path, out_dir: Path, res: dict):
    L = []
    A = L.append
    A("# 435 — 여의도 2단계(`yeouido_cinematic_v2`): 낮 사선광·도로/차선·차량·옥상 설비 구축 리포트")
    A("")
    A("- 결과: **%s**" % ("성공" if res.get("ok") else "부분 실패"))
    A("- 시각: %s (KST) · 소요: %s초" % (now_kst(), res.get("seconds")))
    A("- studio: `%s`" % res.get("studio"))
    A("- blender: `%s`" % res.get("blender"))
    A("- recipe: `%s` (4단계 %s개 명령)" % (RECIPE, (res.get("prereq") or {}).get("recipe_commands")))
    A("- 데이터: **© OpenStreetMap contributors · ODbL 1.0** — https://www.openstreetmap.org/copyright")
    A("  - 도로: `assets/osm/yeouido_roads.json` — 캐시 OSM XML 에서 추출한 여의도 도로 %s개 way (center_shift_m %s)" % (
        (res.get("prereq") or {}).get("roads_ways"), (res.get("prereq") or {}).get("roads_center_shift_m")))
    A("")
    A("## 1. 단계 요약")
    A("")
    A("| 단계 | 결과 | 핵심 수치 |")
    A("|---|---|---|")
    inst = res.get("install") or {}
    A("| 번들 복사 | %s | %d files, sha match=%s |" % ("OK" if inst.get("ok") else "FAIL", len(inst.get("files") or []),
                                                all(f.get("match") for f in (inst.get("files") or []))))
    ext = res.get("extension") or {}
    A("| extension 재설치 (GUI용 api.py·builtin_blocks) | %s | zip %s bytes, installed=%s |" % (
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
    rs = res.get("recipe_smoke") or {}
    sd = rs.get("data") or {}
    A("| recipe_smoke `%s` | %s | passed %s / failed %s, commands %s/%s, objects %s, materials %s |" % (
        RECIPE, "OK" if rs.get("ok") else "FAIL", sd.get("passed"), sd.get("failed"),
        sd.get("commands_ok"), sd.get("commands_total"),
        (sd.get("summary") or {}).get("objects_count"), (sd.get("summary") or {}).get("materials_count")))
    st = res.get("stills") or {}
    if res.get("skip_stills"):
        A("| EEVEE 스틸 2장 | SKIP | --skip-stills |")
    else:
        A("| EEVEE 스틸 2장 | %s | %s |" % ("OK" if st.get("ok") else "FAIL", ", ".join(
            "%s (%s B, luma=%s)" % (s.get("repo_path", "").split("/")[-1], s.get("bytes"), s.get("mean_luma"))
            for s in (st.get("stills") or [])) or "-"))
    gs = res.get("gui_smoke")
    if gs:
        A("| GUI 스모크 (`run_recipe --all` + 카메라뷰 + 재생) | %s | %s |" % (
            "OK" if gs.get("ok") else ("SKIP" if gs.get("skipped_reason") else "FAIL"),
            gs.get("skipped_reason") or ("rc=%s, %ss, view_ok=%s, play_ok=%s" % (
                gs.get("driver_rc"), gs.get("driver_seconds"), gs.get("view_ok"), gs.get("play_ok")))))
    A("")
    A("## 2. `s1.street_detail` — OSM 도로·차선·횡단보도·차량")
    A("")
    st_d = (res.get("stage_results") or {}).get("s1.street_detail|street") or {}
    if st_d:
        A("- 도로 리본 %s개 way · road quads %s · marking quads %s · 차량 **%s대** · 횡단보도 %s개" % (
            st_d.get("roads"), st_d.get("road_quads"), st_d.get("marking_quads"),
            st_d.get("vehicle_count"), st_d.get("crosswalks")))
        A("- 도로 이름: %s" % ", ".join(st_d.get("road_names_used") or []))
        A("- 차량 오브젝트: %s" % ", ".join(st_d.get("vehicles") or []))
        A("- 객체: %s" % ", ".join(st_d.get("objects") or []))
    else:
        A("- (stage result 없음)")
    A("")
    A("## 3. `s1.rooftop_detail` — 옥상 물탱크·HVAC·난간·수증기")
    A("")
    rt_d = (res.get("stage_results") or {}).get("s1.rooftop_detail|rooftop") or {}
    if rt_d:
        A("- 대상 옥상 %s개 · 물탱크 %s · HVAC %s · 수증기 카드 %s장(교차 2면×카드) · 파라펫 quad %s" % (
            rt_d.get("roofs"), rt_d.get("tanks"), rt_d.get("hvacs"), rt_d.get("steam_cards"), rt_d.get("parapet_quads")))
        for r in rt_d.get("roof_list") or []:
            A("  - %s — %s m, 거리 %s units, 면적 %s m²" % (r.get("name") or "(이름없음)", r.get("height_m"), r.get("distance"), r.get("area_m2")))
    else:
        A("- (stage result 없음)")
    A("")
    A("## 4. 낮 하늘·외벽·재질·차량 이동")
    A("")
    sky = (res.get("stage_results") or {}).get("s3.world_sky|sky") or {}
    if sky:
        A("- `s3.world_sky`: %s, 태양 고도 %s°, 방위 %s°, strength %s, camera %s · (밤 HDRI `ph_shanghai_bund` 제거)" % (
            sky.get("sky_type"), sky.get("sun_elevation_deg"), sky.get("sun_rotation_deg"),
            sky.get("strength"), sky.get("camera_strength")))
    cw = (res.get("stage_results") or {}).get("s2.city_window_emissive|city_windows") or {}
    if cw:
        A("- `s2.city_window_emissive`: emission_strength %s, lit_ratio %s, window_color %s, facade `%s`, maps %s" % (
            cw.get("emission_strength"), cw.get("lit_ratio"), cw.get("window_color"),
            cw.get("facade_asset_id"), cw.get("maps_used")))
    xw = (res.get("stage_results") or {}).get("s2.pbr_material|crosswalk_mat") or {}
    if xw:
        A("- `s2.pbr_material` 횡단보도: `%s` · maps %s · opacity_used=%s" % (
            xw.get("asset_id"), xw.get("maps_used"), xw.get("opacity_used")))
    tr = (res.get("stage_results") or {}).get("s4.traffic_stream|") or {}
    if tr:
        A("- `s4.traffic_stream`: 차량 %s대 · 프레임 %s · 이동 %s m(%s units) · fcurves %s · easing %s" % (
            tr.get("vehicles"), tr.get("frames"), tr.get("distance_m"), tr.get("distance_units"),
            tr.get("fcurves"), tr.get("easing")))
    A("")
    A("## 5. recipe_smoke 체크 (%s/%s passed)" % (sd.get("passed"), len(sd.get("checks") or [])))
    A("")
    for c in sd.get("checks") or []:
        A("- [%s] %s" % ("x" if c.get("ok") else " ", c.get("name")))
    sm = sd.get("summary") or {}
    if sm:
        A("")
        A("- assets_used: %s" % ", ".join(sm.get("assets_used") or []))
        A("- external_images: %s · missing_images: %s · warnings: %s" % (
            sm.get("external_images"), sm.get("missing_images"), sm.get("warnings_count")))
        A("- stage durations(ms): %s" % json.dumps(sm.get("stage_results"), ensure_ascii=True))
        A("- final snapshot: `%s`" % sm.get("final_snapshot"))
    A("")
    A("## 6. 스틸 (1080×1920 EEVEE, `render_background.py --background`)")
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
        A("- 원본(스튜디오): `<studio>/live_macro_bridge/previews/%s0001.png`, `%s0120.png`" % (STILL_PREFIX, STILL_PREFIX))
    A("")
    if res.get("gui_smoke"):
        A("## 7. GUI 드라이버 스모크")
        A("")
        A("```json")
        A(json.dumps(res.get("gui_smoke"), ensure_ascii=False, indent=2))
        A("```")
        A("")
    else:
        A("## 7. GUI 드라이버 스모크")
        A("")
        A("- 이 실행은 `--gui-smoke` 없이 실행됨.")
        A("")
    A("## 8. 주열님 실행 방법 (집 PC) — 더블클릭 1번")
    A("")
    A("```bat")
    A("D:\\tools\\3d-studio\\watch_yeouido_v2.bat")
    A("```")
    A("")
    A("- 이 bat 이 라이브 블렌더 창을 열고 `yeouido_cinematic_v2` 를 조립한 뒤 카메라 뷰에서 1~120프레임을 바로 재생합니다.")
    A("- **이미 켜져 있는 라이브 Blender 창이 있으면** bat 이 안내를 띄우고 새 창을 중복으로 열지 않습니다. 그 창이 2단계 설치 이전에 열린 창이라면 새 블록(`s1.street_detail` 등)이 메모리에 없으므로 **창을 닫고 bat 을 다시 더블클릭**하세요.")
    A("- 수동 실행(대안): `python D:\\tools\\3d-studio\\run_recipe.py --recipe yeouido_cinematic_v2 --all --pause 0.2 --view-material`")
    A("")
    A("- 3단계 낮 사선 Sun(고도 약 30°, 5500K) · 절차적 맑은 낮 하늘 · 국소 볼륨 안개 · AgX Medium High Contrast.")
    A("- 라이선스 표기(ODbL): 설명란·엔드카드에 `Map data from OpenStreetMap contributors · https://www.openstreetmap.org/copyright`.")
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
    log("prereq ok=%s roads=%s assets=%s" % (res["prereq"].get("ok"), res["prereq"].get("roads_ways"),
                                              res["prereq"].get("catalog_assets")))
    res["driver"] = check_driver(studio, a.python)
    log("driver list=%s dry=%s doctor=%s" % (res["driver"].get("list_ok"), res["driver"].get("dry_run_ok"), res["driver"].get("doctor_ok")))
    res["extension"] = reinstall_extension(studio, blender, out_dir)
    log("extension ok=%s" % res["extension"].get("ok"))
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
    st_d = res["stage_results"].get("s1.street_detail|street") or {}
    rt_d = res["stage_results"].get("s1.rooftop_detail|rooftop") or {}
    tr_d = res["stage_results"].get("s4.traffic_stream|") or {}
    res["result_line"] = {
        "ok": ok, "blocks": res["test_block"].get("blocks"),
        "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)),
        "recipe_checks": "%s/%s" % (rsd.get("passed"), len(rsd.get("checks") or [])),
        "recipe_commands": "%s/%s" % (rsd.get("commands_ok"), rsd.get("commands_total")),
        "roads": st_d.get("roads"), "vehicles": st_d.get("vehicle_count"), "crosswalks": st_d.get("crosswalks"),
        "roofs": rt_d.get("roofs"), "tanks": rt_d.get("tanks"), "hvacs": rt_d.get("hvacs"), "steam": rt_d.get("steam_cards"),
        "traffic_vehicles": tr_d.get("vehicles"),
        "stills": len((res.get("stills") or {}).get("stills") or []), "seconds": res["seconds"],
        "gui_smoke": (res.get("gui_smoke") or {}).get("ok"),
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
