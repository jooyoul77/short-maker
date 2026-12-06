"""3호기(#108) 썸네일 1280x720 — 한국차 성장의 역설 vs 원가 격차 4.5배 (뉴스 리포트 톤)."""
from __future__ import annotations

from pathlib import Path


def make_thumb_auto_ev(bg: Path, dst: Path):
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    import numpy as np
    FB = r"C:\Windows\Fonts\malgunbd.ttf"
    GOLD, RED = (242, 184, 75), (214, 40, 56)
    im = Image.open(bg).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im = ImageEnhance.Brightness(im).enhance(0.7)
    a = np.asarray(im, dtype=np.float32)
    yy = np.clip((np.linspace(0, 1, 720) - 0.35) / 0.65, 0, 1)[:, None, None]
    a = a * (1 - 0.62 * yy)
    im = Image.fromarray(a.clip(0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    f = lambda s: ImageFont.truetype(FB, s)  # noqa: E731
    sk = dict(stroke_width=8, stroke_fill=(6, 12, 30))
    d.rounded_rectangle((40, 34, 40 + 190, 104), 12, fill=RED)
    d.text((135, 69), "특집 리포트", font=f(38), fill=(255, 255, 255), anchor="mm")
    d.text((250, 69), "숫자로 읽는 세상", font=f(38), fill=GOLD, anchor="lm", stroke_width=4, stroke_fill=(6, 12, 30))
    d.text((640, 220), "팔수록 덜 남는다?", font=f(118), fill=(255, 255, 255), anchor="mm", **sk)
    d.text((640, 390), "원가 4.5배", font=f(150), fill=GOLD, anchor="mm", stroke_width=10, stroke_fill=(6, 12, 30))
    d.text((640, 540), "테슬라·중국차·유럽차", font=f(76), fill=(255, 255, 255), anchor="mm", **sk)
    d.rectangle((0, 640, 1280, 720), fill=(7, 14, 36))
    d.rectangle((0, 640, 1280, 645), fill=GOLD)
    d.text((640, 682), "독일 4,850유로 vs 중국 1,078유로 · 기준 2026.12 · 투자·구매 권유 아님", font=f(30), fill=(225, 232, 248), anchor="mm")
    im.save(dst)
