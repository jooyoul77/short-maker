"""크리스마스 오두막 I2V 8초 클립 (작업 지시서 #210 §3). 로컬 ComfyUI Wan 2.2 5B.

  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.live_i2v_cabin start|generate|loop|all [--seed 210]
실패(ComfyUI 꺼짐·미설치·OOM)는 예외가 아니라 output/_xmas_i2v_info.json 의 fallback 으로 남긴다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

ASSET = HERE / "assets" / "cozy_xmas_cabin_friends.png"
CLIP = HERE / "assets" / "cozy_xmas_cabin_i2v_8s.mp4"
OUT = HERE / "output"
RAW = OUT / "_xmas_i2v_raw.mp4"
INFO = OUT / "_xmas_i2v_info.json"
QC_DIR = ROOT / "rendered" / "cozy_i2v_qc"
DRIVE_QUEUE = Path(r"G:\내 드라이브\shorts-queue")
SIZES = [(1024, 704), (896, 608), (768, 512)]          # 씬 크롭과 같은 약 1.45 비율, 32 배수
CROP_ASPECT, CROP_CX = 1.45, 0.495
SEED, FPS, CLIP_SEC = 210, 24, 5.04

PROMPT = ("cozy pixel-block voxel log cabin interior at Christmas, completely static locked camera on a tripod, "
          "no camera movement, a brick fireplace with softly swaying flame tips and gently rising embers, a decorated "
          "Christmas tree with warm lights twinkling softly, two friends in knit sweaters sitting with mugs of cocoa, "
          "steam rising from the mugs, an orange cat on the wooden windowsill lazily swishing its tail back and forth, "
          "the cat's flank and the friends' shoulders rise and fall with slow calm breathing, snowflakes fall slowly "
          "outside the window, warm lantern light breathes softly, everything else perfectly still, cinematic, peaceful")
NEGATIVE = ("camera movement, zoom, pan, shake, people standing up, walking, cat standing up, tail spinning, fast motion, "
            "morphing, face change, extra limbs, extra people, text, watermark, subtitles, blurry, distortion, "
            "scene change, horizontal letterbox")


def crop_box() -> tuple[int, int]:
    """1920x1080 좌표계에서 I2V 시작 크롭의 (x0, 폭)."""
    cw = round(1080 * CROP_ASPECT)
    return int(round(CROP_CX * 1920 - cw / 2)), cw


def start_frame(w: int, h: int) -> Path:
    img = cv2.imread(str(ASSET))
    if img is None:
        raise SystemExit(f"에셋 없음: {ASSET}")
    full = cv2.resize(img, (1920, 1080), interpolation=cv2.INTER_LANCZOS4)
    x0, cw = crop_box()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"_i2v_start_xmas_{w}x{h}.png"
    cv2.imwrite(str(path), cv2.resize(full[:, x0:x0 + cw], (w, h), interpolation=cv2.INTER_AREA))
    return path


def save_info(info: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    INFO.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def read_frames(path: Path) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    return frames


def generate(seed: int = SEED) -> dict:
    """ok=True 면 RAW 생성. 아니면 fallback_reason."""
    info: dict = {"seed": seed, "tries": [], "ok": False, "fallback_used": True, "fallback_reason": None}
    from ai_gateway import registry
    from ai_gateway.adapters import comfyui_video as cv
    from ai_gateway.adapters.base import VideoRequest

    try:
        urllib.request.urlopen(registry.COMFY_URL + "/object_info", timeout=20).read()
    except Exception as e:  # noqa: BLE001
        info["fallback_reason"] = f"ComfyUI 8188 closed ({type(e).__name__})"
        return info
    wan = registry.get("wan2_2_5b", registry.detect_installed())
    if not wan.get("installed"):
        info["fallback_reason"] = "wan2_2_5b 미설치: " + ", ".join(wan.get("missing") or [])
        return info
    adapter = cv.ComfyVideoAdapter(base_url=registry.COMFY_URL)
    t0 = time.time()
    for w, h in SIZES:
        src = start_frame(w, h)
        req = VideoRequest(model="wan2_2_5b", start_image=str(src), prompt=PROMPT, camera_preset="locked_off",
                           duration_sec=CLIP_SEC, seed=seed, width=w, height=h, fps=FPS, steps=30,
                           negative=NEGATIVE, out_path=str(RAW), timeout_sec=3600)
        for attempt in (1, 2):
            # adapter.generate() 는 OOM 때 세로(576x1024)로 내려가 비율이 깨지므로 한 크기씩 직접 실행한다
            try:
                name = adapter._upload_image(src)
                res = adapter._run_once(wan, req, name, RAW, cv.VideoResult(
                    ok=False, model=wan["id"], installed=True, commercial_ok=bool(wan.get("commercial_ok")),
                    license=wan.get("license", "unknown")))
                ok, err, sec = res.ok, res.error, res.elapsed_sec
            except Exception as e:  # noqa: BLE001
                ok, err, sec = False, f"{type(e).__name__}: {e}", None
            info["tries"].append({"size": f"{w}x{h}", "attempt": attempt, "ok": ok, "elapsed_sec": sec,
                                  "error": (err or "")[:300] or None})
            print(info["tries"][-1], flush=True)
            if ok:
                info.update(ok=True, fallback_used=False, size=[w, h], elapsed_sec=round(time.time() - t0, 1))
                return info
            adapter._free_vram()
    info["fallback_reason"] = "I2V 3칸 모두 실패: " + str(info["tries"][-1]["error"])
    return info


def qc_frames(frames: list[np.ndarray]) -> dict:
    QC_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, i in enumerate(np.linspace(0, len(frames) - 1, 6).round().astype(int)):
        p = QC_DIR / f"xmas_f{k:02d}.png"
        cv2.imwrite(str(p), frames[i])
        paths.append(str(p))
    diffs = [float(np.mean(cv2.absdiff(a, b))) for a, b in zip(frames[:-1], frames[1:])]
    first = float(np.mean([np.mean(cv2.absdiff(frames[0], f)) for f in frames[24::24]]))
    return {"qc_frames": paths, "raw_frames": len(frames), "adjacent_diff_mean": round(float(np.mean(diffs)), 3),
            "from_first_diff_mean": round(first, 3)}


def make_loop(info: dict) -> dict:
    from cozy_lofi.ai_motion_attic import build_loop

    frames = read_frames(RAW)
    unit = build_loop(frames, FPS, xf_sec=1.0)
    total = unit * 2
    h, w = total[0].shape[:2]
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "18",
                          "-preset", "slow", "-pix_fmt", "yuv420p", str(CLIP)], stdin=subprocess.PIPE)
    for f in total:
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("루프 인코딩 실패")
    info["clip"] = str(CLIP)
    info["clip_sec"] = round(len(total) / FPS, 3)
    if DRIVE_QUEUE.exists():
        dst = DRIVE_QUEUE / CLIP.name
        if not dst.exists():
            shutil.copy2(CLIP, dst)
        info["drive_copy"] = str(dst)
    return info


def run_all(seed: int) -> dict:
    if CLIP.exists():
        raise SystemExit(f"이미 있음(덮어쓰기 금지): {CLIP}")
    info = generate(seed)
    if info["ok"]:
        info.update(qc_frames(read_frames(RAW)))
        if not 0.4 <= info["adjacent_diff_mean"] <= 4.0:
            first = dict(info)
            info = generate(seed + 1)
            info["rejected_first"] = {"seed": seed, "adjacent_diff_mean": first["adjacent_diff_mean"]}
            if info["ok"]:
                info.update(qc_frames(read_frames(RAW)))
                if not 0.4 <= info["adjacent_diff_mean"] <= 4.0:
                    info.update(ok=False, fallback_used=True,
                                fallback_reason=f"QC 프레임 차 {info['adjacent_diff_mean']} 범위 밖(0.4~4.0)")
    if info["ok"]:
        make_loop(info)
    save_info(info)
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["start", "generate", "loop", "all"])
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args()
    if a.cmd == "start":
        print(start_frame(*SIZES[0]))
        return 0
    if a.cmd == "generate":
        info = generate(a.seed)
        if info["ok"]:
            info.update(qc_frames(read_frames(RAW)))
        save_info(info)
    elif a.cmd == "loop":
        info = make_loop(json.loads(INFO.read_text("utf-8")))
        save_info(info)
    else:
        info = run_all(a.seed)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
