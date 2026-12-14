"""#317 숲길 시안 썸네일 1장 (1280x720, PIL). 글자는 영문 3단어 타이틀 한 줄뿐.

  studio\\.venv\\Scripts\\python.exe -m cozy_lofi.make_cozy317_thumb [--crop cx,cy,w] [--title "Silent Forest Path"] [--selftest]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SRC = HERE / "output" / "cozy315_concepts" / "cozy315_1_forest_z_image_turbo_09befb1e1c67_1920x1080.png"
OUT = HERE / "output" / "cozy317" / "cozy317_thumb.png"
TITLE = "Silent Forest Path"
CROP_W, CROP_CX, CROP_CY = 0.78, 0.42, 0.60     # 고양이(1920 좌표 x1065~1310,y750~885)가 크롭 안 오른쪽 아래 1/3 에 오도록(왼쪽 아래 타이틀과 겹치지 않게)
CAT_BBOX_SRC = (1065, 750, 1310, 885)            # 원본 1920x1080 좌표의 고양이 bbox (눈으로 확인한 값)
FONTS = [r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\seguisb.ttf",
         r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\malgunbd.ttf"]
TW, TH = 1280, 720
X, BASE_Y, MAX_W, START_PX, STROKE = 72, 720 - 96, 780, 88, 4


def crop_box(w: int, h: int, cx: float, cy: float, cw: float) -> tuple[int, int, int, int]:
    """16:9 크롭 (x0,y0,x1,y1). 중심 (cx,cy) 비율, 폭 비율 cw. 경계 안으로 clamp."""
    bw = min(w, round(cw * w))
    bh = min(h, round(bw * 9 / 16))
    bw = round(bh * 16 / 9)
    x0 = int(min(max(round(cx * w - bw / 2), 0), w - bw))
    y0 = int(min(max(round(cy * h - bh / 2), 0), h - bh))
    return x0, y0, x0 + bw, y0 + bh


def title_words(t: str) -> int:
    n = len(t.split())
    if n >= 4:
        raise ValueError(f"타이틀은 3단어 이하: {n}단어")
    return n


def _font(px: int) -> tuple[ImageFont.ImageFont, str]:
    for p in FONTS:
        try:
            return ImageFont.truetype(p, px), Path(p).name
        except OSError:
            continue
    return ImageFont.load_default(), "default"


def fit_title(draw: ImageDraw.ImageDraw, text: str, max_w: int = MAX_W, start: int = START_PX):
    """textlength ≤ max_w 가 되도록 2px 씩 줄인다. (font, 폰트 파일명, px)"""
    px = start
    while True:
        f, name = _font(px)
        if draw.textlength(text, font=f) <= max_w or px <= 24:
            return f, name, px
        px -= 2


def build(crop=(CROP_CX, CROP_CY, CROP_W), title: str = TITLE, src: Path = SRC, out: Path = OUT) -> dict:
    title_words(title)
    notes: list[str] = []
    im = Image.open(src).convert("RGB").resize((1920, 1080), Image.LANCZOS)
    x0, y0, x1, y1 = crop_box(1920, 1080, crop[0], crop[1], crop[2])
    im = im.crop((x0, y0, x1, y1)).resize((TW, TH), Image.LANCZOS)
    # 스크림: 아래 35% 위→아래 0→0.45 검정
    top = int(TH * 0.65)
    a = np.zeros((TH, 1), np.float32)
    a[top:, 0] = np.linspace(0, 0.45, TH - top)
    arr = np.asarray(im).astype(np.float32) * (1 - a[:, :, None])
    im = Image.fromarray(arr.clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    f, fname, px = fit_title(d, title)
    # 고양이 bbox (썸네일 좌표)
    sx = TW / (x1 - x0)
    cat = ((CAT_BBOX_SRC[0] - x0) * sx, (CAT_BBOX_SRC[1] - y0) * sx, (CAT_BBOX_SRC[2] - x0) * sx, (CAT_BBOX_SRC[3] - y0) * sx)
    y = BASE_Y

    def bbox(yy):
        return d.textbbox((X, yy), title, font=f, anchor="ls", stroke_width=STROKE)

    def overlaps(b):
        return not (b[2] < cat[0] or b[0] > cat[2] or b[3] < cat[1] or b[1] > cat[3])

    b = bbox(y)
    if overlaps(b):
        y -= 40
        b = bbox(y)
        notes.append("고양이와 겹쳐 타이틀을 40px 위로 올림")
    inside = 48 <= b[0] and b[2] <= 1232 and 40 <= b[1] and b[3] <= 700
    if not inside:
        notes.append(f"글자 bbox 가 안전영역 밖: {b}")
    if overlaps(b):
        notes.append("고양이와 여전히 겹침")
    d.text((X, y), title, font=f, fill=(255, 255, 255), anchor="ls", stroke_width=STROKE, stroke_fill=(20, 20, 20))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG")
    return {"out": str(out), "size": list(im.size), "crop": [crop[0], crop[1], crop[2]], "crop_px": [x0, y0, x1, y1],
            "font": fname, "font_px": px, "title_bbox": list(map(int, b)), "cat_bbox": [round(v) for v in cat],
            "overlap": overlaps(b), "bytes": out.stat().st_size, "notes": notes}


def selftest() -> int:
    b = crop_box(1920, 1080, 0.5, 0.6, 0.78)
    assert abs((b[2] - b[0]) * 9 - (b[3] - b[1]) * 16) <= 32, b
    assert 0 <= b[0] and b[2] <= 1920 and 0 <= b[1] and b[3] <= 1080
    c = crop_box(1920, 1080, 1.0, 1.0, 0.78)
    assert c[2] <= 1920 and c[3] <= 1080
    assert title_words(TITLE) == 3
    im = Image.new("RGB", (10, 10))
    _, _, px = fit_title(ImageDraw.Draw(im), TITLE)
    assert px <= START_PX
    print("selftest ok")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--crop", default=None, help="cx,cy,w (비율)")
    ap.add_argument("--title", default=TITLE)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    crop = tuple(float(v) for v in a.crop.split(",")) if a.crop else (CROP_CX, CROP_CY, CROP_W)
    if not SRC.exists():
        print("입력 이미지 없음 — #315 output 재생성 필요")
        return 3
    print(json.dumps(build(crop, a.title), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
