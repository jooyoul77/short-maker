"""12/25 일본 국방비 시안 v2 — 주열님 PD 6컷 콘티(#8050288077). 렌더·발행 아님(시안 전용)."""
import json, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
D = Path(__file__).parent
W, H = 1080, 1920
FB, FR = "C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/malgun.ttf"
ft = lambda p, s: ImageFont.truetype(p, s)
RED, NAVY, WH, SUB, YEL, LINE = "#CC0000", "#0A1A2F", "#FFFFFF", "#9fb0c3", "#ffd54a", "#2a4568"
tw = lambda d, t, f: d.textlength(t, font=f)
def ctext(d, cx, y, t, f, fill):
    for i, ln in enumerate(t.split("\n")): d.text((cx - tw(d, ln, f) / 2, y + i * (f.size + 6)), ln, font=f, fill=fill)

# ---- 출처(2출처 이상만 사용) ----
SRC = {
 "NHK": "https://news.web.nhk/newsweb/na/nd-20261212de90493",
 "KT": "https://koreatimes.co.kr/world/20261212/japan-announces-record-defense-spending-to-build-up-its-military",
 "JANES": "https://www.janes.com/defence-intelligence-insights/defence-news/industry/japan-sets-jpy663-trillion-for-next-five-year-defence-plan",
 "CTOL": "https://ctol.digital/news/japan-410-billion-defense-spending-plan-2031-missiles-contracts-jgb-yen/",
 "LT": "https://latintimes.com/japan-defense-overhaul-nuclear-submarine-study-603029",
 "DP": "https://thedefensepost.com/2026/12/18/japan-new-defense-strategy/",
 "ME": "https://maritime-executive.com/article/japan-s-defense-budget-increased-54-as-it-ponders-nuclear-submarines",
 "MFA_CN": "https://www.mfa.gov.cn/eng/xw/fyrbt/202612/t20261218_12082713.html",
 "MFA_CN1221": "https://www.mfa.gov.cn/web/wjdt_674879/fyrbt_674889/202612/t20261221_12083587.shtml",
 "KT_NK1223": "https://www.koreatimes.co.kr/foreignaffairs/northkorea/20261223/n-korea-calls-japans-security-revisions-reinvasion-bid-threatens-to-target-all-of-japan",
 "KH_NK": "https://koreaherald.com/article/10977994",
 "SCMP_CN": "https://www.scmp.com/news/china/diplomacy/article/3378651/wary-china-warns-japan-nuclear-weapons-after-tokyo-revises-defence-policy",
 "STAR_NK": "https://www.thestar.com.my/aseanplus/aseanplus-news/2026/12/18/north-korea-says-japan-readying-to-become-039war-state039-with-nuclear-powered-subs",
 "SCMP_NK": "https://www.scmp.com/news/asia/east-asia/article/3378626/north-korea-blasts-japans-conspiratorial-way-build-nuclear-submarines",
 "YNA_MND": "https://www.koreancenter.or.kr/news/articleView.html?idxno=1456352",
 "YNA_MOFA": "https://www.koreancenter.or.kr/news/articleView.html?idxno=1456370",
 "RTR30": "https://www.zawya.com/en/capital-markets/bonds/japan-30-year-bond-yield-rises-to-record-high-on-fiscal-stimulus-bets-mgcgtd4h",
 "STD30": "https://www.thestandard.com.hk/finance/article/344586/",
 "JGB36": "https://www.nippon.com/en/news/yjj2026082500936/japan-eyes-record-36-t-yen-for-debt-servicing-costs.html",
 "PORTRAIT": "https://commons.wikimedia.org/wiki/File:Official_portrait_of_Sanae_Takaichi,_Prime_Minister_of_Japan_(HD).jpg",
}
TICKER = "  ●  日 5년 국방비 66.3조 엔(+54%)  ●  핵잠 '검토' 단계, 결론은 FY2027  ●  중국 '엄중 항의'  ●  북한 '전쟁국가'  ●  투자 권유 아님  "

def frame(n, chip, head, src, sub):
    im = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(im)
    d.rectangle([0, 60, W, 150], fill=RED); d.rectangle([0, 60, 250, 150], fill="#8f0000")
    d.text((22, 80), chip, font=ft(FB, 38), fill=WH); d.text((270, 82), "숫자로 읽는 세상 · StoryGenNews", font=ft(FB, 36), fill=WH)
    d.text((40, 166), head, font=ft(FB, 50 if len(head) < 22 else 44), fill=WH)
    d.text((40, 246), f"2026.12.25 · CUT {n}/6", font=ft(FR, 26), fill=SUB)
    d.rectangle([0, 1480, W, 1650], fill=RED)
    for i, l in enumerate(sub): ctext(d, W / 2, 1498 + i * 66, l, ft(FB, 48 if len(l) < 20 else 42), WH)
    d.rectangle([0, 1760, W, 1830], fill="#06101d"); d.rectangle([0, 1760, 150, 1830], fill=YEL)
    d.text((18, 1773), "속보", font=ft(FB, 40), fill="#000"); d.text((160, 1778), TICKER[:62], font=ft(FR, 28), fill=SUB)
    d.text((40, 1850), "※ 출처: " + src + " (URL은 시트 하단 목록) · 시안(렌더 전)", font=ft(FR, 22), fill="#5d7088")
    return im, d

# ---- 합성 소품 ----
def flag(im, box):
    d = ImageDraw.Draw(im); x0, y0, x1, y1 = box
    d.rectangle(box, fill="#f4f4f4"); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; r = (y1 - y0) * 0.3
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#bc002d")
def tint(im, box, color, a):
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(ov).rectangle(box, fill=color + (a,))
    im.paste(Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB"))
def missile(d, x, y, s=1.0, col="#e8e8e8"):
    d.polygon([(x, y), (x + 150*s, y - 14*s), (x + 190*s, y), (x + 150*s, y + 14*s)], fill=col)
    d.polygon([(x + 20*s, y), (x - 20*s, y - 24*s), (x + 40*s, y - 8*s)], fill="#ff8a3d"); d.polygon([(x + 20*s, y), (x - 20*s, y + 24*s), (x + 40*s, y + 8*s)], fill="#ff8a3d")
    d.polygon([(x + 190*s, y), (x + 225*s, y)] + [(x + 190*s, y - 8*s)], fill="#cc0000")
def ship(d, x, y, s=1.0, col="#cfd8e3"):
    d.polygon([(x, y), (x + 260*s, y), (x + 230*s, y + 40*s), (x + 30*s, y + 40*s)], fill=col)
    d.rectangle([x + 90*s, y - 36*s, x + 180*s, y], fill=col); d.rectangle([x + 120*s, y - 70*s, x + 135*s, y - 36*s], fill=col); d.rectangle([x + 60*s, y - 18*s, x + 90*s, y], fill=col)
def tank(d, x, y, s=1.0, col="#b8c4a8"):
    d.rounded_rectangle([x, y, x + 220*s, y + 40*s], radius=18, fill=col); d.rectangle([x + 60*s, y - 36*s, x + 160*s, y], fill=col); d.rectangle([x + 150*s, y - 26*s, x + 290*s, y - 18*s], fill=col)
def sub_nuke(d, x, y, s=1.0, col="#7f93a8"):
    d.ellipse([x, y, x + 520*s, y + 70*s], fill=col); d.rectangle([x + 200*s, y - 40*s, x + 280*s, y + 10*s], fill=col); d.rectangle([x + 245*s, y - 66*s, x + 255*s, y - 40*s], fill=col)
    d.polygon([(x + 10*s, y + 35*s), (x - 40*s, y + 5*s), (x - 40*s, y + 65*s)], fill=col)
def portrait(im, x, y, w):
    p = Image.open(D / "takaichi_portrait.jpg").convert("RGB"); h = int(p.height * w / p.width); p = p.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(im); d.rectangle([x - 4, y - 4, x + w + 4, y + h + 4], outline=YEL, width=4); im.paste(p, (x, y)); return h
def card(d, box, title, body, col, tf=28, bf=26):
    d.rectangle(box, fill="#06101d", outline=col, width=3); d.text((box[0] + 16, box[1] + 12), title, font=ft(FB, tf), fill=col)
    d.multiline_text((box[0] + 16, box[1] + 12 + tf + 14), body, font=ft(FR, bf), fill=WH, spacing=8)
def chip(d, x, y, t, col=YEL, fg="#000"):
    w = tw(d, t, ft(FB, 26)) + 24; d.rectangle([x, y, x + w, y + 42], fill=col); d.text((x + 12, y + 6), t, font=ft(FB, 26), fill=fg)

cuts = []
# ===== 컷1 =====
def c1():
    im, d = frame(1, "BREAKING", "일본, 5년 국방비 66.3조 엔", "NHK·Korea Times·Defense Post·Wikimedia(초상 CC BY 4.0)", ["일본이 5년 동안 쓸 국방비", "66조 3천억 엔입니다"])
    flag(im, (40, 300, W - 40, 1450)); tint(im, (40, 300, W - 40, 1450), (10, 26, 47), 205); d = ImageDraw.Draw(im)
    h = portrait(im, 70, 340, 330); d = ImageDraw.Draw(im)
    d.rectangle([70, 340 + h + 10, 400, 340 + h + 100], fill="#06101d", outline=YEL, width=2)
    d.text((82, 340 + h + 16), "다카이치 사나에", font=ft(FB, 32), fill=WH); d.text((82, 340 + h + 58), "일본 총리 (2025.10~)", font=ft(FR, 24), fill=SUB)
    tank(d, 470, 760, 1.0); ship(d, 450, 640, 1.0); missile(d, 480, 500, 1.4); missile(d, 600, 430, 1.1); missile(d, 520, 570, 1.0)
    ctext(d, 760, 340, "5개년 방위력 정비", ft(FB, 40), YEL)
    ctext(d, 700, 880, "66.3조 엔", ft(FB, 120), WH) if False else None
    d.rectangle([60, 1090, W - 60, 1420], fill="#06101d", outline=RED, width=4)
    ctext(d, W / 2, 1110, "66.3조 엔", ft(FB, 150), WH); ctext(d, W / 2, 1290, "직전 43조 엔 대비 +54%", ft(FB, 50), YEL)
    d.text((70, 1440 - 6), "", font=ft(FR, 20)); return im
# ===== 컷2 =====
def c2():
    im, d = frame(2, "MONEY", "돈 · 움직이는 차트", "Defense Post·Maritime Executive·Janes·ctol(Reuters)", ["직전 5년 43조 엔에서", "이번 66.3조 엔, +54%"])
    d.rectangle([40, 300, W - 40, 1450], fill="#0c1d33", outline=LINE, width=3)
    ctext(d, W / 2, 380, "¥", ft(FB, 900), "#12304f")
    # 급상승 모션 그래프: 계단형 5점 + 잔상 프레임
    pts = [(120, 1250), (330, 1180), (540, 1060), (750, 800), (950, 470)]
    for k, a in enumerate([0.25, 0.45, 0.7]):
        d.line([(x, y + (3 - k) * 40) for x, y in pts], fill=(160, 40, 40), width=6)
    d.line(pts, fill=RED, width=16, joint="curve"); [d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=YEL) for x, y in pts]
    d.polygon([(950, 400), (1000, 480), (900, 480)], fill=YEL)
    ctext(d, 150, 1290, "이전 5년", ft(FB, 30), SUB); ctext(d, 940, 520, "FY2027~31", ft(FB, 30), SUB)
    d.rectangle([60, 330, 520, 500], fill="#06101d", outline=LINE, width=2)
    d.text((76, 340), "이전 5개년  43조 엔", font=ft(FB, 32), fill=SUB); d.text((76, 400), "이번 5개년  66.3조 엔", font=ft(FB, 36), fill=WH); d.text((76, 456), "+23.3조 엔 · +54%", font=ft(FB, 32), fill=YEL)
    chip(d, 700, 322, "▶ 시안: 렌더 시 라인이 우상향으로 그려짐", "#8f0000", WH) if False else d.text((620, 322), "▶ 렌더 시 선이 우상향으로 그려짐", font=ft(FR, 22), fill=SUB)
    d.rectangle([60, 1290, W - 60, 1440], fill="#06101d", outline=YEL, width=2)
    d.text((80, 1300), "집행·재원", font=ft(FB, 30), fill=YEL)
    d.text((80, 1345), "집행: 방위력 정비계획 FY2027.4~FY2031 · 안보 관련 경비 포함 약 90조 엔(66.3조는 그 일부)", font=ft(FR, 22), fill=WH)
    d.text((80, 1385), "재원: 정부 확정안 없음 — 세목은 2출처 확인 전까지 미표기", font=ft(FR, 22), fill="#ff9a9a"); return im
# ===== 컷3 =====
def c3():
    im, d = frame(3, "DETAIL", "경비 항목 & 파급 영향", "Korea Times·ctol(Reuters)·Janes·Latin Times·Reuters 30년물", ["장거리 미사일·무인기·AI 확대", "이자 부담도 사상 최대 수준"])
    d.rectangle([40, 300, W - 40, 1450], fill="#0c1d33", outline=LINE, width=3)
    d.text((70, 320), "확인된 항목 (2출처 이상)", font=ft(FB, 34), fill=YEL)
    items = [("장거리 미사일 확대", "Korea Times·ctol·Latin Times", "m"), ("드론·AI 등 무인 전력", "Korea Times·ctol·Latin Times", "d"), ("방산 기반 재정투융자 2~3조 엔", "Janes·ctol(Reuters)", "y"), ("계약 규모(신규) 약 70조 엔", "Janes·ctol(Reuters)", "y")]
    for i, (t, s, k) in enumerate(items):
        y = 390 + i * 120; d.rectangle([70, y, 700, y + 104], fill="#06101d", outline=LINE, width=2); d.text((90, y + 12), t, font=ft(FB, 32), fill=WH); d.text((90, y + 60), "출처 " + s, font=ft(FR, 21), fill=SUB)
        if k == "m": missile(d, 735, y + 52, 0.9)
        elif k == "d": d.polygon([(780, y + 52), (840, y + 30), (900, y + 52), (840, y + 74)], fill="#cfd8e3"); d.line([(760, y + 30), (920, y + 74)], fill=SUB, width=6)
        else: ctext(d, 850, y + 24, "¥", ft(FB, 60), YEL)
    d.text((70, 900), "재정·동북아 파급", font=ft(FB, 34), fill=YEL)
    card(d, (70, 960, 520, 1200), "30년물 금리", "2026.10 사상 최고\n4.235%  (로이터)\n※ 12월 '4.1~4.2%대'는\n   2출처 미확인", "#ff9a9a", 28, 25)
    card(d, (560, 960, 1010, 1200), "국채비(요구 기준)", "FY2027 36.6조 엔\n사상 최대, 약 +17%\n(지지·교도·한경)\n※ 확정 아님", YEL, 28, 25)
    card(d, (70, 1230, 1010, 1430), "동북아 파급(공식 반응 기준)", "중국 외교부 '전후 질서에 대한 중대한 도전' · 북한 '전쟁국가'\n수치화된 파급 영향도는 검증 출처가 없어 미표기", "#7fb2e5", 28, 24); return im
# ===== 컷4 =====
def c4():
    im, d = frame(4, "SUBMARINE", "핵잠 '검토'와 작전 범위", "Defense Post·Latin Times·Akahata·Reuters·중국 외교부", ["핵추진 잠수함은 '검토' 단계", "결론은 FY2027 안에"])
    d.rectangle([40, 300, W - 40, 1450], fill="#0a2236", outline=LINE, width=3)
    for k in range(1, 8): d.line([40, 300 + k * 144, W - 40, 300 + k * 144], fill="#0f2c46"); d.line([40 + k * 125, 300, 40 + k * 125, 1450], fill="#0f2c46")
    sub_nuke(d, 120, 360, 1.3, "#6f8399")
    d.text((80, 520), "핵추진 잠수함: 도입 '검토'만 명기", font=ft(FB, 34), fill=YEL)
    d.text((80, 570), "결정은 FY2027 내(확정 아님)", font=ft(FR, 28), fill=WH)
    # 작전 범위 지도
    P = lambda pts: [(70 + x * 940, 640 + y * 450) for x, y in pts]
    d.polygon(P([(0, .05), (.42, 0), (.5, .3), (.44, .7), (.3, 1), (0, 1)]), fill="#24415f", outline="#3b5f86")
    d.polygon(P([(.5, .1), (.6, .08), (.64, .25), (.55, .3)]), fill="#3a3550", outline="#6a5f8a")
    d.polygon(P([(.55, .32), (.64, .3), (.65, .5), (.57, .55)]), fill="#1f5a50", outline="#3fa08f")
    d.polygon(P([(.8, .1), (.9, .28), (.86, .5), (.77, .72), (.72, .74), (.79, .5), (.8, .3)]), fill="#7a1f1f", outline="#e05050")
    d.text((140, 800), "中", font=ft(FB, 44), fill="#7fb2e5"); d.text((590, 700), "北", font=ft(FB, 36), fill="#b9a8e8"); d.text((600, 860), "韓", font=ft(FB, 36), fill="#6fe0c8"); d.text((800, 840), "日", font=ft(FB, 44), fill="#ff7b7b")
    d.ellipse([650, 740, 1010, 1090], outline="#ff7b7b", width=4); d.text((720, 1050), "현 작전권(개념도)", font=ft(FR, 22), fill="#ff9a9a")
    d.rectangle([60, 1110, W - 60, 1440], fill="#06101d", outline=LINE, width=2)
    d.text((80, 1120), "미국·협의 현황", font=ft(FB, 30), fill=YEL)
    d.text((80, 1165), "미 의회·트럼프-일본 핵잠 협의: 확인된 보도·공식 발표 없음 → '가능성' 표기 보류", font=ft(FR, 23), fill="#ff9a9a")
    d.text((80, 1210), "작전 범위 변화: '장기 분쟁 수행(지속 전투 능력)' 방향 명시", font=ft(FB, 26), fill=WH)
    d.text((80, 1255), "· 지속 전투 능력·신형 잠수함(VLS)은 중국 외교부·Latin Times 기준", font=ft(FR, 22), fill=SUB)
    d.text((80, 1295), "군함·조기경보기 증강 수량: 공식 세부 미공개(Military Watch) → 미표기", font=ft(FR, 22), fill=SUB)
    d.text((80, 1340), "※ 지도는 개념도, 실제 작전 반경 수치 아님", font=ft(FR, 22), fill="#5d7088"); return im
def pip(d, box, col, tag, l1, l2, l3, cj="C:/Windows/Fonts/msyhbd.ttc"):
    x0, y0, x1, y1 = box
    d.rectangle(box, fill="#050b14", outline=col, width=3)
    d.rectangle([x0, y0 - 26, x0 + 190, y0], fill=col); d.text((x0 + 8, y0 - 25), tag, font=ft(FB, 17), fill="#000")
    CJ = cj; d.text((x0 + 10, y0 + 8), l1, font=ft(CJ, 17), fill=col); d.text((x0 + 10, y0 + 36), l2, font=ft(CJ, 22), fill=WH)
    d.text((x0 + 10, y1 - 28), l3, font=ft(FR, 16), fill=SUB)
# ===== 컷5 =====
def c5():
    im, d = frame(5, "REACTION", "중·북 반발 — 공식 발언", "중국 외교부(12.18)·Reuters/The Star(KCNA, 12.18)", ["중국 \"중대한 도전\"", "북한 \"전쟁국가\""])
    d.rectangle([40, 300, W - 40, 1450], fill="#0c1d33", outline=LINE, width=3)
    d.rectangle([70, 330, W - 70, 840], fill="#1a0b0b", outline="#e05050", width=4)
    d.text((95, 345), "中 외교부 대변인 논평 · 2026.12.18", font=ft(FB, 30), fill="#ff7b7b")
    d.text((95, 395), "\"A grave challenge to the postwar international order,\n and a serious threat to regional peace and stability.\"", font=ft(FB, 31), fill=WH, spacing=10)
    d.text((95, 520), "\"…a flagrant violation of Japan's commitment to the\n exclusively defense-oriented policy.\"", font=ft(FR, 28), fill=WH, spacing=8)
    d.text((95, 640), "→ 국문: '전후 국제질서에 대한 중대한 도전, 지역 평화·안정에\n   대한 심각한 위협' · 일본 측에 엄중 항의(serious protests) 제기", font=ft(FR, 26), fill=SUB, spacing=8)
    d.text((95, 770), "출처: mfa.gov.cn 12.18 논평\n(Revised Three Security Documents)", font=ft(FR, 21), fill="#5d7088")
    pip(d, (700, 748, 1010, 835), "#ff7b7b", "PIP·정지 헤드라인 카드", "外交部例行记者会 2026.12.21", "\"日本防卫费已连续14年增长\"", "mfa.gov.cn · 대변인 郭嘉昆")
    d.rectangle([70, 870, W - 70, 1330], fill="#12102a", outline="#b9a8e8", width=4)
    d.text((95, 885), "北 KCNA 논평 · 보도 2026.12.18 (Reuters)", font=ft(FB, 30), fill="#b9a8e8")
    d.text((95, 935), "\"Today it has emerged as a war state and aggressor state\n in name and reality…\"", font=ft(FB, 31), fill=WH, spacing=10)
    d.text((95, 1050), "\"The more preemptive attacks Japan deploys, the more areas\n of Japan will be put on a target list.\"", font=ft(FR, 27), fill=WH, spacing=8)
    d.text((95, 1160), "핵잠 추진을 '교활하고 음모적인 방식'(crafty and conspiratorial way)이라 비난", font=ft(FR, 24), fill=SUB)
    d.text((95, 1280), "출처: The Star(Reuters) · SCMP", font=ft(FR, 21), fill="#5d7088")
    pip(d, (700, 1222, 1010, 1320), "#b9a8e8", "PIP·정지 성명 카드", "北 외무성 KCNA 문답 2026.12.23", "\"일본 열도 전체가 표적\"", "Korea Times·Herald 보도 인용", FB)
    d.rectangle([70, 1355, W - 70, 1430], fill="#06101d", outline=LINE, width=2)
    d.text((90, 1370), "시진핑 직접 발언: 이번 사안 공식 확인 없음 → 사용하지 않음", font=ft(FR, 24), fill="#ff9a9a"); return im
# ===== 컷6 =====
def c6():
    im, d = frame(6, "KOREA", "한국의 입장과 대응", "연합뉴스(국방부·외교부 12.18)", ["갈등은 관리하고, 독도는 단호하게", "숫자와 결론을 지켜봅니다"])
    d.rectangle([40, 300, W - 40, 1450], fill="#0c1d33", outline=LINE, width=3)
    card(d, (70, 330, W - 70, 640), "국방부 · 2026.12.18", "\"일본의 방위·안보정책이 평화헌법의 정신을 견지하면서\n 역내 평화와 안정에 기여하는 방향으로 이루어지는 것이\n 바람직하다\"\n주한 일본 방위주재관 초치 · 독도 영유권 주장 강력 항의", "#6fe0c8", 30, 25)
    card(d, (70, 670, W - 70, 900), "외교부 · 2026.12.18", "역내 평화·안정에 기여하는 방향이어야 한다는 입장\n독도 영유권 주장 포함에 일본 측 공사 초치·항의", "#6fe0c8", 30, 25)
    d.text((70, 940), "우리의 대응 방향 (시안 제안 · 공식 입장 아님)", font=ft(FB, 32), fill=YEL)
    for i, t in enumerate(["① 핵잠 결론(FY2027) · GDP 3% 목표(FY2031) 모니터링", "② 한·미·일 채널로 투명성 요구, 독도는 별도 단호 대응", "③ 중·북과 긴장 확산 막는 갈등 관리 외교"]):
        d.rectangle([70, 1000 + i * 82, W - 70, 1070 + i * 82], fill="#06101d", outline=LINE, width=2); d.text((90, 1014 + i * 82), t, font=ft(FB, 27), fill=WH)
    d.rectangle([70, 1270, W - 70, 1430], fill="#06101d", outline=YEL, width=3); ctext(d, W / 2, 1300, "일본의 5년 66.3조 엔,\n우리는 '관리'로 답합니다", ft(FB, 48), YEL); return im

ims = [f() for f in (c1, c2, c3, c4, c5, c6)]
for i, im in enumerate(ims, 1): im.save(D / f"pd_cut{i:02d}.png")
# 시트: 3x2 + 하단 출처 URL 목록
cw, ch = 540, 960
urls = ["F01 66.3조·+54%: NHK, Defense Post, Maritime Executive", "F06/계약·재정투융자: Janes, ctol(Reuters), Korea Times", "핵잠·VLS 잠수함: Defense Post, Latin Times, Akahata(2026-12-19)",
        "중국 외교부 12.18 논평 / SCMP / Anadolu", "북한 KCNA(Reuters): The Star / SCMP", "한국 국방부·외교부: 연합뉴스(koreancenter)",
        "30년물 4.235%(10월): Reuters/Zawya, The Standard", "국채비 36.6조: nippon.com(지지), 교도, 한경", "다카이치 초상: Wikimedia Commons, CC BY 4.0 (Cabinet Public Affairs Office)"]
keys = ["NHK|DP|ME", "JANES|CTOL|KT", "DP|LT", "MFA_CN|SCMP_CN|MFA_CN1221", "STAR_NK|SCMP_NK|KT_NK1223|KH_NK", "YNA_MND|YNA_MOFA", "RTR30|STD30", "JGB36", "PORTRAIT"]
lines = []
for t, k in zip(urls, keys):
    lines.append(("▶ " + t, False))
    for kk in k.split("|"):
        if kk in SRC: lines.append(("   " + SRC[kk], True))
sheet = Image.new("RGB", (540 * 3 + 40, 70 + 970 * 2 + 40 + len(lines) * 26 + 30), "#000"); sd = ImageDraw.Draw(sheet)
sd.text((10, 14), "12/25 일본 국방비 66.3조 엔(+54%) — PD 6컷 콘티 시안 v2 (렌더·발행 전)", font=ft(FB, 30), fill=WH)
for i, im in enumerate(ims): sheet.paste(im.resize((cw, ch), Image.LANCZOS), (10 + (i % 3) * 550, 70 + (i // 3) * 970))
y = 70 + 970 * 2 + 20; sd.text((10, y), "출처 URL 목록 (2출처 검증분만 사용 · 미검증·가짜 직함 없음)", font=ft(FB, 24), fill=YEL); y += 40
for t, u in lines: sd.text((10, y), t, font=ft(FR, 19), fill=("#8ab4f8" if u else WH)); y += 26
sheet.save(D / "sheet_pd_v2.jpg", quality=90); sheet.save(D / "sian_20261225_jp_defense_sheet_v2.jpg", quality=90)
# 팩트 게이트 기록
vf = json.loads((D / "verified_facts.json").read_text(encoding="utf-8")); vf["v2_pd"] = {
 "added": {"계약 규모 약 70조 엔": ["JANES", "CTOL"], "재정투융자 2~3조 엔": ["JANES", "CTOL"], "장거리 미사일·드론·AI 확대": ["KT", "CTOL", "LT"], "다카이치 직함: 일본 총리(2025.10~)": ["KT", "MFA_CN"],
   "중국 외교부 12.18 논평 원문": ["MFA_CN", "SCMP_CN"], "북한 KCNA 논평 12.18": ["STAR_NK", "SCMP_NK"], "한국 국방부 12.18 입장": ["YNA_MND"], "한국 외교부 입장": ["YNA_MOFA"]},
 "dropped": {"미 의회·트럼프-일본 핵잠 협의": "검색에서 12월 시점 보도·공식 발표 미확인 → 가능성 표기 보류", "시진핑 발언": "이번 사안 공식 발언 미확인 → 미사용", "군함·조기경보기 수량": "세부 미공개(단일 출처) → 미사용",
   "재원(법인세 등)": "단일 출처 → 미사용", "30년물 4.1~4.2%대(12월)": "2출처 미확인 → 10월 4.235%로 대체", "계약 지급 33.2조 엔 2031 이후": "단일 출처(ctol) → 미사용"},
 "sources": {k: v for k, v in SRC.items()}}
(D / "verified_facts.json").write_text(json.dumps(vf, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok")
