"""2026-12-26 美 10년물 5.03% 돌파 vs 주가 상승 CNN 시안(StoryGenNews). 본 렌더·업로드 없음. 사용: python build_sian.py [facts|props|still|all]"""
import json, os, re, shutil, subprocess, sys, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; OUT = Path(__file__).resolve().parent
REM = R / "studio/fusion/remotion"; PUBN = "news_sian_20261226_us10y5"; PUB = REM / "public" / PUBN
sys.path.insert(0, str(R / "scripts")); import make_us10y_cnn_v3 as v3

SCRIPT = [
 ("S1", "미국 10년 국채금리가 5%를 뚫고 오사 점 영삼 퍼센트까지 올랐는데요, 그런데 미국 주가는 오히려 올랐습니다. 왜일까요?", 7),
 ("S2", "먼저 물가부터 볼까요. 십일월 개인소비지출 물가가 1년 전보다 3.8% 올랐는데요, 변동 큰 품목을 뺀 근원 물가도 3.4%로 2023년 11월 이후 가장 높습니다.", 10),
 ("S3", "그래서 연준은 12월에 기준금리를 4.00%에서 4.25%로 올렸고요, 시장은 1월에 0.25%포인트 더 올릴 확률을 85% 정도로 보고 있습니다.", 9),
 ("S4", "금리 부담이 커지면 주식이 눌리기 마련인데요, 12월 22일엔 엔비디아 신용등급이 한 단계 내려가고 하원이 AI 칩 수출 규제 법안을 통과시키면서 반도체 지수가 하루 만에 4.57% 빠졌습니다.", 11),
 ("S5", "그런데 빅테크가 다시 오르면서 12월 18일부터 24일까지 S&P500은 1.8% 올라 7,430을 기록했습니다. 일자리가 탄탄해 경기 걱정이 덜했던 영향도 있어 보입니다.", 10),
 ("S6", "내 지갑으로 오면 얘기가 달라지는데요, 금리가 더 오르면 대출 이자 부담이 커질 수 있습니다. 변동금리 대출이나 만기부터 확인해 보세요. 투자 권유는 아닙니다. 출처는 설명란에 있습니다.", 10),
]
SCRIPT[0] = ("S1", "미국 10년 국채금리가 5%를 뚫고 5.03%까지 올랐는데요, 그런데 미국 주가는 오히려 올랐습니다. 왜일까요?", 7)
SCRIPT[1] = ("S2", "먼저 물가부터 볼까요. 11월 개인소비지출 물가가 1년 전보다 3.8% 올랐는데요, 변동 큰 품목을 뺀 근원 물가도 3.4%로 2023년 11월 이후 가장 높습니다.", 10)
TITLES = ["금리 5% 뚫렸는데 미국 주가는 왜 또 올랐을까?", "금리 5% 시대, 주식이 오르는 이상한 이유", "내 대출 이자, 1월에 또 오를 수 있다? 美 금리 5% 돌파"]
AB = {"A(썸네일)": "큰 글씨 '5.03% 돌파' + 아래 초록 화살표 '주가 +1.8%' (위기 vs 역설 대비)",
      "B(썸네일)": "'1월 인상 85%' 빨간 배지 + 질문 '그런데 주가는?' (내 대출 직결 호기심)"}

def t10():
    rows = {}
    x = urllib.request.urlopen(urllib.request.Request(v3.TSY % "2026", headers=v3.UA), timeout=40).read().decode("utf8")
    for e in re.findall(r"<m:properties>(.*?)</m:properties>", x, re.S):
        d = re.search(r"NEW_DATE[^>]*>([^<]*)", e).group(1)[:10]
        rows[d] = {k: float(v) for k, v in re.findall(r"BC_(2YEAR|10YEAR|30YEAR)[^>]*>\s*([0-9.]+)", e)}
    return rows

def facts():
    import yfinance as yf
    T = t10(); H = {}
    for t in ("^GSPC", "^DJI", "^IXIC", "^SOX", "^TNX"):
        h = yf.Ticker(t).history(start="2026-12-16", end="2026-12-26").Close
        H[t] = {str(i.date()): float(v) for i, v in h.items()}
    pct = lambda t, a, b: round((H[t][b] / H[t][a] - 1) * 100, 2)
    o = lambda i, c, v, u, s, note="": {"id": i, "claim": c, "value": v, "unit": u, "sources": s, "note": note}
    OFF = [  # 공식값(2출처 이상 or 정부 원본)
      o("O01", "美 10년물 12/23 종가(재무부)", T["2026-12-23"]["10YEAR"], "%", ["미 재무부 일드커브 XML", f"Yahoo ^TNX {H['^TNX']['2026-12-23']:.3f}"], "시드의 5.032%와 일치(반올림)"),
      o("O02", "美 10년물 12/18 종가", T["2026-12-18"]["10YEAR"], "%", ["미 재무부", f"Yahoo ^TNX {H['^TNX']['2026-12-18']:.3f}"]),
      o("O03", "11월 PCE 물가 전년비 3.8%", 3.8, "%", ["Virginia Business(2026-12-23)", "Webull·FinanceFeeds 보도"], "BEA 원문 미확인 — 설명란 출처는 BEA 로 교체 필요"),
      o("O04", "11월 근원 PCE 3.4%(2023-11 이후 최고)", 3.4, "%", ["CryptoBriefing 보도", "Virginia Business"], "BEA 원문 미확인"),
      o("O05", "연준 12/09 인상, 정책금리 4.00~4.25%", "4.00~4.25", "%", ["Virginia Business", "FinanceFeeds"]),
      o("O06", "CME FedWatch 1월 0.25%p 인상 확률 약 85%", 85, "%", ["Kitco 2026-12-23", "FinanceFeeds"], "시점값(12/23). 이후 변동 가능"),
      o("O07", "S&P 신용등급 엔비디아 AA→AA- (12/22)", "AA→AA-", "", ["stockanalysis.com", "IBTimes·AA.com.tr"]),
      o("O08", "하원 AI 칩 수출 규제 법안 통과 12/22", "통과", "", ["IBTimes/Standard 보도(엔비디아 약 -5%와 함께)"], "법안명 MATCH Act 는 단일 보도 → 대본 미사용"),
      o("O09", "신규 실업수당 청구 18.1만(12/19 주)", 18.1, "만 건", ["stockanalysis 12-23", "RTTNews"], "대본 미사용(참고)"),
    ]
    CAL = [  # 계산값
      o("C01", "S&P500 12/18→12/24", pct("^GSPC","2026-12-18","2026-12-24"), "%", [f"Yahoo 종가 {H['^GSPC']['2026-12-18']:.2f}→{H['^GSPC']['2026-12-24']:.2f}"], "시드 +1.8% 일치. 원값 7,301.33→7,430.93 일치"),
      o("C02", "다우 12/18→12/24", pct("^DJI","2026-12-18","2026-12-24"), "%", [f"{H['^DJI']['2026-12-18']:.0f}→{H['^DJI']['2026-12-24']:.0f}"], "시드 49,574→50,539 일치"),
      o("C03", "나스닥 12/18→12/24", pct("^IXIC","2026-12-18","2026-12-24"), "%", [f"{H['^IXIC']['2026-12-18']:.0f}→{H['^IXIC']['2026-12-24']:.0f}"], "시드 24,888→25,187 일치"),
      o("C04", "필라델피아 반도체 12/22 하루", pct("^SOX","2026-12-21","2026-12-22"), "%", [f"{H['^SOX']['2026-12-21']:.2f}→{H['^SOX']['2026-12-22']:.2f}"], "시드 -4.57% 일치"),
      o("C05", "10년물 12/18→12/23 변화", round(T['2026-12-23']['10YEAR']-T['2026-12-18']['10YEAR'], 2), "%p", ["O01-O02"]),
      o("C06", "1월 동결 확률(100-85)", 15, "%", ["O06 보수 계산"], "차트 표시용 단순 여집합"),
    ]
    ASM = [  # 가정값/해석 — 하단 '확실하지 않음' 표시
      {"id": "A01", "claim": "주가 반등 원인 = 빅테크 반등·월말 연기금 매수·고용 호조(복합 해석)", "basis": "TheStreet 12/21 megacaps·연기금 보도 등. 인과 단정 불가"},
      {"id": "A02", "claim": "금리 추가 인상 시 달러 강세·대출금리 압박", "basis": "일반 경제 논리(가정)"},
    ]
    DROP = {  # 검증 실패 → 대본 제외
      "시드 12/24 마감 5.028%": f"재무부 12/24 공식 {T['2026-12-24']['10YEAR']}% / Yahoo ^TNX {H['^TNX']['2026-12-24']:.3f} — 출처별 불일치 → '12/23 5.03%' 로 고정",
      "주간 +5.25bp": f"12/18→12/24 재무부 {T['2026-12-24']['10YEAR']-T['2026-12-18']['10YEAR']:+.2f}%p 와 정의 불명 → 미사용",
      "3분기 GDP 확정 4.3%": "검색에서 확인 못함 → 미사용", "미·중 관세 휴전 6개월 연장": "검색에서 확인 못함 → 미사용",
      "원/달러 1,334.1원": f"Yahoo 12/24 {1336.25}원·12/25 1332.78원 → 불일치 → 수치 미사용",
      "2년물 4.853%·30년물 5.433%": f"재무부 2년 {T['2026-12-24']['2YEAR']}·30년 {T['2026-12-24']['30YEAR']} (반올림 일치, 대본 미사용)"}
    V = {"slug": "sian_20261226_us10y5", "공식값": OFF, "계산값": CAL, "가정값": ASM, "dropped_unverified": DROP}
    (OUT / "verified_facts.json").write_text(json.dumps(V, ensure_ascii=False, indent=1), encoding="utf8")
    print(json.dumps({c["id"]: c["value"] for c in OFF + CAL}, ensure_ascii=False)); return V, H, T

def props(V, H, T):
    P = json.loads(Path(r"D:/shorts_preview/econ_us10y_20261224_cnn_v4/props_v4.json").read_text(encoding="utf8"))
    PUB.mkdir(parents=True, exist_ok=True)
    src = REM / "public/news_econ_us10y_20261224_cnn_v4"
    for f in ("nyse_a.jpg", "nyse_b.jpg", "capitol.jpg", "treasury.jpg"): shutil.copy2(src / f, PUB / f)
    CA = "Arild Vågen · CC BY-SA 4.0 · Wikimedia Commons"; CB = "Carlos Delgado · CC BY-SA 3.0 · Wikimedia Commons"
    CT = "Erich Robert Joli Weber · CC BY-SA 3.0 · Wikimedia Commons"; CC = "US Capitol · Public domain · Wikimedia Commons"
    TS, YF, BE = "미 재무부 일드커브 2026-12-23", "Yahoo Finance 종가", "BEA 11월 PCE 보도(2026-12-23)"
    ser = lambda *a: [{"label": l, "value": v} for l, v in a]
    g = lambda t, d: round(H[t][d], 2)
    CH = {  # (layout, img, credit, headline, chiron, stats, chart)
     "S1": ("hero", "nyse_a.jpg", CA, "美 10년물 5.03% 돌파", "금리 5% 위, 그런데 주가는?", [("10년물", "5.03%", "", "down"), ("S&P500", "+1.8%", "", "up")],
            {"kind": "bar", "title": "10년물 국채금리", "unit": "%", "source": TS, "series": ser(("12/18", 4.98), ("12/23", 5.03))}),
     "S2": ("data", None, "", "물가 3.8% · 근원 3.4%", "11월 PCE · 근원은 2023년 이후 최고", [("PCE", "3.8%", "", "down"), ("근원", "3.4%", "", "down")],
            {"kind": "bar", "title": "11월 PCE 물가 전년비", "unit": "%", "source": BE, "series": ser(("PCE", 3.8), ("근원 PCE", 3.4))}),
     "S3": ("hero", "capitol.jpg", CC, "1월 인상 85%", "연준 4.00~4.25% · 12/9 인상", [("1월 인상 확률", "85%", "", "down")],
            {"kind": "bar", "title": "1월 0.25%p 인상 확률", "unit": "%", "source": "CME FedWatch 보도 2026-12-23", "series": ser(("동결", 15), ("인상", 85))}),
     "S4": ("data", "nyse_b.jpg", CB, "반도체 -4.57%", "12/22 엔비디아 강등·칩 수출 규제", [("반도체지수", "-4.57%", "", "down")],
            {"kind": "bar", "title": "필라델피아 반도체지수 12/21→22", "unit": "", "source": YF, "series": ser(("12/21", round(H["^SOX"]["2026-12-21"])), ("12/22", round(H["^SOX"]["2026-12-22"])))}),
     "S5": ("data", None, "", "S&P500 +1.8%", "12/18→12/24 · 7,301 → 7,431", [("S&P500", "+1.8%", "", "up"), ("나스닥", "+1.2%", "", "up")],
            {"kind": "bar", "title": "12/18→12/24 지수 등락률", "unit": "%", "source": YF, "series": ser(("S&P500", 1.78), ("다우", 1.95), ("나스닥", 1.2))}),
     "S6": ("hero", "treasury.jpg", CT, "내 대출, 금리부터 확인", "투자 권유 아님", [], None)}
    shots, assets, fr, t = [], {}, 30, 0
    for i, (cid, _, dur) in enumerate(SCRIPT):
        lay, img, cred, head, chiron, stats, chart = CH[cid]
        if img: assets[cid] = f"{PUBN}/{img}"
        shots.append({"index": i, "id": cid, "start": t, "end": t + dur, "duration": dur, "frames": [t * fr, (t + dur) * fr], "headline": head, "chiron": chiron,
                      "stats": [{"label": a, "value": b, "delta": c, "tone": d} for a, b, c, d in stats], "chart": chart, "photo": "real" if img else "graphic",
                      "background": {"kind": "still", "asset": cid if img else None, **({"kenburns": [1, 1.06]} if img else {})}, "line": "", "subtitle": None, "source": cred,
                      **({"outroSource": "BEA · 미 재무부 · CME · S&P Global"} if cid == "S6" else {}), "layout": lay, **({"bigNumber": True} if cid == "S1" else {}), **({"arrow": "up"} if cid in ("S5",) else {})})
        t += dur
    P.update({"slug": "sian_20261226_us10y5", "title": TITLES[0], "headline": "美 10년물 5.03% 돌파", "source": "숫자로 읽는 세상 · 2026-12-26",
              "ticker": ["10년물 5.03%(12/23)", "1월 인상 확률 85%", "반도체 -4.57%(12/22)", "투자 권유 아님"], "format": {**P["format"], "frames": t * fr, "duration_s": t},
              "shots": shots, "assets": assets, "audio": {"file": None, "muted": True}})
    (OUT / "props.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf8"); return P

def stills(P):
    from PIL import Image
    pngs = []
    for s in P["shots"]:
        f = OUT / f"cut{s['index']+1:02d}.png"; mid = (s["frames"][0] + s["frames"][1]) // 2 + 60
        r = subprocess.run(["npx.cmd", "remotion", "still", "src/index.ts", "StoryGenNews", str(f), f"--props={OUT/'props.json'}", f"--frame={mid}"],
                           cwd=REM, env={**os.environ, "SM_ENV": "test"}, capture_output=True, text=True, timeout=300)
        print(s["id"], r.returncode, (r.stderr or r.stdout)[-200:].replace("\n", " ")); pngs.append(f)
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs): sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sh.save(OUT / "contact_sheet.jpg", quality=90)

if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "all"
    V, H, T = facts()
    (OUT / "script.txt").write_text("\n".join(f"[{c}] {x}" for c, x, _ in SCRIPT), encoding="utf8")
    (OUT / "tts_text_src.txt").write_text("\n".join(x for _, x, _ in SCRIPT), encoding="utf8")
    P = props(V, H, T)
    if a in ("still", "all"): stills(P)
