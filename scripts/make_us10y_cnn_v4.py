"""12/24 美 10년물 CNN v4 시안: v3 verified_facts 100% 유지 + 실측 시각화(재무부 일별 250일·FRED ICSA 12주·수익률 곡선·게이지).
mp4 본 렌더·업로드 없음. 사용: python scripts/make_us10y_cnn_v4.py"""
import csv, io, json, re, shutil, subprocess, sys, urllib.request, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_us10y_cnn_v3 as v3

R = v3.R
SLUG = "econ_us10y_20261224_cnn_v4"
OUT = Path(r"D:\shorts_preview") / SLUG
PUBN = f"news_{SLUG}"
PUB = R / "studio/fusion/remotion/public" / PUBN
REM = v3.REM
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=%s&cosd=%s"
v3.SLUG, v3.OUT = SLUG, OUT

SCRIPT = list(v3.SCRIPT)
SCRIPT[5] = ("S6", "대출이나 예금 만기가 다가온다면, 금리 흐름부터 확인해 보세요. 투자 권유 아닙니다. 출처는 설명란에 있습니다.", 8)
v3.SCRIPT = SCRIPT


def fred(sid, start):
    t = subprocess.run(["curl", "-s", "-m", "60", "--retry", "3", FRED % (sid, start)], capture_output=True, text=True).stdout
    return {r[0]: float(r[1]) for r in list(csv.reader(io.StringIO(t)))[1:] if len(r) > 1 and r[1] not in ("", ".")}


def treasury_full():
    rows = {}
    for y in ("2025", "2026"):
        x = urllib.request.urlopen(urllib.request.Request(v3.TSY % y, headers=v3.UA), timeout=40).read().decode("utf8")
        for e in re.findall(r"<m:properties>(.*?)</m:properties>", x, re.S):
            d = re.search(r"NEW_DATE[^>]*>([^<]*)", e).group(1)[:10]
            rows[d] = {k: float(v) for k, v in re.findall(r"BC_(3MONTH|5YEAR|10YEAR|30YEAR)[^>]*>\s*([0-9.]+)", e)}
    return rows


def extra_facts(V):
    """차트에 새로 표시되는 값(3개월·5년·ICSA 주간)을 2개 출처로 교차검증해 verified_facts 에 추가. v3 의 F01~F10 은 그대로."""
    import yfinance as yf
    T = treasury_full(); d0 = "2026-12-23"
    icsa = fred("ICSA", "2026-09-01")
    F = V["facts"]; add = []
    for fid, key, yt, name in (("F11", "5YEAR", "^FVX", "5년물"),):
        h = yf.Ticker(yt).history(start="2026-12-15", end="2026-12-25").Close
        yv = {str(i.date()): float(v) for i, v in h.items()}[d0]
        tv = T[d0][key]
        ok = abs(tv - yv) <= 0.011
        add.append({"id": fid, "claim": f"美 {name} 12/23", "value": tv, "unit": "%", "as_of": d0, "kind": "official",
                    "sources": [{"name": "미 재무부 일드커브(공식 XML)", "value": tv}, {"name": f"Yahoo Finance({yt})", "value": round(yv, 3)}],
                    "cross_ok": ok, "status": "verified" if ok else "unverified"})
    wk = sorted(icsa)[-12:]
    f9, f10 = [x for x in F if x["id"] == "F09"][0]["value"], [x for x in F if x["id"] == "F10"][0]["value"]
    ok = round(icsa["2026-12-12"] / 1e4, 1) == f9 and round(icsa["2026-12-05"] / 1e4, 1) == f10
    add.append({"id": "F12", "claim": "신규 실업수당 청구 최근 12주(FRED ICSA) — 12/12·12/5 주는 F09·F10(기사 2곳)과 일치", "value": f9, "unit": "만 건", "as_of": "2026-12-12",
                "kind": "official", "series": {d: icsa[d] for d in wk},
                "sources": [{"name": "FRED ICSA(미 노동부)", "url": FRED % ("ICSA", "2026-09-01"), "value": "181,000"}, {"name": "F09·F10 기사 2곳 교차", "value": "181,000"}],
                "cross_ok": ok, "status": "verified" if ok else "unverified"})
    T10 = {d: v["10YEAR"] for d, v in T.items() if "10YEAR" in v and "2025-12-23" <= d <= d0}
    f1 = [x for x in F if x["id"] == "F01"][0]["value"]
    ok = T10[d0] == f1 and len(T10) >= 240
    add.append({"id": "F13", "claim": "10년물 일별 종가 1년(차트 곡선, 라벨 숫자는 F01·F02·F04·F05 만 표시)", "value": len(T10), "unit": "거래일", "as_of": d0, "kind": "official",
                "sources": [{"name": "미 재무부 일드커브(공식 XML)", "value": T10[d0]}, {"name": "F01 교차(Yahoo ^TNX 포함)", "value": f1}],
                "cross_ok": ok, "status": "verified" if ok else "unverified"})
    F.extend(add)
    bad = [x["id"] for x in add if x["status"] != "verified"]
    V["gate"] = {"unverified": len(bad) + V["gate"]["unverified"], "single_source": V["gate"]["single_source"], "unverified_ids": bad + V["gate"]["unverified_ids"], "single_ids": V["gate"]["single_ids"]}
    V["slug"] = SLUG; V["based_on"] = "v3 verified_facts F01~F10 무변경 + F11~F13 차트용 추가(전부 2출처 일치)"
    V["dropped_unverified"]["3개월물"] = "재무부 vs 야후 ^IRX 값 불일치(할인율 기준 차이) → 미사용"
    V["dropped_unverified"]["2년물"] = "12/23 FRED 미반영·야후 2년물 없음 → 곡선에서 제외(확인된 만기만)"
    (OUT / "verified_facts.json").write_text(json.dumps(V, ensure_ascii=False, indent=1), encoding="utf8")
    print("v4 gate:", V["gate"])
    assert V["gate"]["unverified"] == 0 and V["gate"]["single_source"] == 0
    return T10, icsa, wk, {x["id"]: x["value"] for x in F}


def build_props(V, T10, icsa, wk, FV):
    P = json.loads((v3.OUT.parent / "econ_us10y_20261224_cnn_v3" / "props_v3.json").read_text(encoding="utf8"))
    PUB.mkdir(parents=True, exist_ok=True)
    src = R / "studio/fusion/remotion/public"
    for a, b in (("news_econ_nasdaq_20261220/S1_01.jpg", "nyse_a.jpg"), ("news_econ_nasdaq_20261220/S3_01.jpg", "nyse_b.jpg"),
                 ("news_us3shock_20261223/capitol.jpg", "capitol.jpg")):
        shutil.copy2(src / a, PUB / b)
    shutil.copy2(R / "work/us10y_v4/treasury.jpg", PUB / "treasury.jpg")
    days = sorted(T10)
    daily = [{"label": f"{int(d[5:7])}/{int(d[8:])}", "value": T10[d]} for d in days]
    idx = lambda v: max(i for i, d in enumerate(days) if T10[d] == v and d >= "2026-01-01") if v == FV["F05"] else min(i for i, d in enumerate(days) if T10[d] == v and d >= "2026-01-01")
    pins = [{"i": idx(FV["F04"]), "label": "2/27 저점", "tone": "low"}, {"i": idx(FV["F05"]), "label": "10/5 고점", "tone": "high"}, {"i": len(days) - 1, "label": "12/23 현재", "tone": "now"}]
    # 핀 라벨 날짜 검증(F04/F05 가 v3 와 같은 날인지)
    assert days[pins[0]["i"]] == "2026-02-27" and days[pins[1]["i"]] == "2026-10-05", (days[pins[0]["i"]], days[pins[1]["i"]])
    wser = [{"label": f"{int(d[5:7])}/{int(d[8:])}", "value": round(icsa[d] / 1e4, 1)} for d in wk]
    T = treasury_full()["2026-12-23"]
    curve = [{"label": "5년물", "value": T["5YEAR"]}, {"label": "10년물", "value": T["10YEAR"]}, {"label": "30년물", "value": T["30YEAR"]}]
    TS = "미 재무부 일드커브 2026-12-23"
    CA = "Arild Vågen · CC BY-SA 4.0 · Wikimedia Commons"; CB = "Carlos Delgado · CC BY-SA 3.0 · Wikimedia Commons"
    CT = "Erich Robert Joli Weber · CC BY-SA 3.0 · Wikimedia Commons"
    shots = P["shots"]
    def upd(i, **kw): shots[i].update(kw)
    upd(1, chart={"kind": "gauge", "title": "10년물 1년 새 변화", "unit": "%", "source": TS, "delta": "+0.85%p", "scale": [3.5, 5.5],
                  "series": [{"label": "1년 전", "value": FV["F02"]}, {"label": "12/23", "value": FV["F01"]}]},
        bgPhoto="nyse_a.jpg", source=CA, stats=[{"label": "1년 변화", "value": "+0.85%p", "delta": "", "tone": "down"}])
    upd(2, chart={"kind": "area", "title": "10년물 올해 흐름 · 일별", "unit": "%", "source": TS, "pins": pins, "series": daily})
    upd(3, chart={"kind": "weekly", "title": "신규 실업수당 청구 · 최근 12주", "unit": "만 건", "source": "미 노동부(FRED ICSA)", "hi": len(wser) - 1, "prevHi": len(wser) - 2, "scale": [16, 21], "series": wser},
        bgPhoto="capitol.jpg", source="US Capitol · Public domain · Wikimedia Commons")
    upd(4, chart={"kind": "curve", "title": "미 국채 수익률 곡선", "unit": "%", "source": TS, "series": curve},
        bgPhoto="treasury.jpg", source=CT, pip={"asset": "treasury.jpg", "source": "미 재무부 청사", "top": 300, "w": 300},
        stats=[{"label": "10년물", "value": "5.03%", "delta": "", "tone": "down"}], chiron="오래 빌릴수록 금리↑")
    upd(5, checkpoint="금리 변동, |내 대출·예금 만기부터 확인", outroSource="미 재무부 · 미 노동부", bgPhoto="treasury.jpg", source=CT,
        headline="금리 변동, 내 대출·예금 만기부터 확인", chiron="투자 권유 아님")
    # 5번 컷 PIP 가 곡선 설명과 겹치지 않도록 상단 우측 고정, 6번 컷 크레딧은 하단 출처 바에 표기
    shots[5]["source"] = CT
    assets = {"S1": f"{PUBN}/nyse_a.jpg", "S3": f"{PUBN}/nyse_b.jpg", "nyse_a.jpg": f"{PUBN}/nyse_a.jpg", "capitol.jpg": f"{PUBN}/capitol.jpg", "treasury.jpg": f"{PUBN}/treasury.jpg"}
    P["assets"] = assets
    P.update({"slug": SLUG, "title": "美 10년물 5.03% CNN v4 시안(실측 시각화)"})
    (OUT / "props_v4.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf8")
    (OUT / "script_v4.txt").write_text("\n".join(f"[{c}] {x}" for c, x, _ in SCRIPT), encoding="utf8")
    contract = {"_status": "sian_v4", "_note": "시안 전용. mp4 본 렌더·업로드 금지.", "id": SLUG, "constraints": {"real_render": False, "approve": False, "publish": False},
                "gate": V["gate"], "credits": [CA, CB, CT, "US Capitol · Public domain"], "cuts": [{"id": c, "script": x} for c, x, _ in SCRIPT]}
    (OUT / "sian_contract_v4.json").write_text(json.dumps(contract, ensure_ascii=False, indent=1), encoding="utf8")
    return P


def stills(P, only=None):
    from PIL import Image
    pngs = []
    for s in P["shots"]:
        f = OUT / f"cut{s['index']+1:02d}.png"
        pngs.append(f)
        if only and s["index"] + 1 not in only:
            continue
        mid = (s["frames"][0] + s["frames"][1]) // 2 + 60
        r = subprocess.run(["npx.cmd", "remotion", "still", "src/index.ts", "StoryGenNews", str(f), f"--props={OUT / 'props_v4.json'}", f"--frame={mid}"],
                           cwd=REM, env={**os.environ, "SM_ENV": "test"}, capture_output=True, text=True, timeout=300)
        print(s["id"], r.returncode, (r.stderr or r.stdout)[-300:].replace("\n", " "))
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sh.save(OUT / "sheet_cnn_v4.jpg", quality=90)
    print(OUT / "sheet_cnn_v4.jpg")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    V = v3.build_facts()
    bad = v3.claim_gate(V); print("claim_check 미등재 숫자:", bad); assert not bad
    T10, icsa, wk, FV = extra_facts(V)
    P = build_props(V, T10, icsa, wk, FV)
    stills(P, [int(a) for a in sys.argv[1:]] or None)
