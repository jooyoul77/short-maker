"""3호기 썸네일 1280x720 — 비트코인 반토막 · 코스피 -5% · 엔화 816원."""
from __future__ import annotations

from pathlib import Path


def make_thumb_03(bg: Path, dst: Path):
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    import numpy as np
    FB = r"C:\Windows\Fonts\malgunbd.ttf"
    GOLD, CORAL = (242, 184, 75), (255, 107, 107)
    im = Image.open(bg).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im = ImageEnhance.Brightness(im).enhance(0.72)
    a = np.asarray(im, dtype=np.float32)
    yy = np.clip((np.linspace(0, 1, 720) - 0.45) / 0.55, 0, 1)[:, None, None]
    a = a * (1 - 0.6 * yy)
    im = Image.fromarray(a.clip(0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    f = lambda s: ImageFont.truetype(FB, s)  # noqa: E731
    sk = dict(stroke_width=8, stroke_fill=(6, 12, 30))
    d.rounded_rectangle((50, 40, 64, 120), 6, fill=GOLD)
    d.text((80, 38), "숫자로 읽는 세상", font=f(40), fill=GOLD, stroke_width=4, stroke_fill=(6, 12, 30))
    d.text((640, 150), "8만 → 4만", font=f(138), fill=(255, 255, 255), anchor="mm", **sk)
    d.text((640, 300), "비트코인 반토막", font=f(84), fill=CORAL, anchor="mm", **sk)
    d.text((640, 470), "코스피 -5%", font=f(120), fill=(255, 255, 255), anchor="mm", **sk)
    d.text((640, 610), "엔화 19년 만의 816원", font=f(78), fill=GOLD, anchor="mm", **sk)
    d.text((640, 693), "기준 2026.12.04~06 · 투자 권유 아님", font=f(26), fill=(215, 225, 245), anchor="mm", stroke_width=3, stroke_fill=(6, 12, 30))
    im.save(dst)
