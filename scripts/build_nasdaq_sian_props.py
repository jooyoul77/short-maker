"""『나스닥의 부활』 시안 props(storygen_news_props_v1)+계약서 생성. K자형(e6482999)과 같은 CNN 고밀도 스킨. 스틸 전용(본 렌더 금지)."""
import json
from pathlib import Path

R = Path(__file__).resolve().parents[1]
K = json.loads((R / "docs/reports/sian_stills_20261220/props.json").read_text(encoding="utf-8"))
OUT = R / "docs/reports/sian_stills_nasdaq_20261220"
FPS = 30
SRC = "뉴욕 마감 2026-12-18"
NYSE1 = "Arild Vågen · CC BY-SA 4.0 · Wikimedia Commons"
NYSE2 = "Carlos Delgado · CC BY-SA 3.0 · Wikimedia Commons"
FLOW = {"title": "급락 → 반등 → 변수 흐름", "steps": [
    {"label": "화 15일 올해 상승분 반납", "value": "고점 대비 -12%"},
    {"label": "사흘 반등", "value": "+7.7% · 4월 이후 최대"},
    {"label": "조정 탈출", "value": "고점 대비 -9.8%"},
    {"label": "주도주 앤트로픽·반도체", "value": "+12.78% · 주간 +11.2%"},
    {"label": "변수: 10년물 4.99%", "value": "1월 금리 인상 경계"}]}
def bar(title, pts, unit="%"):
    return {"kind": "bar", "title": title, "unit": unit, "source": SRC, "series": [{"label": a, "value": b} for a, b in pts]}
# id, start, end, headline, chiron, stats, chart, layout, extra, cards, active
C = [
 ("S1", 0, 5, "나스닥의 부활", "사흘 만에 +7.7%", [("사흘 상승", "+7.7%", "2025년 4월 이후 최대", "up")],
  bar("나스닥 종합 사흘 누적", [("사흘", 7.7), ("주간", 5.51)]), "hero", {"bigNumber": True},
  [("나스닥 종합", "24,888.18", "+1.92% · +468.00p", "up"), ("주간", "+5.51%", "18일 마감", "up"), ("고점 대비", "-9.8%", "화요일 -12%에서", "up")], 1),
 ("S2", 5, 15, "나스닥 24,888.18 (+1.92%)", "S&P500·다우·VIX 동반", [("나스닥", "+1.92%", "+468.00p", "up")],
  bar("18일 지수 등락률", [("나스닥", 1.92), ("S&P500", 1.46), ("다우", 1.23), ("VIX", -14.03)]), "data", {"arrow": "up"},
  [("S&P500", "7,301.33", "+1.46%", "up"), ("다우", "49,574.63", "+1.23%", "up"), ("VIX", "17.52", "-14.03%", "up")], 1),
 ("S3", 15, 26, "앤트로픽 +12.78%", "12/21 나스닥100 편입", [("앤트로픽", "+12.78%", "시총 2.1조 달러", "up")],
  bar("주도주 등락률", [("앤트로픽", 12.78), ("반도체(주간)", 11.2), ("사이버보안", 6.0)]), "hero", {},
  [("앤트로픽", "+12.78%", "시총 2.1조 달러", "up"), ("필라델피아 반도체", "+11.2%", "주간", "up"), ("사이버보안", "약 +6%", "크라우드스트라이크·지스케일러", "up")], 3),
 ("S4", 26, 38, "그런데 마이크론 -6.22%", "수출통제·중국 역풍", [("마이크론", "-6.22%", "", "down"), ("10년물", "4.99%", "", "down")],
  bar("반등 속 엇갈린 종목·금리", [("앤트로픽", 12.78), ("사이버보안", 6.0), ("마이크론", -6.22)]), "data", {"arrow": "down"},
  [("마이크론", "-6.22%", "수출통제·중국 역풍", "down"), ("미 10년물", "4.99%", "5% 턱밑", "down"), ("1월 연준", "인상 경계", "윌리엄스 총재", "down")], 4),
 ("S5", 38, 46, "그래서 반등, 끝일까?", "조정 탈출 · 변수 남음", [("고점 대비", "-9.8%", "", "up")],
  {"kind": "line", "title": "바닥 -12.0% → V자 반등 -9.8%", "unit": "%", "source": SRC, "series": [{"label": "12/15 바닥", "value": -12.0}, {"label": "12/18 V자 반등", "value": -9.8}]}, "data", {"arrow": "up"},
  [("화요일", "-12%", "올해 상승분 반납", "down"), ("금요일", "-9.8%", "조정 국면 탈출", "up"), ("사흘", "+7.7%", "4월 이후 최대", "up")], 2),
 ("S6", 46, 52, "투자 권유 아님", "자세한 내용은 설명란", [], None, "data", {"outroSource": "연합뉴스 · CNBC · Reuters (2026-12-18 뉴욕 마감)"}, [], -1),
]
shots, assets = [], {"S3": "news_econ_nasdaq_20261220/S3_01.jpg", "S1_pip": "news_econ_nasdaq_20261220/S1_pip.png"}
for i, (cid, a, b, head, chiron, st, ch, lay, ex, cards, act) in enumerate(C):
    real = cid in assets
    board = cid == "S1"
    s = {"index": i, "id": cid, "start": a, "end": b, "duration": b - a, "frames": [a * FPS, b * FPS], "headline": head, "chiron": chiron,
         "stats": [{"label": x, "value": y, "delta": z, "tone": t} for x, y, z, t in st], "chart": ch,
         "photo": "real" if real else "graphic",
         "background": {"kind": "still", "asset": cid, "kenburns": [1, 1.06]} if real else ({"kind": "board", "asset": None} if board else {"kind": "still", "asset": None}),
         "line": "", "subtitle": None, "source": NYSE2 if real else "", "layout": lay}
    s.update(ex)
    if cid == "S1": s["pip"] = {"asset": "S1_pip", "source": "Source: Bloomberg"}
    if cards: s["cards"] = [{"label": x, "value": y, "note": z, "tone": t} for x, y, z, t in cards]
    if cid != "S6": s["flow"] = {**FLOW, "active": act}
    shots.append(s)
P = dict(K)
P.update({"slug": "econ_nasdaq_20261220", "title": "나스닥의 부활 시안", "kicker": "마켓 브리핑 · 뉴욕증시", "tickerLabel": "마켓 브리핑", "headline": "나스닥의 부활",
          "ticker": ["나스닥 24,888.18 +1.92%", "사흘간 +7.7% · 4월 이후 최대", "앤트로픽 +12.78%", "마이크론 -6.22% · 10년물 4.99%", "투자 권유 아님"],
          "source": "숫자로 읽는 세상 · 2026-12-20 · 뉴욕 마감 2026-12-18",
          "format": {**K["format"], "frames": 52 * FPS, "duration_s": 52},
          "shots": shots, "assets": assets, "audio": {"file": None, "muted": True}})
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "props.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
contract = {"_status": "draft_v3", "_note": "시안 전용 계약서. 실렌더·approve·발행 금지(6컷 스틸 컨펌 먼저).",
  "id": "econ_nasdaq_cnn_20261220", "renderer": "StoryGenNews", "style": "cnn_news", "skin": "cnn_dense", "character_allowed": False,
  "format": {"aspect": "9:16", "width": 1080, "height": 1920, "target_sec": "48~52"},
  "reference": "e6482999 (K자형 CNN 고밀도: ECharts 메인 차트 + KPI 카드 3칸 + 5단계 흐름 박스 + 로어서드)",
  "constraints": {"real_render": False, "approve": False, "publish": False, "credit_required_per_cut": True},
  "facts_basis": "뉴욕 마감 2026-12-18 (주열님 확정 팩트만 사용, 다른 수치 금지)",
  "script_draft": "docs/reports/sian_stills_nasdaq_20261220/gemini_script_draft.json",
  "cuts": [{"id": s["id"], "role": r, "start": s["start"], "end": s["end"], "screen_text": s["headline"],
            "chart": (s["chart"] or {}).get("kind"), "cards": len(s.get("cards", [])), "flow": "flow" in s,
            "real_media": ({"description": "뉴욕증권거래소 외관", "credit_text": s["source"], "credit_position": "top_right"} if s["photo"] == "real" else None)}
           for s, r in zip(shots, ["hook", "fact1", "fact2", "twist", "conclusion", "outro"])]}
(OUT / "sian_contract.json").write_text(json.dumps(contract, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok")
