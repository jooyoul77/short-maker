"""`숫자로 읽는 세상` 0원 섹터·지표 스캐너 (#201 B).

무료 Yahoo 일봉(yfinance)으로 지수·섹터 ETF 15개를 훑어 4대 지표가 겹친 티커와 첫 3초 훅 초안을 낸다.
import 시점에는 네트워크·yfinance 를 건드리지 않는다. 주문서를 만들거나 발행하지 않는다(초안 JSON 까지).

  python -m studio.tools.market_signal_scanner [--offline] [--tickers SPY,QQQ] [--min-score 3] [--out PATH]
  python -m studio.tools.market_signal_scanner --selftest | --dry-run
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "work" / "market_signals_latest.json"
CACHE_DIR = ROOT / "work" / "market_signals_cache"
SCHEMA = "market_signals_v1"
SOURCE = "Yahoo Finance (yfinance)"
KST = timezone(timedelta(hours=9))
MIN_ROWS, YEAR_BARS, STALE_DAYS = 200, 252, 7
HOOK_MAX = 60                                   # direct_run.LIM_CARD

UNIVERSE = (
    ("SPY", "미국 S&P500", "지수"), ("QQQ", "미국 나스닥100", "지수"), ("DIA", "미국 다우30", "지수"),
    ("IWM", "미국 러셀2000", "지수"), ("XLK", "미국 기술", "섹터"), ("XLF", "미국 금융", "섹터"),
    ("XLE", "미국 에너지", "섹터"), ("XLV", "미국 헬스케어", "섹터"), ("XLI", "미국 산업재", "섹터"),
    ("SOXX", "미국 반도체", "섹터"), ("KWEB", "중국 인터넷", "섹터"), ("TLT", "미국 20년 국채", "금리"),
    ("GLD", "금", "원자재"), ("069500.KS", "코스피200", "한국"), ("229200.KS", "코스닥150", "한국"),
)
HOOK_NAMES = {"SPY": "미국 에스앤피500"}        # 훅에는 영문을 쓰지 않는다


# ------------------------------------------------------------------ 지표 (순수 함수)
def rsi14(closes: list[float], period: int = 14) -> float | None:
    """Wilder RSI. 값이 period+1 개 미만이면 None."""
    if len(closes) <= period:
        return None
    diffs = [b - a for a, b in zip(closes, closes[1:])]
    gain = sum(max(d, 0.0) for d in diffs[:period]) / period
    loss = sum(max(-d, 0.0) for d in diffs[:period]) / period
    for d in diffs[period:]:
        gain = (gain * (period - 1) + max(d, 0.0)) / period
        loss = (loss * (period - 1) + max(-d, 0.0)) / period
    if loss == 0:
        return 100.0 if gain > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + gain / loss)


def signals_for(rows: list[dict]) -> dict:
    """일봉(오래된 것부터, high·low·close·volume) → 신호. 200봉 미만이면 ValueError."""
    if len(rows) < MIN_ROWS:
        raise ValueError(f"데이터 부족({len(rows)})")
    closes = [float(r["close"]) for r in rows]
    close, prev = closes[-1], closes[-2]
    year = rows[-YEAR_BARS:]
    hi, lo = max(float(r["high"]) for r in year), min(float(r["low"]) for r in year)
    rsi = rsi14(closes)
    before = [float(r.get("volume") or 0) for r in rows[-21:-1]]       # 오늘 제외 직전 20봉
    base, today = sum(before) / len(before), float(rows[-1].get("volume") or 0)
    ratio = today / base if base > 0 and today > 0 else None
    ma = sum(closes[-200:]) / 200
    old = closes[:-1][-200:]
    prev_ma = sum(old) / len(old)
    above = close > ma
    if above and prev <= prev_ma:
        event = "cross_up"
    elif not above and prev > prev_ma:
        event = "cross_down"
    else:
        event = "above" if above else "below"
    return {"near_52w_high": close >= hi * 0.95, "near_52w_low": close <= lo * 1.05,
            "rsi": None if rsi is None else round(rsi, 1),
            "rsi_overbought": rsi is not None and rsi >= 70, "rsi_oversold": rsi is not None and rsi <= 30,
            "vol_ratio": None if ratio is None else round(ratio, 2),
            "vol_surge": ratio is not None and ratio >= 2.0,
            "ma200": round(ma, 2), "above_ma200": above, "ma200_event": event,
            "ma200_dist_pct": round((close / ma - 1) * 100, 2), "ma200_near": abs(close / ma - 1) <= 0.03,
            "close": round(close, 2), "prev_close": round(prev, 2),
            "chg_1d_pct": round((close / prev - 1) * 100, 2) if prev else 0.0,
            "pct_from_52w_high": round((close / hi - 1) * 100, 2) if hi else 0.0,
            "pct_from_52w_low": round((close / lo - 1) * 100, 2) if lo else 0.0}


def score(sig: dict) -> int:
    """차원당 1점(0~4): 52주 근접 · RSI 극단 · 거래량 2배 · 200일선 이벤트(돌파·이탈 또는 ±3% 근접).
    above/below 단독은 상시 참이라 점수를 주지 않는다(#212)."""
    return sum((bool(sig.get("near_52w_high") or sig.get("near_52w_low")),
                bool(sig.get("rsi_overbought") or sig.get("rsi_oversold")),
                bool(sig.get("vol_surge")),
                sig.get("ma200_event") in ("cross_up", "cross_down") or bool(sig.get("ma200_near"))))


def select(items: list[dict], min_score: int = 3) -> list[dict]:
    picked = [c for c in items if c["score"] >= min_score and not c.get("stale")]
    return sorted(picked, key=lambda c: (-c["score"], -abs(c["signals"]["chg_1d_pct"]), c["ticker"]))


# ------------------------------------------------------------------ 훅 초안
def _hook_name(cand: dict) -> str:
    return HOOK_NAMES.get(cand["ticker"], cand["name_ko"])


def _hook_texts(cand: dict) -> list[str]:
    """우선순위대로 만들 수 있는 훅 문장들. 마지막 둘은 항상 만들 수 있다."""
    s, n = cand["signals"], _hook_name(cand)
    chg = abs(s["chg_1d_pct"])
    move = "올랐습니다" if s["chg_1d_pct"] >= 0 else "빠졌습니다"
    out = []
    if s["near_52w_high"] and s["rsi_overbought"]:
        gap = abs(s["pct_from_52w_high"])
        out.append(f"{n} 52주 신고가 {gap:.1f}% 앞… 지금이 과열일까요?" if gap >= 0.05
                   else f"{n} 52주 신고가에서 하루 {chg:.1f}% {move}. 과열일까요?")
    if s["near_52w_low"] and s["rsi_oversold"]:
        gap = abs(s["pct_from_52w_low"])
        out.append(f"{n} 52주 최저가 {gap:.1f}% 앞… 바닥일까요?" if gap >= 0.05
                   else f"{n} 52주 최저가에서 하루 {chg:.1f}% {move}. 바닥일까요?")
    if s["vol_surge"] and s["ma200_event"] == "cross_up":
        out.append(f"거래량 {s['vol_ratio']:.1f}배 터진 {n}, 지금이 시작일까요?")
    if s["ma200_event"] in ("cross_down", "below") and s["chg_1d_pct"] < 0:
        out.append(f"{n} 200일선 아래로… 하루 {chg:.1f}% 빠졌습니다. 왜일까요?")
    out.append(f"{n} 신호 {cand['score']}개 겹침… 무슨 일일까요?")
    out.append(f"{n} 하루 {chg:.1f}% {move}. 왜일까요?")
    return [t for t in out if len(t) <= HOOK_MAX]


def fact_draft(cand: dict) -> list[dict]:
    """훅에 쓸 수 있는 모든 숫자를 훅과 같은 표기로 담는다(숫자 잠금 통과 조건)."""
    s, kr = cand["signals"], cand["ticker"].endswith(".KS")

    def money(v):
        return f"{v:,.0f}원" if kr else f"{v:,.2f}달러"

    parts = [f"{_hook_name(cand)} 종가 {money(s['close'])}",
             f"52주 최고가 대비 {abs(s['pct_from_52w_high']):.1f}%",
             f"52주 최저가 대비 {abs(s['pct_from_52w_low']):.1f}%",
             f"하루 {abs(s['chg_1d_pct']):.1f}% {'상승' if s['chg_1d_pct'] >= 0 else '하락'}",
             f"200일선 {money(s['ma200'])}", f"신호 {cand['score']}개"]
    vol = f", 거래량 {s['vol_ratio']:.1f}배" if s["vol_ratio"] is not None else ""
    return [{"text": f"{', '.join(parts)} ({cand['as_of']} 종가{vol})", "source": "Yahoo Finance",
             "as_of": cand["as_of"]}]


def make_hook(cand: dict) -> dict:
    texts = _hook_texts(cand)
    return {"hook": texts[0], "hook_alt": texts[1], "fact_draft": fact_draft(cand)}


# ------------------------------------------------------------------ 데이터
def _download(ticker: str) -> list[dict]:
    import yfinance as yf
    df = yf.Ticker(ticker).history(period="2y", interval="1d", auto_adjust=True)
    rows = []
    for ts, r in df.iterrows():
        vals = [float(r[k]) for k in ("Open", "High", "Low", "Close", "Volume")]
        if any(math.isnan(v) for v in vals[:4]):
            continue
        rows.append({"date": ts.strftime("%Y-%m-%d"), "open": vals[0], "high": vals[1], "low": vals[2],
                     "close": vals[3], "volume": 0.0 if math.isnan(vals[4]) else vals[4]})
    if not rows:
        raise RuntimeError("조회 결과 없음")
    return rows


def load_rows(ticker: str, *, offline: bool, cache_dir: Path, today: date, fetch=None) -> tuple[list[dict], bool]:
    """(일봉, 캐시 사용 여부). 같은 날은 캐시, --offline 은 가장 최근 캐시만."""
    path = cache_dir / f"{ticker}_{today:%Y%m%d}.json"
    if offline and not path.is_file():
        old = sorted(cache_dir.glob(f"{ticker}_" + "[0-9]" * 8 + ".json"))
        path = old[-1] if old else path
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8")), True
        except ValueError:
            if offline:
                raise
    if offline:
        raise RuntimeError("캐시 없음(--offline)")
    try:
        rows = (fetch or _download)(ticker)
    except Exception:  # noqa: BLE001 — 1회 재시도
        time.sleep(1.0)
        rows = (fetch or _download)(ticker)
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / f"{ticker}_{today:%Y%m%d}.json").write_text(json.dumps(rows), encoding="utf-8")
    return rows, False


def scan(universe, loader, *, min_score: int = 3, today: date | None = None) -> dict:
    """loader(ticker) → (일봉, 캐시 사용). 실패는 errors 에 모으고 계속한다."""
    today = today or datetime.now(KST).date()
    errors, items, dates, cached = [], [], [], False
    for ticker, name, _group in universe:
        try:
            rows, used = loader(ticker)
            cached = cached or used
            sig = signals_for(rows)
            as_of = str(rows[-1]["date"])[:10]
            stale = (today - date.fromisoformat(as_of)).days > STALE_DAYS
        except Exception as e:  # noqa: BLE001
            errors.append({"ticker": ticker, "reason": str(e)[:160] or type(e).__name__})
            continue
        dates.append(as_of)
        items.append({"ticker": ticker, "name_ko": name, "score": score(sig), "signals": sig, "as_of": as_of,
                      "stale": stale})
    cands = select(items, min_score)
    for c in cands:
        c.update(make_hook(c))
    return {"schema": SCHEMA, "generated_at": datetime.now(KST).isoformat(timespec="seconds"), "source": SOURCE,
            "as_of_max": max(dates) if dates else None, "min_score": min_score, "scanned": len(universe),
            "cache": "used" if cached else "fresh",
            "universe": [{"ticker": t, "name_ko": n, "group": g} for t, n, g in universe],
            "errors": errors, "candidates": cands}


def summary(rep: dict) -> str:
    lines = [f"스캔 {rep['scanned']}개 · 실패 {len(rep['errors'])}개 · 후보 {len(rep['candidates'])}개 "
             f"(기준 {rep['min_score']}점, {rep['as_of_max']})"]
    lines += [f"  {c['ticker']} {c['score']}점 {c['hook']}" for c in rep["candidates"][:5]]
    lines += [f"  ! {e['ticker']}: {e['reason']}" for e in rep["errors"]]
    return "\n".join(lines)


# ------------------------------------------------------------------ 합성 데이터·자체 검사
def synthetic_rows(kind: str = "high", n: int = 300, end: date | None = None) -> list[dict]:
    """high=상승 끝(신고가·과열·거래량 3배) · low=하락 끝 · flat=신호 없음 · cross_up · cross_down."""
    end = end or datetime.now(KST).date()

    def wave(i):
        return 100.0 + (1.0 if i % 2 else -1.0)

    if kind == "high":
        closes = [100 + i * 0.5 for i in range(n)]
    elif kind == "low":
        closes = [400 - i * 0.8 for i in range(n)]
    elif kind == "cross_up":
        closes = [wave(i) for i in range(n - 2)] + [95.0, 108.0]
    elif kind == "cross_down":
        closes = [wave(i) for i in range(n - 2)] + [105.0, 92.0]
    else:
        closes = [wave(i) for i in range(n)]
    rows = [{"date": (end - timedelta(days=n - 1 - i)).isoformat(), "open": c, "high": c, "low": c, "close": c,
             "volume": 1000.0} for i, c in enumerate(closes)]
    if kind != "flat":
        rows[-1]["volume"] = 3000.0
    return rows


def _synthetic_loader(universe):
    kinds = ("high", "low", "cross_up", "cross_down", "flat")
    table = {t: kinds[i % len(kinds)] for i, (t, _, _) in enumerate(universe)}
    return lambda ticker: (synthetic_rows(table[ticker]), False)


def selftest() -> int:
    from ai_gateway.fact_check import fact_whitelist_check
    from studio.tools.video_precheck import check_hook
    fails = []

    def ok(cond, name):
        if not cond:
            fails.append(name)
            print("  X " + name)

    ok(rsi14([float(i) for i in range(40)]) >= 70, "RSI 과열")
    ok(rsi14([float(-i) for i in range(40)]) <= 30, "RSI 과매도")
    ok(30 < rsi14([100.0 + i % 2 for i in range(40)]) < 70, "RSI 중립")
    hi, lo = signals_for(synthetic_rows("high")), signals_for(synthetic_rows("low"))
    ok(hi["near_52w_high"] and not hi["near_52w_low"], "52주 신고가 근접")
    ok(lo["near_52w_low"] and not lo["near_52w_high"], "52주 신저가 근접")
    ok(hi["vol_ratio"] == 3.0 and hi["vol_surge"], "거래량(오늘 제외 평균)")
    ok(signals_for(synthetic_rows("cross_up"))["ma200_event"] == "cross_up", "200일선 돌파")
    ok(signals_for(synthetic_rows("cross_down"))["ma200_event"] == "cross_down", "200일선 이탈")
    rep = scan(UNIVERSE, _synthetic_loader(UNIVERSE))
    keys = [(-c["score"], -abs(c["signals"]["chg_1d_pct"]), c["ticker"]) for c in rep["candidates"]]
    ok(rep["candidates"] and keys == sorted(keys) and max(c["score"] for c in rep["candidates"]) <= 4, "점수·정렬")
    with tempfile.TemporaryDirectory() as tmp:
        facts = Path(tmp) / "facts.json"
        for c in rep["candidates"]:
            facts.write_text(json.dumps({"facts": c["fact_draft"]}, ensure_ascii=False), encoding="utf-8")
            for text in (c["hook"], c["hook_alt"]):
                ok(len(text) <= HOOK_MAX and "?" in text and not any(ch.isascii() and ch.isalpha() for ch in text)
                   and check_hook(hook_texts=[text])["ok"], "훅 규칙: " + text)
                ok(fact_whitelist_check([("hook", text)], facts)["ok"], "훅 숫자 근거: " + text)
        old = datetime.now(KST).date() - timedelta(days=30)
        bad = scan(UNIVERSE[:2], lambda t: (synthetic_rows("high", n=100) if t == "SPY"
                                            else synthetic_rows("high", end=old), False))
        ok(len(bad["errors"]) == 1 and not bad["candidates"], "데이터 부족·stale 제외")
        none = scan(UNIVERSE[:3], lambda t: load_rows(t, offline=True, cache_dir=Path(tmp) / "none",
                                                      today=date.today()))
        ok(len(none["errors"]) == 3 and not none["candidates"], "offline 캐시 없음")
    print(f"SELFTEST 실패 {len(fails)}건" if fails else "SELFTEST 통과")
    return 1 if fails else 0


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.tools.market_signal_scanner")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="합성 데이터로 배선 확인(네트워크·파일 쓰기 없음)")
    ap.add_argument("--offline", action="store_true", help="캐시만 사용")
    ap.add_argument("--tickers", help="쉼표로 구분, 유니버스 대체")
    ap.add_argument("--min-score", type=int, default=3)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    universe = UNIVERSE
    if a.tickers:
        known = {u[0]: u for u in UNIVERSE}
        picked = [t.strip() for t in a.tickers.split(",") if t.strip()]
        universe = tuple(known.get(t, (t, t, "사용자")) for t in picked)
    if a.dry_run:
        rep = scan(universe, _synthetic_loader(universe), min_score=a.min_score)
        print("[dry-run] 합성 데이터 — 실제 시세가 아닙니다 (파일 저장 없음)")
        print(summary(rep))
        return 0
    if not a.offline:
        try:
            import yfinance  # noqa: F401
        except ImportError:
            print("[의존성] yfinance 가 없습니다: pip install yfinance")
            return 3
    today = datetime.now(KST).date()

    def loader(ticker):
        rows, used = load_rows(ticker, offline=a.offline, cache_dir=CACHE_DIR, today=today)
        if not used:
            time.sleep(0.4)
        return rows, used

    rep = scan(universe, loader, min_score=a.min_score, today=today)
    if len(rep["errors"]) >= len(universe):
        print(summary(rep))
        return 3
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.quiet:
        print(summary(rep))
        print(f"저장: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
