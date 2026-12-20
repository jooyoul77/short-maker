"""K자형 시안 props(storygen_news_props_v1) 생성 — 시안 계약서 + 수집 media 6컷. 스틸 전용(본 렌더 금지)."""
import json, shutil
from pathlib import Path

R = Path(__file__).resolve().parents[1]
C = json.loads((R / "docs/reports/sian_contract_econ_kshape_20261220.json").read_text(encoding="utf-8"))
D = json.loads((R / "studio/fusion/remotion/src/storygenNewsDefaultProps.json").read_text(encoding="utf-8"))
PUB = R / "studio/fusion/remotion/public/news_econ_kshape_20261220"
PUB.mkdir(parents=True, exist_ok=True)
FPS = 30
SRC = "KIEP '고환율의 산업별 파급효과'(2026-12)"
BOK = "한국은행 금융안정 설명회 2026-09-22"
CH = {
 "S1": ("bar", "내수 업종 중 원가 부담 우세", "%", SRC, [("우세 업종", 91.1), ("그 외", 8.9)],
        "고환율, 반도체만 웃는다", "환율 10% 상승 시", [("원가 우세", "91.1%", "41/45개", "down")]),
 "S2": ("bar", "내수 업종 45개 분포", "개", SRC, [("원가 부담 우세", 41), ("그 외", 4)],
        "내수 업종 91.1% 원가 부담 우세", "KIEP · 환율 10%↑", [("우세 업종", "41/45", "91.1%", "down")]),
 "S3": ("line", "식료품 누적 원가 압력", "%p", SRC, [("2022", 0), ("2025", 6.6)],
        "식료품 누적 +6.6%p", "2022~2025 누적", [("식료품", "+6.6%p", "2022~2025", "down")]),
 "S4": ("bar", "기준금리 0.25%p↑ 이자 증가", "조 원", BOK, [("가계", 3.3), ("기업", 3.65)],
        "기준금리 0.25%p↑ → 이자 약 7조 원↑", "한국은행 · 단순 계산", [("가계", "약 3.3조", "", "down"), ("기업", "3.6~3.7조", "", "down")]),
 "S5": ("bar", "업종별 누적 원가 압력", "%p", SRC, [("식료품", 6.6), ("음식·숙박", 4.5), ("건설", 4.2)],
        "물가↑ + 이자↑ = 이중고", "2022~2025 누적", [("식료품", "+6.6%p", "", "down")]),
 "S6": (None, "", "", "", [], "출처 · KIEP, 한국은행", "투자 권유 아님", []),
}
shots, assets = [], {}
for i, u in enumerate(C["cuts"]):
    cid = u["id"]
    src = R / u["real_media"]["source"]["path"]
    shutil.copy2(src, PUB / src.name)
    assets[cid] = f"news_econ_kshape_20261220/{src.name}"
    kind, title, unit, srcname, pts, head, chiron, stats = CH[cid]
    chart = None if not kind else {"kind": kind, "title": title, "unit": unit, "source": srcname,
                                   "series": [{"label": a, "value": b} for a, b in pts]}
    f0, f1 = u["start"] * FPS, u["end"] * FPS
    shots.append({"index": i, "id": cid, "start": u["start"], "end": u["end"], "duration": u["end"] - u["start"],
        "frames": [f0, f1], "headline": head, "chiron": chiron,
        "stats": [{"label": a, "value": b, "delta": c, "tone": t} for a, b, c, t in stats],
        "chart": chart, "photo": "real",
        "background": {"kind": "still", "asset": cid, "kenburns": [1, 1.06]},
        "line": "", "subtitle": None,
        "source": u["real_media"]["source"]["license"] and u["real_media"]["credit_text"]})
P = dict(D)
P.update({"slug": "econ_kshape_20261220", "title": "K자형 고환율·고금리 시안", "kicker": "속보 · 경제",
          "headline": "고환율, 반도체만 웃는다", "source": "숫자로 읽는 세상 · 2026-12-20",
          "ticker": ["속보 환율 10%↑ 내수 업종 91.1% 원가 부담 우세", "식료품 누적 +6.6%p",
                     "기준금리 0.25%p↑ 이자 약 7조 원↑", "투자 권유 아님"],
          "format": {**D["format"], "frames": shots[-1]["frames"][1], "duration_s": shots[-1]["end"]},
          "palette": {**D["palette"], "alert": "#CC0000", "down": "#ff5a5a"},
          "renderer": {"scrim": "light", "skin": "cnn"},
          "layout": {**D["layout"], "chart": [64, 1000, 952, 440], "source": [64, 1446, 952, 40], "stats": [64, 1490, 952, 150]},
          "shots": shots, "assets": assets, "audio": {"file": None, "muted": True}})
_K = {"S1": "bar", "S2": "donut", "S3": "line", "S4": "stack", "S5": "bar"}  # ECharts SSR 종류
for _s in shots:
    if _s.get("chart") and _s["id"] in _K:
        _s["chart"]["kind"] = _K[_s["id"]]
# 디렉팅(2026-12-20): 실사는 S1·S3 훅/현장 컷만, 나머지는 사진 없이 데이터 꽉 채움
_L = {"S1": {"layout": "hero", "bigNumber": True}, "S3": {"layout": "hero"},
      "S2": {"layout": "data", "arrow": "up"}, "S4": {"layout": "data", "arrow": "up"},
      "S5": {"layout": "data", "arrow": "up"}, "S6": {"layout": "data"}}
for _s in shots:
    _s.update(_L[_s["id"]])
    if _s["layout"] == "data":
        _s["photo"] = "graphic"
        _s["background"] = {"kind": "still", "asset": None}
        _s["source"] = ""
out = R / "docs/reports/sian_stills_20261220/props.json"
out.write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf-8")
print(out)
