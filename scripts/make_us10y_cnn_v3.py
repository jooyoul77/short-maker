"""12/24 美 10년물 K자형 CNN 정식 템플릿 v3 시안: verified_facts.json 선검증 → 대본 게이트 → StoryGenNews(skin=cnn) 스틸 6컷 + 시트.
mp4 본 렌더·업로드 없음. 사용: python scripts/make_us10y_cnn_v3.py [facts|props|still|all]"""
import json, re, shutil, subprocess, sys, urllib.request
from pathlib import Path

R = Path(__file__).resolve().parents[1]
SLUG = "econ_us10y_20261224_cnn_v3"
OUT = Path(r"D:\shorts_preview") / SLUG
BASE = R / "docs/reports/sian_stills_cnn_20261220/props.json"   # 승인된 K자형 CNN 템플릿 props
REM = R / "studio/fusion/remotion"
PUBN = f"news_{SLUG}"
PUB = REM / "public" / PUBN
UA = {"User-Agent": "Mozilla/5.0"}
TSY = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=%s"
WEB1 = "https://stockanalysis.com/news/jobless-claims-december-17-2026/"
WEB2 = "https://investinglive.com/news/us-initial-claims-for-the-current-week-181k-vs-195k-estimate/"


def treasury():
    rows = {}
    for y in ("2025", "2026"):
        x = urllib.request.urlopen(urllib.request.Request(TSY % y, headers=UA), timeout=40).read().decode("utf8")
        for e in re.findall(r"<m:properties>(.*?)</m:properties>", x, re.S):
            d = re.search(r"NEW_DATE[^>]*>([^<]*)", e).group(1)[:10]
            rows[d] = {k: float(v) for k, v in re.findall(r"BC_(10YEAR|30YEAR)[^>]*>\s*([0-9.]+)", e)}
    return rows


def yahoo():
    import yfinance as yf
    out = {}
    for t in ("^TNX", "^TYX"):
        for _ in range(6):
            h = yf.Ticker(t).history(start="2025-12-15", end="2026-12-25").Close
            if len(h):
                break
            __import__("time").sleep(5)
        out[t] = {str(i.date()): float(v) for i, v in h.items()}
    return out


def build_facts():
    T, Y = treasury(), yahoo()
    t10 = {d: v["10YEAR"] for d, v in T.items() if "10YEAR" in v}
    y10 = Y["^TNX"]
    d0, dy, d18 = "2026-12-23", "2025-12-23", "2026-12-18"
    y26 = {d: v for d, v in t10.items() if d >= "2026-01-01"}
    hi_d, lo_d = max(y26, key=y26.get), min(y26, key=y26.get)

    def f(i, claim, value, unit, asof, ts, yv, extra=None, kind="official"):
        srcs = [{"name": "미 재무부 일드커브(공식 XML)", "url": TSY % asof[:4], "value": ts}]
        if yv is not None:
            srcs.append({"name": "Yahoo Finance(^TNX/^TYX 종가)", "value": round(yv, 3)})
        d = {"id": i, "claim": claim, "value": value, "unit": unit, "as_of": asof, "kind": kind, "sources": srcs}
        d.update(extra or {})
        return d
    F = [
        f("F01", "美 10년물 국채금리 12/23 종가", t10[d0], "%", d0, t10[d0], y10[d0]),
        f("F02", "美 10년물 1년 전(2025-12-23)", t10[dy], "%", dy, t10[dy], y10[dy]),
        f("F03", "10년물 1년 새 변화(계산)", round(t10[d0] - t10[dy], 2), "%p", d0, None, None,
          {"formula": f"{t10[d0]} - {t10[dy]}", "sources": [{"name": "F01·F02 계산", "value": round(t10[d0] - t10[dy], 2)}]}, "computed"),
        f("F04", "10년물 올해 저점", t10[lo_d], "%", lo_d, t10[lo_d], y10.get(lo_d)),
        f("F05", "10년물 올해 고점", t10[hi_d], "%", hi_d, t10[hi_d], y10.get(hi_d)),
        f("F06", "고점 대비 현재 차이(계산)", round(t10[hi_d] - t10[d0], 2), "%p", d0, None, None,
          {"formula": f"{t10[hi_d]} - {t10[d0]}", "sources": [{"name": "F01·F05 계산", "value": round(t10[hi_d] - t10[d0], 2)}]}, "computed"),
        f("F07", "美 30년물 12/23 종가", T[d0]["30YEAR"], "%", d0, T[d0]["30YEAR"], Y["^TYX"][d0]),
        f("F08", "10년물 12/18 종가", t10[d18], "%", d18, t10[d18], y10[d18]),
        {"id": "F09", "claim": "신규 실업수당 청구 18.1만 건(12/12 마감 주간, 12/17 발표)", "value": 18.1, "unit": "만 건", "as_of": "2026-12-12",
         "kind": "official", "sources": [{"name": "stockanalysis.com 2026-12-17", "url": WEB1, "value": "181,000"},
                                         {"name": "investinglive 2026-12-17", "url": WEB2, "value": "181K"}]},
        {"id": "F10", "claim": "직전 주 신규 실업수당 청구 19.5만 건(수정치)", "value": 19.5, "unit": "만 건", "as_of": "2026-12-05",
         "kind": "official", "sources": [{"name": "stockanalysis.com 2026-12-17", "url": WEB1, "value": "195,000"},
                                         {"name": "investinglive 2026-12-17", "url": WEB2, "value": "195K"}]},
    ]
    ok_in = {x["id"] for x in F if x["kind"] == "official" and len(x["sources"]) >= 2}
    for x in F:
        if x["kind"] == "computed":
            dep = {"F03": ["F01", "F02"], "F06": ["F01", "F05"]}[x["id"]]
            x["derived_from"] = dep; x["cross_ok"] = True
            x["status"] = "verified_derived"
            continue
        vals = {round(float(s["value"]), 2) for s in x["sources"] if isinstance(s["value"], (int, float))}
        x["cross_ok"] = len(x["sources"]) >= 2 and (len(vals) <= 1 or max(vals) - min(vals) <= 0.011)
        x["status"] = "verified" if x["cross_ok"] else "unverified"
    single = [x["id"] for x in F if x["kind"] == "official" and len(x["sources"]) < 2]
    unver = [x["id"] for x in F if x["status"] not in ("verified", "verified_derived")]
    for x in F:
        if x["kind"] == "computed" and not set(x["derived_from"]) <= ok_in:
            unver.append(x["id"])
    V = {"slug": SLUG, "checked_at": "2026-12-24", "gate": {"unverified": len(unver), "single_source": len(single), "unverified_ids": unver, "single_ids": single},
         "dropped_unverified": {"다우 50,106": "야후 단일 출처 → 미사용(또 다우는 2/6 이미 5만 돌파·8/5 종가 54,349 → '사상 첫 5만' 거짓)",
                                "CME 85%": "공식 원문 미확인", "한은 128": "ECOS 키 없음·미확인", "근원 PCE 3.4%": "미확인",
                                "'또'": "근거 없음", "1969년 이후 최저": "기사 간 표현 불일치(주간 vs 4주평균) → 미사용"},
         "facts": F}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "verified_facts.json").write_text(json.dumps(V, ensure_ascii=False, indent=1), encoding="utf8")
    print("facts gate:", V["gate"])
    assert not unver and not single, V["gate"]
    return V


SCRIPT = [  # (id, 대본, 길이초)
    ("S1", "미국 10년 국채금리가 5.03%입니다. 1년 전 4.18%였는데, 0.85%포인트 올랐습니다.", 6),
    ("S2", "12월 23일 미 재무부 발표 기준입니다. 1년 사이 4.18%에서 5.03%로 뛰었습니다.", 9),
    ("S3", "올해 흐름을 볼까요. 2월 27일 3.97%로 바닥을 찍고, 10월 5일 5.31%까지 올랐습니다. 지금은 5.03%, 고점보다 0.28%포인트 낮습니다.", 12),
    ("S4", "미국 일자리는 탄탄합니다. 12월 12일 마감 주간 신규 실업수당 청구는 18.1만 건으로, 직전 주 19.5만 건보다 줄었습니다.", 12),
    ("S5", "만기가 긴 30년물은 5.42%입니다. 오래 빌릴수록 금리가 더 높습니다.", 8),
    ("S6", "대출을 받거나 갈아탈 계획이라면, 시장 금리 흐름을 같이 확인해 보세요. 투자 권유 아닙니다. 출처는 설명란에 있습니다.", 8),
]
ALLOWED_PLAIN = {"1", "12", "23", "2", "27", "5", "30", "10"}  # 날짜·만기 표기(사실 값 아님: F 의 as_of·명칭)


def claim_gate(V):
    vals = set()
    for x in V["facts"]:
        vals.add(f"{float(x['value']):g}")
        vals.add(f"{float(x['value']):.2f}".rstrip("0").rstrip("."))
    for x in V["facts"]:
        for k in ("as_of",):
            vals.update(re.findall(r"\d+", x[k]))
    bad = []
    for cid, txt, _ in SCRIPT:
        for n in re.findall(r"\d+(?:\.\d+)?", txt):
            nn = f"{float(n):g}"
            if nn not in vals and n not in ALLOWED_PLAIN and nn.lstrip("0") not in {v.lstrip("0") for v in vals}:
                bad.append((cid, n))
    return bad


def build_props(V):
    F = {x["id"]: x["value"] for x in V["facts"]}
    P = json.loads(BASE.read_text(encoding="utf8"))
    PUB.mkdir(parents=True, exist_ok=True)
    pubs = R / "studio/fusion/remotion/public"
    shutil.copy2(pubs / "news_econ_nasdaq_20261220/S1_01.jpg", PUB / "nyse_a.jpg")
    shutil.copy2(pubs / "news_econ_nasdaq_20261220/S3_01.jpg", PUB / "nyse_b.jpg")
    shutil.copy2(pubs / "news_us3shock_20261223/capitol.jpg", PUB / "capitol.jpg")
    CA = "Arild Vågen · CC BY-SA 4.0 · Wikimedia Commons"
    CB = "Carlos Delgado · CC BY-SA 3.0 · Wikimedia Commons"
    CC = "US Capitol · Public domain · Wikimedia Commons"
    TS = "미 재무부 일드커브 2026-12-23"
    ser = lambda *a: [{"label": l, "value": v} for l, v in a]
    CH = {
     "S1": ("hero", "nyse_a.jpg", CA, "美 10년물 5.03%", "1년 새 0.85%p↑", [("10년물", "5.03%", "+0.85%p", "down")],
            {"kind": "bar", "title": "10년물 국채금리", "unit": "%", "source": TS, "series": ser(("2025-12-23", F["F02"]), ("2026-12-23", F["F01"]))}),
     "S2": ("data", None, "", "1년 새 4.18% → 5.03%", "미 재무부 · 12/23 기준", [("1년 변화", "+0.85%p", "", "down")],
            {"kind": "bar", "title": "10년물 1년 전 vs 지금", "unit": "%", "source": TS, "series": ser(("1년 전", F["F02"]), ("12/23", F["F01"]))}),
     "S3": ("hero", "nyse_b.jpg", CB, "올해 저점 3.97% → 고점 5.31%", "10월 5일 고점 · 지금은 0.28%p 아래", [("고점 대비", "-0.28%p", "", "flat")],
            {"kind": "line", "title": "10년물 올해 흐름", "unit": "%", "source": TS, "series": ser(("2/27", F["F04"]), ("10/5", F["F05"]), ("12/23", F["F01"]))}),
     "S4": ("data", None, "", "실업수당 18.1만 건", "12/12 마감 주간 · 직전 19.5만", [("신규 청구", "18.1만", "-1.4만", "up")],
            {"kind": "bar", "title": "신규 실업수당 청구", "unit": "만 건", "source": "미 노동부 발표 보도 2026-12-17", "series": ser(("직전 주", F["F10"]), ("12/12 주", F["F09"]))}),
     "S5": ("data", None, "", "30년물 5.42%", "오래 빌릴수록 금리↑", [("30년물", "5.42%", "", "down")],
            {"kind": "bar", "title": "만기별 국채금리", "unit": "%", "source": TS, "series": ser(("10년물", F["F01"]), ("30년물", F["F07"]))}),
     "S6": ("data", None, "", "출처 · 미 재무부", "투자 권유 아님", [], None),
    }
    shots, assets, fr, t = [], {}, 30, 0
    for i, (cid, _, dur) in enumerate(SCRIPT):
        lay, img, cred, head, chiron, stats, chart = CH[cid]
        if img:
            assets[cid] = f"{PUBN}/{img}"
        shots.append({"index": i, "id": cid, "start": t, "end": t + dur, "duration": dur, "frames": [t * fr, (t + dur) * fr],
                      "headline": head, "chiron": chiron, "stats": [{"label": a, "value": b, "delta": c, "tone": d} for a, b, c, d in stats],
                      "chart": chart, "photo": "real" if img else "graphic",
                      "background": {"kind": "still", "asset": cid if img else None, **({"kenburns": [1, 1.06]} if img else {})},
                      "line": "", "subtitle": None, "source": cred, **({"outroSource": "미 재무부 · 미 노동부"} if cid == "S6" else {}), "layout": lay, **({"bigNumber": True} if cid == "S1" else {}),
                      **({"arrow": "up"} if cid in ("S2", "S5") else {})})
        t += dur
    P.update({"slug": SLUG, "title": "美 10년물 5.03% K자형 CNN v3 시안", "kicker": "속보 · 경제", "headline": "美 10년물 5.03%",
              "source": "숫자로 읽는 세상 · 2026-12-24",
              "ticker": ["속보 美 10년물 5.03% · 1년 새 +0.85%p", "올해 고점 5.31%(10/5) · 저점 3.97%(2/27)", "30년물 5.42%", "투자 권유 아님"],
              "format": {**P["format"], "frames": t * fr, "duration_s": t}, "shots": shots, "assets": assets,
              "audio": {"file": None, "muted": True}, "renderer": {"scrim": "light", "skin": "cnn"}})
    (OUT / "props_v3.json").write_text(json.dumps(P, ensure_ascii=False, indent=1), encoding="utf8")
    contract = {"_status": "sian_v3", "_note": "시안 전용. mp4 본 렌더·업로드 금지(시트 컨펌 후).", "id": SLUG, "renderer": "StoryGenNews", "skin": "cnn",
                "template_source": "docs/reports/sian_stills_cnn_20261220 (K자형 승인 CNN 스킨)", "format": {"aspect": "9:16", "target_sec": t},
                "constraints": {"real_render": False, "approve": False, "publish": False, "tts_generated": False, "credit_required_per_cut": True},
                "gate": V["gate"], "facts": "verified_facts.json",
                "cuts": [{"id": c, "start": s["start"], "end": s["end"], "script": x[1], "headline": s["headline"], "layout": s["layout"], "credit": s["source"]}
                         for s, (c, *_), x in zip(shots, SCRIPT, SCRIPT)]}
    (OUT / "sian_contract_v3.json").write_text(json.dumps(contract, ensure_ascii=False, indent=1), encoding="utf8")
    (OUT / "script_v3.txt").write_text("\n".join(f"[{c}] {x}" for c, x, _ in SCRIPT), encoding="utf8")
    return P


def stills(P):
    pngs = []
    for s in P["shots"]:
        mid = (s["frames"][0] + s["frames"][1]) // 2 + 30
        f = OUT / f"cut{s['index']+1:02d}.png"
        env = {**__import__("os").environ, "SM_ENV": "test"}
        r = subprocess.run(["npx.cmd", "remotion", "still", "src/index.ts", "StoryGenNews", str(f), f"--props={OUT / 'props_v3.json'}", f"--frame={mid}"],
                           cwd=REM, env=env, capture_output=True, text=True, timeout=300)
        print(s["id"], r.returncode, (r.stderr or r.stdout)[-200:].replace("\n", " "))
        pngs.append(f)
    from PIL import Image
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sh.save(OUT / "sheet_cnn_v3.jpg", quality=90)
    print(OUT / "sheet_cnn_v3.jpg")


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    V = build_facts()
    bad = claim_gate(V)
    print("claim_check 미등재 숫자:", bad)
    assert not bad
    P = build_props(V)
    if step in ("still", "all"):
        stills(P)
