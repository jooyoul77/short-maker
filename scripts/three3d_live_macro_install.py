#!/usr/bin/env python3
"""Install the Blender Live Macro Bridge + pilot scene into D:\\tools\\3d-studio.

Runs on the home PC (Windows, Git Bash, studio/.venv python) and also on Linux
for sandbox validation:

    python scripts/three3d_live_macro_install.py

Steps (all idempotent):
  1. copy bundle (scripts/three3d_live_macro/bundle) -> <studio>/live_macro_bridge etc.
  2. scan assets -> assets/catalog.json (build_catalog.py)
  3. build live/base/live_base_stage0.blend (Blender --background)
  4. build extension zip + install into dedicated profile live/blender_profile
  5. headless smoke: test_bridge.py (bridge contract), test_recipe.py (pilot_scale_v1 4 stages + snapshots)
  6. background stills of the final snapshot (frame 1 & 57) via render_background.py
  7. write out/live_macro_install_result.json + out/live_macro_install_report.md, last line RESULT {...}

Only writes under <studio>. Does not touch repo-short-maker's econ shorts pipeline.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
TASK_SCHEMA = "live_macro_install_v1"
EXTENSION_FILES = [
    "blender_manifest.toml", "__init__.py", "config.py", "util.py", "schema.py",
    "registry.py", "api.py", "builtin_blocks.py", "bridge.py",
]
RUNTIME_DIRS = ["inbox", "processing", "done", "failed", "outbox", "snapshots",
                "previews", "renders", "audit"]
TOP_FILES = ["start_live_blender.cmd", "run_pilot_scale.py", "live_macro.py", "render_background.py"]


def now_kst():
    return datetime.now(KST).isoformat(timespec="seconds")


def log(msg):
    print("[%s] %s" % (datetime.now(KST).strftime("%H:%M:%S"), msg), flush=True)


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


def run_logged(cmd, env=None, timeout=900, log_path=None):
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace", env=env, timeout=timeout)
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


def copy_bundle(bundle: Path, studio: Path):
    copied = []
    dst_bridge = studio / "live_macro_bridge"
    src_bridge = bundle / "live_macro_bridge"
    if not src_bridge.is_dir():
        raise SystemExit("bundle missing: %s" % src_bridge)
    for src in src_bridge.rglob("*"):
        if src.is_dir():
            continue
        rel = src.relative_to(src_bridge)
        top = rel.parts[0]
        if top in RUNTIME_DIRS or rel.name in ("session.json", "status.json", "owner.lock", "runtime_config.json"):
            continue
        if "__pycache__" in rel.parts or src.suffix in (".pyc", ".pyo"):
            continue
        dst = dst_bridge / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(str(dst.relative_to(studio)).replace("\\", "/"))
    for name in TOP_FILES:
        src = bundle / name
        if not src.is_file():
            continue
        dst = studio / name
        shutil.copy2(src, dst)
        if name.endswith(".py"):
            try:
                os.chmod(dst, 0o755)
            except Exception:
                pass
        copied.append(name)
    for d in RUNTIME_DIRS:
        (dst_bridge / d).mkdir(parents=True, exist_ok=True)
    return copied


def build_catalog(studio: Path, bridge_dir: Path):
    tools_dir = str(bridge_dir / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import importlib
    bc = importlib.import_module("build_catalog")
    importlib.reload(bc)
    cat = bc.build_catalog(studio)
    out = studio / "assets" / "catalog.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cat, f, ensure_ascii=False, indent=2)
    kinds = {}
    for a in cat["assets"]:
        kinds[a["kind"]] = kinds.get(a["kind"], 0) + 1
    return cat, kinds, out


def build_base_blend(blender, bridge_dir: Path, studio: Path, out_dir: Path):
    base = studio / "live" / "base" / "live_base_stage0.blend"
    script = bridge_dir / "tools" / "make_base_blend.py"
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["LIVE_MACRO_STUDIO"] = str(studio)
    env["LIVE_MACRO_ROOT"] = str(bridge_dir)
    cmd = [blender, "-b", "--factory-startup", "--python", str(script),
           "--python-exit-code", "3", "--", "--out", str(base)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "install_make_base_blend.log")
    res = parse_prefixed(out, "BASE_BLEND_RESULT")
    ok = rc == 0 and base.exists() and base.stat().st_size > 0 and (res or {}).get("ok") is True
    return {"ok": bool(ok), "rc": rc, "seconds": secs, "path": str(base),
            "bytes": base.stat().st_size if base.exists() else 0, "result": res}


def install_extension(blender, bridge_dir: Path, studio: Path, out_dir: Path):
    profile = studio / "live" / "blender_profile"
    profile.mkdir(parents=True, exist_ok=True)
    dist = bridge_dir / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    zpath = dist / "live_macro_bridge-0.1.0.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in EXTENSION_FILES:
            src = bridge_dir / fn
            if not src.is_file():
                return {"ok": False, "error": "missing extension file: %s" % fn}
            z.write(src, "live_macro_bridge/" + fn)
    env = dict(os.environ)
    env["BLENDER_USER_RESOURCES"] = str(profile)
    env["PYTHONUTF8"] = "1"
    cmd = [blender, "--command", "extension", "install-file", "-r", "user_default", "-e", str(zpath)]
    rc, out, secs = run_logged(cmd, env=env, timeout=180, log_path=out_dir / "install_extension.log")
    inst_dir = profile / "extensions" / "user_default" / "live_macro_bridge"
    ok = rc == 0 and inst_dir.is_dir() and (inst_dir / "blender_manifest.toml").is_file()
    return {"ok": bool(ok), "rc": rc, "seconds": secs, "zip": str(zpath), "zip_bytes": zpath.stat().st_size,
            "installed_dir": str(inst_dir), "installed": inst_dir.is_dir()}


def run_test_bridge(blender, studio: Path, bridge_dir: Path, out_dir: Path):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["LIVE_MACRO_STUDIO"] = str(studio)
    env["LIVE_MACRO_ROOT"] = str(bridge_dir)
    js = out_dir / "live_macro_bridge_test.json"
    cmd = [blender, "-b", "--factory-startup", "--python", str(bridge_dir / "tools" / "test_bridge.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=300, log_path=out_dir / "install_test_bridge.log")
    data = None
    try:
        data = json.loads(js.read_text(encoding="utf-8"))
    except Exception:
        pass
    ok = rc == 0 and isinstance(data, dict) and data.get("ok") is True
    return {"ok": bool(ok), "rc": rc, "seconds": secs, "json": str(js),
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "blocks": (data or {}).get("blocks"),
            "failed_checks": [c for c in (data or {}).get("checks", []) if not c.get("ok")][:8],
            "result": parse_prefixed(out, "BRIDGE_TEST_RESULT")}


def run_test_recipe(blender, studio: Path, bridge_dir: Path, base: Path, out_dir: Path):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["LIVE_MACRO_STUDIO"] = str(studio)
    env["LIVE_MACRO_ROOT"] = str(bridge_dir)
    js = out_dir / "live_macro_recipe_smoke.json"
    cmd = [blender, "-b", "--factory-startup", str(base), "--python", str(bridge_dir / "tools" / "test_recipe.py"),
           "--python-exit-code", "3", "--", "--studio", str(studio), "--out", str(js)]
    rc, out, secs = run_logged(cmd, env=env, timeout=600, log_path=out_dir / "install_test_recipe.log")
    data = None
    try:
        data = json.loads(js.read_text(encoding="utf-8"))
    except Exception:
        pass
    ok = rc == 0 and isinstance(data, dict) and data.get("ok") is True
    summ = (data or {}).get("summary") or {}
    return {"ok": bool(ok), "rc": rc, "seconds": secs, "json": str(js),
            "passed": (data or {}).get("passed"), "failed": (data or {}).get("failed"),
            "failed_checks": [c for c in (data or {}).get("checks", []) if not c.get("ok")][:8] + (data or {}).get("failures", [])[:4],
            "summary": summ, "result": parse_prefixed(out, "RECIPE_SMOKE_RESULT")}


def run_stills(studio: Path, bridge_dir: Path, final_snap, session_id, out_dir: Path, blender, frames="1,57"):
    if not final_snap or not os.path.exists(final_snap):
        return {"ok": False, "error": "no final snapshot for stills"}
    previews = bridge_dir / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    prefix = "still_%s_f" % (session_id or "smoke")
    js = out_dir / "install_still_result.json"
    cmd = [sys.executable, str(studio / "render_background.py"), "--snapshot", final_snap,
           "--out", str(previews), "--frames", frames, "--prefix", prefix,
           "--blender", blender, "--json", str(js)]
    rc, out, secs = run_logged(cmd, env=dict(os.environ, PYTHONUTF8="1"), timeout=900,
                               log_path=out_dir / "install_stills.log")
    data = None
    try:
        data = json.loads(js.read_text(encoding="utf-8"))
    except Exception:
        pass
    ok = rc == 0 and isinstance(data, dict) and data.get("ok") is True
    files = (data or {}).get("files") or []
    stats = []
    for p in files:
        st = {"path": p, "bytes": os.path.getsize(p) if os.path.exists(p) else 0}
        for pf in (data or {}).get("per_frame") or []:
            if p.endswith("_f%04d.png" % int(pf.get("frame", -1))):
                st.update({k: pf.get(k) for k in ("frame", "seconds", "mean_luma", "alpha_coverage", "max_rgb", "size")})
        stats.append(st)
    nonblack = all((s.get("mean_luma") is None or s.get("mean_luma", 0) > 0.002) and s["bytes"] > 0 for s in stats) if stats else False
    return {"ok": bool(ok and nonblack), "rc": rc, "seconds": secs, "prefix": prefix,
            "files": stats, "nonblack": nonblack, "resolution": (data or {}).get("resolution"),
            "engine": (data or {}).get("engine"), "json": str(js),
            "result": parse_prefixed(out, "RENDER_SUMMARY")}


def write_report(studio: Path, out_dir: Path, res: dict):
    lines = []
    L = lines.append
    ok = res.get("ok")
    L("# Live Macro Bridge install & pilot_scale_v1 smoke report")
    L("")
    L("- 결과: **%s**" % ("성공" if ok else "실패"))
    L("- 시각: %s (KST) · 소요: %s초" % (res.get("finished_at"), res.get("seconds")))
    L("- studio: `%s`" % studio)
    L("- blender: `%s` (%s)" % (res.get("blender"), res.get("blender_version")))
    L("")
    L("## 1. 단계 요약")
    L("")
    L("| 단계 | 결과 | 핵심 수치 |")
    L("|---|---|---|")
    files = res.get("files_copied") or []
    L("| bundle 복사 | %s | %d files |" % ("OK" if files else "FAIL", len(files)))
    cat = res.get("catalog") or {}
    L("| catalog.json | %s | assets %s %s |" % ("OK" if cat.get("assets") else "FAIL", cat.get("assets"), json.dumps(cat.get("kinds"), ensure_ascii=True)))
    base = res.get("base_blend") or {}
    L("| base blend | %s | %s bytes, rc %s |" % ("OK" if base.get("ok") else "FAIL", base.get("bytes"), base.get("rc")))
    ext = res.get("extension") or {}
    L("| extension install | %s | zip %s bytes, installed=%s |" % ("OK" if ext.get("ok") else "FAIL", ext.get("zip_bytes"), ext.get("installed")))
    tb = res.get("test_bridge") or {}
    L("| test_bridge (headless) | %s | passed %s / failed %s (blocks %s) |" % ("OK" if tb.get("ok") else "FAIL", tb.get("passed"), tb.get("failed"), tb.get("blocks")))
    tr = res.get("test_recipe") or {}
    sm = tr.get("summary") or {}
    L("| test_recipe pilot_scale_v1 | %s | passed %s / failed %s, objects %s, materials %s |" % (
        "OK" if tr.get("ok") else "FAIL", tr.get("passed"), tr.get("failed"), sm.get("objects_count"), sm.get("materials_count")))
    stl = res.get("stills") or {}
    L("| background stills | %s | %s |" % ("OK" if stl.get("ok") else ("SKIP" if stl.get("skipped") else "FAIL"),
                                         ", ".join("%s (%s B, luma=%s)" % (os.path.basename(f.get("path", "")), f.get("bytes"), f.get("mean_luma")) for f in (stl.get("files") or [])) or stl.get("error")))
    L("")
    L("## 2. pilot_scale_v1 스모크 상세")
    L("")
    if sm:
        L("- session: `%s` · scene_revision %s · last_seq %s" % (sm.get("session_id"), sm.get("session_revision"), sm.get("last_seq")))
        L("- objects %s · materials %s · images %s" % (sm.get("objects_count"), sm.get("materials_count"), sm.get("images_count")))
        L("- snapshots:")
        for k, v in (sm.get("snapshots") or {}).items():
            try:
                sz = os.path.getsize(v)
            except Exception:
                sz = 0
            L("  - S%s: `%s` (%s bytes)" % (k, v, sz))
        L("- framing (UV bounds): `%s`" % json.dumps(sm.get("framing"), ensure_ascii=True))
    checks = []
    try:
        checks = json.loads(Path(tr.get("json", "")).read_text(encoding="utf-8")).get("checks", [])
    except Exception:
        checks = []
    if checks:
        L("")
        L("### checks")
        for c in checks:
            L("- [%s] %s" % ("x" if c.get("ok") else " ", c.get("name")))
    L("")
    L("## 3. 실패 항목")
    L("")
    fails = []
    for name in ("base_blend", "extension", "test_bridge", "test_recipe", "stills"):
        blk = res.get(name) or {}
        if blk and not blk.get("ok") and not blk.get("skipped"):
            fails.append({"step": name, "failed_checks": blk.get("failed_checks"), "rc": blk.get("rc"), "result": blk.get("result")})
    L("```json")
    L(json.dumps(fails, ensure_ascii=False, indent=2)[:8000])
    L("```")
    L("")
    L("## 4. 설치 파일 위치")
    L("")
    L("- `%s\\start_live_blender.cmd` — 더블클릭 1회로 라이브 블렌더(전용 프로필) + 브리지 기동" % studio)
    L("- `%s\\run_pilot_scale.py` — 4단계 매크로를 inbox로 보내는 드라이버 (`--stage 1`, `--all`, `--from-stage 2`)" % studio)
    L("- `%s\\render_background.py` — GUI와 분리된 `--background` 스틸/영상 렌더" % studio)
    L("- `%s\\live_macro.py` — CLI (status/doctor/send/snapshot/view/still/render/undo/reset/resume)" % studio)
    L("- `%s\\live_macro_bridge\\` — 확장 소스 + 파일 큐(runtime) + macros/blocks + recipes" % studio)
    L("- `%s\\live\\blender_profile\\` — 전용 BLENDER_USER_RESOURCES (기본 프로필 무간섭)" % studio)
    L("- `%s\\live\\base\\live_base_stage0.blend` — 세션 시작 템플릿" % studio)
    L("- `%s\\assets\\catalog.json` — 에셋 카탈로그(실제 폴더 스캔)" % studio)
    L("")
    L("## 5. 다음 단계 (주열님)")
    L("")
    L("1. `D:\\tools\\3d-studio\\start_live_blender.cmd` 더블클릭 -> 라이브 블렌더 창(전용 프로필)이 뜸")
    L("2. 새 터미널에서 `python D:\\tools\\3d-studio\\run_pilot_scale.py --stage 1 --pause 0.4` (또는 `--all`)")
    L("3. 뷰포트를 마우스로 360도 돌려보며 1호 씬(미·일 금리차 물리 저울) 조립 과정 라이브 구경")
    L("4. `python D:\\tools\\3d-studio\\live_macro.py view --mode MATERIAL` (2단계 끝나고 재질 확인)")
    L("")
    L("RESULT " + json.dumps(res.get("result_line"), ensure_ascii=True, sort_keys=True))
    L("")
    p = out_dir / "live_macro_install_report.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def main(argv=None):
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="Install Live Macro Bridge into 3d-studio")
    ap.add_argument("--studio", default=os.environ.get("THREE3D_STUDIO_DIR") or "D:/tools/3d-studio")
    ap.add_argument("--bundle", default=str(here / "three3d_live_macro" / "bundle"))
    ap.add_argument("--blender", default="")
    ap.add_argument("--skip-stills", action="store_true")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--still-frames", default="1,57")
    a = ap.parse_args(argv)
    studio = Path(a.studio).resolve()
    bundle = Path(a.bundle).resolve()
    t_start = time.time()
    started = now_kst()
    out_dir = studio / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    log("studio=%s bundle=%s" % (studio, bundle))
    if not (studio / "assets").is_dir():
        print("REFUSE: assets folder missing under %s (run asset fetch first)" % studio)
        return 2
    blender = find_blender(studio, a.blender or None)
    if not blender:
        print("REFUSE: Blender 5.2.6 executable not found (use --blender)")
        return 2
    log("blender=%s" % blender)

    res = {"schema": TASK_SCHEMA, "ok": False, "started_at": started, "studio": str(studio).replace("\\", "/"),
           "blender": blender.replace("\\", "/"), "python": sys.version.split()[0]}

    # blender version
    rc, out, _ = run_logged([blender, "--version"], timeout=60)
    first = (out or "").strip().splitlines()[0] if out else ""
    res["blender_version"] = first.replace("Blender ", "").strip()
    log("blender version: %s" % res["blender_version"])

    # 1) copy bundle
    copied = copy_bundle(bundle, studio)
    res["files_copied"] = copied
    bridge_dir = studio / "live_macro_bridge"
    log("copied %d files into %s" % (len(copied), studio))

    runtime_cfg = {
        "studio": str(studio).replace("\\", "/"),
        "root": str(bridge_dir).replace("\\", "/"),
        "recipe_id": "pilot_scale_v1",
        "blender": blender.replace("\\", "/"),
        "installed_at": now_kst(),
        "bridge_version": "0.1.0",
    }
    (bridge_dir / "runtime_config.json").write_text(json.dumps(runtime_cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) catalog
    cat, kinds, cat_path = build_catalog(studio, bridge_dir)
    res["catalog"] = {"assets": len(cat["assets"]), "kinds": kinds, "path": str(cat_path),
                      "built_at": cat.get("built_at")}
    log("catalog: %d assets %s" % (len(cat["assets"]), kinds))

    # 3) base blend
    res["base_blend"] = build_base_blend(blender, bridge_dir, studio, out_dir)
    log("base blend: ok=%s bytes=%s" % (res["base_blend"]["ok"], res["base_blend"]["bytes"]))
    if not res["base_blend"]["ok"]:
        res["finished_at"] = now_kst()
        res["seconds"] = round(time.time() - t_start, 1)
        res["result_line"] = {"ok": False, "step": "base_blend", "rc": res["base_blend"]["rc"]}
        rp = write_report(studio, out_dir, res)
        (out_dir / "live_macro_install_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True))
        return 1

    # 4) extension
    res["extension"] = install_extension(blender, bridge_dir, studio, out_dir)
    log("extension: ok=%s installed=%s" % (res["extension"]["ok"], res["extension"].get("installed")))

    # 5) headless smoke tests
    skipped_tests = bool(a.skip_tests)
    res["tests_skipped"] = skipped_tests
    if not skipped_tests:
        res["test_bridge"] = run_test_bridge(blender, studio, bridge_dir, out_dir)
        log("test_bridge: ok=%s passed=%s failed=%s" % (res["test_bridge"]["ok"], res["test_bridge"]["passed"], res["test_bridge"]["failed"]))
        res["test_recipe"] = run_test_recipe(blender, studio, bridge_dir, studio / "live" / "base" / "live_base_stage0.blend", out_dir)
        log("test_recipe: ok=%s passed=%s failed=%s" % (res["test_recipe"]["ok"], res["test_recipe"]["passed"], res["test_recipe"]["failed"]))
    else:
        res["test_bridge"] = {"ok": True, "skipped": True}
        res["test_recipe"] = {"ok": True, "skipped": True, "summary": {}}

    # 6) stills
    sm = (res.get("test_recipe") or {}).get("summary") or {}
    if a.skip_stills or skipped_tests or not res["test_recipe"].get("ok"):
        res["stills"] = {"ok": True, "skipped": True, "reason": "skipped or recipe smoke failed"}
    else:
        res["stills"] = run_stills(studio, bridge_dir, sm.get("final_snapshot"), sm.get("session_id"), out_dir, blender,
                                   frames=a.still_frames)
        log("stills: ok=%s files=%d" % (res["stills"]["ok"], len(res["stills"].get("files") or [])))

    res["finished_at"] = now_kst()
    res["seconds"] = round(time.time() - t_start, 1)
    ok = bool(res["base_blend"].get("ok") and res["extension"].get("ok") and
              res.get("test_bridge", {}).get("ok") and res.get("test_recipe", {}).get("ok") and
              res.get("stills", {}).get("ok") and len(copied) > 0)
    res["ok"] = ok
    res["result_line"] = {
        "ok": ok,
        "catalog_assets": len(cat["assets"]),
        "blocks": (res.get("test_bridge") or {}).get("blocks"),
        "bridge_checks": "%s/%s" % (res["test_bridge"].get("passed"), (res["test_bridge"].get("passed") or 0) + (res["test_bridge"].get("failed") or 0)) if not skipped_tests else "skipped",
        "recipe_checks": "%s/%s" % (res["test_recipe"].get("passed"), (res["test_recipe"].get("passed") or 0) + (res["test_recipe"].get("failed") or 0)) if not skipped_tests else "skipped",
        "objects": sm.get("objects_count"),
        "stills": len((res.get("stills") or {}).get("files") or []),
        "seconds": res["seconds"],
    }
    report = write_report(studio, out_dir, res)
    (out_dir / "live_macro_install_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    log("report=%s" % report)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
