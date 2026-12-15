"""#317 코지 1번 숲길 I2V 8초 심리스 루프 (Wan 2.2 5B · 로컬 ComfyUI). 본편 렌더·업로드 없음.

  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.live_i2v_forest start|generate|loop|all [--seed 317] [--force]
실패(ComfyUI 꺼짐·미설치·OOM)는 예외가 아니라 output/cozy317/cozy317_report.json 의 fallback_reason 으로 남긴다.
#317b: motion 명령(V2 seed320 → 0.60 미만이면 V3 seed321, 큰 쪽 채택).
종료 코드: 0 완료 / 2 인자·import 오류 / 3 ComfyUI 꺼짐·모델 미설치·입력 없음 / 4 3크기 전부 실패 / 5 인코딩·먹스 실패.
I2V 가 실패해도 켄번즈·정지 줌으로 대체하지 않는다(모션 판단용 프리뷰).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

ASSET = HERE / "output" / "cozy315_concepts" / "cozy315_1_forest_z_image_turbo_09befb1e1c67_1920x1080.png"
OUT = HERE / "output" / "cozy317"
RAW = OUT / "cozy317_forest_i2v_raw.mp4"
VID = OUT / "cozy317_forest_loop_8s_video.mp4"
CLIP = OUT / "cozy317_forest_loop_8s.mp4"
THUMB = OUT / "cozy317_thumb.png"
AMB = OUT / "_amb_src.wav"
AUD = OUT / "_amb_loop_8s.wav"
INFO = OUT / "cozy317_report.json"
QC_DIR = HERE / "output" / "cozy317_qc"
DRIVE_DIR = Path(r"G:\내 드라이브") / "shorts-queue" / "cozy_317_preview"
SIZES = [(1152, 640), (1024, 576), (896, 512)]
SEED, FPS, CLIP_SEC, STEPS = 317, 24, 5.0, 30
XF_SEC = 1.0
W, H = 1920, 1080
SR = 44100
# #317c: 오디오 8.0초에 맞춰 -shortest 가 영상 5프레임을 잘랐다 → 오디오를 194/24 로 맞춘다.
AUD_START, AUD_SRC_SEC, AUD_XF = 12.0, 8.6, 0.5   # SRC 8.6: 접기에 8.0833+0.5 필요
AUD_SEC = round(194 / FPS, 6)   # 8.083333 — 영상 194프레임과 정확히 같게(-shortest 로 꼬리가 잘리지 않게)
CAT_BOX = (0.555, 0.694, 0.682, 0.819)   # 고양이 영역(비율 x0,y0,x1,y1) — 1920x1080 원본 bbox 1065,750,1310,885

PROMPT_V2 = ("cozy pixel-block voxel forest path at early morning, locked-off camera on a tripod, tall voxel trees with "
             "mossy trunks on both sides, a winding stone path leading into soft white mist, slow thick fog rolling steadily "
             "across the path and drifting between the tree rows, long golden sunbeams sweeping slowly over the path stones as "
             "the leaves move in the breeze, small dry leaves and petals drifting down through the light and floating past the "
             "camera, tiny fireflies drifting upward and slowly circling in the shade with a soft glow, ferns and wildflowers "
             "nodding in a light breeze, faint glowing mushrooms along the roots, a small grey voxel cat curled asleep on a flat "
             "mossy stone beside the path, its flank rising and falling with slow visible breathing, one sunbeam sliding across "
             "its fur, cinematic, peaceful")
PROMPT_V3 = ("cozy pixel-block voxel forest path at early morning, locked-off camera on a tripod, a steady wind moves through "
             "the tall voxel trees and their mossy branches sway, thick white fog flows across the winding stone path from left "
             "to right and spills between the tree rows, long golden sunbeams sweep across the mossy stones and the grass, dry "
             "leaves and small petals stream steadily through the sunbeams and past the camera, tiny fireflies rise and circle "
             "in the shade with a soft glow, ferns and wildflowers sway, a small grey voxel cat curled asleep on a flat mossy "
             "stone, its flank rising and falling with clear slow breathing and one ear twitching, cinematic, peaceful")
PROMPT = PROMPT_V2
MOTION_MIN, MOTION_RETRY_BELOW = 0.45, 0.60
NEGATIVE = ("camera movement, zoom, pan, shake, people, hands, walking, cat standing up, cat walking away, fast motion, "
            "morphing, face change, extra limbs, text, watermark, subtitles, blurry, distortion, scene change, "
            "horizontal letterbox")


# ------------------------------------------------------------------ 순수 함수 (테스트 대상)
def mount_sizes() -> list[tuple[int, int]]:
    return list(SIZES)


def loop_frames(n: int, fps: int, xf_sec: float) -> int:
    return n - max(1, int(round(xf_sec * fps)))


def total_frames(unit: int) -> int:
    return unit * 2


def fold_audio(y: np.ndarray, sr: int = SR, sec: float = AUD_SEC, xf: float = AUD_XF) -> np.ndarray:
    """(N,2) f32 → 끝 xf 초를 앞 xf 초에 등전력 크로스페이드로 접어 정확히 sec 초. 피크 0.9."""
    n, k, tot = len(y), int(xf * sr), int(sec * sr)
    if n < tot + k:
        raise ValueError(f"오디오가 짧음: {n} < {tot + k}")
    y = y[: tot + k]
    fade_in = (np.linspace(0, 1, k) ** 0.5)[:, None]
    fade_out = (np.linspace(1, 0, k) ** 0.5)[:, None]
    head = y[:k] * fade_in + y[tot:tot + k] * fade_out
    u = np.concatenate([head, y[k:tot]]).astype(np.float32)
    return u / (np.abs(u).max() + 1e-9) * 0.9


def drive_copy(files: list, dst_dir: Path | None = None) -> dict:
    """파일을 드라이브 폴더로 복사하고 바이트 크기로 검증. 실패는 예외 대신 skipped+reason."""
    dst_dir = Path(dst_dir) if dst_dir else DRIVE_DIR
    files = [Path(f) for f in files]
    missing = [str(f) for f in files if not f.exists()]
    if missing:
        return {"status": "skipped", "reason": "원본 없음: " + ", ".join(missing)}
    try:
        dst_dir.mkdir(parents=True, exist_ok=True)
        done = []
        for f in files:
            d = dst_dir / f.name
            shutil.copy2(f, d)
            if d.stat().st_size != f.stat().st_size:
                return {"status": "skipped", "reason": f"크기 불일치: {f.name}"}
            done.append({"name": f.name, "bytes": d.stat().st_size})
        return {"status": "copied", "dir": str(dst_dir), "files": done}
    except Exception as e:  # noqa: BLE001
        return {"status": "skipped", "reason": f"{type(e).__name__}: {e}"[:300]}


# ------------------------------------------------------------------ I/O
def start_frame(w: int, h: int) -> Path:
    img = cv2.imread(str(ASSET))
    if img is None:
        raise FileNotFoundError(f"입력 이미지 없음: {ASSET}")
    full = cv2.resize(img, (1920, 1080), interpolation=cv2.INTER_AREA) if img.shape[:2] != (1080, 1920) else img
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"_i2v_start_forest_{w}x{h}.png"
    cv2.imwrite(str(path), cv2.resize(full, (w, h), interpolation=cv2.INTER_AREA))   # 크롭 없이 전체 축소
    return path


def save_info(info: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    INFO.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def load_info() -> dict:
    return json.loads(INFO.read_text("utf-8")) if INFO.exists() else {}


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


def generate(seed: int = SEED, force: bool = False, prompt: str = PROMPT, out: Path | None = None,
             sizes: list | None = None) -> dict:
    """ok=True 면 RAW 생성. 아니면 fallback_reason (rc 는 info['rc'])."""
    info: dict = {"seed": seed, "steps": STEPS, "tries": [], "ok": False, "fallback_used": True,
                  "fallback_reason": None, "rc": 0}
    out = Path(out) if out else RAW
    if out.exists() and not force:
        info.update(ok=True, fallback_used=False, reused_raw=True)
        return info
    if not ASSET.exists():
        info.update(fallback_reason="입력 이미지 없음 — #315 output 재생성 필요", rc=3)
        return info
    from ai_gateway import registry
    from ai_gateway.adapters import comfyui_video as cv
    from ai_gateway.adapters.base import VideoRequest

    info["prompt_sanitized_same"] = cv.sanitize_prompt(prompt) == prompt
    print("sanitize_prompt(prompt) == prompt:", info["prompt_sanitized_same"], flush=True)
    try:
        urllib.request.urlopen(registry.COMFY_URL + "/object_info", timeout=20).read()
    except Exception as e:  # noqa: BLE001
        info.update(fallback_reason=f"ComfyUI 8188 closed ({type(e).__name__})", rc=3)
        return info
    wan = registry.get("wan2_2_5b", registry.detect_installed())
    if not wan.get("installed"):
        info.update(fallback_reason="wan2_2_5b 미설치: " + ", ".join(wan.get("missing") or []), rc=3)
        return info
    adapter = cv.ComfyVideoAdapter(base_url=registry.COMFY_URL)
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    for w, h in (sizes or mount_sizes()):
        src = start_frame(w, h)
        req = VideoRequest(model="wan2_2_5b", start_image=str(src), prompt=prompt, camera_preset="locked_off",
                           duration_sec=CLIP_SEC, seed=seed, width=w, height=h, fps=FPS, steps=STEPS,
                           negative=NEGATIVE, out_path=str(out), timeout_sec=3600)
        for attempt in (1, 2):
            try:
                name = adapter._upload_image(src)
                res = adapter._run_once(wan, req, name, out, cv.VideoResult(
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
    info.update(fallback_reason="I2V 3칸 모두 실패: " + str(info["tries"][-1]["error"]), rc=4)
    return info


def qc_frames(frames: list[np.ndarray]) -> dict:
    QC_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, i in enumerate(np.linspace(0, len(frames) - 1, 6).round().astype(int)):
        p = QC_DIR / f"forest_f{k:02d}.png"
        cv2.imwrite(str(p), frames[i])
        paths.append(str(p))
    diffs = [float(np.mean(cv2.absdiff(a, b))) for a, b in zip(frames[:-1], frames[1:])]
    return {"qc_frames": paths, "raw_frames": len(frames), "raw_sec": round(len(frames) / FPS, 3),
            "adjacent_diff_mean": round(float(np.mean(diffs)), 3)}


def _region(f: np.ndarray, box=CAT_BOX) -> np.ndarray:
    h, w = f.shape[:2]
    return f[int(box[1] * h):int(box[3] * h), int(box[0] * w):int(box[2] * w)]


def make_loop(info: dict, cat_box=CAT_BOX) -> dict:
    from cozy_lofi.ai_motion_attic import build_loop

    frames = read_frames(RAW)
    unit = build_loop(frames, FPS, xf_sec=XF_SEC)
    total = [cv2.resize(f, (W, H), interpolation=cv2.INTER_LANCZOS4) for f in unit * 2]
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "18",
                          "-preset", "slow", "-pix_fmt", "yuv420p", "-r", str(FPS), str(VID)], stdin=subprocess.PIPE)
    for f in total:
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait():
        info["rc"] = 5
        info["fallback_reason"] = "루프 인코딩 실패"
        return info
    seam = float(np.mean(cv2.absdiff(unit[-1], unit[0])))
    fd = float(np.mean([np.mean(cv2.absdiff(a, b)) for a, b in zip(unit[:-1], unit[1:])]))
    info.update(unit_frames=len(unit), unit_sec=round(len(unit) / FPS, 3), total_frames=len(total),
                total_sec=round(len(total) / FPS, 3), seam_diff=round(seam, 3), frame_diff=round(fd, 3),
                cat_region_diff=round(float(np.mean(cv2.absdiff(_region(unit[0], cat_box), _region(unit[-1], cat_box)))), 3))
    info.setdefault("notes", [])
    if seam > 2 * fd:
        info["notes"].append("이음매 큼")
    return info


def make_audio(info: dict) -> dict:
    cmd = [sys.executable, str(HERE / "audio" / "make_lofi_bgm.py"), "--minutes", "1", "--preset", "stargaze_piano",
           "--fire", "0.15", "--night", "1.0", "--lufs", "-20", "--seed", "317", "--out", str(AMB)]
    info["bgm_cmd"] = " ".join(cmd)
    if not AMB.exists():
        subprocess.run(cmd, check=True)
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(AUD_START), "-t", str(AUD_SRC_SEC),
                        "-i", str(AMB), "-vn", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    y = np.frombuffer(r.stdout, np.float32).reshape(-1, 2)
    u = fold_audio(y)
    with wave.open(str(AUD), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((u * 32767).astype(np.int16).tobytes())
    return info


def mux(info: dict) -> dict:
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(VID), "-i", str(AUD),
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-af", "loudnorm=I=-18:TP=-1.5", "-shortest", "-movflags", "+faststart", str(CLIP)])
    if r.returncode:
        info.update(rc=5, fallback_reason="먹스 실패")
        return info
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,duration",
                         "-of", "json", str(CLIP)], capture_output=True, text=True)
    info["ffprobe"] = json.loads(pr.stdout).get("streams")
    info["clip_bytes"] = CLIP.stat().st_size
    return info


def finish_loop(info: dict) -> dict:
    make_loop(info)
    if not info.get("rc"):
        make_audio(info)
        mux(info)
    if not info.get("rc"):
        info["drive"] = drive_copy([CLIP])
    return info


def motion(force: bool = True) -> dict:
    """#317b: V2(seed 320) → 프레임 차 0.60 미만이면 V3(seed 321) → 큰 쪽을 RAW 로 채택. 0.45 미만이어도 멈추지 않는다."""
    info: dict = {"attempts": [], "ok": False, "rc": 0, "notes": []}
    plan = [("V2", PROMPT_V2, 320), ("V3", PROMPT_V3, 321)]
    cands = []
    for name, pr, seed in plan:
        out = OUT / f"cozy317_forest_i2v_raw_s{seed}.mp4"
        g = generate(seed, force, pr, out, [SIZES[0]])
        if not g["ok"] and g["rc"] == 4:
            g = generate(seed, True, pr, out, [SIZES[1]])
        row = {"prompt": name, "seed": seed, "size": g.get("size"), "ok": g["ok"], "tries": g["tries"],
               "elapsed_s": g.get("elapsed_sec"), "sanitized_same": g.get("prompt_sanitized_same"),
               "reason": g.get("fallback_reason"), "raw": str(out)}
        if g["ok"]:
            row.update(qc_frames(read_frames(out)))
            cands.append(row)
        info["attempts"].append(row)
        if g["rc"] == 3:
            info.update(rc=3, fallback_reason=g["fallback_reason"])
            return info
        if g["ok"] and row["adjacent_diff_mean"] >= MOTION_RETRY_BELOW:
            break
    if cands:
        best = max(cands, key=lambda r: r["adjacent_diff_mean"])
        shutil.copy2(best["raw"], RAW)
        info.update(ok=True, adopted={"prompt": best["prompt"], "seed": best["seed"],
                                      "adjacent_diff_mean": best["adjacent_diff_mean"]})
        info.update(qc_frames(read_frames(RAW)))
        if best["adjacent_diff_mean"] < MOTION_MIN:
            info["notes"].append(f"모션 약함({best['adjacent_diff_mean']})")
    else:
        fb = OUT / "cozy317_forest_i2v_raw_s318.mp4"
        if fb.exists():
            shutil.copy2(fb, RAW)
            info.update(ok=True, notes=["폴백: #317 raw(모션 약함)"])
        else:
            info.update(rc=4, fallback_reason="두 시도 모두 실패")
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["start", "generate", "loop", "all", "motion"])
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "start":
            print(start_frame(*SIZES[0]))
            return 0
        if a.cmd == "motion":
            info = motion()
            save_info(info)
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return int(info.get("rc") or 0)
        if a.cmd == "all" and CLIP.exists() and not a.force:
            print(f"이미 있음(--force 로만 덮어씀): {CLIP}")
            return 0
        if a.cmd in ("generate", "all"):
            info = generate(a.seed, a.force)
            if info["ok"]:
                info.update(qc_frames(read_frames(RAW)))
                if not 0.4 <= info["adjacent_diff_mean"] <= 4.0 and not info.get("reused_raw"):
                    first = dict(info)
                    info = generate(a.seed + 1, True)
                    info["rejected_first"] = {"seed": a.seed, "adjacent_diff_mean": first["adjacent_diff_mean"]}
                    if info["ok"]:
                        info.update(qc_frames(read_frames(RAW)))
                        if not 0.4 <= info["adjacent_diff_mean"] <= 4.0:
                            info.update(ok=False, fallback_used=True, rc=4,
                                        fallback_reason=f"QC 프레임 차 {info['adjacent_diff_mean']} 범위 밖(0.4~4.0)")
            if a.cmd == "all" and info["ok"]:
                finish_loop(info)
        else:
            info = load_info()
            if not RAW.exists():
                print("RAW 없음 — generate 먼저")
                return 3
            finish_loop(info)
        save_info(info)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return int(info.get("rc") or 0)
    except FileNotFoundError as e:
        print(e)
        return 3


if __name__ == "__main__":
    sys.exit(main())
