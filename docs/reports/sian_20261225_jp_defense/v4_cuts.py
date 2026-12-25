# v4 컷1·2 교체(#8055902435). build_v3 의 ns 안에서 exec 된다(ft·cover·dark·vignette·credit·frame 등 사용).
def _img(n): return Image.open(V4 / f"{n}.jpg").convert("RGB")

def c1():
    im, d = frame(1, "BREAKING", "일본, 5년 국방비 66.3조 엔", "", [""])
    x0, y0, x1, y1 = P = (40, 300, 1040, 1450); base = Image.new("RGB", (x1 - x0, y1 - y0), (8, 10, 16))
    # 상단: 일본 방위성 미사일 발사(CC BY 4.0) / 하단 좌: 무인기 MQ-9 / 하단 우: 토마호크 발사
    base.paste(dark(cover(_img("m2"), 1000, 520, .5, .4), .6, .15), (0, 0))
    base.paste(dark(cover(_img("d1"), 500, 360, .5, .5), .7, .12), (0, 520)); base.paste(dark(cover(_img("m1"), 500, 360, .5, .5), .8, .12), (500, 520))
    base = vignette(base, .85); im.paste(base, (x0, y0)); d = ImageDraw.Draw(im)
    d.line([(x0, y0 + 519), (x1, y0 + 519)], fill=RED, width=5); d.line([(x0 + 500, y0 + 520), (x0 + 500, y0 + 880)], fill=RED, width=4)
    for t, xy in (("무인기", (x0 + 14, y0 + 534)), ("순항미사일", (x0 + 514, y0 + 534))):
        d.rectangle([xy[0], xy[1], xy[0] + 190, xy[1] + 40], fill="#06101d"); d.text((xy[0] + 10, xy[1] + 3), t, font=ft(FB, 28), fill=YEL)
    # 진지한 표정의 공식 사진(Cabinet Secretariat, CC BY 4.0) — 원본 그대로 크롭만
    p = _img("b7"); pw = 300; p = p.resize((pw, int(p.height * pw / p.width)), Image.LANCZOS); p = p.crop((0, 0, pw, 390))
    im.paste(p, (70, 330)); d.rectangle([66, 326, 74 + pw, 334 + p.height], outline=YEL, width=4)
    d.rectangle([70, 730, 70 + pw, 786], fill="#06101d", outline=YEL, width=2); d.text((80, 741), "다카이치 사나에 · 일본 총리", font=ft(FB, 21), fill=WH)
    d.rectangle([620, 330, 1010, 392], fill="#06101d", outline=RED, width=3); d.text((634, 342), "군비 증강 · 긴장 고조", font=ft(FB, 32), fill="#ff9a9a")
    d.rectangle([60, 1090, W - 60, 1420], fill="#06101d", outline=RED, width=4)
    ctext(d, W / 2, 1120, "66.3조 엔", ft(FB, 160), WH); ctext(d, W / 2, 1310, "직전 대비 +54%", ft(FB, 56), YEL)
    credit(d, 60, 1060, "사진: 방위성(CC BY 4.0) · 미 공군·미 해군(PD) · 총리 초상 내각관방(CC BY 4.0)")
    d.rectangle([0, 1840, W, 1900], fill=NAVY); d.text((40, 1850), "※ 출처: NHK·Korea Times·Defense Post", font=ft(FR, 22), fill="#5d7088"); return im
ns_c1 = c1; ns["c1"] = c1

def c2():
    im, d = frame(2, "MONEY", "돈 · 움직이는 차트", "Defense Post·Maritime Executive·Janes·CTOL Digital(Reuters)", [""])
    x0, y0, x1, y1 = 40, 300, W - 40, 1450
    bg = _img("y1"); bg = dark(cover(bg, x1 - x0, y1 - y0, .5, .45), .42, 0)
    bg = Image.blend(bg, Image.new("RGB", bg.size, (12, 29, 51)), .35); im.paste(vignette(bg, .8), (x0, y0)); d = ImageDraw.Draw(im)
    d.rectangle([x0, y0, x1, y1], outline=LINE, width=3)
    pts = [(120, 1250), (330, 1180), (540, 1060), (750, 800), (950, 470)]
    for k in range(3): d.line([(x, y + (3 - k) * 40) for x, y in pts], fill=(160, 40, 40), width=6)
    d.line(pts, fill=RED, width=16, joint="curve"); [d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=YEL) for x, y in pts]
    d.polygon([(950, 400), (1000, 480), (900, 480)], fill=YEL)
    # 차트 요소: 실제 엔화 지폐 사진을 시작점(작게)·끝점(크게)에 배치
    def note(name, w, cx, cy, ang):
        n = cover(_img(name), 400, 210, .5, .5).resize((w, int(w * 210 / 400)), Image.LANCZOS).convert("RGBA")
        n = n.rotate(ang, expand=True, resample=Image.BICUBIC); sh = Image.new("RGBA", n.size, (0, 0, 0, 0))
        a = n.getchannel("A").point(lambda v: 150 if v else 0); sh.putalpha(a); sh = sh.filter(ImageFilter.GaussianBlur(8))
        base = im.convert("RGBA"); base.alpha_composite(sh, (cx - n.width // 2 + 8, cy - n.height // 2 + 12)); base.alpha_composite(n, (cx - n.width // 2, cy - n.height // 2))
        im.paste(base.convert("RGB"))
    note("y2", 230, 190, 1130, 8); note("y1", 230, 380, 1050, 6); note("y1", 330, 660, 900, -4); note("y2", 330, 840, 640, -7)
    d = ImageDraw.Draw(im)
    ctext(d, 150, 1290, "이전 5년", ft(FB, 30), SUB); ctext(d, 940, 520, "FY2027~31", ft(FB, 30), SUB)
    d.rectangle([60, 330, 520, 500], fill="#06101d", outline=LINE, width=2)
    d.text((76, 340), "이전 5개년  43조 엔", font=ft(FB, 32), fill=SUB); d.text((76, 400), "이번 5개년  66.3조 엔", font=ft(FB, 36), fill=WH); d.text((76, 456), "+23.3조 엔 · +54%", font=ft(FB, 32), fill=YEL)
    d.rectangle([60, 1290, W - 60, 1440], fill="#06101d", outline=YEL, width=2)
    d.text((80, 1300), "집행·재원", font=ft(FB, 30), fill=YEL)
    d.text((80, 1345), "집행: 방위력 정비계획 FY2027.4~FY2031 · 안보 관련 경비 포함 약 90조 엔(66.3조는 그 일부)", font=ft(FR, 22), fill=WH)
    d.text((80, 1385), "재원: 정부 확정안 없음 — 세목은 2출처 확인 전까지 미표기", font=ft(FR, 22), fill="#ff9a9a")
    credit(d, 60, 1262, "엔화 지폐 사진: Wikimedia Commons(Public domain)")
    return im
ns["c2"] = c2

def c3():
    im, d = frame(3, "DETAIL", "경비 항목 & 파급 영향", "Korea Times·CTOL Digital(Reuters)·Janes·Latin Times·Reuters 30년물", [""])
    d.rectangle([40, 300, W - 40, 1450], fill="#0c1d33", outline=LINE, width=3)
    d.text((70, 320), "확인된 항목 (2출처 이상)", font=ft(FB, 34), fill=YEL)
    items = [("장거리 미사일 확대", "Korea Times · CTOL Digital · Latin Times", "m1"), ("드론·AI 등 무인 전력", "Korea Times · CTOL Digital · Latin Times", "d1"),
             ("방산 기반 재정투융자 2~3조 엔", "Janes · CTOL Digital(Reuters)", "y1"), ("계약 규모(신규) 약 70조 엔", "Janes · CTOL Digital(Reuters)", "y2")]
    def thumb(k, box, w, h, xy, r=18, br=1.0):
        th = ImageEnhance.Brightness(_img(k).crop(box).resize((w, h), Image.LANCZOS)).enhance(br); m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
        im.paste(th, xy, m); d.rounded_rectangle([xy[0], xy[1], xy[0] + w - 1, xy[1] + h - 1], radius=r, outline=YEL, width=3)
    for i, (t, s_, k) in enumerate(items):
        y = 390 + i * 120; d.rectangle([70, y, 700, y + 104], fill="#06101d", outline=LINE, width=2); d.text((90, y + 12), t, font=ft(FB, 32), fill=WH); d.text((90, y + 60), "출처 " + s_, font=ft(FR, 21), fill=SUB)
    # 1행 미사일: 탄체(수직 비행체)+발사 불꽃이 보이게 타이트 크롭 / 2행 드론 원본 유지
    thumb("m1", (420, 230, 1050, 460), 280, 104, (720, 390), br=1.9)
    th = cover(_img("d1"), 280, 104, .5, .5); m = Image.new("L", (280, 104), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, 279, 103], radius=18, fill=255)
    im.paste(th, (720, 510), m); d.rounded_rectangle([720, 510, 999, 613], radius=18, outline=YEL, width=3)
    # 3·4행: 오른쪽 이미지 칸을 위아래 2행(row-span 2)으로 병합 — 엔화 지폐 다발 실사 1장(y 630~853, 280x224)
    thumb("y3", (80, 0, 1430, 1080), 280, 224, (720, 630))
    d.text((70, 880), "사진: 미 해군·미 공군(PD) · 엔화 다발 David Pursehouse(CC BY 2.0, Wikimedia Commons)", font=ft(FR, 19), fill="#c9d3df")
    d.text((70, 910), "재정·동북아 파급", font=ft(FB, 34), fill=YEL)
    card(d, (70, 960, 520, 1200), "30년물 금리", "2026.10 사상 최고\n4.235%  (로이터)\n※ 12월 '4.1~4.2%대'는\n   2출처 미확인", "#ff9a9a", 28, 25)
    card(d, (560, 960, 1010, 1200), "국채비(요구 기준)", "FY2027 36.6조 엔\n사상 최대, 약 +17%\n(지지·교도·한경)\n※ 확정 아님", YEL, 28, 25)
    card(d, (70, 1230, 1010, 1430), "동북아 파급(공식 반응 기준)", "중국 외교부 '전후 질서에 대한 중대한 도전' · 북한 '전쟁국가'\n수치화된 파급 영향도는 검증 출처가 없어 미표기", "#7fb2e5", 28, 24); return im
ns["c3"] = c3
