#!/usr/bin/env python3
"""Install the real-OSM Yeouido city block (s1.osm_city_block + s2.city_window_emissive
+ recipe yeouido_real_100_v1) into D:\\tools\\3d-studio and run headless smoke + EEVEE stills.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and on Linux (sandbox, with
--skip-stills because the software-EGL sandbox cannot render full 1080x1920 EEVEE):

    python scripts/three3d_osm_city_block_install.py [--gui-smoke]

Steps (all idempotent):
  1. copy bundle -> studio: api.py, 2 blocks, recipe, cached OSM JSON (+ODbL note),
     run_recipe.py, recipe_smoke.py
  2. re-pack + reinstall the live_macro_bridge extension into live/blender_profile
     (the GUI Blender loads api.py from the extension copy)
  3. headless tests: test_block.py, test_bridge.py, recipe_smoke.py --recipe yeouido_real_100_v1
  4. 1080x1920 EEVEE stills via render_background.py (frames 1,120) -> repo docs/reports/434_osm_city_block_stills/
  5. optional --gui-smoke: start start_live_blender.cmd, drive run_recipe.py --recipe yeouido_real_100_v1
     --all --pause 0.1, verify exit 0, then close the launched Blender
  6. write docs/reports/434_osm_city_block_report.md and studio out/434_result.json; last line RESULT {...}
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
TASK_SCHEMA = "three3d_osm_city_block_434_v1"
RECIPE = "yeouido_real_100_v1"
STILL_FRAMES = "1,120"
STILL_PREFIX = "yeouido_real_100_v1_f"
STILLS_DIR_NAME = "434_osm_city_block_stills"
REPORT_NAME = "434_osm_city_block_report.md"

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
    items = []
    mapping = [
        (bundle / "live_macro_bridge" / "api.py", bridge / "api.py", "bridge_api", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s1_osm_city_block.py",
         bridge / "macros" / "blocks" / "s1_osm_city_block.py", "block_s1", False),
        (bundle / "live_macro_bridge" / "macros" / "blocks" / "s2_city_window_emissive.py",
         bridge / "macros" / "blocks" / "s2_city_window_emissive.py", "block_s2", False),
        (bundle / "live_macro_bridge" / "macros" / "recipes" / (RECIPE + ".json"),
         bridge / "macros" / "recipes" / (RECIPE + ".json"), "recipe", False),
        (bundle / "assets" / "osm" / "yeouido_buildings.json",
         studio / "assets" / "osm" / "yeouido_buildings.json", "osm_cache", False),
        (bundle / "assets" / "osm" / "ATTRIBUTION.md",
         studio / "assets" / "osm" / "ATTRIBUTION.md", "osm_attribution", False),
        (bundle / "run_recipe.py", studio / "run_recipe.py", "driver", True),
        (bundle / "live_macro_bridge" / "tools" / "recipe_smoke.py",
         bridge / "tools" / "recipe_smoke.py", "smoke_tool", False),
    ]
    for src, dst, role, exe in mapping:
        if not src.is_file():
            return {"ok": False, "error": "bundle file missing: %s" % src, "files": items}
        it = copy_file(src, dst, executable=exe)
        it["role"] = role
        it["match"] = it["sha256"] == sha256_file(src)
        items.append(it)
    return {"ok": all(i.get("match") for i in items), "files": items}


def check_prereqs(studio: Path, bundle: Path):
    bridge = studio / "live_macro_bridge"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cat = load_json(studio / "assets" / "catalog.json") or {}
    ids = {a.get("asset_id") for a in (cat.get("assets") or [])}
    osm = load_json(studio / "assets" / "osm" / "yeouido_buildings.json") or {}
    recipe = load_json(bridge / "macros" / "recipes" / (RECIPE + ".json")) or {}
    wanted = recipe.get("assets_used") or []
    missing_assets = [a for a in wanted if a not in ids]
    # acg_Facade017 has facade_fallback=true in the recipe; other textures are required
    required = [a for a in wanted if a != "acg_Facade017_2K-JPG"]
    req_missing = [a for a in required if a not in ids]
    return {
        "bridge_root": bridge.is_dir(),
        "base_blend": base.is_file(),
        "catalog": (studio / "assets" / "catalog.json").is_file(),
        "catalog_assets": len(ids),
        "required_assets_missing": req_missing,
        "optional_facade_missing": [a for a in missing_assets if a not in required],
        "osm_cache": (studio / "assets" / "osm" / "yeouido_buildings.json").is_file(),
        "osm_counts": osm.get("counts"),
        "osm_license": osm.get("license"),
        "osm_attribution": osm.get("attribution"),
        "recipe_commands": sum(len(v) for v in (recipe.get("stages") or {}).values() if isinstance(v, list)),
        "ok": bridge.is_dir() and base.is_file() and not req_missing and bool(osm.get("features")),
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
            "doctor_ok": rc3 == 0, "list_tail": (out1 or "").strip().splitlines()[-4:],
            "dry_run_tail": (out2 or "").strip().splitlines()[-2:],
            "doctor_tail": (out3 or "").strip().splitlines()[-8:]}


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
    js = out_dir / "osm_test_block.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_block.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "osm_test_block.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "blocks": (data or {}).get("blocks"), "checks": (data or {}).get("checks"),
            "failed": (data or {}).get("failed"), "failures": (data or {}).get("failures"),
            "result": parse_prefixed(out, "BLOCK_TEST_RESULT")}


def run_test_bridge(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "osm_test_bridge.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "osm_test_bridge.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"), "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_recipe_smoke(studio: Path, bridge: Path, blender: str, out_dir: Path):
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "LIVE_MACRO_STUDIO": str(studio), "LIVE_MACRO_ROOT": str(bridge)})
    js = out_dir / "osm_recipe_smoke.json"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge / "tools" / "recipe_smoke.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--recipe", RECIPE, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600, log_path=out_dir / "osm_recipe_smoke.log")
    data = load_json(js)
    return {"ok": rc == 0 and isinstance(data, dict) and data.get("ok") is True, "rc": rc, "seconds": secs,
            "json_path": str(js), "result": parse_prefixed(out, "RECIPE_SMOKE_RESULT"), "data": data}


def collect_stage_results(bridge: Path, session_id: str):
    """Map '<block>|<macro_id>' -> result JSON for one smoke session.

    done/<seq>_<id>.json carries session_id; outbox/<id>.result.json carries the result.
    """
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
        rid = cmd.get("id")
        rp = bridge / "outbox" / ("%s.result.json" % rid)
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
    rj = out_dir / "osm_still_render.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", STILL_FRAMES, "--prefix", STILL_PREFIX,
           "--blender", blender, "--timeout", "1800", "--json", str(rj)]
    rc, out, secs = run_logged(cmd, env=env, timeout=1900, log_path=out_dir / "osm_still_render.log")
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
    """Launch start_live_blender.cmd, run the driver against the live GUI bridge, then close it."""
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
    # Only launch when no live bridge is already running (do not disturb an open window)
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
    log_path = out_dir / "osm_gui_smoke.log"
    proc = None
    try:
        proc = subprocess.Popen(["cmd", "/c", str(cmd_file)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", env=env)
        alive = False
        t0 = time.time()
        while time.time() - t0 < 75:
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
                [python_exe, str(studio / "run_recipe.py"), "--recipe", RECIPE, "--all", "--pause", "0.1"],
                env=env, timeout=300)
            res.update({"driver_rc": rc2, "driver_seconds": secs2,
                        "driver_tail": (out2 or "").strip().splitlines()[-4:],
                        "ok": rc2 == 0 and "DRIVER_DONE" in out2 and "ok=True" in out2})
        else:
            res["error"] = "bridge did not become alive within 75s"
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
    A("# 434 — 여의도 실제 OSM 도시 블록(`s1.osm_city_block`) 구축·100동 스모크 리포트")
    A("")
    A("- 결과: **%s**" % ("성공" if res.get("ok") else "부분 실패"))
    A("- 시각: %s (KST) · 소요: %s초" % (now_kst(), res.get("seconds")))
    A("- studio: `%s`" % res.get("studio"))
    A("- blender: `%s`" % res.get("blender"))
    A("- recipe: `%s` (4단계 %s개 명령)" % (RECIPE, (res.get("prereq") or {}).get("recipe_commands")))
    A("- 데이터: **© OpenStreetMap contributors · ODbL 1.0** — https://www.openstreetmap.org/copyright")
    A("  - OSM main API 0.6 `/map` 1회 추출(Overpass 미러 6곳 동시 장애) → `assets/osm/yeouido_buildings.json` 캐시(296 KB)")
    A("  - bbox `(37.5180,126.9100)-(37.5370,126.9480)` · 원점 `37.527,126.927` · 건물 %s동(way %s + relation %s), height %s · levels %s · name %s" % (
        (res["osm"].get("total") if res.get("osm") else "?"), (res["osm"].get("ways") if res.get("osm") else "?"),
        (res["osm"].get("relations") if res.get("osm") else "?"), (res["osm"].get("with_height") if res.get("osm") else "?"),
        (res["osm"].get("with_levels") if res.get("osm") else "?"), (res["osm"].get("with_name") if res.get("osm") else "?")))
    A("")
    A("## 1. 단계 요약")
    A("")
    A("| 단계 | 결과 | 핵심 수치 |")
    A("|---|---|---|")
    inst = res.get("install") or {}
    A("| 번들 복사 | %s | %d files, sha match=%s |" % ("OK" if inst.get("ok") else "FAIL", len(inst.get("files") or []), all(f.get("match") for f in (inst.get("files") or []))))
    ext = res.get("extension") or {}
    A("| extension 재설치 (GUI용 api.py) | %s | zip %s bytes, installed=%s |" % ("OK" if ext.get("ok") else ("SKIP" if ext.get("skipped") else "FAIL"), ext.get("zip_bytes"), ext.get("installed")))
    A("| driver 점검 | %s | list=%s dry_run=%s doctor=%s |" % (
        "OK" if all((res.get("driver") or {}).get(k) for k in ("list_ok", "dry_run_ok")) else "FAIL",
        (res.get("driver") or {}).get("list_ok"), (res.get("driver") or {}).get("dry_run_ok"), (res.get("driver") or {}).get("doctor_ok")))
    tb = res.get("test_block") or {}
    A("| test_block (headless) | %s | blocks %s, checks %s, failed %s |" % ("OK" if tb.get("ok") else "FAIL", tb.get("blocks"), tb.get("checks"), tb.get("failed")))
    tbr = res.get("test_bridge") or {}
    A("| test_bridge (headless) | %s | passed %s / failed %s |" % ("OK" if tbr.get("ok") else "FAIL", tbr.get("passed"), tbr.get("failed")))
    rs = res.get("recipe_smoke") or {}
    A("| recipe_smoke `%s` | %s | passed %s / failed %s, commands %s/%s, objects %s, materials %s |" % (
        RECIPE, "OK" if rs.get("ok") else "FAIL", (rs.get("data") or {}).get("passed"), (rs.get("data") or {}).get("failed"),
        (rs.get("data") or {}).get("commands_ok"), (rs.get("data") or {}).get("commands_total"),
        ((rs.get("data") or {}).get("summary") or {}).get("objects_count"),
        ((rs.get("data") or {}).get("summary") or {}).get("materials_count")))
    st = res.get("stills") or {}
    if res.get("skip_stills"):
        A("| EEVEE 스틸 2장 | SKIP | --skip-stills |")
    else:
        A("| EEVEE 스틸 2장 | %s | %s |" % ("OK" if st.get("ok") else "FAIL", ", ".join(
            "%s (%s B, luma=%s)" % (s.get("repo_path", "").split("/")[-1], s.get("bytes"), s.get("mean_luma"))
            for s in (st.get("stills") or [])) or "-"))
    gs = res.get("gui_smoke")
    if gs:
        A("| GUI 스모크 (`run_recipe.py --all --pause 0.1`) | %s | %s |" % (
            "OK" if gs.get("ok") else ("SKIP" if gs.get("skipped_reason") else "FAIL"),
            gs.get("skipped_reason") or (("rc=%s, %ss" % (gs.get("driver_rc"), gs.get("driver_seconds"))) if gs.get("attempted") else "")))
    A("")
    A("## 2. `s1.osm_city_block` 실행 결과 (실제 OSM)")
    A("")
    s1 = (res.get("stage_results") or {}).get("s1.osm_city_block|osm_yeouido") or {}
    if s1:
        A("- objects: `%s` · **buildings %s동** · vertices %s · faces %s · skipped %s" % (
            s1.get("objects"), s1.get("buildings"), s1.get("vertices"), s1.get("faces"), s1.get("skipped")))
        A("- heights: min %s m · max %s m (meter_scale %s → z max %s)" % (
            s1.get("min_height_m"), s1.get("max_height_m"), s1.get("meter_scale"), (s1.get("bounds") or {}).get("z")))
        A("- bounds(units): x=%s · y=%s · z=%s · center_shift_m=%s · uv_ok=%s" % (
            (s1.get("bounds") or {}).get("x"), (s1.get("bounds") or {}).get("y"), (s1.get("bounds") or {}).get("z"),
            s1.get("center_shift_m"), s1.get("uv_ok")))
        A("- 랜드마크 실측 override 적용:")
        for lm in s1.get("landmarks_applied") or []:
            A("  - %s — %s m (`%s`)" % (lm.get("name"), lm.get("height"), lm.get("osm_id")))
        A("- attribution: %s" % s1.get("attribution"))
    else:
        A("- (stage result 없음)")
    A("")
    A("## 3. `s2.city_window_emissive` 결과")
    A("")
    s2 = (res.get("stage_results") or {}).get("s2.city_window_emissive|city_windows") or {}
    if s2:
        A("- material `%s` · assigned %s objects · maps_used %s" % (s2.get("material"), s2.get("assigned_count"), s2.get("maps_used")))
        A("- lit_ratio %s · emission_strength %s · window_color `%s` · seed %s · facade_asset_id `%s`" % (
            s2.get("lit_ratio"), s2.get("emission_strength"), s2.get("window_color"), s2.get("seed"), s2.get("facade_asset_id")))
    else:
        A("- (stage result 없음)")
    A("")
    sm = (rs.get("data") or {}).get("summary") or {}
    A("## 4. recipe_smoke 체크 (%s/%s passed)" % ((rs.get("data") or {}).get("passed"), len((rs.get("data") or {}).get("checks") or [])))
    A("")
    for c in (rs.get("data") or {}).get("checks") or []:
        A("- [%s] %s" % ("x" if c.get("ok") else " ", c.get("name")))
    if sm:
        A("")
        A("- assets_used: %s" % ", ".join(sm.get("assets_used") or []))
        A("- external_images: %s · missing_images: %s · warnings: %s" % (sm.get("external_images"), sm.get("missing_images"), sm.get("warnings_count")))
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
        A("- 원본(스튜디오): `<studio>/live_macro_bridge/previews/%s0001.png`, `%s0120.png`" % (STILL_PREFIX, STILL_PREFIX))
    A("")
    if res.get("gui_smoke"):
        A("## 6. GUI 드라이버 스모크")
        A("")
        A("```json")
        A(json.dumps(res.get("gui_smoke"), ensure_ascii=False, indent=2))
        A("```")
        A("")
    A("## 7. 주열님 실행 방법 (집 PC)")
    A("")
    A("```bat")
    A("D:\\tools\\3d-studio\\start_live_blender.cmd")
    A("python D:\\tools\\3d-studio\\run_recipe.py --recipe yeouido_real_100_v1 --all --pause 0.1")
    A("```")
    A("")
    A("- 1단계에서 OSM 건물 180동 압출(파크원 333 m·IFC 284 m·63빌딩 249 m·FKI 245 m·TP 220 m·KRX 105 m override), 2단계 창문 발광(절차 + acg_Facade017), 3단계 사선 Sun·안개·AgX, 4단계 24mm 부감 카메라·120프레임.")
    A("- 라이선스 표기(ODbL): 설명란·엔드카드에 `Map data from OpenStreetMap contributors · https://www.openstreetmap.org/copyright`.")
    A("- 블록 단독 설정: `s1.osm_city_block(source=\"assets/osm/yeouido_buildings.json\", max_buildings=...)`, `s2.city_window_emissive(target=\"macro/osm_yeouido\", lit_ratio=0.28, emission_strength=2.6, facade_asset_id=\"acg_Facade017_2K-JPG\")`.")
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
    res["prereq"] = check_prereqs(studio, bundle)
    osm = load_json(studio / "assets" / "osm" / "yeouido_buildings.json") or {}
    res["osm"] = osm.get("counts")
    log("prereq ok=%s osm=%s" % (res["prereq"].get("ok"), res["osm"]))
    res["driver"] = check_driver(studio, a.python)
    log("driver list=%s dry=%s doctor=%s" % (res["driver"].get("list_ok"), res["driver"].get("dry_run_ok"), res["driver"].get("doctor_ok")))
    res["extension"] = reinstall_extension(studio, blender, out_dir)
    log("extension ok=%s" % res["extension"].get("ok"))
    res["test_block"] = run_test_block(studio, studio / "live_macro_bridge", blender, out_dir)
    log("test_block ok=%s blocks=%s checks=%s failed=%s" % (res["test_block"].get("ok"), res["test_block"].get("blocks"), res["test_block"].get("checks"), res["test_block"].get("failed")))
    res["test_bridge"] = run_test_bridge(studio, studio / "live_macro_bridge", blender, out_dir)
    log("test_bridge ok=%s passed=%s failed=%s" % (res["test_bridge"].get("ok"), res["test_bridge"].get("passed"), res["test_bridge"].get("failed")))
    res["recipe_smoke"] = run_recipe_smoke(studio, studio / "live_macro_bridge", blender, out_dir)
    # keep report JSON small: drop embedded data duplicate? keep data for write_report
    log("recipe_smoke ok=%s passed=%s failed=%s" % (res["recipe_smoke"].get("ok"), (res["recipe_smoke"].get("data") or {}).get("passed"), (res["recipe_smoke"].get("data") or {}).get("failed")))
    summary = (res["recipe_smoke"].get("data") or {}).get("summary") or {}
    res["stage_results"] = collect_stage_results(studio / "live_macro_bridge", summary.get("session_id"))
    final_snap = summary.get("final_snapshot")
    if not a.skip_stills and final_snap and os.path.isfile(final_snap):
        res["stills"] = run_stills(studio, blender, final_snap, out_dir, repo_reports)
        # attach luma/size stats from render result per frame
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
    s1 = res["stage_results"].get("s1.osm_city_block|osm_yeouido") or {}
    res["result_line"] = {
        "ok": ok, "buildings": s1.get("buildings"), "vertices": s1.get("vertices"),
        "blocks": res["test_block"].get("blocks"), "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)),
        "recipe_checks": "%s/%s" % ((res["recipe_smoke"].get("data") or {}).get("passed"), len((res["recipe_smoke"].get("data") or {}).get("checks") or [])),
        "recipe_commands": "%s/%s" % ((res["recipe_smoke"].get("data") or {}).get("commands_ok"), (res["recipe_smoke"].get("data") or {}).get("commands_total")),
        "stills": len((res.get("stills") or {}).get("stills") or []), "seconds": res["seconds"],
        "gui_smoke": (res.get("gui_smoke") or {}).get("ok"),
    }
    (out_dir / "osm_city_block_434_result.json").write_text(
        json.dumps({k: v for k, v in res.items() if k != "recipe_smoke"} | {"recipe_smoke_summary": {kk: vv for kk, vv in res["recipe_smoke"].items() if kk != "data"}},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    report = write_report(repo_reports, out_dir, res)
    log("report=%s" % report)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
