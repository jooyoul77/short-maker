"""Cozy Block Lofi 6화 — 로컬 ComfyUI I2V(Wan 2.2 5B) 리얼 모션 실내 루프 (Phase 92, 작업 지시서 #99).

  (studio\\.venv\\Scripts\\python.exe 로 실행 — ComfyUI 127.0.0.1:8188 가동 필요)
  python comfy_indoor_loop.py generate   # I2V 클립 생성(카메라 고정) → output/cozy_comfy_raw.mp4
  python comfy_indoor_loop.py loop       # 크로스페이드 루프 10초 → output/cozy_comfy_indoor_loop.mp4
  python comfy_indoor_loop.py preview    # 루프 반복 + 수면 로파이 3곡 믹스 → 드라이브 rendered/cozy_ep06_comfy_preview.mp4
  python comfy_indoor_loop.py all        # 위 3단계 + 리포트

루프: 원본 클립 C(길이 L)의 끝 XF 초를 앞 XF 초와 섞어 길이 L-XF 의 이음매 없는 단위 U 를 만들고,
      U 를 반복해 10초(= U 정수배가 되도록 L 을 잡는다). 핑퐁은 불꽃·눈이 거꾸로 흘러 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

ASSET = HERE / "assets" / "cozy_voxel_attic_v2.png"
BGM = [HERE / "assets" / "bgm" / f"cozy_sleep_0{i}.mp3" for i in (1, 2, 3)]
OUT = HERE / "output"
RENDERED = Path(r"G:\내 드라이브\shorts-queue\rendered")
RAW = OUT / "cozy_comfy_raw.mp4"
LOOP = OUT / "cozy_comfy_indoor_loop.mp4"
PREVIEW = OUT / "cozy_ep06_comfy_preview.mp4"
REPORT = OUT / "cozy_ep06_report.json"

FPS = 24
XF_SEC = 1.0
LOOP_SEC = 10.0
CLIP_SEC = 5.0                      # 어댑터 상한 121프레임. U=4초(이음매 1초 소모)를 5초로 1.25배 느리게 늘려 ×2 = 10초
PREVIEW_SEC = 30.0
SIZES = [(1024, 576), (896, 512), (768, 448)]     # 16:9, 32 배수. OOM 시 다음 칸

PROMPT = ("cozy pixel-block voxel attic room at night, completely static locked camera, tripod, no camera movement, "
          "the fire in the brick fireplace burns naturally with softly swaying flames and gently rising embers, "
          "the hanging and table lanterns glow with a warm, soft, slowly breathing light, "
          "the sleeping character under the plaid blanket and the sleeping dog and cat breathe very slightly and calmly, "
          "snowflakes fall slowly and softly outside the window, starry night sky, "
          "everything else perfectly still, cinematic, peaceful")
NEGATIVE = ("camera movement, zoom, pan, shake, people walking, waking up, fast motion, morphing, face change, "
            "text, watermark, blurry, distortion, extra objects, scene change")


def generate(seed: int = 99) -> dict:
    from ai_gateway import registry
    from ai_gateway.adapters import comfyui_video as cv
    from ai_gateway.adapters.base import VideoRequest

    OUT.mkdir(parents=True, exist_ok=True)
    models = registry.detect_installed()
    wan = registry.get("wan2_2_5b", models)
    if not wan.get("installed"):
        raise RuntimeError("Wan 2.2 5B 미설치: " + ", ".join(wan.get("missing") or []))
    adapter = cv.ComfyVideoAdapter(base_url=registry.COMFY_URL) if hasattr(cv, "ComfyVideoAdapter") else None
    if adapter is None:                                   # 클래스 이름 차이 대비
        cls = next(c for n, c in vars(cv).items() if isinstance(c, type) and hasattr(c, "_run_once"))
        adapter = cls(base_url=registry.COMFY_URL)
    tries = []
    for w, h in SIZES:
        src = OUT / f"_start_{w}x{h}.png"
        img = cv2.imread(str(ASSET))
        cv2.imwrite(str(src), cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA))
        req = VideoRequest(model="wan2_2_5b", start_image=str(src), prompt=PROMPT, camera_preset="locked_off",
                           duration_sec=CLIP_SEC, seed=seed, width=w, height=h, fps=FPS, steps=30,
                           negative=NEGATIVE, out_path=str(RAW), timeout_sec=3600)
        res = adapter.generate(wan, req)
        tries.append({"size": f"{w}x{h}", "ok": res.ok, "elapsed_sec": res.elapsed_sec, "error": res.error})
        print(tries[-1], flush=True)
        if res.ok or not cv.is_oom(res.error):
            break
    if not RAW.is_file():
        raise RuntimeError(f"I2V 실패: {tries}")
    return {"tries": tries, "seed": seed}


def read_frames(path: Path) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    fr = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        fr.append(f)
    cap.release()
    return fr


def make_loop() -> dict:
    fr = read_frames(RAW)
    n, xf = len(fr), int(XF_SEC * FPS)
    unit_len = int((CLIP_SEC - XF_SEC) * FPS)             # 96
    if n < unit_len + xf:
        raise RuntimeError(f"클립이 짧다: {n}프레임 < {unit_len + xf}")
    unit = []
    for t in range(unit_len):
        if t < xf:
            a = t / xf                                   # 0→1: 끝부분에서 앞부분으로 넘어감
            unit.append(cv2.addWeighted(fr[unit_len + t], 1 - a, fr[t], a, 0))
        else:
            unit.append(fr[t])
    out_len = int(LOOP_SEC / 2 * FPS)                    # 120 = 5초 단위 (느린 호흡으로 리타이밍)
    rt = []
    for k in range(out_len):
        x = k * unit_len / out_len
        i0 = int(x); b = x - i0
        rt.append(cv2.addWeighted(unit[i0], 1 - b, unit[(i0 + 1) % unit_len], b, 0))
    unit, unit_len = rt, out_len
    total = int(LOOP_SEC * FPS)
    W, H = 1920, 1080
    tmp = OUT / "_loop_raw.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "16",
                          "-preset", "slow", "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    ups = [cv2.resize(f, (W, H), interpolation=cv2.INTER_LANCZOS4) for f in unit]
    for i in range(total):
        p.stdin.write(ups[i % unit_len].tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("루프 인코딩 실패")
    shutil.move(str(tmp), LOOP)
    seam = float(np.mean(np.abs(ups[-1].astype(np.int16) - ups[0].astype(np.int16))))
    step = float(np.mean(np.abs(ups[10].astype(np.int16) - ups[11].astype(np.int16))))
    return {"raw_frames": n, "unit_frames": unit_len, "loop_sec": LOOP_SEC,
            "seam_diff": round(seam, 3), "normal_frame_diff": round(step, 3)}


def make_preview() -> dict:
    seg = (PREVIEW_SEC + 2 * 1.5) / 3                    # 3곡을 1.5초 크로스페이드로 이어 30초
    ins, flt = [], []
    for i, b in enumerate(BGM):
        ins += ["-ss", "20", "-t", f"{seg:.2f}", "-i", str(b)]
    flt = (f"[1:a][2:a]acrossfade=d=1.5[x];[x][3:a]acrossfade=d=1.5,"
           f"afade=t=in:d=2,afade=t=out:st={PREVIEW_SEC - 3}:d=3,loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    flt = flt.replace("[1:a]", "[0:a]").replace("[2:a]", "[1:a]").replace("[3:a]", "[2:a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(LOOP)]
    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + ins + ["-stream_loop", "-1", "-i", str(LOOP),
           "-filter_complex", flt, "-map", "3:v", "-map", "[a]", "-t", str(PREVIEW_SEC),
           "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(PREVIEW)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])
    RENDERED.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PREVIEW, RENDERED / PREVIEW.name)
    return {"preview": str(RENDERED / PREVIEW.name), "preview_sec": PREVIEW_SEC}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["generate", "loop", "preview", "all"])
    ap.add_argument("--seed", type=int, default=99)
    a = ap.parse_args(argv)
    rep = json.loads(REPORT.read_text("utf-8")) if REPORT.is_file() else {"phase": 92, "task": "#99"}
    t0 = time.time()
    if a.cmd in ("generate", "all"):
        rep["generate"] = generate(a.seed)
        rep["prompt"] = PROMPT
    if a.cmd in ("loop", "all"):
        rep["loop"] = make_loop()
    if a.cmd in ("preview", "all"):
        rep["preview"] = make_preview()
    rep["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2), f"\n{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
