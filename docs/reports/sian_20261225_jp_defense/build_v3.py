"""12/25 일본 국방비 시안 v3 — 실사 콜라주(컷1)·위성 지도(컷4)·중북 대변인(컷5)·탈-PPT. 렌더·발행 아님."""
import json, math, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageChops
D = Path(__file__).parent; A = D / "v3_assets"
src = (D / "build_pd.py").read_text(encoding="utf-8").split("ims = [f() for f in")[0]
ns = {"__file__": str(D / "build_pd.py")}; exec(compile(src, "build_pd_defs", "exec"), ns)
W, H = 1080, 1920; ft = ns["ft"]; FB, FR = ns["FB"], ns["FR"]; RED, NAVY, WH, SUB, YEL, LINE = ns["RED"], ns["NAVY"], ns["WH"], ns["SUB"], ns["YEL"], ns["LINE"]
tw, ctext, card = ns["tw"], ns["ctext"], ns["card"]; CJK = "C:/Windows/Fonts/msyhbd.ttc"; CJKR = "C:/Windows/Fonts/msyh.ttc"
def okimg(n):
    for e in ("jpg", "png"):
        p = A / f"{n}.{e}"
        if p.exists() and p.read_bytes()[:4] in (b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"\x89PNG", b"\xff\xd8\xff\xdb", b"\xff\xd8\xff\xee"): return Image.open(p).convert("RGB")
    return None
def cover(img, w, h, fx=.5, fy=.5):
    s = max(w / img.width, h / img.height); im = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    x = int((im.width - w) * fx); y = int((im.height - h) * fy); return im.crop((x, y, x + w, y + h))
def dark(im, f=.5, red=0):
    im = ImageEnhance.Brightness(ImageEnhance.Contrast(im).enhance(1.15)).enhance(f)
    if red: im = Image.blend(im, Image.new("RGB", im.size, (120, 0, 0)), red)
    return im
def vignette(im, k=.75):
    w, h = im.size; m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).ellipse([-w * .2, -h * .2, w * 1.2, h * 1.2], fill=255); m = m.filter(ImageFilter.GaussianBlur(min(w, h) // 4))
    return Image.composite(im, Image.new("RGB", (w, h), (0, 0, 0)), m.point(lambda v: int(v * k + 255 * (1 - k))))
def credit(d, x, y, t): d.text((x, y), t, font=ft(FR, 19), fill="#c9d3df", stroke_width=2, stroke_fill="#000")
TL = {1: ("00:00–00:08", "느린 줌인 105→112% + 숫자 카운트업"), 2: ("00:08–00:22", "차트 좌→우 드로잉 + 패럴랙스"), 3: ("00:22–00:36", "항목 카드 순차 등장·팬"),
      4: ("00:36–00:52", "지도 줌인 + 작전 범위 원 확장"), 5: ("00:52–01:08", "좌 사진→우 인용 카드 슬라이드·형광펜"), 6: ("01:08–01:18", "도쿄 방향 완만한 푸시인 · CTA")}
ONE = {1: "5년 국방비 66조 3천억 엔", 2: "43조 → 66.3조 엔 · +54%", 3: "장거리 미사일 · 무인기 · AI", 4: "핵잠은 '검토' 단계", 5: "중·북 모두 '강력 반발'", 6: "숫자와 결론을 지켜봅니다"}
_orig = ns["frame"]
def frame(n, chip, head, srcs, sub):
    im, d = _orig(n, chip, head, srcs, [""]); d.rectangle([0, 1480, W, 1650], fill=RED)
    ctext(d, W / 2, 1530, ONE[n], ft(FB, 58 if len(ONE[n]) < 16 else 50), WH)
    d.rectangle([420, 240, W - 40, 280], fill="#06101d", outline=YEL, width=1)
    d.text((430, 244), f"{TL[n][0]} · 모션: {TL[n][1]}", font=ft(FR, 20), fill=YEL); return im, d
ns["frame"] = frame

# ===== 컷1: 위기감 실사 콜라주 =====
def c1():
    im, d = frame(1, "BREAKING", "일본, 5년 국방비 66.3조 엔", "", [""])
    P = (40, 300, 1040, 1450); x0, y0, x1, y1 = P; base = Image.new("RGB", (x1 - x0, y1 - y0), (8, 10, 16))
    ms = okimg("missile") or okimg("tomahawk"); sh, tk = okimg("ship"), okimg("tank")
    if ms: base.paste(dark(cover(ms, 1000, 520, .5, .35), .5, .22), (0, 0))
    base.paste(dark(cover(sh, 500, 360, .5, .55), .5, .22), (0, 520)); base.paste(dark(cover(tk, 500, 360, .5, .6), .5, .22), (500, 520))
    if ms and okimg("tomahawk") and ms is not okimg("tomahawk"): pass
    base = vignette(base, .8); im.paste(base, (x0, y0)); d = ImageDraw.Draw(im)
    for k in range(3): d.line([(x0 - 30 + k * 28, y0 + 880), (x1, y0 + 440 - k * 20)], fill="#cc0000", width=3)   # 빨간 강조선
    d.line([(x0, y0 + 519), (x1, y0 + 519)], fill=RED, width=5); d.line([(x0 + 500, y0 + 520), (x0 + 500, y0 + 880)], fill=RED, width=4)
    p = Image.open(D / "takaichi_portrait.jpg").convert("RGB"); pw = 300; p = p.resize((pw, int(p.height * pw / p.width)), Image.LANCZOS)
    p = ImageEnhance.Brightness(p).enhance(.85); im.paste(p, (70, 330)); d.rectangle([66, 326, 74 + pw, 334 + p.height], outline=YEL, width=4)
    d.rectangle([70, 340 + p.height, 70 + pw, 340 + p.height + 56], fill="#06101d", outline=YEL, width=2); d.text((80, 346 + p.height), "다카이치 사나에 · 일본 총리", font=ft(FB, 25), fill=WH)
    d.rectangle([620, 330, 1010, 392], fill="#06101d", outline=RED, width=3); d.text((634, 342), "군비 증강 · 긴장 고조", font=ft(FB, 32), fill="#ff9a9a")
    d.rectangle([60, 1090, W - 60, 1420], fill="#06101d", outline=RED, width=4)
    ctext(d, W / 2, 1120, "66.3조 엔", ft(FB, 160), WH); ctext(d, W / 2, 1310, "직전 대비 +54%", ft(FB, 56), YEL)
    credit(d, 60, 1018 + 0, "")
    credit(d, 60, 1060, "자료사진: 육상·해상자위대(방위성, CC BY 4.0) · 미 해군(PD) · 초상 Cabinet Office(CC BY 4.0)")
    d.rectangle([0, 1840, W, 1900], fill=NAVY); d.text((40, 1850), "※ 출처: NHK·Korea Times·Defense Post · 사진 라이선스는 시트 하단 목록 · 시안(렌더 전)", font=ft(FR, 22), fill="#5d7088"); return im
ns["c1"] = c1

# ===== 컷4: 위성풍 지도 + 잠수함 실사 =====
def c4():
    im, d = frame(4, "SUBMARINE", "핵잠 '검토'와 작전 범위", "", [""])
    mp = Image.open(A / "map.jpg").convert("RGB"); S = mp.width / 1200
    box = (int(560 * S), int(285 * S), int(1010 * S), int(285 * S + 450 * S * 680 / 1000)); mm = mp.crop(box).resize((1000, 680), Image.LANCZOS)
    mm = ImageEnhance.Brightness(mm).enhance(1.9); mm = vignette(mm, .6); im.paste(mm, (40, 300)); d = ImageDraw.Draw(im)
    d.rectangle([40, 300, 1040, 980], outline=LINE, width=3)
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    jp = (770, 600)   # 작전 기점(개념): 일본 남서 해역
    for r, a in ((140, 150), (260, 110), (380, 70)): od.ellipse([jp[0] - r, jp[1] - r, jp[0] + r, jp[1] + r], outline=(255, 90, 90, a), width=4)
    od.line([jp, (600, 760), (470, 880)], fill=(255, 213, 74, 230), width=6); od.polygon([(470, 880), (500, 850), (520, 885)], fill=(255, 213, 74, 230))
    im.paste(Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")); d = ImageDraw.Draw(im)
    for t, xy, c in (("中", (150, 560), "#7fb2e5"), ("北", (560, 380), "#b9a8e8"), ("韓", (580, 520), "#6fe0c8"), ("日", (850, 470), "#ff7b7b")): d.text(xy, t, font=ft(FB, 54), fill=c, stroke_width=4, stroke_fill="#000")
    d.text((70, 322), "동아시아 야간 위성영상 + 작전 범위(개념도)", font=ft(FB, 30), fill=YEL, stroke_width=3, stroke_fill="#000")
    d.text((60, 940), "※ 범위·항로 그래픽은 개념도, 실제 작전 반경 아님", font=ft(FR, 21), fill="#c9d3df", stroke_width=2, stroke_fill="#000")
    sb = vignette(dark(cover(okimg("sub"), 1000, 400, .5, .5), .85), .85); im.paste(sb, (40, 1000)); d = ImageDraw.Draw(im); d.rectangle([40, 1000, 1040, 1400], outline=RED, width=4)
    d.rectangle([60, 1012, 520, 1062], fill="#06101d", outline=YEL, width=2); d.text((72, 1018), "핵추진 잠수함: 도입 '검토'만 명기", font=ft(FB, 28), fill=YEL)
    d.rectangle([60, 1340, 760, 1388], fill="#06101d"); d.text((70, 1346), "결정은 FY2027 내(확정 아님) · 사진은 해자대 소류급(재래식)", font=ft(FR, 22), fill=WH)
    credit(d, 60, 1412, "위성: NASA Earth Observatory(PD) · 잠수함: Hunini(CC BY-SA 4.0)")
    d.rectangle([0, 1840, W, 1900], fill=NAVY); d.text((40, 1850), "※ 출처: Defense Post·Latin Times·Akahata·Reuters · 사진 라이선스는 시트 하단 목록 · 시안(렌더 전)", font=ft(FR, 22), fill="#5d7088"); return im
ns["c4"] = c4

# ===== 컷5: 중·북 반발 =====
def c5():
    im, d = frame(5, "REACTION", "중·북 반발 — 공식 발언", "", [""])
    d.rectangle([40, 300, W - 40, 1450], fill="#0c1d33", outline=LINE, width=3)
    def box(y0, y1, col, bg, date, who, issuer):
        d.rectangle([70, y0, W - 70, y1], fill=bg, outline=col, width=4)
        d.rectangle([800, y0 + 14, 1000, y0 + 66], fill=RED); d.text((818, y0 + 20), "강력 반발", font=ft(FB, 34), fill=WH)
        d.rectangle([640, y0 + 14, 780, y0 + 66], fill="#06101d", outline=col, width=2); d.text((662, y0 + 22), date, font=ft(FB, 32), fill=col)
        d.text((92, y0 + 22), issuer, font=ft(FB, 28), fill=col)
    # 중국
    box(330, 810, "#ff7b7b", "#1a0b0b", "12.21", "", "중국 외교부 · 정례 브리핑")
    g = okimg("guo")
    if g: g = cover(g, 240, 260, .5, .2); im.paste(g, (92, 420)); d = ImageDraw.Draw(im); d.rectangle([92, 420, 332, 680], outline="#ff7b7b", width=3)
    d.rectangle([92, 686, 332, 736], fill="#06101d"); d.text((100, 692), "郭嘉昆", font=ft(CJK, 28), fill=WH); d.text((190, 696), "대변인", font=ft(FB, 24), fill=WH); d.text((92, 746), "사진: China News Service\n(CC BY 3.0)", font=ft(FR, 17), fill=SUB)
    d.rectangle([350, 420, 1010, 720], fill="#06101d", outline="#ff7b7b", width=2)
    d.text((366, 436), "日本防卫费已经连续14年增长", font=ft(CJK, 34), fill=WH); d.text((366, 494), "严重挑战战后国际秩序、威胁地区和平稳定", font=ft(CJK, 26), fill="#ffb4b4")
    d.rectangle([366, 552, 640, 556], fill=YEL); d.text((366, 572), "\"일본 방위비 14년 연속 증가\"", font=ft(FB, 32), fill=YEL); d.text((366, 626), "\"전후 국제질서에 대한 중대한 도전\"", font=ft(FB, 30), fill=WH)
    d.text((350, 780), "출처: mfa.gov.cn 2026.12.21 정례 브리핑(원문 확인)", font=ft(FR, 21), fill="#5d7088")
    # 북한
    box(840, 1340, "#b9a8e8", "#12102a", "12.23", "", "북한 외무성 · KCNA 문답 성명")
    d.rectangle([92, 950, 332, 1210], fill="#06101d", outline="#b9a8e8", width=3)
    ctext(d, 212, 985, "조선중앙통신", ft(FB, 32), "#b9a8e8"); ctext(d, 212, 1040, "KCNA", ft(FB, 52), WH); ctext(d, 212, 1110, "DPRK 외무성", ft(FB, 28), SUB); ctext(d, 212, 1148, "성명(텍스트 카드)", ft(FR, 22), SUB)
    d.text((92, 1222), "공식 대변인 사진·실명 없음\n→ 임의 합성 안 함", font=ft(FR, 19), fill="#ff9a9a")
    d.rectangle([350, 950, 1010, 1230], fill="#06101d", outline="#b9a8e8", width=2)
    d.text((366, 962), "\"a grave challenge to regional\n peace and stability\"", font=ft(FB, 32), fill=WH, spacing=6); d.text((366, 1060), "\"turning Japan into a war state\"", font=ft(FB, 30), fill="#d8ccff")
    d.rectangle([366, 1118, 640, 1122], fill=YEL); d.text((366, 1136), "\"지역 평화·안정에 대한 중대한 도전\"", font=ft(FB, 29), fill=YEL)
    d.text((350, 1250), "출처: Korea Times·Korea Herald(Yonhap) 2026.12.23 (원문 확인)", font=ft(FR, 21), fill="#5d7088")
    d.text((70, 1370), "시진핑 직접 발언: 이번 사안 확인 안 됨 → 미사용", font=ft(FR, 22), fill="#ff9a9a")
    d.rectangle([0, 1840, W, 1900], fill=NAVY); d.text((40, 1850), "※ 출처: mfa.gov.cn(12.21) · Korea Times/Herald(12.23) · 시안(렌더 전)", font=ft(FR, 22), fill="#5d7088"); return im
ns["c5"] = c5

ims = [ns[f"c{i}"]() for i in range(1, 7)]
for i, im in enumerate(ims, 1): im.save(D / f"v3_cut{i:02d}.png")
meta = {}
for p in ("sources.json", "sources_b.json"):
    if (A / p).exists(): meta.update(json.loads((A / p).read_text(encoding="utf-8")))
LIC = [("컷1 탱크: JGSDF 10식 전차 — 육상자위대(방위성)", "CC BY 4.0", "tank"), ("컷1 군함: JS Maya(DDG-179) — 해상자위대", "CC BY 4.0", "ship"),
       ("컷1 미사일: Type 12 SSM 발사 — 방위성", "CC BY 4.0", "missile"), ("컷1 미사일(예비): Tomahawk — 미 해군", "Public domain", "tomahawk"),
       ("컷1·6 다카이치 초상 — Cabinet Public Affairs Office", "CC BY 4.0", None), ("컷4 위성: East Asia at night(VIIRS) — NASA Earth Observatory", "Public domain", "map"),
       ("컷4 잠수함: JS Soryu(SS-501) — Hunini", "CC BY-SA 4.0", "sub"), ("컷5 곽가곤 — China News Service(Wikimedia)", "CC BY 3.0", "guo")]
used = [(t, l, k) for t, l, k in LIC if k is None or okimg(k) is not None]
cw, ch = 540, 960; lines = [("▶ " + t + "  [" + l + "]", False) for t, l, k in used]
extra = ["컷5 북한: 외무성 성명(KCNA 문답)은 실명 대변인·공식 사진이 없어 텍스트 카드로 대체(가짜 합성 금지)", "컷5 인용 원문: mfa.gov.cn 2026.12.21 정례 브리핑 · Korea Times/Herald 2026.12.23 (직접 열람 확인)"]
sheet = Image.new("RGB", (540 * 3 + 40, 70 + 970 * 2 + 40 + (len(lines) + len(extra)) * 28 + 40), "#000"); sd = ImageDraw.Draw(sheet)
sd.text((10, 14), "12/25 일본 국방비 66.3조 엔(+54%) — 6컷 시안 v3 (실사·탈-PPT · 렌더·발행 전)", font=ft(FB, 30), fill=WH)
for i, im in enumerate(ims): sheet.paste(im.resize((cw, ch), Image.LANCZOS), (10 + (i % 3) * 550, 70 + (i // 3) * 970))
y = 70 + 970 * 2 + 20; sd.text((10, y), "사용 실사 출처·라이선스 (Wikimedia Commons)", font=ft(FB, 24), fill=YEL); y += 40
for t, _ in lines: sd.text((10, y), t, font=ft(FR, 20), fill=WH); y += 28
for t in extra: sd.text((10, y), "※ " + t, font=ft(FR, 20), fill="#ff9a9a"); y += 28
sheet.save(D / "sheet_v3.jpg", quality=90); sheet.save(D / "sian_20261225_jp_defense_sheet_v3.jpg", quality=90); print("ok", [k for _, _, k in used])
