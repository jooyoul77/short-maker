# -*- coding: utf-8 -*-
import json, pathlib
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont
H = pathlib.Path(__file__).parent
mods = json.load(open(H / "modules.json", encoding="utf8"))
(H / "png").mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
    for m in mods:
        pg.goto((H / "m" / f"{m['id']}.html").as_uri()); pg.wait_for_timeout(4200)
        pg.screenshot(path=str(H / "png" / f"{m['id']}.png"))
    # index 확인용
    pg2 = b.new_page(viewport={"width": 1500, "height": 1000}); pg2.goto((H / "index.html").as_uri()); pg2.wait_for_timeout(1500)
    pg2.screenshot(path=str(H / "png" / "_index_top.png")); b.close()
F = lambda s, bold=False: ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf", s)
TW, TH, LAB, COLS, G = 360, 640, 96, 6, 12
rows = 4; W = COLS * (TW + G) + G; Ht = 90 + rows * (TH + LAB + G) + G
sh = Image.new("RGB", (W, Ht), "#0b0e14"); d = ImageDraw.Draw(sh)
d.text((G + 8, 14), "세계 방송사 I/M/O 모듈 22종 — 9:16 · Remotion 0회 · 청록 점선 = safeBottom 1500 (자막 영역)", font=F(34, True), fill="#fff")
d.text((G + 8, 58), "I 인트로 7  |  M 중간 데이터 10  |  O 클로징 5  ·  수치는 샘플(일부 예시) · 방송사명은 화면 문법 참고, 로고 미사용", font=F(22), fill="#8a94a8")
col = {"I": "#4da3ff", "M": "#3ddc84", "O": "#ffb454"}
for i, m in enumerate(mods):
    x = G + (i % COLS) * (TW + G); y = 90 + G + (i // COLS) * (TH + LAB + G)
    sh.paste(Image.open(H / "png" / f"{m['id']}.png").convert("RGB").resize((TW, TH), Image.LANCZOS), (x, y))
    d.rectangle([x, y + TH, x + TW, y + TH + LAB], fill="#141a26")
    d.rectangle([x, y + TH, x + 8, y + TH + LAB], fill=col[m["slot"]])
    d.text((x + 16, y + TH + 6), f"{m['id']}  {m['name']}", font=F(23, True), fill=col[m["slot"]])
    d.text((x + 16, y + TH + 40), f"{m['bc']} · {m['engine'].split('(')[0].strip()}".replace("−","-"), font=F(18), fill="#c4cce0")
    d.text((x + 16, y + TH + 66), m["sample"].replace("−","-")[:26], font=F(17), fill="#8a94a8")
out = pathlib.Path("D:/shorts_preview"); out.mkdir(exist_ok=True)
sh.save(out / "broadcast_modules_22.jpg", quality=90); sh.save(H / "broadcast_modules_22.jpg", quality=90); print("sheet", sh.size)
