"""423: 3D 스튜디오 D: 설치 (Blender 5.2.6 LTS + MPFB 2.0.18 + MakeHuman system assets) + 1일차 스모크 S1~S5.

직행(Direct Script) 레인에서 `studio/.venv` 파이썬으로 실행한다. 인자 없이 한 번 돌면:
  1) `D:\\tools\\3d-studio\\` 에만 내려받기·압축 해제·환경고정 (C: 대용량 설치/캐시 금지)
  2) Blender 포터블(5.2.6 LTS) + MPFB 확장(2.0.18) + makehuman_system_assets(CC0) 설치
  3) `blender -b --python three3d_smoke_day1.py --python-exit-code 3` 로 S1~S5 실행
  4) `toolchain.json` · `smoke_day1.json` · `result.json` 기록, 마지막 줄 `RESULT {...}` 출력

모든 단계는 멱등 — 이미 받은 zip(sha256 일치)·압축 해제·확장이 있으면 건너뛴다.
Linux 경로는 이 스크립트를 작업대(리눅스)에서 그대로 검증하기 위한 것으로, 집 PC(Windows)에서는
`os.name == "nt"` 분기로 Windows 포터블 zip 을 쓴다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

KST = timezone(timedelta(hours=9))
SCHEMA = "three3d_studio_install_v1"
TASK_ID = "423"

# ---- 고정 버전·해시 (2026-12-18 확인) --------------------------------------
BLENDER_SERIES = "5.2"
BLENDER_VERSION = "5.2.6 LTS"
MPFB_VERSION = "2.0.18"
MPFB_SHA256 = "c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad"
MPFB_URL = ("https://extensions.blender.org/download/sha256:" + MPFB_SHA256 +
            "/add-on-mpfb-v2.0.18.zip?repository=%2Fapi%2Fv1%2Fextensions%2F&blender_version_min=4.2.0")
ASSETS_ID = "makehuman_system_assets"
ASSETS_FILE = "makehuman_system_assets_cc0.zip"
ASSETS_URL = ("https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/"
              "makehuman_system_assets_cc0.zip")
ASSETS_SHA256 = "b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107"
ASSETS_BYTES = 280737770

WIN_BASE = "D:/tools/3d-studio"
WIN_BLEND = dict(
    zip_name="blender-5.2.6-windows-x64.zip",
    dir_name="blender-5.2.6-windows-x64",
    exe_rel="blender.exe",
    url="https://download.blender.org/release/Blender5.2/blender-5.2.6-windows-x64.zip",
    sha256="005457c5228eb777adadc3587a8d8eef864cac730b92001f6cffd1918c1f033e",
    archive="zip",
)
LINUX_BLEND = dict(
    zip_name="blender-5.2.6-linux-x64.tar.xz",
    dir_name="blender-5.2.6-linux-x64",
    exe_rel="blender",
    url="https://download.blender.org/release/Blender5.2/blender-5.2.6-linux-x64.tar.xz",
    sha256="cb46b4a3f2cb033e4a1813d024ca5b184bd8738194e5aca8e6d313cd8a4cde4e",
    archive="tarxz",
)


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def log(msg: str) -> None:
    # cp949 콘솔에서도 안전하도록 ASCII 만 출력한다
    print("[%s] %s" % (datetime.now(KST).strftime("%H:%M:%S"), msg), flush=True)


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def download(url: str, dest: Path, expect_sha: str, expect_bytes: int | None = None,
             retries: int = 3, timeout: int = 60) -> dict:
    """dest 로 내려받고 sha256 검증. 이미 같은 파일이 있으면 건너뛴다(멱등)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        if sha256_file(dest) == expect_sha:
            return {"status": "cached", "path": str(dest), "bytes": dest.stat().st_size}
        log("hash mismatch on existing %s -> re-download" % dest.name)
        dest.unlink(missing_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            have = part.stat().st_size if part.exists() else 0
            req = urllib.request.Request(url, headers={"User-Agent": "short-maker/three3d-studio-install"})
            if have > 0:
                req.add_header("Range", "bytes=%d-" % have)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                code = getattr(r, "status", None) or r.getcode()
                mode = "ab" if (have > 0 and code == 206) else "wb"
                if mode == "wb":
                    have = 0
                total = r.headers.get("Content-Length")
                total = (int(total) + have) if total and str(total).isdigit() else (expect_bytes or 0)
                with open(part, mode) as f:
                    done = have
                    last_pct = -10
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        done += len(b)
                        if total:
                            pct = int(done * 100 / total)
                            if pct >= last_pct + 10:
                                last_pct = pct
                                log("  %s %d%% (%d/%d MB)" % (dest.name, pct, done // (1 << 20), total // (1 << 20)))
            got = sha256_file(part)
            if got != expect_sha:
                last_err = "sha256 mismatch: got %s want %s" % (got, expect_sha)
                part.unlink(missing_ok=True)
                continue
            os.replace(part, dest)
            sz = dest.stat().st_size
            if expect_bytes and sz != expect_bytes:
                last_err = "size mismatch: got %d want %d" % (sz, expect_bytes)
                continue
            return {"status": "downloaded", "path": str(dest), "bytes": sz, "sha256": got,
                    "attempts": attempt}
        except Exception as e:  # noqa: BLE001
            last_err = "%s: %s" % (type(e).__name__, e)
            log("  download attempt %d failed: %s" % (attempt, last_err))
            time.sleep(2 * attempt)
    raise RuntimeError("download failed for %s: %s" % (url, last_err))


def run_cmd(cmd: list, env: dict | None = None, timeout: int = 600, cwd: str | None = None) -> tuple:
    t0 = time.time()
    try:
        p = subprocess.run(cmd, env=env, cwd=cwd, timeout=timeout, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or ""), round(time.time() - t0, 1)
    except subprocess.TimeoutExpired as e:
        return 124, "TIMEOUT after %ss: %s" % (timeout, str(e)[:300]), round(time.time() - t0, 1)
    except OSError as e:
        return 127, "OSError: %s" % e, round(time.time() - t0, 1)


def blender_env(base: Path) -> dict:
    env = dict(os.environ)
    env["BLENDER_USER_CONFIG"] = str(base / "blender_config")
    env["BLENDER_USER_EXTENSIONS"] = str(base / "blender_extensions")
    env["BLENDER_USER_SCRIPTS"] = str(base / "blender_scripts")
    env["BLENDER_USER_DATAFILES"] = str(base / "blender_datafiles")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


PROBE_USER_DATA = r'''
import importlib, sys
try:
    import bl_ext.user_default.mpfb.services.locationservice as ls
    print("MPFB_USER_DATA=" + ls.LocationService.get_user_data())
    print("MPFB_USER_HOME=" + ls.LocationService.get_user_home())
except Exception as e:
    print("MPFB_PROBE_ERROR=" + repr(e))
    sys.exit(1)
'''


def probe_mpfb_user_data(exe: Path, env: dict, base: Path) -> tuple:
    p = base / "out" / "_probe_user_data.py"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(PROBE_USER_DATA, encoding="utf-8")
    rc, out, sec = run_cmd([str(exe), "-b", "--python", str(p), "--python-exit-code", "3"],
                           env=env, timeout=180)
    user_data, user_home, err = "", "", ""
    for line in out.splitlines():
        if line.startswith("MPFB_USER_DATA="):
            user_data = line.split("=", 1)[1].strip()
        elif line.startswith("MPFB_USER_HOME="):
            user_home = line.split("=", 1)[1].strip()
        elif line.startswith("MPFB_PROBE_ERROR="):
            err = line.split("=", 1)[1].strip()
    return {"rc": rc, "user_data": user_data, "user_home": user_home, "error": err, "seconds": sec}


def asset_counts(data_dir: Path) -> dict:
    out = {}
    for sub in ("skins", "clothes", "hair", "eyes", "eyebrows", "eyeslashes", "eyelashes",
                "teeth", "tongue", "proxymeshes"):
        d = data_dir / sub
        if d.is_dir():
            exts = (".mhmat", ".mhclo", ".mhskel", ".proxy", ".target")
            out[sub] = sum(1 for f in d.rglob("*") if f.is_file() and f.suffix.lower() in exts)
            if out[sub] == 0:
                out[sub] = sum(1 for _ in d.rglob("*"))
    return out


def gpu_info() -> str:
    try:
        rc, out, _ = run_cmd(["nvidia-smi", "--query-gpu=name,driver_version,memory.total",
                              "--format=csv,noheader"], timeout=20)
        if rc == 0:
            return out.strip().splitlines()[0].strip()
    except Exception:  # noqa: BLE001
        pass
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="423 3D 스튜디오 D: 설치 + 1일차 스모크")
    ap.add_argument("--plan", action="store_true", help="계획만 출력하고 끝낸다")
    a = ap.parse_args(argv)

    is_win = os.name == "nt"
    bl = dict(WIN_BLEND if is_win else LINUX_BLEND)
    base = Path(os.environ.get("THREE3D_STUDIO_DIR") or (WIN_BASE if is_win else (Path.home() / "3d-studio")))
    # Windows에서는 반드시 D: 아래여야 한다(대용량 C: 금지). 테스트용 env override 가 있을 때만 예외.
    if is_win and not os.environ.get("THREE3D_STUDIO_DIR") and base.drive.upper() != "D:":
        print("REFUSE: base is not on D: -> %s" % base)
        return 2
    if a.plan:
        print("RESULT " + json.dumps({
            "ok": True, "plan": {
                "base": str(base), "blender": bl, "mpfb": {"version": MPFB_VERSION, "sha256": MPFB_SHA256},
                "assets": {"file": ASSETS_FILE, "sha256": ASSETS_SHA256, "bytes": ASSETS_BYTES},
                "smoke": "three3d_smoke_day1.py S1~S5",
            }}, ensure_ascii=True, sort_keys=True))
        return 0

    started = time.time()
    res = {"schema": SCHEMA, "task": TASK_ID, "ok": False, "base": str(base), "platform": sys.platform,
           "started_at": now_kst(), "steps": {}, "errors": []}
    steps = res["steps"]

    def fail(step: str, msg: str) -> int:
        steps.setdefault(step, {})["ok"] = False
        steps[step]["error"] = msg
        res["errors"].append("%s: %s" % (step, msg))
        res["seconds"] = round(time.time() - started, 1)
        res["ended_at"] = now_kst()
        out_dir = base / "out"
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass
        print("RESULT " + json.dumps(res, ensure_ascii=True, separators=(",", ":")))
        return 1

    # ---- 0. 폴더·디스크 ----------------------------------------------------
    try:
        for d in ("downloads", "out", "blender_config", "blender_extensions",
                  "blender_scripts", "blender_datafiles"):
            (base / d).mkdir(parents=True, exist_ok=True)
        du = shutil.disk_usage(str(base.anchor) if Path(base).anchor else str(base))
        steps["dirs"] = {"ok": True, "free_gb": round(du.free / (1 << 30), 1),
                         "total_gb": round(du.total / (1 << 30), 1)}
        if du.free < 4 * (1 << 30):
            res["warnings"] = ["low disk: free_gb=%s" % steps["dirs"]["free_gb"]]
    except Exception as e:  # noqa: BLE001
        return fail("dirs", repr(e))
    log("base=%s free=%sGB" % (base, steps["dirs"]["free_gb"]))

    # ---- 1. Blender 다운로드 + 해제 ----------------------------------------
    bl_zip = base / "downloads" / bl["zip_name"]
    try:
        d = download(bl["url"], bl_zip, bl["sha256"])
        steps["blender_download"] = {"ok": True, **d}
        log("blender archive: %s (%s)" % (d["status"], d["bytes"]))
    except Exception as e:  # noqa: BLE001
        return fail("blender_download", str(e))

    blender_dir = base / bl["dir_name"]
    exe = blender_dir / bl["exe_rel"]
    if not exe.exists():
        log("extracting blender archive ...")
        try:
            t0 = time.time()
            if bl["archive"] == "zip":
                with zipfile.ZipFile(bl_zip) as z:
                    z.extractall(base)
            else:
                with tarfile.open(bl_zip, "r:xz") as tf:
                    tf.extractall(base)
            steps["blender_extract"] = {"ok": exe.exists(), "seconds": round(time.time() - t0, 1)}
            log("extracted in %.1fs" % (time.time() - t0))
        except Exception as e:  # noqa: BLE001
            return fail("blender_extract", repr(e))
    else:
        steps["blender_extract"] = {"ok": True, "status": "already extracted"}
    if not exe.exists():
        return fail("blender_extract", "blender executable not found: %s" % exe)
    if not is_win:
        try:
            exe.chmod(exe.stat().st_mode | 0o111)
        except OSError:
            pass

    env = blender_env(base)
    rc, out, sec = run_cmd([str(exe), "--version"], env=env, timeout=60)
    vline = next((ln.strip() for ln in out.splitlines() if ln.strip().lower().startswith("blender")), "")
    steps["blender_version"] = {"ok": rc == 0 and BLENDER_VERSION.split()[0] in out, "line": vline,
                                "rc": rc, "seconds": sec}
    log("blender --version: %s" % vline)
    if not steps["blender_version"]["ok"]:
        return fail("blender_version", "unexpected version output: %s" % out[-300:])

    # ---- 2. MPFB 확장 설치 --------------------------------------------------
    mpfb_zip = base / "downloads" / ("mpfb-%s.zip" % MPFB_VERSION)
    try:
        d = download(MPFB_URL, mpfb_zip, MPFB_SHA256)
        steps["mpfb_download"] = {"ok": True, **d}
        log("mpfb archive: %s (%s)" % (d["status"], d["bytes"]))
    except Exception as e:  # noqa: BLE001
        return fail("mpfb_download", str(e))

    manifest = base / "blender_extensions" / "user_default" / "mpfb" / "blender_manifest.toml"
    mpfb_version_found = ""
    if manifest.is_file():
        steps["mpfb_install"] = {"ok": True, "status": "already installed", "manifest": str(manifest)}
    else:
        log("installing MPFB extension via blender --command extension install-file ...")
        rc, out, sec = run_cmd([str(exe), "--command", "extension", "install-file",
                                "-r", "user_default", "-e", str(mpfb_zip)], env=env, timeout=600)
        status_line = next((ln.strip() for ln in out.splitlines() if ln.strip().startswith("STATUS")), "")
        steps["mpfb_install"] = {"ok": manifest.is_file(), "rc": rc, "status_line": status_line,
                                 "seconds": sec, "tail": out[-1200:]}
        log("mpfb install: %s" % (status_line or ("rc=%s" % rc)))
        if not manifest.is_file():
            return fail("mpfb_install", "manifest missing after install: " + out[-500:])
    try:
        for ln in manifest.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.strip().startswith("version"):
                mpfb_version_found = ln.split("=", 1)[1].strip().strip('"')
                break
    except OSError:
        pass
    steps["mpfb_install"]["version"] = mpfb_version_found
    if mpfb_version_found != MPFB_VERSION:
        return fail("mpfb_install", "mpfb version mismatch: %r" % mpfb_version_found)

    # ---- 3. MakeHuman system assets (CC0) ----------------------------------
    assets_zip = base / "downloads" / ASSETS_FILE
    try:
        d = download(ASSETS_URL, assets_zip, ASSETS_SHA256, expect_bytes=ASSETS_BYTES, timeout=120)
        steps["assets_download"] = {"ok": True, **d}
        log("assets archive: %s (%s)" % (d["status"], d["bytes"]))
    except Exception as e:  # noqa: BLE001
        return fail("assets_download", str(e))

    probe = probe_mpfb_user_data(exe, env, base)
    steps["mpfb_user_data_probe"] = probe
    user_data = Path(probe["user_data"]) if probe.get("user_data") else (
        base / "blender_extensions" / ".user" / "user_default" / "mpfb" / "data")
    log("mpfb user_data=%s" % user_data)

    counts_before = asset_counts(user_data) if user_data.is_dir() else {}
    if counts_before.get("skins"):
        steps["assets_extract"] = {"ok": True, "status": "already extracted", "counts": counts_before}
    else:
        log("extracting system assets -> %s ..." % user_data)
        try:
            t0 = time.time()
            user_data.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(assets_zip) as z:
                z.extractall(user_data)
            counts = asset_counts(user_data)
            steps["assets_extract"] = {"ok": bool(counts.get("skins")), "seconds": round(time.time() - t0, 1),
                                       "counts": counts}
            log("assets extracted in %.1fs: %s" % (time.time() - t0, counts))
        except Exception as e:  # noqa: BLE001
            return fail("assets_extract", repr(e))
        if not steps["assets_extract"]["ok"]:
            return fail("assets_extract", "skins dir empty after extract")
    res["asset_packs"] = [{"id": ASSETS_ID, "file": ASSETS_FILE, "sha256": ASSETS_SHA256,
                           "bytes": ASSETS_BYTES, "license": "CC0", "url": ASSETS_URL,
                           "counts": steps["assets_extract"].get("counts", {})}]

    # ---- 4. 스모크 S1~S5 -----------------------------------------------------
    here = Path(__file__).resolve().parent
    smoke_src = here / "three3d_smoke_day1.py"
    if not smoke_src.is_file():
        return fail("smoke", "smoke script missing next to installer: %s" % smoke_src)
    smoke_dst = base / "three3d_smoke_day1.py"
    shutil.copyfile(smoke_src, smoke_dst)
    out_dir = base / "out"
    smoke_json = out_dir / "smoke_day1.json"
    smoke_glb = out_dir / "smoke_day1.glb"
    for p in (smoke_json,):
        p.unlink(missing_ok=True)
    log("running smoke_day1 (blender -b --python ... --python-exit-code 3) ...")
    rc, out, sec = run_cmd([str(exe), "-b", "--python", str(smoke_dst), "--python-exit-code", "3",
                            "--", "--out", str(smoke_json), "--work-dir", str(out_dir)],
                           env=env, timeout=900, cwd=str(base))
    (out_dir / "smoke_day1.log").write_text(out, encoding="utf-8")
    smoke = {}
    try:
        if smoke_json.is_file():
            smoke = json.loads(smoke_json.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        res["errors"].append("smoke json parse: %r" % (e,))
    checks_ok = {k: bool(v.get("ok")) for k, v in (smoke.get("checks") or {}).items()}
    steps["smoke"] = {"ok": rc == 0 and bool(smoke.get("ok")), "rc": rc, "seconds": sec,
                      "passed": smoke.get("summary", {}).get("passed"),
                      "total": smoke.get("summary", {}).get("total"),
                      "checks": checks_ok, "json": str(smoke_json), "glb_bytes": (
                          smoke_glb.stat().st_size if smoke_glb.exists() else 0)}
    log("smoke rc=%s %s/%s %s" % (rc, steps["smoke"]["passed"], steps["smoke"]["total"], checks_ok))
    if not steps["smoke"]["ok"]:
        res["smoke_tail"] = out[-1500:]
        return fail("smoke", "smoke failed rc=%s checks=%s" % (rc, checks_ok))

    # ---- 5. toolchain.json ---------------------------------------------------
    try:
        exe_sha = sha256_file(exe)
    except OSError:
        exe_sha = ""
    tc = {
        "schema_version": "1.0",
        "pinned_at": now_kst(),
        "blender": {
            "version": BLENDER_VERSION, "version_string": smoke.get("blender", {}).get("version_string", ""),
            "build_hash": smoke.get("blender", {}).get("build_hash", ""),
            "exe": str(exe).replace("\\", "/"), "exe_sha256": exe_sha,
            "archive": bl["zip_name"], "archive_sha256": bl["sha256"], "source": bl["url"],
            "user_config": str(base / "blender_config"), "user_extensions": str(base / "blender_extensions"),
        },
        "mpfb": {"version": MPFB_VERSION, "manifest": str(manifest).replace("\\", "/"),
                 "license": "GPL-3.0-or-later", "zip_sha256": MPFB_SHA256, "source": MPFB_URL,
                 "user_data": str(user_data).replace("\\", "/")},
        "asset_packs": res.get("asset_packs", []),
        "rig": {"type": "rigify", "lib": "rigify " + BLENDER_SERIES, "metarig": "rigify.human_toes"},
        "host": {"platform": platform.platform(), "machine": platform.machine(),
                 "python": sys.version.split()[0], "gpu": gpu_info()},
        "smoke": {"file": "out/smoke_day1.json", "passed": steps["smoke"]["passed"],
                  "total": steps["smoke"]["total"], "checks": checks_ok,
                  "metrics": {k: v.get("metrics", {}) for k, v in (smoke.get("checks") or {}).items()}},
    }
    (base / "toolchain.json").write_text(json.dumps(tc, ensure_ascii=False, indent=1), encoding="utf-8")
    steps["toolchain"] = {"ok": True, "path": str(base / "toolchain.json")}

    res["ok"] = True
    res["seconds"] = round(time.time() - started, 1)
    res["ended_at"] = now_kst()
    res["summary"] = {
        "blender": steps["blender_version"]["line"],
        "mpfb": mpfb_version_found,
        "smoke": "%s/%s" % (steps["smoke"]["passed"], steps["smoke"]["total"]),
        "checks": checks_ok,
        "vertices": (smoke.get("checks", {}).get("S2", {}).get("metrics", {}) or {}).get("vertices"),
        "bones_default": (smoke.get("checks", {}).get("S3", {}).get("metrics", {}) or {}).get("bones"),
        "bones_rigify": (smoke.get("checks", {}).get("S4", {}).get("metrics", {}) or {}).get("generated_bones"),
        "glb_bytes": steps["smoke"]["glb_bytes"],
        "exe": str(exe), "toolchain": str(base / "toolchain.json"),
    }
    try:
        (out_dir / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    log("DONE ok=True in %.1fs" % res["seconds"])
    print("RESULT " + json.dumps(res, ensure_ascii=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        sys.exit(1)
