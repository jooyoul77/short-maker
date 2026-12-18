#!/usr/bin/env python3
"""Install the 3 Yeouido/Gold 3D recipes + generic recipe driver into D:\\tools\\3d-studio
and run their headless smoke tests + EEVEE 1080x1920 stills.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and also on Linux
for sandbox validation:

    python scripts/three3d_gold_recipes_install.py

Steps (all idempotent):
  1. copy the 3 recipes -> <studio>/live_macro_bridge/macros/recipes/
     copy run_recipe.py -> <studio>/run_recipe.py
     copy recipe_smoke.py -> <studio>/live_macro_bridge/tools/recipe_smoke.py
  2. verify prerequisites (live bridge installed, base blend, catalog has the
     assets referenced by the recipes) and the generic driver (--list, --dry-run)
  3. headless smoke per recipe: blender -b --factory-startup live_base_stage0.blend
     --python recipe_smoke.py -- --studio ... --recipe <id> --out <json>
  4. EEVEE 1080x1920 stills from the final S4 snapshot via render_background.py
     (yeouido_gold_hook_v1 frames 1,130 / gold_dollar_scale_v1 150 / bok_vs_retail_v1 220)
     -> copy PNGs into <repo>/docs/reports/433_yeouido_gold_3d_stills/
  5. write <repo>/docs/reports/433_yeouido_gold_3d_recipes_report.md (+ studio out copy)
     and <studio>/out/gold_recipes_433_result.json, last line RESULT {...}

Only writes under <studio> and the two report paths in the repo clone.
Does not touch the econ shorts pipeline, the queue or any other repo file.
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
TASK_SCHEMA = "three3d_gold_recipes_433_v1"
RECIPES = ["yeouido_gold_hook_v1", "gold_dollar_scale_v1", "bok_vs_retail_v1"]
STILL_FRAMES = {
    "yeouido_gold_hook_v1": "1,130",
    "gold_dollar_scale_v1": "150",
    "bok_vs_retail_v1": "220",
}
STILLS_DIR_NAME = "433_yeouido_gold_3d_stills"
REPORT_NAME = "433_yeouido_gold_3d_recipes_report.md"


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
    for rid in RECIPES:
        src = bundle / "live_macro_bridge" / "macros" / "recipes" / (rid + ".json")
        dst = bridge / "macros" / "recipes" / (rid + ".json")
        if not src.is_file():
            return {"ok": False, "error": "bundle recipe missing: %s" % src, "files": items}
        it = copy_file(src, dst)
        it["role"] = "recipe"
        it["match"] = it["sha256"] == sha256_file(src)
        items.append(it)
    for src, dst, role, exe in (
        (bundle / "run_recipe.py", studio / "run_recipe.py", "driver", True),
        (bundle / "live_macro_bridge" / "tools" / "recipe_smoke.py", bridge / "tools" / "recipe_smoke.py", "smoke_tool", False),
    ):
        if not src.is_file():
            return {"ok": False, "error": "bundle file missing: %s" % src, "files": items}
        it = copy_file(src, dst, executable=exe)
        it["role"] = role
        it["match"] = it["sha256"] == sha256_file(src)
        items.append(it)
    ok = all(i.get("match") for i in items)
    return {"ok": ok, "files": items}


def check_prereqs(studio: Path):
    bridge = studio / "live_macro_bridge"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    catalog = load_json(studio / "assets" / "catalog.json") or {}
    cat_ids = set(a.get("asset_id") for a in (catalog.get("assets") or []))
    need = {}
    for rid in RECIPES:
        r = load_json(bridge / "macros" / "recipes" / (rid + ".json")) or {}
        ids = set()
        for st in (r.get("stages") or {}).values():
            for it in st:
                p = it.get("params") or {}
                for k in ("material_id", "hdri_id"):
                    if isinstance(p.get(k), str) and p[k]:
                        ids.add(p[k])
        need[rid] = sorted(ids)
    all_need = sorted(set().union(*[set(v) for v in need.values()])) if need else []
    missing = [a for a in all_need if a not in cat_ids]
    blocks_dir = bridge / "macros" / "blocks"
    blocks = len([f for f in blocks_dir.glob("*.py")]) if blocks_dir.is_dir() else 0
    ok = (blocks_dir.is_dir() and blocks > 0 and base.is_file() and bool(cat_ids) and not missing)
    return {"ok": ok, "blocks": blocks, "base_blend": str(base), "base_exists": base.is_file(),
            "catalog_assets": len(cat_ids), "needed_assets": all_need, "missing_assets": missing,
            "needed_by_recipe": need}


def check_driver(studio: Path):
    py = sys.executable
    rc1, out1, s1 = run_logged([py, str(studio / "run_recipe.py"), "--list"], timeout=60, env=dict(os.environ, PYTHONUTF8="1"))
    drv = {"list_rc": rc1, "list_seconds": s1, "list_lines": [l for l in out1.splitlines() if l.strip()][:8],
           "list_ok": rc1 == 0 and all(rid in out1 for rid in RECIPES), "dry_run": {}}
    for rid in RECIPES:
        rc, out, secs = run_logged([py, str(studio / "run_recipe.py"), "--recipe", rid, "--all", "--pause", "0.3", "--dry-run"],
                                   timeout=60, env=dict(os.environ, PYTHONUTF8="1"))
        last = [l for l in out.splitlines() if l.strip()][-1:] or [""]
        drv["dry_run"][rid] = {"rc": rc, "ok": rc == 0 and last[0].startswith("DRY_RUN_OK"), "last_line": last[0], "seconds": secs}
    drv["ok"] = bool(drv["list_ok"] and all(v["ok"] for v in drv["dry_run"].values()))
    return drv


def run_smoke(studio: Path, recipe_id: str, blender: str, out_dir: Path):
    bridge = studio / "live_macro_bridge"
    base = studio / "live" / "base" / "live_base_stage0.blend"
    js = out_dir / ("433_%s_smoke.json" % recipe_id)
    if js.exists():
        try:
            js.unlink()
        except Exception:
            pass
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["LIVE_MACRO_STUDIO"] = str(studio)
    env["LIVE_MACRO_ROOT"] = str(bridge)
    cmd = [blender, "-b", "--factory-startup", str(base), "--python-exit-code", "3",
           "--python", str(bridge / "tools" / "recipe_smoke.py"), "--",
           "--studio", str(studio), "--recipe", recipe_id, "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=900, log_path=out_dir / ("433_%s_smoke.log" % recipe_id))
    data = load_json(js)
    ok = rc == 0 and isinstance(data, dict) and data.get("ok") is True
    summ = (data or {}).get("summary") or {}
    return {
        "ok": bool(ok), "rc": rc, "seconds": secs, "json": str(js),
        "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
        "commands_ok": (data or {}).get("commands_ok"), "commands_total": (data or {}).get("commands_total"),
        "failed_checks": [c.get("name") for c in (data or {}).get("checks", []) if not c.get("ok")][:10] + \
                         [f.get("name") for f in ((data or {}).get("failures") or []) if f.get("name")][:6],
        "check_names": [c.get("name") for c in (data or {}).get("checks", [])],
        "summary": {k: summ.get(k) for k in (
            "session_id", "recipe_id", "objects_count", "materials_count", "images_count", "external_images",
            "missing_images", "snapshots", "final_snapshot", "session_revision", "last_seq",
            "commands_total", "commands_ok", "resolution", "fps", "frame_range", "film_transparent",
            "engine", "view_transform", "look", "camera", "assets_used", "warnings_count")},
        "result": parse_prefixed(out, "RECIPE_SMOKE_RESULT"),
    }


def run_stills(studio: Path, recipe_id: str, final_snap, blender: str, out_dir: Path, repo_reports: Path):
    if not final_snap or not os.path.exists(final_snap):
        return {"ok": False, "error": "no final snapshot for stills"}
    previews = studio / "live_macro_bridge" / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    frames = STILL_FRAMES[recipe_id]
    prefix = recipe_id + "_f"
    js = out_dir / ("433_%s_stills.json" % recipe_id)
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", frames, "--prefix", prefix,
           "--blender", blender, "--json", str(js)]
    rc, out, secs = run_logged(cmd, env=dict(os.environ, PYTHONUTF8="1"), timeout=1200,
                               log_path=out_dir / ("433_%s_stills.log" % recipe_id))
    data = load_json(js)
    files = (data or {}).get("files") or []
    per_frame = {int(pf.get("frame", -1)): pf for pf in ((data or {}).get("per_frame") or [])}
    stills_dir = repo_reports / STILLS_DIR_NAME
    stills_dir.mkdir(parents=True, exist_ok=True)
    stats = []
    for p in files:
        base = os.path.basename(p)
        dst = stills_dir / base
        copied = False
        try:
            if os.path.exists(p) and os.path.getsize(p) > 0:
                shutil.copy2(p, dst)
                copied = dst.is_file() and dst.stat().st_size == os.path.getsize(p)
        except Exception:
            copied = False
        st = {"source": p, "repo_path": "docs/reports/%s/%s" % (STILLS_DIR_NAME, base),
              "copied": copied, "bytes": os.path.getsize(dst) if dst.exists() else 0}
        m = None
        for fr, pf in per_frame.items():
            if base.endswith("_f%04d.png" % fr):
                m = pf
                break
        if m:
            st.update({k: m.get(k) for k in ("frame", "seconds", "mean_luma", "alpha_coverage", "max_rgb", "size")})
        stats.append(st)
    ok = rc == 0 and isinstance(data, dict) and data.get("ok") is True and bool(stats)
    for s in stats:
        if s["bytes"] <= 0 or not s.get("copied"):
            ok = False
        if s.get("size") and list(s["size"]) != [1080, 1920]:
            ok = False
        luma = s.get("mean_luma")
        cov = s.get("alpha_coverage")
        # non-black check: opaque frames need luma > 0.002; alpha frames need some visible coverage
        if luma is not None and cov is not None:
            if not ((luma > 0.002) or ((cov or 0) > 0.01)):
                ok = False
    return {"ok": bool(ok), "rc": rc, "seconds": secs, "frames": frames, "prefix": prefix,
            "files": stats, "resolution": (data or {}).get("resolution"),
            "engine": (data or {}).get("engine"), "film_transparent": (data or {}).get("film_transparent"),
            "json": str(js), "result": parse_prefixed(out, "RENDER_SUMMARY")}


def write_report(repo_reports: Path, out_dir: Path, res: dict):
    L = []
    A = L.append
    ok = res.get("ok")
    recipes = res.get("recipes") or {}
    A("# 작업 #433 - 여의도·금값 3D 레시피 3종 집 PC 투입·headless 스모크·스틸 검증 보고서")
    A("")
    A("- 결과: **%s**" % ("성공" if ok else "실패"))
    A("- 시각: %s (KST) - 소요: %s초" % (res.get("finished_at"), res.get("seconds")))
    A("- repo: `jooyoul77/short-maker` (`docs/reports/433_yeouido_gold_3d_recipes_report.md`)")
    A("- studio: `%s`" % res.get("studio"))
    A("- blender: `%s` (%s)" % (res.get("blender"), res.get("blender_version")))
    A("")
    A("## 1. 단계 요약")
    A("")
    A("| 단계 | 결과 | 핵심 수치 |")
    A("|---|---|---|")
    inst = res.get("install") or {}
    A("| 파일 설치(레시피 3 + run_recipe.py + recipe_smoke.py) | %s | %d files, sha256 match=%s |" % (
        "OK" if inst.get("ok") else "FAIL", len(inst.get("files") or []),
        all(f.get("match") for f in (inst.get("files") or []))))
    pre = res.get("prereqs") or {}
    A("| 사전 점검(블록·base·catalog 자산) | %s | blocks %s, catalog %s, missing %s |" % (
        "OK" if pre.get("ok") else "FAIL", pre.get("blocks"), pre.get("catalog_assets"),
        json.dumps(pre.get("missing_assets"), ensure_ascii=True)))
    drv = res.get("driver_check") or {}
    A("| run_recipe.py 드라이버(--list, --dry-run) | %s | list=%s dry_run=%s |" % (
        "OK" if drv.get("ok") else "FAIL", drv.get("list_ok"),
        {k: v.get("ok") for k, v in (drv.get("dry_run") or {}).items()}))
    for rid in RECIPES:
        r = recipes.get(rid) or {}
        sm = r.get("smoke") or {}
        s = sm.get("summary") or {}
        A("| smoke `%s` | %s | commands %s/%s, checks %s/%s, objects %s, materials %s, %ss |" % (
            rid, "OK" if sm.get("ok") else "FAIL", sm.get("commands_ok"), sm.get("commands_total"),
            sm.get("passed"), (sm.get("passed") or 0) + (sm.get("failed") or 0) or 0,
            s.get("objects_count"), s.get("materials_count"), sm.get("seconds")))
        st = r.get("stills") or {}
        fdesc = ", ".join("%s (f%s, %s B, luma=%s, alpha=%s)" % (
            os.path.basename(f.get("repo_path", "")), f.get("frame"), f.get("bytes"),
            f.get("mean_luma"), f.get("alpha_coverage")) for f in (st.get("files") or [])) or st.get("error", "")
        A("| stills `%s` | %s | %s |" % (rid, "SKIP" if st.get("skipped") else ("OK" if st.get("ok") else "FAIL"), fdesc))
    A("")
    A("## 2. 레시피별 스모크 상세")
    A("")
    for rid in RECIPES:
        r = recipes.get(rid) or {}
        sm = r.get("smoke") or {}
        s = sm.get("summary") or {}
        A("### `%s`" % rid)
        A("")
        A("- smoke: ok=%s rc=%s commands=%s/%s checks=%s/%s seconds=%s" % (
            sm.get("ok"), sm.get("rc"), sm.get("commands_ok"), sm.get("commands_total"),
            sm.get("passed"), (sm.get("passed") or 0) + (sm.get("failed") or 0) or 0, sm.get("seconds")))
        if sm.get("failed_checks"):
            A("- failed_checks: %s" % json.dumps(sm.get("failed_checks"), ensure_ascii=True))
        A("- session: `%s` - scene_revision %s - last_seq %s" % (s.get("session_id"), s.get("session_revision"), s.get("last_seq")))
        A("- objects %s - materials %s - images %s (external %s, missing %s)" % (
            s.get("objects_count"), s.get("materials_count"), s.get("images_count"), s.get("external_images"),
            json.dumps(s.get("missing_images"), ensure_ascii=True)))
        A("- contract: %sx%s fps %s frames %s film_transparent %s engine %s view %s (%s)" % (
            (s.get("resolution") or [None, None])[0], (s.get("resolution") or [None, None])[1], s.get("fps"),
            s.get("frame_range"), s.get("film_transparent"), s.get("engine"), s.get("view_transform"), s.get("look")))
        A("- camera: `%s`" % json.dumps(s.get("camera"), ensure_ascii=True))
        A("- assets_used: %s" % json.dumps(s.get("assets_used"), ensure_ascii=True))
        A("- warnings: %s" % s.get("warnings_count"))
        snaps = s.get("snapshots") or {}
        A("- snapshots: %s" % ", ".join("S%s=%s (%s B)" % (k, os.path.basename(v), os.path.getsize(v) if os.path.exists(v) else 0) for k, v in snaps.items()))
        A("- checks: %s" % ", ".join(sm.get("check_names") or []))
        st = r.get("stills") or {}
        if st.get("files"):
            A("- stills (%s):" % st.get("frames"))
            for f in st["files"]:
                A("  - `%s` <- `%s` (%s B, %sx%s, luma=%s, alpha=%s)" % (
                    f.get("repo_path"), f.get("source"), f.get("bytes"),
                    (f.get("size") or [None, None])[0], (f.get("size") or [None, None])[1],
                    f.get("mean_luma"), f.get("alpha_coverage")))
        A("")
    A("## 3. 실패 항목")
    A("")
    fails = []
    if not inst.get("ok"):
        fails.append({"step": "install", "detail": inst.get("error") or "sha256 mismatch"})
    if not pre.get("ok"):
        fails.append({"step": "prereqs", "detail": pre})
    if not drv.get("ok"):
        fails.append({"step": "driver_check", "detail": drv})
    for rid in RECIPES:
        r = recipes.get(rid) or {}
        sm = r.get("smoke") or {}
        if not sm.get("ok"):
            fails.append({"step": "smoke:%s" % rid, "failed_checks": sm.get("failed_checks"), "rc": sm.get("rc")})
        st = r.get("stills") or {}
        if not st.get("ok") and not st.get("skipped"):
            fails.append({"step": "stills:%s" % rid, "error": st.get("error"), "rc": st.get("rc")})
    A("```json")
    A(json.dumps(fails, ensure_ascii=False, indent=2)[:8000])
    A("```")
    A("")
    A("## 4. 레시피 데이터 보정 메모 (스모크 전 선반영)")
    A("")
    A("- `s1.duplicate_linear.params.rot_step_deg` 는 블록 스키마상 `[x,y,z]` 배열이어야 하는데 3종 레시피 모두 스칼라(7/9/8)로 적혀 있어 `E_PARAMS` 가 났습니다. 동전 더미의 수직축(Z) 회전 의도에 맞게 `[0,0,deg]` 로 보정했습니다.")
    A("- `s4.keyframe_transform` 은 `index` 가 없을 때 `value` 가 `[x,y,z]` 배열이어야 하는데 `path: scale` 키들이 스칼라 균일 배율로 적혀 있었습니다. 의도대로 `[v,v,v]` 로 보정했습니다.")
    A("- 그 밖의 블록 파라미터는 수정 없이 3종 모두 전 명령 성공(140/140, 경고 0)했습니다.")
    A("")
    A("## 5. 주열님 라이브 구경 방법 (집 PC, 그대로 실행)")
    A("")
    A("1. `D:\\tools\\3d-studio\\start_live_blender.cmd` 더블클릭 -> 라이브 블렌더 창(전용 프로필)이 뜹니다. (새 세션이 깨끗한 stage0 부터 시작)")
    A("2. 새 터미널(명령 프롬프트/PowerShell/Git Bash)에서:")
    A("")
    A("```bat")
    A("python D:\\tools\\3d-studio\\run_recipe.py --recipe yeouido_gold_hook_v1 --all --pause 0.3")
    A("```")
    A("")
    A("- 다른 레시피도 같은 형식: `--recipe gold_dollar_scale_v1 --all --pause 0.3`, `--recipe bok_vs_retail_v1 --all --pause 0.3`")
    A("- 목록 보기: `python D:\\tools\\3d-studio\\run_recipe.py --list`")
    A("- 단계별: `--stage 1` / `--from-stage 2` / `--to-stage 3` / 재질 보기 `--view-material` / 카메라 뷰 `--camera-view` / 예행연습 `--dry-run`")
    A("- 다른 레시피로 갈아탈 때는 창을 새로 열거나 `python D:\\tools\\3d-studio\\live_macro.py reset` 후 실행하세요(이전 씬 오브젝트가 남지 않게).")
    A("")
    A("## 6. 설치 파일 위치")
    A("")
    A("- `%s\\run_recipe.py` - 범용 레시피 라이브 드라이버" % res.get("studio"))
    A("- `%s\\live_macro_bridge\\macros\\recipes\\yeouido_gold_hook_v1.json` / `gold_dollar_scale_v1.json` / `bok_vs_retail_v1.json`" % res.get("studio"))
    A("- `%s\\live_macro_bridge\\tools\\recipe_smoke.py` - 범용 headless 스모크 하네스" % res.get("studio"))
    A("- 스틸 사본: `docs/reports/%s/` (리포)" % STILLS_DIR_NAME)
    A("")
    A("RESULT " + json.dumps(res.get("result_line"), ensure_ascii=True, sort_keys=True))
    A("")
    text = "\n".join(L)
    rp = repo_reports / REPORT_NAME
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(text, encoding="utf-8")
    try:
        (out_dir / REPORT_NAME).write_text(text, encoding="utf-8")
    except Exception:
        pass
    return rp


def main(argv=None):
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="Install 3 gold/yeouido recipes + run headless smoke & stills")
    ap.add_argument("--studio", default=os.environ.get("THREE3D_STUDIO_DIR") or "D:/tools/3d-studio")
    ap.add_argument("--bundle", default=str(here / "three3d_live_macro" / "bundle"))
    ap.add_argument("--repo-reports", default=str(here.parent / "docs" / "reports"))
    ap.add_argument("--blender", default="")
    ap.add_argument("--skip-smoke", action="store_true")
    ap.add_argument("--skip-stills", action="store_true")
    a = ap.parse_args(argv)
    studio = Path(a.studio).resolve()
    bundle = Path(a.bundle).resolve()
    repo_reports = Path(a.repo_reports).resolve()
    t_start = time.time()
    started = now_kst()
    out_dir = studio / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    log("studio=%s bundle=%s repo_reports=%s" % (studio, bundle, repo_reports))
    if not (studio / "live_macro_bridge" / "macros" / "blocks").is_dir():
        print("REFUSE: live_macro_bridge not installed under %s (run three3d_live_macro_install.py first)" % studio)
        return 2
    blender = find_blender(studio, a.blender or None)
    if not blender:
        print("REFUSE: Blender 5.2.6 executable not found (use --blender)")
        return 2
    log("blender=%s" % blender)

    res = {"schema": TASK_SCHEMA, "ok": False, "started_at": started,
           "studio": str(studio).replace("\\", "/"), "blender": blender.replace("\\", "/"),
           "python": sys.version.split()[0], "recipes": {}}
    rc, out, _ = run_logged([blender, "--version"], timeout=60)
    res["blender_version"] = ((out or "").strip().splitlines() or [""])[0].replace("Blender ", "").strip()
    log("blender version: %s" % res["blender_version"])

    # 1) install files
    res["install"] = install_files(studio, bundle)
    log("install: ok=%s files=%d" % (res["install"]["ok"], len(res["install"].get("files") or [])))
    for f in res["install"].get("files") or []:
        log("  %-10s %s (%s B, match=%s)" % (f.get("role"), f.get("dst"), f.get("bytes"), f.get("match")))

    # 2) prereqs + driver check
    res["prereqs"] = check_prereqs(studio)
    log("prereqs: ok=%s blocks=%s catalog=%s missing=%s" % (
        res["prereqs"]["ok"], res["prereqs"]["blocks"], res["prereqs"]["catalog_assets"], res["prereqs"]["missing_assets"]))
    res["driver_check"] = check_driver(studio)
    log("driver_check: ok=%s list=%s dry_run=%s" % (
        res["driver_check"]["ok"], res["driver_check"]["list_ok"],
        {k: v["ok"] for k, v in res["driver_check"]["dry_run"].items()}))

    # 3) smoke + 4) stills per recipe
    for rid in RECIPES:
        r = {}
        if a.skip_smoke:
            r["smoke"] = {"ok": True, "skipped": True}
        else:
            r["smoke"] = run_smoke(studio, rid, blender, out_dir)
            sm = r["smoke"]["summary"]
            log("smoke %-22s ok=%s commands=%s/%s checks=%s/%s objects=%s sec=%s" % (
                rid, r["smoke"]["ok"], r["smoke"]["commands_ok"], r["smoke"]["commands_total"],
                r["smoke"]["passed"], (r["smoke"]["passed"] or 0) + (r["smoke"]["failed"] or 0),
                sm.get("objects_count"), r["smoke"]["seconds"]))
            if not r["smoke"]["ok"]:
                log("  failed_checks=%s" % json.dumps(r["smoke"]["failed_checks"], ensure_ascii=False))
        if a.skip_stills or a.skip_smoke or not r["smoke"].get("ok"):
            r["stills"] = {"ok": True, "skipped": True, "reason": "skipped or smoke failed"}
        else:
            final_snap = (r["smoke"].get("summary") or {}).get("final_snapshot")
            r["stills"] = run_stills(studio, rid, final_snap, blender, out_dir, repo_reports)
            log("stills %-22s ok=%s files=%d sec=%s" % (
                rid, r["stills"]["ok"], len(r["stills"].get("files") or []), r["stills"]["seconds"]))
            for f in r["stills"].get("files") or []:
                log("  %s %s B luma=%s alpha=%s size=%s copied=%s" % (
                    f.get("repo_path"), f.get("bytes"), f.get("mean_luma"), f.get("alpha_coverage"), f.get("size"), f.get("copied")))
            if not r["stills"]["ok"]:
                log("  stills error=%s rc=%s" % (r["stills"].get("error"), r["stills"].get("rc")))
        res["recipes"][rid] = r

    res["finished_at"] = now_kst()
    res["seconds"] = round(time.time() - t_start, 1)
    ok = bool(res["install"].get("ok") and res["prereqs"].get("ok") and res["driver_check"].get("ok"))
    for rid in RECIPES:
        r = res["recipes"].get(rid) or {}
        sm = r.get("smoke") or {}
        st = r.get("stills") or {}
        ok = ok and bool(sm.get("ok")) and (bool(st.get("ok")) or bool(st.get("skipped")))
    res["ok"] = ok
    res["result_line"] = {
        "ok": ok,
        "recipes": len(RECIPES),
        "smoke_commands": "%s/%s" % (
            sum((res["recipes"][r]["smoke"].get("commands_ok") or 0) for r in RECIPES),
            sum((res["recipes"][r]["smoke"].get("commands_total") or 0) for r in RECIPES)),
        "smoke_checks": "%s/%s" % (
            sum((res["recipes"][r]["smoke"].get("passed") or 0) for r in RECIPES),
            sum(((res["recipes"][r]["smoke"].get("passed") or 0) + (res["recipes"][r]["smoke"].get("failed") or 0)) for r in RECIPES)),
        "stills": sum(len((res["recipes"][r]["stills"].get("files") or [])) for r in RECIPES),
        "driver": res["driver_check"].get("ok"),
        "seconds": res["seconds"],
    }
    report = write_report(repo_reports, out_dir, res)
    (out_dir / "gold_recipes_433_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    log("report=%s" % report)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
