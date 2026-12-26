"""v2 시안: 지수 추이·한국 영향 컷·면책 제거·압축. 본 렌더/업로드 없음. python build_v2.py [props|still|all]"""
import json, os, shutil, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; OUT = Path(__file__).resolve().parent; V1 = R / "Test/sian_20261226_us10y5"
REM = R / "studio/fusion/remotion"; PUBN = "news_sian_20261226_us10y5_v2"; PUB = REM / "public" / PUBN
sys.path.insert(0, str(R / "scripts"))
import yfinance as yf
SCRIPT = json.loads((OUT / "script.json").read_text(encoding="utf8")) if (OUT / "script.json").exists() else None
def hist(t):
    h = yf.Ticker(t).history(start="2026-12-14", end="2026-12-26").Close
    return {str(i.date()): float(v) for i, v in h.items()}
H = {t: hist(t) for t in ("^GSPC", "^DJI", "^IXIC", "^SOX", "^KS11", "^TNX")}
D0, D1 = "2026-12-16", "2026-12-24"
ret = lambda t, a=D0, b=D1: round((H[t][b] / H[t][a] - 1) * 100, 2)
DAYS = ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
sp_cum = [{"label": d[5:].replace("-", "/"), "value": round((H["^GSPC"][d] / H["^GSPC"][D0] - 1) * 100, 2)} for d in DAYS]
R_ = {k: ret(k) for k in ("^GSPC", "^DJI", "^IXIC", "^KS11")}
sox = round((H["^SOX"]["2026-12-22"] / H["^SOX"]["2026-12-21"] - 1) * 100, 2)
r1 = lambda v: round(v + 1e-9, 1)
f = lambda v: f"{r1(v):+.1f}%"
SC = [  # (id, text, dur)
 ("S1", "미국 10년물 금리가 5.03%까지 올랐는데요, 주가는 오히려 올랐습니다. 왜일까요?", 7),
 ("S2", f"금리가 뛰는 동안에도 12월 16일 저점 뒤로 S&P500은 {r1(R_['^GSPC'])}%, 나스닥은 {r1(R_['^IXIC'])}% 올랐습니다.", 10),
 ("S3", "물가는 여전히 뜨겁습니다. 11월 PCE는 3.8%, 근원은 3.4%, 연준의 1월 추가 인상 확률은 85%입니다.", 10),
 ("S4", f"그래서 흔들린 날도 있었습니다. 22일엔 반도체지수가 하루 만에 {abs(sox):.2f}% 빠졌는데요, 빅테크가 다시 오르면서 만회하게 된 겁니다.", 10),
 ("S5", f"한국도 같이 움직였습니다. 코스피는 같은 기간 {r1(R_['^KS11'])}% 올라 오천이백사십육에 마감했는데요, 한국은행 기준금리는 3.25%입니다.", 10),
 ("S6", "다만 미국 금리가 더 오르면 우리 대출 이자에도 부담이 될 수 있습니다. 변동금리 대출 만기부터 확인해 보세요. 자세한 건 고정댓글에서 확인하세요.", 10),
]
VR = OUT / 'voice_report.json'
if VR.exists():
    _v = json.loads(VR.read_text(encoding='utf8')); SC = [(a, b, round(v['sec'], 2)) for (a, b, _), v in zip(SC, _v)]
if SCRIPT: SC = [(a, b, c) for (a, _, _), (b, c) in zip(SC, [(x["text"], x["dur"]) for x in SCRIPT])]
TITLES = ["금리 5%인데 주가는 왜 올랐을까? 한국 증시까지 정리", "美 10년물 5.03% 돌파, 그래도 코스피가 오른 이유", "금리 5% 시대, 내 대출 이자는 어떻게 될까?"]

def props():
    P = json.loads((V1 / "props.json").read_text(encoding="utf8"))
    PUB.mkdir(parents=True, exist_ok=True)
    for fn in ("nyse_a.jpg", "nyse_b.jpg", "capitol.jpg", "treasury.jpg"): shutil.copy2(REM / "public/news_sian_20261226_us10y5" / fn, PUB / fn)
    CA = "Arild Vågen · CC BY-SA 4.0 · Wikimedia Commons"; CB = "Carlos Delgado · CC BY-SA 3.0 · Wikimedia Commons"; CT = "Erich Robert Joli Weber · CC BY-SA 3.0 · Wikimedia Commons"
    YF = "Yahoo Finance 종가"; ser = lambda *a: [{"label": l, "value": v} for l, v in a]
    CH = {
     "S1": ("hero", "nyse_a.jpg", CA, "美 10년물 5.03% 돌파", "금리 5% 위, 그런데 주가는?",
            [("10년물", "5.03%", "", "down"), ("S&P500", f(R_["^GSPC"]), "", "up"), ("코스피", f(R_["^KS11"]), "", "up")],
            {"kind": "bar", "title": "10년물 국채금리", "unit": "%", "source": "미 재무부 일드커브 2026-12-23", "series": ser(("12/18", 4.98), ("12/23", 5.03))}),
     "S2": ("data", None, "", f"S&P500 {f(R_['^GSPC'])} 반등", "12/16 저점 → 12/24 · 금리 5% 위에서",
            [("나스닥", f(R_["^IXIC"]), "", "up"), ("다우", f(R_["^DJI"]), "", "up"), ("10년물", "5.03%", "", "down")],
            {"kind": "area", "title": "S&P500 12/16 저점 대비 누적 등락", "unit": "%", "source": YF, "startLabel": "12/16 저점", "series": sp_cum,
             "pins": [{"i": 0, "label": "12/16 저점", "tone": "low"}, {"i": 6, "label": "12/24", "tone": "now"}]}),
     "S3": ("data", None, "", "PCE 3.8% · 1월 인상 85%", "근원 3.4% · 연준 4.00~4.25%",
            [("1월 인상 확률", "85%", "", "down"), ("근원 PCE", "3.4%", "", "down")],
            {"kind": "bar", "title": "11월 PCE 물가 전년비", "unit": "%", "source": "BEA 11월 PCE 보도 · CME FedWatch 보도(12/23)", "series": ser(("PCE", 3.8), ("근원 PCE", 3.4))}),
     "S4": ("data", "nyse_b.jpg", CB, f"반도체 {sox:.2f}%", "12/22 엔비디아 강등·칩 수출 규제",
            [("반도체지수", f"{sox:.2f}%", "", "down"), ("S&P500", "만회", "", "up")],
            {"kind": "bar", "title": "필라델피아 반도체지수 12/21→22", "unit": "", "source": YF, "series": ser(("12/21", round(H["^SOX"]["2026-12-21"])), ("12/22", round(H["^SOX"]["2026-12-22"])))}),
     "S5": ("data", None, "", f"코스피 {f(R_['^KS11'])} · 5,246", "한국 영향 · 기준금리 3.25%",
            [("코스피", f(R_["^KS11"]), "", "up"), ("한은 기준금리", "3.25%", "", "down")],
            {"kind": "bar", "title": "12/16→12/24 지수 등락률", "unit": "%", "source": YF + " · 기준금리 언론 보도", "series": ser(("나스닥", R_["^IXIC"]), ("S&P500", R_["^GSPC"]), ("다우", R_["^DJI"]), ("코스피", R_["^KS11"]))}),
     "S6": ("hero", "treasury.jpg", CT, "내 대출, 금리부터 확인", "변동금리 · 만기 체크", [], None)}
    shots, assets, fr, t = [], {}, 30, 0
    for i, (cid, _, dur) in enumerate(SC):
        lay, img, cred, head, chiron, stats, chart = CH[cid]
        if img: assets[cid] = f"{PUBN}/{img}"
        shots.append({"index": i, "id": cid, "start": t, "end": t + dur, "duration": dur, "frames": [round(t * fr), round((t + dur) * fr)], "headline": head, "chiron": chiron,
                      "stats": [{"label": a, "value": b, "delta": c, "tone": d} for a, b, c, d in stats], "chart": chart, "photo": "real" if img else "graphic",
                      "background": {"kind": "still", "asset": cid if img else None, **({"kenburns": [1, 1.06]} if img else {})}, "line": "", "subtitle": None, "source": cred,
                      **({"outroSource": "미 재무부 · BEA · CME · Yahoo Finance"} if cid == "S6" else {}), "layout": lay, **({"bigNumber": True} if cid == "S1" else {})})
        t += dur
    P.update({"slug": "sian_20261226_us10y5_v2", "title": TITLES[0], "headline": "美 10년물 5.03% 돌파", "source": "숫자로 읽는 세상 · 2026-12-26",
              "ticker": ["10년물 5.03%(12/23)", f"S&P500 {f(R_['^GSPC'])}", f"코스피 {f(R_['^KS11'])}", "한은 기준금리 3.25%"],
              "format": {**P["format"], "frames": round(t * fr), "duration_s": t}, "shots": shots, "assets": assets, "audio": {"file": None, "muted": True}})
    (OUT / "props.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf8")
    (OUT / "script.txt").write_text("\n".join(f"[{c}] {x}" for c, x, _ in SC), encoding="utf8")
    (OUT / "tts_text_src.txt").write_text("\n".join(x for _, x, _ in SC), encoding="utf8")
    print(R_, sox); return P

def stills(P):
    from PIL import Image
    pngs = []
    for s in P["shots"]:
        fn = OUT / f"cut{s['index']+1:02d}.png"; mid = (s["frames"][0] + s["frames"][1]) // 2 + 60
        r = subprocess.run(["npx.cmd", "remotion", "still", "src/index.ts", "StoryGenNews", str(fn), f"--props={OUT/'props.json'}", f"--frame={mid}"],
                           cwd=REM, env={**os.environ, "SM_ENV": "test"}, capture_output=True, text=True, timeout=300)
        print(s["id"], r.returncode, (r.stderr or r.stdout)[-200:].replace("\n", " ")); pngs.append(fn)
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, fn in enumerate(pngs): sh.paste(Image.open(fn).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sh.save(OUT / "contact_sheet.jpg", quality=90)

if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "all"
    P = props()
    if a in ("still", "all"): stills(P)
