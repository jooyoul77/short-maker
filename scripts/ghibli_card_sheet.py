r"""후처리(약한 Bloom·따뜻한 색보정·종이결) + 레이어 구성 시트. 사용: python scripts/ghibli_card_sheet.py <out_dir>"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = Path(sys.argv[1]); cards = out / "cards"
F = r"C:\Windows\Fonts\malgunbd.ttf"
raw = Image.open(out / "raw_final.png").convert("RGB")
a = np.asarray(raw, np.float32) / 255
hi = np.clip((a - 0.72) / 0.28, 0, 1)
bl = np.asarray(Image.fromarray((hi * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(22)), np.float32) / 255
a = 1 - (1 - a) * (1 - bl * 0.35)                         # screen bloom
a = a * np.array([1.03, 1.0, 0.96]) + np.array([0.01, 0.005, 0.0])  # 따뜻한 색보정
l = a.mean(-1, keepdims=True); a = l + (a - l) * 1.08      # 채도 살짝
h, w = a.shape[:2]; yy, xx = np.mgrid[0:h, 0:w]
v = 1 - 0.14 * (((xx / w - .5) ** 2 + (yy / h - .5) ** 2) * 2.2)
a = a * v[..., None] * (0.985 + 0.03 * np.random.default_rng(1).random((h, w, 1)))
final = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)); final.save(out / "ghibli_card_npr_v1_still_1080x1920.png")

# 시트
W, H = 2650, 2000; S = Image.new("RGB", (W, H), (244, 240, 230)); d = ImageDraw.Draw(S)
ft, fs = ImageFont.truetype(F, 40), ImageFont.truetype(F, 26)
d.text((40, 24), "지브리풍 2D 수채화 알파 카드 + EEVEE NPR — 레이어 구성 (v1)", font=ft, fill=(60, 60, 70))
names = [("card_sky.png", "① 하늘·구름·먼 산"), ("card_branch_a.png", "② 잎 가지 A"), ("card_branch_b.png", "② 잎 가지 B"), ("card_bush.png", "② 덤불"),
         ("card_sign_cross.png", "③ 표지판"), ("card_sign_mill.png", "③ 표지판"), ("card_sign_slow.png", "③ 표지판"), ("card_person.png", "④ 원경 인물"), ("card_ground.png", "(땅 텍스처 — 3D 평면에 입힘)")]
tw, th, x0, y0 = 250, 300, 40, 100
for i, (n, cap) in enumerate(names):
    im = Image.open(cards / n).convert("RGBA"); im.thumbnail((tw, th))
    cx, cy = x0 + i * (tw + 12), y0
    chk = Image.new("RGB", (tw, th), (214, 214, 220)); cd = ImageDraw.Draw(chk)
    for gy in range(0, th, 20):
        for gx in range(0, tw, 20):
            if (gx // 20 + gy // 20) % 2: cd.rectangle([gx, gy, gx + 19, gy + 19], fill=(235, 235, 240))
    chk.paste(im, ((tw - im.width) // 2, (th - im.height) // 2), im); S.paste(chk, (cx, cy))
    d.text((cx, cy + th + 6), cap, font=fs, fill=(70, 70, 80))
y1 = y0 + th + 60
d.text((40, y1), "3D 소품만 (카드 숨김, NPR 셰이더)", font=fs, fill=(70, 70, 80)); d.text((820, y1), "3D 뷰포트식 배치 (카드+소품)", font=fs, fill=(70, 70, 80)); d.text((1740, y1), "최종 스틸 (합성 후)", font=fs, fill=(70, 70, 80))
oh = 1500
o = Image.open(out / "raw_3d_only.png").convert("RGB"); o = o.resize((int(o.width * oh / o.height * 0.55), int(oh * 0.55)))
S.paste(o, (40, y1 + 40))
lay = Image.open(out / "raw_layout.png").convert("RGB"); lay = lay.resize((880, 660)); S.paste(lay, (820, y1 + 40))
f2 = final.resize((int(1080 * 0.85 * 0.9), int(1920 * 0.85 * 0.9))); S.paste(f2, (1740, y1 + 40))
d.text((820, y1 + 720), "노랑/검정 차단기·전봇대·울타리·철길·흙길 = 단순 3D (직선·원통)\n나머지 시각 80% = 2D 수채화 알파 카드 (PIL 절차 생성)", font=fs, fill=(70, 70, 80))
S.crop((0, 0, W, y1 + 40 + f2.height + 30)).save(out / "ghibli_card_npr_v1_layers_sheet.png")
print("ok")
