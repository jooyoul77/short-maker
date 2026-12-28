#!/usr/bin/env python3
"""제품 본체 원본 고정 + 배경만 교체 (0원, 로컬 ComfyUI flux1-schnell-fp8).

흐름: ① rembg 로 본체 누끼(알파) → ② ComfyUI 로 빈 한국 실내 배경 생성(제품·사람 없음)
      → ③ 원본 본체 픽셀을 모양 그대로(리사이즈만) 합성 + 바닥 그림자 + 미세 색온도 보정.
제품 모양을 생성 모델이 건드리지 않는다(본체는 AI 입력이 아님).

사용: studio\\.venv\\Scripts\\python.exe tools\\product_bg_swap.py 01.jpg --preset night_bedroom --out D:\\shorts_preview\\x
      (--preset all 이면 4종 전부, --list 로 프리셋 목록)
"""
import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from urllib import request

import numpy as np
from PIL import Image, ImageFilter

SERVER = "127.0.0.1:8188"
CKPT = "flux1-schnell-fp8.safetensors"
SIZE = 1024
NEG_NOTE = "flux-schnell 은 negative 미지원 → 긍정 프롬프트에 'no people, no objects' 를 명시"

COMMON = ("empty surface in the foreground with nothing on it, no people, no hands, no objects on the surface, "
          "no kettle, no text, photorealistic interior photo, shallow depth of field, Korean apartment")
# table_y: 제품 바닥선(이미지 높이 비율), height: 제품 높이(이미지 높이 비율), warm: 색온도 보정 강도 0~1
PRESETS = {
    "night_bedroom": dict(
        prompt="wide empty wooden table surface filling the whole bottom half of the frame, in a cozy Korean bedroom at "
               "night, warm dim bedside lamp glow in the far blurred background, cozy mood, " + COMMON,
        seed=11, table_y=0.86, height=0.50, warm=0.35, shadow=0.7),
    "morning_living": dict(
        prompt="empty light oak coffee table top in a bright Korean living room in the morning, soft natural window "
               "light, blurred sofa and green plant in background, airy warm white interior, " + COMMON,
        seed=23, table_y=0.85, height=0.50, warm=0.12, shadow=0.65),
    "kids_room": dict(
        prompt="empty pale wooden kids desk top in a tidy Korean children's room, soft pastel walls, warm "
               "ambient light, blurred toy shelf in background, " + COMMON,
        seed=37, table_y=0.80, height=0.52, warm=0.2, shadow=0.4),
    "minimal_desk": dict(
        prompt="empty clean wooden desk top in a minimal Korean home office, warm desk light, blurred bookshelf "
               "and monitor in background, neutral beige tones, " + COMMON,
        seed=41, table_y=0.80, height=0.52, warm=0.2, shadow=0.4),
}


def _post(url, payload):
    req = request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _get(url):
    with request.urlopen(url, timeout=60) as r:
        return r.read()


def gen_background(prompt, seed, out_path):
    """ComfyUI flux-schnell 4스텝 txt2img → out_path(PNG)."""
    wf = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": SIZE, "height": SIZE, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0],
            "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "bgswap"}},
    }
    pid = _post(f"http://{SERVER}/prompt", {"prompt": wf, "client_id": uuid.uuid4().hex})["prompt_id"]
    for _ in range(300):
        hist = json.loads(_get(f"http://{SERVER}/history/{pid}"))
        if pid in hist:
            imgs = [i for o in hist[pid]["outputs"].values() for i in o.get("images", [])]
            if not imgs:
                raise SystemExit("ComfyUI 출력 이미지 없음")
            i = imgs[0]
            from urllib.parse import urlencode
            data = _get(f"http://{SERVER}/view?" + urlencode(
                {"filename": i["filename"], "subfolder": i["subfolder"], "type": i["type"]}))
            Path(out_path).write_bytes(data)
            return
        time.sleep(1)
    raise SystemExit("ComfyUI 시간 초과")


def cutout(img):
    """rembg 누끼 → RGBA. 알파가 비정상(너무 작거나 전체)이면 흰 배경 임계 마스크로 폴백."""
    try:
        from rembg import remove
        out = remove(img.convert("RGB")).convert("RGBA")
        a = np.array(out.split()[3])
        if 0.05 < (a > 128).mean() < 0.95:
            return out
    except Exception as e:  # shortcut: rembg 모델 없을 때 폴백, 흰 제품이면 정확도 낮음
        print("rembg 실패 → 임계 마스크:", e, file=sys.stderr)
    rgb = np.array(img.convert("RGB")).astype(int)
    bg = (rgb.min(axis=2) >= 252)
    from scipy import ndimage
    lab, _ = ndimage.label(bg)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    mask = ~np.isin(lab, list(border))
    out = img.convert("RGBA")
    out.putalpha(Image.fromarray((mask * 255).astype("uint8")))
    return out


def composite(prod, bg, table_y, height, warm, shadow):
    bg = bg.convert("RGB").resize((SIZE, SIZE))
    bbox = prod.split()[3].point(lambda v: 255 if v > 8 else 0).getbbox()
    prod = prod.crop(bbox)
    h = int(SIZE * height)
    w = int(prod.width * h / prod.height)
    prod = prod.resize((w, h), Image.LANCZOS)
    x = (SIZE - w) // 2
    y = int(SIZE * table_y) - h
    canvas = bg.convert("RGBA")
    # 그림자: 접지 타원(진하고 작게) + 넓은 부드러운 그림자
    for scale_w, scale_h, blur, op in ((0.95, 0.07, 10, shadow), (1.25, 0.16, 28, shadow * 0.6)):
        sh = Image.new("L", (SIZE, SIZE), 0)
        sw, shh = int(w * scale_w), int(w * scale_h)
        cx, cy = x + w // 2, y + h - int(shh * 0.15)
        from PIL import ImageDraw
        ImageDraw.Draw(sh).ellipse([cx - sw // 2, cy - shh // 2, cx + sw // 2, cy + shh // 2], fill=int(255 * op))
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        black = Image.new("RGBA", (SIZE, SIZE), (20, 12, 6, 255))
        black.putalpha(sh)
        canvas = Image.alpha_composite(canvas, black)
    # 색온도: 본체 RGB 에 따뜻한 곱셈 틴트(형태·알파 불변)
    arr = np.array(prod).astype(float)
    tint = np.array([1.0, 1 - 0.07 * warm / 0.35 * 0.5, 1 - 0.16 * warm / 0.35 * 0.5])
    arr[..., :3] = np.clip(arr[..., :3] * tint, 0, 255)
    prod = Image.fromarray(arr.astype("uint8"), "RGBA")
    canvas.alpha_composite(prod, (x, y))
    # 리얼 필터: 약한 필름 그레인 + 비네팅(전체)
    out = np.array(canvas.convert("RGB")).astype(float)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    vig = 1 - 0.18 * (((xx - SIZE / 2) ** 2 + (yy - SIZE / 2) ** 2) / (SIZE / 2) ** 2 / 2)
    out = out * vig[..., None] + np.random.default_rng(0).normal(0, 2.2, out.shape)
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8")), (x, y, w, h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?")
    ap.add_argument("--preset", default="night_bedroom")
    ap.add_argument("--out", default="output/bg_swap")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list or not a.image:
        print("\n".join(PRESETS))
        return
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    src = Image.open(a.image)
    prod = cutout(src)
    stem = Path(a.image).stem
    prod.save(out_dir / f"{stem}_cutout.png")
    for name in (PRESETS if a.preset == "all" else [a.preset]):
        p = PRESETS[name]
        bg_path = out_dir / f"{stem}_{name}_bg.png"
        gen_background(p["prompt"], p["seed"], bg_path)
        res, box = composite(prod, Image.open(bg_path), p["table_y"], p["height"], p["warm"], p["shadow"])
        dst = out_dir / f"{stem}_{name}.jpg"
        res.save(dst, quality=93)
        print("OK", dst, "box", box)


if __name__ == "__main__":
    main()
