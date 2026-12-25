"""12/25 일본 국방비 시안 v2 — CNN(StoryGenNews) 고밀도 6컷. 렌더·발행 아님(시안 전용)."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

D = Path(__file__).parent
S = lambda n, u: {"name": n, "url": u}
U = {
 "sipri": S("SIPRI 2026-04 군사비 보고", "https://www.sipri.org/media/press-release/2026/global-military-expenditure-rises-2025"),
 "defnews": S("Defense News 2026-04-27", "https://www.defensenews.com/global/2026/04/27/global-military-spending-surges-and-reaches-record-high/"),
 "asiae": S("아시아경제(영문) SIPRI 한국", "https://www.asiae.co.kr/en/article/2026042710533180989"),
 "std30": S("The Standard HK(로이터) 30년물 최고", "https://www.thestandard.com.hk/finance/article/344586/"),
 "zawya30": S("Zawya(로이터) 30년물 최고", "https://www.zawya.com/en/capital-markets/bonds/japan-30-year-bond-yield-rises-to-record-high-on-fiscal-stimulus-bets-mgcgtd4h"),
 "nippon36": S("nippon.com(지지) 국채비 36조 엔", "https://www.nippon.com/en/news/yjj2026082500936/japan-eyes-record-36-t-yen-for-debt-servicing-costs.html"),
 "std36": S("The Standard HK(교도) 국채비 사상 최대", "https://www.thestandard.com.hk/finance/article/340884/"),
 "hk36": S("한국경제 국채비 36조엔", "https://www.hankyung.com/article/202608236929i"),
}
vf = json.loads((D / "verified_facts.json").read_text(encoding="utf-8"))
vf["facts"] = [f for f in vf["facts"] if int(f["id"][1:]) <= 13]  # 멱등
def F(i, claim, value, unit, kind, srcs, **kw):
    d = {"id": i, "claim": claim, "value": value, "unit": unit, "kind": kind,
         "sources": [U[s] for s in srcs], "cross_ok": True,
         "status": "verified_derived" if kind == "computed" else "verified"}
    d.update(kw); return d
vf["facts"] += [
 F("F14", "SIPRI 2025년 군사비 — 중국(추정)", 336, "십억 달러", "official", ["sipri", "defnews"], note="2025 역년 실적, SIPRI 기준"),
 F("F15", "SIPRI 2025년 군사비 — 일본(GDP 대비 1.4%, 1958년 이후 최고)", 62.2, "십억 달러", "official", ["sipri", "defnews"], note="계획 전 실적. 66.3조 엔 계획과 직접 비교 금지"),
 F("F16", "SIPRI 2025년 군사비 — 한국(GDP 대비 2.6%)", 47.8, "십억 달러", "official", ["sipri", "asiae"]),
 F("F17", "일본 30년물 국채금리 사상 최고(2026-10 초)", 4.235, "%", "official", ["std30", "zawya30"], note="12월 현재가 아님. '10월 기록'으로만 표기"),
 F("F18", "2027회계연도 국채비(요구 기준, 사상 최대) — 2026 당초 31.3조 엔 대비 약 +17%", 36.6, "조 엔", "official", ["nippon36", "std36", "hk36"], note="확정 아님, 예산 요구 단계"),
 F("F19", "일본 5년 연평균(직전 계획)", 8.6, "조 엔/년", "computed", [], formula="43/5", derived_from=["F02"]),
]
vf["dropped"].update({
 "증세·국채 발행 논쟁": "재원 구체안 미제시·1/5 미정은 단일 출처 → 수치·단정 없이 '이자 부담'(F18)로만 표현. 2출처 확보 시 추가",
 "30년물 4.1~4.2%대(12월)": "12월 시점 2출처 미확인. 확인된 건 10월 최고 4.235%(F17) → '10월 기록'으로 표기",
 "일본 이전 5개년 27.5조 엔(2019~23)": "43조와 집계 기준 상이(브루킹스·재팬 등 혼재) → 미사용",
 "중·한 자국통화 공식 예산(위안·원)": "2026 예산안 2출처 미확인 → SIPRI 달러 기준 3국 동일 연도로 대체"})
(D / "verified_facts.json").write_text(json.dumps(vf, ensure_ascii=False, indent=1), encoding="utf-8")

cuts = [
 dict(n=1, role="훅", head="日 5년 국방비 66.3조 엔", chip="BREAKING", src="NHK·Defense Post", kind="hook",
  sub=["일본이 5년 동안 쓸 국방비", "66조 3천억 엔입니다"],
  tts="일본이 앞으로 오 년 동안 쓸 국방비가 육십육조 삼천억 엔입니다. 사 년 전 계획은 사십삼조 엔이었습니다.", facts="F01·F02"),
 dict(n=2, role="역사 체감", head="1년 평균 8.6조 → 13.3조 엔", chip="ANALYSIS", src="계산: F01·F02", kind="hist",
  sub=["한 해 평균으로 바꾸면", "8.6조 엔에서 13.3조 엔"],
  tts="한 해 평균으로 바꾸면 팔조 육천억 엔에서 십삼조 삼천억 엔입니다. 오십사 퍼센트가 늘었습니다.", facts="F03·F05·F19"),
 dict(n=3, role="주변국", head="한·중·일 군사비 비교", chip="DATA", src="SIPRI 2025", kind="peers",
  sub=["같은 기준(SIPRI 2025년)", "중 3360억 · 일 622억 · 한 478억 달러"],
  tts="이웃과 견줘 볼까요. 스톡홀름 국제평화연구소 기준 이천이십오 년 군사비는 중국 삼천삼백육십억 달러, 일본 육백이십이억 달러, 한국 사백칠십팔억 달러입니다. 일본 수치는 이번 계획 이전 실적입니다.", facts="F14·F15·F16"),
 dict(n=4, role="전략 지도", head="핵잠 '검토'에 이웃 반응 갈려", chip="MAP", src="SCMP·The Star·외교부", kind="map",
  sub=["중국 엄중 항의 · 북한 '전쟁국가'", "한국 \"역내 평화에 기여해야\""],
  tts="지도로 보면 반응이 갈립니다. 일본은 원자력 추진 잠수함을 검토한다고 적었고, 중국은 엄중히 항의했습니다. 북한은 전쟁국가라고 불렀고, 한국은 역내 평화에 기여하는 방향이어야 한다고 밝혔습니다.", facts="F09·F11·F12·F13"),
 dict(n=5, role="재정 충격", head="30년물 4.235% 최고 · 국채비 36.6조", chip="MARKETS", src="로이터·지지·교도", kind="fiscal",
  sub=["30년물 금리는 10월 4.235%로 최고", "내년 국채 이자 36.6조 엔(요구 기준)"],
  tts="왜 지금 문제일까요. 일본 삼십 년물 금리는 시월에 사 점 이삼오 퍼센트로 사상 최고를 찍었습니다. 내년 국채 이자 비용은 예산 요구 기준 삼십육조 육천억 엔으로 사상 최대입니다.", facts="F17·F18"),
 dict(n=6, role="펀치·마무리", head="쓸 곳도, 갚을 이자도 사상 최대", chip="THE POINT", src="F01·F08·F09·F18", kind="punch",
  sub=["쓸 돈도, 갚을 이자도 커집니다", "핵잠 결론·GDP 3% 목표를 보세요"],
  tts="쓸 돈도, 갚을 이자도 사상 최대 수준입니다. 핵잠 결론과 이천삼십일 회계연도 국내총생산 삼 퍼센트 목표, 둘을 지켜보세요. 출처는 설명란, 정리는 고정댓글에 있습니다.", facts="F01·F18·F09·F08"),
]
(D / "script_6cuts_v2.json").write_text(json.dumps({"slug": "econ_jp_defense_20261225", "version": "v2", "cuts": [
 {"cut": c["n"], "role": c["role"], "subtitle_text": c["sub"], "tts_text": c["tts"], "facts": c["facts"]} for c in cuts],
 "uncertain": ["증세·국채 발행 논쟁: 2출처 미확보로 단정 표현 제외", "30년물 12월 현재가 미확인(10월 최고만 사용)", "SIPRI 일본 62.2십억 달러는 계획 이전 실적 — 66.3조 엔과 직접 비교 금지"]},
 ensure_ascii=False, indent=1), encoding="utf-8")

# ---------------- 그래픽 (1080x1920 캔버스, 시트에서 1/2 축소) ----------------
W, H = 1080, 1920
FB, FR = "C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/malgun.ttf"
ft = lambda p, s: ImageFont.truetype(p, s)
RED, NAVY, NAVY2, WH, SUB, YEL, BLUE, LINE = "#CC0000", "#0A1A2F", "#13263f", "#FFFFFF", "#9fb0c3", "#ffd54a", "#5b9bd5", "#243a57"
TICKER = "  ●  日 5년 국방비 66.3조 엔(+54%)  ●  핵잠 '검토' 단계, 결론은 FY2027  ●  30년물 10월 4.235% 최고  ●  국채비 36.6조 엔(요구 기준)  ●  투자 권유 아님  "

def tw(d, t, f): return d.textlength(t, font=f)
def ctext(d, cx, y, t, f, fill):
    for i, ln in enumerate(t.split("\n")):
        d.text((cx - tw(d, ln, f) / 2, y + i * (f.size + 6)), ln, font=f, fill=fill)

def frame(c):
    im = Image.new("RGB", (W, H), NAVY); d = ImageDraw.Draw(im)
    for x in range(0, W, 60): d.line([x, 0, x, H], fill="#0d2038")
    for y in range(0, H, 60): d.line([0, y, W, y], fill="#0d2038")
    # 상단 BREAKING 배너
    d.rectangle([0, 60, W, 150], fill=RED)
    d.rectangle([0, 60, 250, 150], fill="#8f0000"); d.text((22, 80), c["chip"], font=ft(FB, 40), fill=WH)
    d.text((270, 82), "숫자로 읽는 세상 · StoryGenNews", font=ft(FB, 36), fill=WH)
    d.rectangle([W - 470, 246, W - 24, 292], fill="#06101d", outline=SUB, width=2)   # 우상단 출처 배지
    d.ellipse([W - 458, 260, W - 436, 278], fill=RED); d.text((W - 426, 252), "LIVE", font=ft(FB, 28), fill=WH)
    d.text((W - 340, 256), "출처 " + c["src"], font=ft(FR, 22), fill=SUB)
    d.text((40, 166), c["head"], font=ft(FB, 52 if len(c["head"])<22 else 46), fill=WH)
    d.text((40, 252), f"2026.12.25 · CUT {c['n']}/6 · {c['role']}", font=ft(FR, 26), fill=SUB)
    # 하단: 자막 바 + 티커
    d.rectangle([0, 1480, W, 1640], fill=RED)
    for i, l in enumerate(c["sub"]): ctext(d, W / 2, 1494 + i * 66, l, ft(FB, 50 if len(l) < 20 else 44), WH)
    d.rectangle([0, 1760, W, 1830], fill="#06101d")
    d.rectangle([0, 1760, 150, 1830], fill=YEL); d.text((18, 1773), "속보", font=ft(FB, 40), fill="#000")
    d.text((160, 1778), TICKER[:62], font=ft(FR, 28), fill=SUB)
    d.text((40, 1860), "※ 출처·산식은 설명란 · 검증 통과 수치만 사용 · 시안(렌더 전)", font=ft(FR, 24), fill="#5d7088")
    return im, d

BOX = (40, 300, W - 40, 1450)   # 그래픽 영역
def panel(d):
    d.rectangle(BOX, fill="#0c1d33", outline=LINE, width=3)

def bars(d, items, x0, y0, w, h, vmax, unit_fmt, label_font=26, hl=None, gap=40):
    n = len(items); bw = (w - gap * (n + 1)) // n
    for i, (lab, v, col) in enumerate(items):
        x = x0 + gap + i * (bw + gap); bh = int(h * v / vmax)
        d.rectangle([x, y0 + h - bh, x + bw, y0 + h], fill=col)
        ctext(d, x + bw / 2, y0 + h - bh - 50, unit_fmt(v), ft(FB, 40), WH)
        ctext(d, x + bw / 2, y0 + h + 12, lab, ft(FR, label_font), SUB)

def mapfig(d, bx, by, bw, bh, pins=True):
    P = lambda pts: [(bx + x * bw, by + y * bh) for x, y in pts]
    d.rectangle([bx, by, bx + bw, by + bh], fill="#0a2236", outline=LINE, width=2)
    for k in range(1, 6): d.line([bx, by + bh * k / 6, bx + bw, by + bh * k / 6], fill="#0f2c46"); d.line([bx + bw * k / 6, by, bx + bw * k / 6, by + bh], fill="#0f2c46")
    d.polygon(P([(0, .05), (.5, 0), (.58, .22), (.5, .42), (.46, .68), (.3, 1), (0, 1)]), fill="#24415f", outline="#3b5f86")   # 중국
    d.polygon(P([(.55, .20), (.68, .17), (.72, .30), (.62, .36)]), fill="#3a3550", outline="#6a5f8a")                       # 북
    d.polygon(P([(.60, .37), (.72, .34), (.72, .52), (.63, .56)]), fill="#1f5a50", outline="#3fa08f")                       # 한
    d.polygon(P([(.84, .16), (.93, .30), (.90, .52), (.80, .74), (.74, .76), (.82, .52), (.84, .34)]), fill="#7a1f1f", outline="#e05050")  # 일
    if pins:
        for (x, y, t, col) in [(.18, .40, "中", "#7fb2e5"), (.60, .24, "北", "#b9a8e8"), (.64, .47, "韓", "#6fe0c8"), (.88, .42, "日", "#ff7b7b")]:
            cx, cy = bx + x * bw, by + y * bh
            d.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=NAVY, outline=col, width=4); ctext(d, cx, cy - 20, t, ft(FB, 34), col)

def gauge(d, cx, cy, r, frac, col, label, sub, width=46):
    d.arc([cx - r, cy - r, cx + r, cy + r], 180, 360, fill=LINE, width=width)
    d.arc([cx - r, cy - r, cx + r, cy + r], 180, 180 + 180 * frac, fill=col, width=width)
    ctext(d, cx, cy - 90, label, ft(FB, 70), WH); ctext(d, cx, cy - 8, sub, ft(FR, 26), SUB)

def draw(c):
    im, d = frame(c); panel(d); k = c["kind"]; x0, y0, x1, y1 = BOX
    if k == "hook":
        d.text((70, 330), "5개년 방위력 정비 총액(조 엔)", font=ft(FB, 34), fill=YEL)
        bars(d, [("직전 계획\nFY2023~27", 43, "#5b7794"), ("이번 계획\nFY2027~31", 66.3, RED)], x0 + 20, 470, 640, 560, 70, lambda v: f"{v:g}조")
        d.ellipse([430, 520, 640, 730], fill=YEL); ctext(d, 535, 565, "+54%", ft(FB, 66), "#000"); ctext(d, 535, 650, "+23.3조", ft(FB, 32), "#000")
        mapfig(d, 720, 380, 300, 330, pins=False); ctext(d, 870, 725, "동아시아 전략 지도", ft(FR, 22), SUB)
        d.rectangle([720, 770, 1020, 1030], fill="#06101d", outline=LINE, width=2)
        d.text((738, 785), "ONE LINE", font=ft(FB, 26), fill=RED); d.text((738, 825), "4년 만에 계획\n개정, 1.5배", font=ft(FB, 38), fill=WH)
        d.text((738, 940), "개정 간격 2022.12→2026.12", font=ft(FR, 20), fill=SUB)
        d.rectangle([70, 1130, W - 70, 1420], fill="#06101d", outline=LINE, width=2)
        d.text((100, 1150), "참고 · 안보 관련 경비 포함 약 90조 엔 (66.3조는 그 일부 · 합산 금지)", font=ft(FB, 30), fill=YEL)
        d.rectangle([100, 1230, W - 100, 1290], fill=LINE); d.rectangle([100, 1230, 100 + int((W - 200) * 66.3 / 90), 1290], fill=RED)
        d.text((120, 1238), "방위력 정비 66.3조", font=ft(FB, 32), fill=WH); d.text((W - 380, 1238), "관련 경비 약 90조", font=ft(FR, 30), fill=SUB)
        d.text((100, 1330), "달러 환산 약 4,100억 달러(언론 환산)", font=ft(FR, 28), fill=SUB)
    elif k == "hist":
        d.text((70, 330), "5년 총액 → 1년 평균(조 엔)", font=ft(FB, 34), fill=YEL)
        bars(d, [("직전 연평균", 8.6, "#5b7794"), ("이번 연평균", 13.26, RED)], x0 + 10, 520, 520, 420, 14, lambda v: f"{v:.1f}조")
        d.rectangle([600, 420, 1020, 940], fill="#06101d", outline=LINE, width=2)
        for i, (a, b, col) in enumerate([("5년 총액", "43조 → 66.3조", WH), ("증가액", "+23.3조 엔", YEL), ("증가율", "+54%", "#ff6b6b"), ("1년 평균", "+4.7조 엔/년", WH)]):
            d.text((625, 440 + i * 120), a, font=ft(FR, 26), fill=SUB); d.text((625, 474 + i * 120), b, font=ft(FB, 40), fill=col)
        gauge(d, 330, 1250, 190, 0.54, RED, "+54%", "직전 계획 대비 증가율", 44)
        d.text((620, 1090), "이전 vs 이번 5개년", font=ft(FB, 30), fill=YEL)
        d.rectangle([620, 1150, 1000, 1190], fill="#5b7794"); d.text((630, 1154), "FY2023~27  43조", font=ft(FR, 26), fill=WH)
        d.rectangle([620, 1215, 620 + int(380 * 66.3 / 66.3), 1255], fill=RED); d.text((630, 1219), "FY2027~31  66.3조", font=ft(FB, 26), fill=WH)
        d.text((620, 1300), "※ 2019~23 계획(27.5조)은 집계\n   기준이 달라 비교에서 제외", font=ft(FR, 22), fill="#5d7088")
    elif k == "peers":
        d.text((70, 330), "2025년 군사비 · SIPRI 동일 기준(십억 달러)", font=ft(FB, 34), fill=YEL)
        bars(d, [("중국(추정)", 336, "#d9534f"), ("일본", 62.2, "#e0a030"), ("한국", 47.8, "#4aa3df")], x0 + 10, 470, 1000, 520, 360, lambda v: f"{v:g}")
        for (lab, a) in [("GDP 대비", "")]: pass
        d.rectangle([70, 1100, W - 70, 1420], fill="#06101d", outline=LINE, width=2)
        d.text((100, 1115), "GDP 대비 비중", font=ft(FB, 30), fill=YEL)
        d.text((100, 1170), "일본 1.4%  (1958년 이후 최고)", font=ft(FB, 36), fill=WH)
        d.text((100, 1230), "한국 2.6%", font=ft(FB, 36), fill=WH)
        d.text((100, 1300), "중국: GDP 비중 표기 없음(미사용)", font=ft(FR, 26), fill=SUB)
        d.text((100, 1350), "※ 일본 62.2은 2025 실적. 66.3조 엔 계획과 직접 비교 금지", font=ft(FR, 24), fill="#ff9a9a")
    elif k == "map":
        mapfig(d, 70, 340, 940, 760)
        for (x, y, w, h, t, col) in [(80, 1120, 300, 310, "中 외교부", "#7fb2e5"), (390, 1120, 300, 310, "北 '전쟁국가'", "#b9a8e8"), (700, 1120, 310, 310, "韓 외교부", "#6fe0c8")]:
            d.rectangle([x, y, x + w, y + h], fill="#06101d", outline=col, width=3); d.text((x + 16, y + 14), t, font=ft(FB, 30), fill=col)
        d.text((96, 1175), "강력 반대·\n엄중 항의,\n국방부\n'신군국주의'", font=ft(FR, 27), fill=WH)
        d.text((406, 1175), "핵잠 검토를\n'위험한 전쟁\n도박'으로 비난", font=ft(FR, 27), fill=WH)
        d.text((716, 1175), "\"역내 평화·\n안정에 기여\n하는 방향\"\n독도 주장 항의", font=ft(FR, 27), fill=WH)
        d.rectangle([640, 360, 990, 470], fill="#7a1f1f", outline="#e05050", width=3)
        d.text((656, 372), "日: 원자력 추진 잠수함\n'검토' · 결론 FY2027", font=ft(FB, 28), fill=WH)
        d.line([640, 440, 520, 520], fill="#ff7b7b", width=5); d.line([640, 440, 600, 700], fill="#ff7b7b", width=5)
    elif k == "fiscal":
        d.text((70, 330), "금리 · 이자 부담", font=ft(FB, 34), fill=YEL)
        gauge(d, 300, 640, 230, 4.235 / 5, RED, "4.235%", "30년물 사상 최고(2026.10)", 52)
        d.text((60, 670), "0%", font=ft(FR, 24), fill=SUB); d.text((520, 670), "5%", font=ft(FR, 24), fill=SUB)
        d.rectangle([600, 360, 1020, 700], fill="#06101d", outline=LINE, width=2)
        d.text((625, 375), "BREAKING MARKETS", font=ft(FB, 26), fill=RED)
        d.text((625, 420), "배경: 다카이치\n재정 확대 우려\n(로이터 보도)\n※ 10월 기록 기준", font=ft(FR, 28), fill=WH)
        d.text((70, 760), "국채비(원리금 상환) · 조 엔", font=ft(FB, 32), fill=YEL)
        bars(d, [("2026 당초", 31.3, "#5b7794"), ("2027 요구", 36.6, RED)], x0 + 10, 860, 620, 450, 40, lambda v: f"{v:g}조")
        d.ellipse([430, 900, 620, 1090], fill=YEL); ctext(d, 525, 950, "약 +17%", ft(FB, 40), "#000"); ctext(d, 525, 1005, "5.3조↑", ft(FB, 32), "#000")
        d.rectangle([680, 860, 1010, 1330], fill="#06101d", outline=LINE, width=2)
        d.text((700, 880), "왜 지금\n문제인가", font=ft(FB, 44), fill=YEL)
        d.text((700, 1010), "방위비는 늘고,\n이자 비용도\n사상 최대\n(요구 기준)", font=ft(FB, 34), fill=WH)
        d.text((70, 1370), "※ 국채비는 예산 요구 단계 수치(확정 아님)", font=ft(FR, 24), fill="#5d7088")
    else:  # punch
        d.text((70, 330), "정리 · 지켜볼 두 가지", font=ft(FB, 34), fill=YEL)
        gauge(d, 300, 760, 210, 0.54, RED, "+54%", "방위비 5개년 증가", 46)
        gauge(d, 780, 760, 210, 0.17 * 2, "#ffb020", "+17%", "내년 국채비(요구)", 46)
        d.rectangle([70, 830, W - 70, 1010], fill="#06101d", outline=YEL, width=3)
        ctext(d, W / 2, 855, "쓸 돈도, 갚을 이자도 사상 최대", ft(FB, 52), YEL)
        ctext(d, W / 2, 935, "※ 두 증가율은 기간·기준이 달라 직접 비교 아님", ft(FR, 24), SUB)
        for i, (t1, t2) in enumerate([("① 핵잠 결론", "FY2027 내 · 아직 '검토'"), ("② GDP 3% 목표", "FY2031 안보 관련 경비 · 약")]):
            y = 1060 + i * 170
            d.rectangle([70, y, W - 70, y + 140], fill=NAVY2, outline=LINE, width=2); d.text((100, y + 14), t1, font=ft(FB, 44), fill=WH); d.text((100, y + 80), t2, font=ft(FR, 30), fill=SUB)
    return im

ims = [draw(c) for c in cuts]
for c, im in zip(cuts, ims): im.save(D / f"cut{c['n']:02d}_v2.png")
sheet = Image.new("RGB", (540 * 3 + 40, 960 * 2 + 30 + 70), "#000"); sd = ImageDraw.Draw(sheet)
sd.text((10, 14), "12/25 일본 국방비 66.3조 엔(+54%) — StoryGenNews CNN 고밀도 시안 v2 (렌더·발행 전)", font=ft(FB, 30), fill=WH)
for i, im in enumerate(ims): sheet.paste(im.resize((540, 960), Image.LANCZOS), (10 + (i % 3) * 550, 70 + (i // 3) * 970))
sheet.save(D / "sheet_v2.jpg", quality=90)
sheet.save(D / "sian_20261225_jp_defense_sheet_v2.jpg", quality=90)
print("ok")
