"""2호기 썸네일 1280x720 — FOMC 전 체크 포인트."""
from __future__ import annotations

from pathlib import Path


def make_thumb_02(bg: Path, dst: Path):
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    import numpy as np
    FB = r"C:\Windows\Fonts\malgunbd.ttf"
    GOLD = (242, 184, 75)
    im = Image.open(bg).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im = ImageEnhance.Brightness(im).enhance(0.7)
    a = np.asarray(im, dtype=np.float32)
    g = np.clip(1 - np.linspace(0, 1, 1280) / 0.85, 0, 1)[None, :, None]
    a = a * (1 - 0.72 * g) + np.array([8, 16, 40], dtype=np.float32) * 0.72 * g
    im = Image.fromarray(a.clip(0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    f = lambda s: ImageFont.truetype(FB, s)  # noqa: E731
    sk = dict(stroke_width=7, stroke_fill=(6, 12, 30))
    d.rounded_rectangle((60, 70, 74, 190), 6, fill=GOLD)
    d.text((95, 66), "12월 9일 결정 · 점도표", font=f(50), fill=(235, 242, 255), **sk)
    d.text((95, 134), "숫자로 읽는 세상", font=f(32), fill=GOLD, stroke_width=3, stroke_fill=(6, 12, 30))
    d.text((60, 235), "FOMC 전", font=f(120), fill=(255, 255, 255), **sk)
    d.text((55, 365), "체크 3가지", font=f(190), fill=GOLD, stroke_width=10, stroke_fill=(6, 12, 30))
    d.text((64, 600), "3.75~4.00% · 10-2 · 점도표 4.1%", font=f(44), fill=(255, 255, 255), **sk)
    d.text((64, 670), "기준일 2026.12.06 · 투자 권유 아님", font=f(26), fill=(200, 212, 235), stroke_width=3, stroke_fill=(6, 12, 30))
    im.save(dst)
