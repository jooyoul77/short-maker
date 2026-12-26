"""#8080914806 승인 '삼전↑ vs 하이닉스↓' 8컷 풀파워 시안. 업로드·본 렌더 없음. python build_v3.py [props|still|all]"""
import json, os, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; OUT = Path(__file__).resolve().parent; V1 = R / "Test/sian_20261226_us10y5"
REM = R / "studio/fusion/remotion"; PUBN = "news_sian_20261226_us10y8cut_v3"; PUB = REM / "public" / PUBN
import yfinance as yf
def hist(t):
    h = yf.Ticker(t).history(start="2026-12-15", end="2026-12-26").Close
    return {str(i.date()): float(v) for i, v in h.items()}
H = {t: hist(t) for t in ("^GSPC", "^IXIC", "^KS11", "005930.KS", "000660.KS")}
A, B = "2026-12-18", "2026-12-24"
DAYS = ["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
ret = lambda t: round((H[t][B] / H[t][A] - 1) * 100, 1)
cum = lambda t: [{"label": d[5:].replace("-", "/"), "value": round((H[t][d] / H[t][A] - 1) * 100, 2)} for d in DAYS]
SP, NQ, KS, SS, HY = ret("^GSPC"), ret("^IXIC"), ret("^KS11"), ret("005930.KS"), ret("000660.KS")
assert (SP, NQ, KS, HY) == (1.8, 1.2, 1.9, -3.8), (SP, NQ, KS, SS, HY)
assert (H["005930.KS"][A], H["005930.KS"][B], H["000660.KS"][A], H["000660.KS"][B]) == (178100, 183700, 1225000, 1178000)
assert (round(H["^KS11"][A]), round(H["^KS11"][B])) == (5150, 5246)
# (id, 자막 문구, TTS 문구, 기본 초)
SC = [
 ("S1", "월요일 코스피 열리기 전, 삼성전자·SK하이닉스 든 분만 보세요. 둘이 정반대로 갈렸습니다.", "월요일 코스피 열리기 전, 삼성전자, 에스케이하이닉스 든 분만 보세요. 둘이 정반대로 갈렸습니다.", 7.4),
 ("S2", "미국 10년물 금리는 4.98에서 5.03%로 올랐고, 11월 PCE 물가는 3.8%였습니다.", "미국 십년물 금리는 사점구팔에서 오점영삼 퍼센트로 올랐고, 십일월 피씨이 물가는 삼점팔 퍼센트였습니다.", 7.4),
 ("S3", "그래도 미국 증시는 올랐습니다. S&P500은 12월 18일부터 1.8% 상승했습니다.", "그래도 미국 증시는 올랐습니다. 에스앤피오백은 십이월 십팔일부터 일점팔 퍼센트 상승했습니다.", 7.4),
 ("S4", "나스닥도 1.2% 올랐습니다. 금리 5% 위에서도 지수는 버텼습니다.", "나스닥도 일점이 퍼센트 올랐습니다. 금리 오 퍼센트 위에서도 지수는 버텼습니다.", 7.4),
 ("S5", "코스피도 1.9% 올랐습니다. 외국인은 23일 하루 2,442억 원, 14거래일 만에 순매수했습니다.", "코스피도 일점구 퍼센트 올랐습니다. 외국인은 이십삼일 하루 이천사백사십이억 원, 십사 거래일 만에 순매수했습니다.", 7.4),
 ("S6", "삼성전자는 18만 3,700원으로 올랐고, SK하이닉스는 3.8% 내렸습니다.", "삼성전자는 십팔만 삼천칠백 원으로 올랐고, 에스케이하이닉스는 삼점팔 퍼센트 내렸습니다.", 7.4),
 ("S7", "월요일 상승 쪽 조건은 세 가지입니다. 외국인 순매수 이어짐, 美 금리 5% 안팎 유지, 반도체 대형주 반등.", "월요일 상승 쪽 조건은 세 가지입니다. 외국인 순매수 이어짐, 미국 금리 오 퍼센트 안팎 유지, 반도체 대형주 반등.", 7.4),
 ("S8", "반대로 하이닉스 약세, 금리 5% 위 재상승, 물가 부담은 주의 조건입니다. 투자 권유 아닙니다.", "반대로 하이닉스 약세, 금리 오 퍼센트 위 재상승, 물가 부담은 주의 조건입니다. 투자 권유 아닙니다.", 7.4),
]
VR = OUT / "voice_report.json"
if VR.exists():
    _v = json.loads(VR.read_text(encoding="utf8")); SC = [(a, b, c, round(_v[i]["sec"], 2)) for i, (a, b, c, _) in enumerate(SC)]
CA = "Arild Vågen · CC BY-SA 4.0 · Wikimedia Commons"; CB = "Carlos Delgado · CC BY-SA 3.0 · Wikimedia Commons"; CT = "Erich Robert Joli Weber · CC BY-SA 3.0 · Wikimedia Commons"
YF = "Yahoo Finance 종가"; TS = "미 재무부 일드커브"
def props():
    P = json.loads((V1 / "props.json").read_text(encoding="utf8"))
    PUB.mkdir(parents=True, exist_ok=True)
    for fn in ("nyse_a.jpg", "nyse_b.jpg", "capitol.jpg", "treasury.jpg"): shutil.copy2(REM / "public/news_sian_20261226_us10y5" / fn, PUB / fn)
    sv = lambda v: {"label": "", "value": v}
    CH = {
     "S1": dict(layout="hero", img="nyse_a.jpg", cred=CA, head="삼전 ↑ vs 하이닉스 ↓", chiron="월요일 개장 전 · 정반대로 갈렸다",
        stats=[("삼성전자", f"+{SS}%", "up"), ("SK하이닉스", f"{HY}%", "down")],
        chart={"kind": "bar", "title": "12/18→12/24 종가 등락률", "unit": "%", "source": YF, "series": [{"label": "삼성전자", "value": SS}, {"label": "SK하이닉스", "value": abs(HY)}]}),
     "S2": dict(layout="data", head="10년물 4.98→5.03%", chiron="PCE 3.8% · 근원 3.4%",
        chart={"kind": "gauge", "title": "美 10년물 · 12/18→12/23", "unit": "%", "source": TS + " 12/23 · BEA 12/23", "delta": "+0.05%p", "gaugeTitle": "5일 새 10년물 변화", "scale": [4.8, 5.2],
               "series": [{"label": "12/18", "value": 4.98, "sub": "12/18"}, {"label": "12/23", "value": 5.03, "sub": "12/23"}]},
        cards=[{"label": "11월 PCE", "value": "3.8%", "note": "전년비"}, {"label": "근원 PCE", "value": "3.4%", "note": "2023년 이후 최고"}]),
     "S3": dict(layout="data", head=f"S&P500 +{SP}%", chiron="12/18 → 12/24", arrow="up", chart={"kind": "area", "title": "S&P500 12/18 대비 누적 등락", "unit": "%", "source": YF, "startLabel": "12/18 기준 0%", "series": cum("^GSPC"),
        "pins": [{"i": 2, "label": "12/22 눌림", "tone": "low"}, {"i": 4, "label": "12/24", "tone": "now"}]}),
     "S4": dict(layout="data", head=f"나스닥 +{NQ}%", chiron="S&P500 +1.8% · 12/18→12/24", arrow="up",
        chart={"kind": "weekly", "title": "12/18→12/24 미국 지수 등락률", "unit": "%", "source": YF, "suffix": "%", "ticks": [0.5, 1.0, 1.5, 2.0], "scale": [0, 2.2], "hi": 0, "prevHi": 1, "hiSub": "S&P500", "prevSub": "나스닥", "allLabels": True,
               "series": [{"label": "S&P500", "value": SP}, {"label": "나스닥", "value": NQ}]}),
     "S5": dict(layout="data", head=f"코스피 +{KS}% · 5,246", chiron="외국인 12/23 순매수 2,442억", arrow="up",
        chart={"kind": "area", "title": "코스피 12/18 대비 누적 등락", "unit": "%", "source": YF, "startLabel": "12/18 5,150", "series": cum("^KS11"), "pins": [{"i": 1, "label": "12/21", "tone": "high"}, {"i": 4, "label": "12/24", "tone": "now"}]},
        cards=[{"label": "외국인 12/23", "value": "+2,442억", "note": "14거래일 만의 순매수"}, {"label": "코스피", "value": "5,246", "note": "12/24 종가"}]),
     "S6": dict(layout="data", head="삼전 ↑ vs 하이닉스 ↓", chiron="12/18 → 12/24 종가", chart={"kind": "diverge", "title": "반도체 대장주 엇갈림", "unit": "%", "source": YF, "scale": [-5, 5],
        "series": [{"label": "삼성전자", "value": SS}, {"label": "SK하이닉스", "value": HY}]},
        cards=[{"label": "삼성전자", "value": "183,700원", "note": "178,100원에서 ↑"}, {"label": "SK하이닉스", "value": "1,178,000원", "note": "1,225,000원에서 -3.8%"}]),
     "S7": dict(layout="data", head="월요일 상승 쪽 조건", chiron="체크포인트 3개", flow={"title": "상승 쪽 체크포인트", "active": -1, "steps": [{"label": "외국인 순매수", "value": "이어지나"}, {"label": "美 10년물", "value": "5% 안팎 유지"}, {"label": "반도체 대형주", "value": "동반 반등"}]}, outro="미 재무부 · BEA · 거래소 보도 · Yahoo Finance"),
     "S8": dict(layout="data", head="월요일 주의 조건", chiron="투자 권유 아님", flow={"title": "주의 쪽 체크포인트", "active": -1, "steps": [{"label": "하이닉스", "value": "약세 지속"}, {"label": "美 10년물", "value": "5% 위 재상승"}, {"label": "PCE 물가", "value": "3.8% 부담"}]}, outro="미 재무부 · BEA · 거래소 보도 · Yahoo Finance"),
    }
    shots, assets, fr, t = [], {}, 30, 0
    for i, (cid, sub, _, dur) in enumerate(SC):
        c = CH[cid]; img = c.get("img")
        if img: assets[cid] = f"{PUBN}/{img}"
        s = {"index": i, "id": cid, "start": t, "end": t + dur, "duration": dur, "frames": [round(t * fr), round((t + dur) * fr)], "headline": c["head"], "chiron": c["chiron"],
             "stats": [{"label": a, "value": b, "delta": "", "tone": d} for a, b, d in c.get("stats", [])], "chart": c.get("chart"), "photo": "real" if img else "graphic",
             "background": {"kind": "still", "asset": cid if img else None, **({"kenburns": [1, 1.06]} if img else {})}, "line": "", "subtitle": None, "source": c.get("cred", ""), "layout": c["layout"]}
        for k in ("cards", "flow", "arrow"):
            if k in c: s[k] = c[k]
        if c.get("outro"): s["outroSource"] = c["outro"]
        if cid == "S1": s["bigNumber"] = True
        shots.append(s); t += dur
    P.update({"slug": "sian_20261226_us10y8cut_v3", "title": "삼전 ↑ vs 하이닉스 ↓ 엇갈림, 월요일 체크포인트", "headline": "삼전 ↑ vs 하이닉스 ↓", "source": "숫자로 읽는 세상 · 2026-12-26",
              "ticker": ["10년물 5.03%(12/23)", f"S&P500 +{SP}%", f"코스피 +{KS}%", f"하이닉스 {HY}%"],
              "format": {**P["format"], "frames": round(t * fr), "duration_s": round(t, 2)}, "shots": shots, "assets": assets, "audio": {"file": None, "muted": True}, "safeBottom": 1500})
    (OUT / "props.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf8")
    (OUT / "script.txt").write_text("\n".join(f"[{c}] {x}" for c, x, _, _ in SC), encoding="utf8")
    (OUT / "tts_text_src.txt").write_text("\n".join(x for _, _, x, _ in SC), encoding="utf8")
    print("total", round(t, 1), SP, NQ, KS, SS, HY); return P
def stills(P):
    from PIL import Image
    pngs = []
    for s in P["shots"]:
        fn = OUT / f"cut{s['index']+1:02d}.png"; mid = (s["frames"][0] + s["frames"][1]) // 2 + 60
        r = subprocess.run(["npx.cmd", "remotion", "still", "src/index.ts", "StoryGenNews", str(fn), f"--props={OUT/'props.json'}", f"--frame={mid}"], cwd=REM, env={**os.environ, "SM_ENV": "test"}, capture_output=True, text=True, timeout=300)
        print(s["id"], r.returncode, (r.stderr or r.stdout)[-200:].replace("\n", " ")); pngs.append(fn)
    sh = Image.new("RGB", (2160, 1920), "#070b14")
    for k, fn in enumerate(pngs): sh.paste(Image.open(fn).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 4 * 540, k // 4 * 960))
    sh.save(OUT / "contact_sheet.jpg", quality=90)
if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "all"; P = props()
    if a in ("still", "all"): stills(P)
