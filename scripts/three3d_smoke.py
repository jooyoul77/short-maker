"""#394 Three.js + Remotion 3D 경제 차트 스모크.

D 드라이브에만 설치 -> tsc --noEmit -> 스틸 4장 -> 8초 렌더 -> 게이트 N1~N6 -> 드라이브 복사 -> RESULT 1줄.
C 드라이브 사용 금지(주열님 지시 2026-12-17). --plan 은 아무것도 실행하지 않고 계획만 출력한다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REMOTION = ROOT / "studio" / "fusion" / "remotion"
OUT_DIR = ROOT / "out" / "three3d" / "394"
COMPOSITION = "Econ3D"
FPS = 30
FRAMES = 240
WIDTH = 1920
HEIGHT = 1080
THREE_VER = "0.187.0"
TYPES_THREE_VER = "0.187.0"
CACHE_ROOT = Path("D:/cache")
DRIVE_SUBDIR = "3d_exp"
DEFAULT_DRIVE = "G:/내 드라이브/shorts-queue"
STILL_FRAMES = (0, 45, 120, 210)
GL_MODES = ("angle", "swangle", "off")
NPM_TIMEOUT = 900
NPX_TIMEOUT = 900
GOLD_BGR = (81, 196, 245)
RED_BGR = (79, 77, 255)
COLOR_TOL = 26
_DRIVE_RE = re.compile(r"^([A-Za-z]):[\\/]")

def _drive_letter(p) -> str:
    m = _DRIVE_RE.match(str(p))
    return m.group(1).upper() if m else ""


def assert_d_drive(path, allow_non_d: bool = False) -> Path:
    p = Path(path)
    if allow_non_d:
        return p
    if _drive_letter(p) != "D":
        raise SystemExit("D 드라이브가 아닙니다(설치 금지): " + str(p))
    return p


def task_env(base=None, cache_root=None) -> dict:
    env = dict(os.environ if base is None else base)
    cache = Path(cache_root) if cache_root is not None else CACHE_ROOT
    env["npm_config_cache"] = str(cache / "npm")
    env["npm_config_update_notifier"] = "false"
    env["npm_config_fund"] = "false"
    env["npm_config_audit"] = "false"
    env["TMP"] = str(cache / "tmp")
    env["TEMP"] = str(cache / "tmp")
    env["TMPDIR"] = str(cache / "tmp")
    env["PYTHONUTF8"] = "1"
    return env


def node_bin(name: str) -> str:
    return shutil.which(name) or shutil.which(name + ".cmd") or name


def npm_install_args() -> list[str]:
    return ["install", "--no-audit", "--no-fund", "--save-exact",
            "three@" + THREE_VER, "@types/three@" + TYPES_THREE_VER]


def gl_flags(mode: str) -> list[str]:
    if mode == "angle":
        return ["--gl=angle"]
    if mode == "swangle":
        return ["--gl=swangle"]
    if mode == "off":
        return []
    raise ValueError("모르는 gl 모드: " + str(mode))


def still_args(frame: int, out) -> list[str]:
    return ["remotion", "still", "src/index.ts", COMPOSITION, str(out), "--frame=" + str(frame),
            "--concurrency=1", "--overwrite", *gl_flags("angle")]


def render_args(out, mode: str = "angle") -> list[str]:
    return ["remotion", "render", "src/index.ts", COMPOSITION, str(out), "--concurrency=1",
            "--muted", "--codec=h264", "--overwrite", *gl_flags(mode)]


def run_cmd(cmd: list[str], cwd=None, env=None, timeout: int = NPX_TIMEOUT) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=str(cwd or REMOTION), env=env, timeout=timeout,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "실행 실패: " + str(exc)
    return p.returncode, (p.stdout or "") + (p.stderr or "")

def ffprobe_info(path) -> dict:
    rc, text = run_cmd(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                        "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames",
                        "-of", "json", str(path)], cwd=Path.cwd(), timeout=120)
    if rc != 0:
        return {}
    try:
        stream = json.loads(text)["streams"][0]
    except (ValueError, KeyError, IndexError):
        return {}
    num, _, den = str(stream.get("r_frame_rate", "0/1")).partition("/")
    try:
        fps = round(float(num) / float(den or 1), 3)
    except (TypeError, ValueError, ZeroDivisionError):
        fps = 0.0
    return {"width": int(stream.get("width") or 0), "height": int(stream.get("height") or 0),
            "fps": fps, "frames": int(stream.get("nb_read_frames") or 0)}


def black_segments(path) -> int:
    rc, text = run_cmd(["ffmpeg", "-hide_banner", "-i", str(path), "-vf",
                        "blackdetect=d=0.1:pix_th=0.03", "-f", "null", "-"],
                       cwd=Path.cwd(), timeout=300)
    return text.count("black_start")


def frame_stats(bgr) -> dict:
    import numpy as np
    arr = np.asarray(bgr)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError("BGR 3채널 이미지가 아닙니다")
    total = float(arr.shape[0] * arr.shape[1])
    cast = arr.astype(np.int16)
    gold = np.abs(cast - np.array(GOLD_BGR, dtype=np.int16)).max(axis=2) <= COLOR_TOL
    red = np.abs(cast - np.array(RED_BGR, dtype=np.int16)).max(axis=2) <= COLOR_TOL
    return {"mean": round(float(arr.mean()), 2), "std": round(float(arr.std()), 2),
            "gold_pct": round(float(gold.sum()) / total * 100, 3),
            "red_pct": round(float(red.sum()) / total * 100, 3)}


def gate(stats: dict, meta: dict) -> dict:
    values = list(stats.values())
    checks = {
        "dims": (meta.get("width") == WIDTH and meta.get("height") == HEIGHT
                 and abs(float(meta.get("fps") or 0) - FPS) < 0.01
                 and abs(int(meta.get("frames") or 0) - FRAMES) <= 1),
        "black": int(meta.get("black") or 0) == 0,
        "luma": bool(values) and all(10 <= v["mean"] <= 150 for v in values),
        "flat": bool(values) and all(v["std"] >= 8 for v in values),
        "accent": bool(values) and max(v["gold_pct"] + v["red_pct"] for v in values) >= 0.2,
        "motion": float(meta.get("motion") or 0) >= 1.0,
    }
    return {"ok": all(checks.values()), "checks": checks}

def load_bgr(path):
    import cv2
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError("이미지를 읽지 못했습니다: " + str(path))
    return img


def image_stats(path) -> dict:
    return frame_stats(load_bgr(path))


def frame_motion(a, b) -> float:
    import numpy as np
    x = load_bgr(a).astype(np.int16)
    y = load_bgr(b).astype(np.int16)
    return round(float(np.abs(x - y).mean()), 3)


def drive_copy(paths: list, drive_dir: str) -> tuple[list, str]:
    if not drive_dir:
        return [], "드라이브 경로 없음"
    try:
        target = Path(drive_dir)
        target.mkdir(parents=True, exist_ok=True)
        copied = []
        for src in paths:
            src = Path(src)
            shutil.copy2(src, target / src.name)
            copied.append(src.name)
        return copied, ""
    except OSError as exc:
        return [], "드라이브 복사 실패: " + str(exc)


def result_line(res: dict) -> str:
    return "RESULT " + json.dumps(res, ensure_ascii=True, sort_keys=True)

def plan() -> dict:
    npx = node_bin("npx")
    return {
        "task": "394",
        "composition": COMPOSITION,
        "frames": FRAMES,
        "fps": FPS,
        "cache": str(CACHE_ROOT),
        "install": [node_bin("npm")] + npm_install_args(),
        "tsc": [npx, "tsc", "--noEmit"],
        "stills": [[npx] + still_args(f, Path("out") / ("econ3d_394_f%03d.png" % f)) for f in STILL_FRAMES],
        "render": [[npx] + render_args(Path("out") / "econ3d_394.mp4", mode) for mode in GL_MODES],
        "drive_subdir": DRIVE_SUBDIR,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="#394 3D 경제 차트 스모크")
    ap.add_argument("--plan", action="store_true", help="계획만 출력하고 끝낸다")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    ap.add_argument("--drive-dir", default=DEFAULT_DRIVE.rstrip("/") + "/" + DRIVE_SUBDIR)
    ap.add_argument("--no-drive", action="store_true")
    ap.add_argument("--allow-non-d", action="store_true")
    a = ap.parse_args(argv)

    if a.plan:
        print(result_line({"ok": True, "plan": plan()}))
        return 0

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    env = task_env()
    started = time.time()
    res = {"ok": False, "task": "394", "root": str(ROOT), "cache": env["npm_config_cache"],
           "gl": "", "gl_attempts": 0, "tsc_ok": False}

    assert_d_drive(ROOT, allow_non_d=a.allow_non_d)
    mods = REMOTION / "node_modules"
    if mods.exists() and not a.allow_non_d:
        assert_d_drive(mods.resolve())

    t0 = time.time()
    rc, text = run_cmd([node_bin("npm")] + npm_install_args(), env=env, timeout=NPM_TIMEOUT)
    res["npm_seconds"] = round(time.time() - t0, 1)
    res["npm_rc"] = rc
    if rc != 0:
        res["error"] = "npm install 실패"
        res["npm_tail"] = text[-1500:]
        print(result_line(res))
        return 2

    rc, text = run_cmd([node_bin("npx"), "tsc", "--noEmit"], env=env)
    res["tsc_ok"] = rc == 0
    if rc != 0:
        res["error"] = "tsc --noEmit 실패"
        res["tsc_tail"] = text[-2000:]
        print(result_line(res))
        return 2

    npx = node_bin("npx")
    stills = []
    for f in STILL_FRAMES:
        path = out / ("econ3d_394_f%03d.png" % f)
        rc, text = run_cmd([npx] + still_args(f, path), env=env)
        if rc != 0 or not path.exists():
            res["error"] = "스틸 실패 frame=" + str(f)
            res["still_tail"] = text[-1500:]
            print(result_line(res))
            return 2
        stills.append(str(path))

    mp4 = out / "econ3d_394.mp4"
    for mode in GL_MODES:
        res["gl_attempts"] += 1
        res["gl"] = mode
        rc, text = run_cmd([npx] + render_args(mp4, mode), env=env)
        if rc == 0 and mp4.exists():
            break
    res["render_seconds"] = round(time.time() - started, 1)
    if not mp4.exists():
        res["error"] = "렌더 실패(모든 gl 모드)"
        res["render_tail"] = text[-2000:]
        print(result_line(res))
        return 2

    meta = ffprobe_info(mp4)
    meta["black"] = black_segments(mp4)
    meta["motion"] = frame_motion(stills[0], stills[1])
    stats = {Path(p).name: image_stats(p) for p in stills}
    res["meta"] = meta
    res["stills"] = stats
    res["gate"] = gate(stats, meta)
    res["mp4"] = {"name": mp4.name, "bytes": mp4.stat().st_size,
                  "sha256": hashlib.sha256(mp4.read_bytes()).hexdigest()[:16]}
    res["still_files"] = [{"name": Path(p).name, "bytes": Path(p).stat().st_size} for p in stills]
    if a.no_drive:
        res["drive_files"], res["drive_error"] = [], "건너뜀(--no-drive)"
    else:
        res["drive_files"], res["drive_error"] = drive_copy([mp4] + stills, a.drive_dir)
    res["ok"] = bool(res["gate"]["ok"])
    res["seconds"] = round(time.time() - started, 1)
    (out / "econ3d_394_result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(result_line(res))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
