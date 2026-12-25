"""주간 진화 결산 리포트 (표준 라이브러리만, LLM 토큰 0).

사용: python tools/weekly_evolution.py --days 7 [--events 경로] [--metrics 경로]
입력: logs/process_events.jsonl, (선택) logs/format_metrics.jsonl
기준표: docs/reason_codes.md
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from log_event import DEFAULT_FILE, DOMAINS, domain_of, load_events, status_of  # noqa: E402

DEFAULT_METRICS = DEFAULT_FILE.parent / "format_metrics.jsonl"
CODES = ("403_block", "login_expired", "captcha_hit", "jitter_fail", "audio_defect", "fact_fail",
         "tty_locked", "timeout", "rate_limit_429", "vram_oom", "selector_miss", "missing_report_json", "stt_number_mismatch", "unknown")
_KEYWORDS = (
    ("missing_report_json", ("missing_report", "report_json", "report.json")),
    ("stt_number_mismatch", ("number_misread", "number_mismatch", "숫자 불일치", "숫자 오독")),
    ("403_block", ("403", "forbidden")),
    ("login_expired", ("login", "로그인", "needs_login", "2단계")),
    ("captcha_hit", ("captcha", "캡차")),
    ("jitter_fail", ("jitter", "지터")),
    ("audio_defect", ("audio", "음성", "tts", "clip")),
    ("fact_fail", ("fact", "팩트", "claim", "검증")),
    ("tty_locked", ("tty", "lock", "락")),
    ("timeout", ("timeout", "timed out", "시간 초과")),
    ("rate_limit_429", ("429", "rate", "한도")),
    ("vram_oom", ("vram", "oom", "out of memory", "gpu")),
    ("selector_miss", ("selector", "셀렉터", "no such element")),
)
STOP_WEEKS = 4


def normalize_reason(raw: str) -> str:
    r = (raw or "").strip().lower()
    if r in CODES:
        return r
    for code, kws in _KEYWORDS:
        if any(k in r for k in kws):
            return code
    return "unknown"


def _rate(ok: int, n: int) -> str:
    return f"{100 * ok / n:.0f}%" if n else "-"


def _track_stats(events):
    g = defaultdict(lambda: [0, 0])
    for e in events:
        g[e.get("track", "?")][0] += 1
        g[e.get("track", "?")][1] += e.get("result") == "pass"
    return g


def top_bottlenecks(events, n=3):
    c = defaultdict(int)
    for e in events:
        if e.get("result") != "pass":
            c[normalize_reason(e.get("reason_code", ""))] += 1
    return sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def load_metrics(file) -> list[dict]:
    p = Path(file)
    if not p.exists():
        return []
    out = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        try:
            m = json.loads(raw)
            t = datetime.fromisoformat(m["ts"])
            m["_t"] = t if t.tzinfo else t.astimezone()
            m["format"]
        except (ValueError, KeyError, TypeError):
            continue
        out.append(m)
    return out


def _num(m, k):
    try:
        return float(m.get(k) or 0)
    except (TypeError, ValueError):
        return 0.0


def replicate_candidates(metrics, since):
    """기간 내 포맷별 조회 합 기준 상위 20%(최소 1개, 조회>0)."""
    v = defaultdict(float)
    for m in metrics:
        if m["_t"] >= since:
            v[m["format"]] += _num(m, "views")
    ranked = sorted(((f, x) for f, x in v.items() if x > 0), key=lambda kv: -kv[1])
    k = max(1, -(-len(v) // 5)) if ranked else 0  # ceil(20%)
    return ranked[:k]


def stop_candidates(metrics, now, weeks=STOP_WEEKS):
    """최근 `weeks` 주 각각에 기록이 있고 모두 조회·클릭·수익 0 인 포맷."""
    fmts = {m["format"] for m in metrics}
    out = []
    for f in sorted(fmts):
        ok = True
        for w in range(weeks):
            hi, lo = now - timedelta(days=7 * w), now - timedelta(days=7 * (w + 1))
            rows = [m for m in metrics if m["format"] == f and lo < m["_t"] <= hi]
            if not rows or any(_num(m, k) > 0 for m in rows for k in ("views", "clicks", "revenue")):
                ok = False
                break
        if ok:
            out.append(f)
    return out


def build_report(events, metrics, days=7, now=None) -> str:
    now = now or datetime.now(timezone.utc)
    cur = [e for e in events if _in(e, now - timedelta(days=days), now)]
    prev = [e for e in events if _in(e, now - timedelta(days=2 * days), now - timedelta(days=days))]
    L = [f"# 주간 진화 결산 (최근 {days:g}일)"]
    n, ok = len(cur), sum(e.get("result") == "pass" for e in cur)
    pn, pok = len(prev), sum(e.get("result") == "pass" for e in prev)
    cost = sum(float(e.get("est_cost_usd") or 0) for e in cur)
    secs = sum(float(e.get("elapsed_s") or 0) for e in cur)
    L.append(f"총 {n}건 | 성공률 {_rate(ok, n)} | 가상비용 ${cost:.2f} | 소요 {secs / 60:.1f}분")
    if pn and n:
        d = 100 * ok / n - 100 * pok / pn
        L.append(f"전주 대비: 건수 {n - pn:+d} | 성공률 {d:+.0f}%p (전주 {_rate(pok, pn)}, {pn}건)")
    else:
        L.append("전주 대비: 비교 데이터 없음")
    L.append("\n## 트랙별 성공률 (전주)")
    ps = _track_stats(prev)
    for t, (c, s) in sorted(_track_stats(cur).items()):
        pc, pss = ps.get(t, [0, 0]) if t in ps else (0, 0)
        L.append(f"- {t}: {s}/{c} ({_rate(s, c)}) · 전주 {_rate(pss, pc)}")
    if not cur:
        L.append("- (기록 없음)")
    L.append("\n## 최다 병목 Top 3 (reason_code)")
    top = top_bottlenecks(cur)
    L += [f"{i}. {c} · {k}건" for i, (c, k) in enumerate(top, 1)] or ["- (없음)"]
    L += domain_section(cur)
    L.append("\n## 컷/복제 기준")
    if not metrics:
        L.append("- 지표 없음 (logs/format_metrics.jsonl)")
    else:
        rep = replicate_candidates(metrics, now - timedelta(days=days))
        L += [f"- ★복제후보 {f} (조회 {v:.0f})" for f, v in rep] or ["- ★복제후보 없음"]
        stop = stop_candidates(metrics, now)
        L += [f"- ✖중단후보 {f} ({STOP_WEEKS}주 연속 조회·클릭·수익 0)" for f in stop] or ["- ✖중단후보 없음"]
    return "\n".join(L)


def domain_section(cur) -> list[str]:
    """도메인별 성공률 + 도메인별 Top 실패 사유 3개 + 이번 주 먹힌 성공 패턴."""
    L = ["\n## 도메인별 성공률 · Top 실패 사유 3"]
    g = defaultdict(list)
    for e in cur:
        g[domain_of(e)].append(e)
    for d in [x for x in DOMAINS if x in g] + sorted(set(g) - set(DOMAINS)):
        evs = g[d]
        ok = sum(status_of(e) == "ok" for e in evs)
        fails = defaultdict(int)
        for e in evs:
            if status_of(e) != "ok":
                fails[normalize_reason(e.get("reason_code", ""))] += 1
        top = sorted(fails.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        tail = " · ".join(f"{c} {k}건" for c, k in top) or "실패 없음"
        L.append(f"- {d}: {ok}/{len(evs)} ({_rate(ok, len(evs))}) | 실패: {tail}")
    if not g:
        L.append("- (기록 없음)")
    L.append("\n## 이번 주 먹힌 성공 패턴")
    wins = [e for e in cur if status_of(e) == "ok" and (e.get("note") or e.get("artifact"))]
    for e in wins[-10:]:
        L.append(f"- [{domain_of(e)}] {e.get('artifact') or '-'}: {e.get('note') or '(메모 없음)'}")
    if not wins:
        L.append("- (note 달린 성공 기록 없음)")
    return L


def _in(e, lo, hi) -> bool:
    try:
        t = datetime.fromisoformat(e["ts"])
    except (KeyError, ValueError, TypeError):
        return False
    if t.tzinfo is None:
        t = t.astimezone()
    return lo <= t < hi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--events", default=str(DEFAULT_FILE))
    ap.add_argument("--metrics", default=str(DEFAULT_METRICS))
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ev = load_events(a.events, days=2 * a.days)
    print(build_report(ev, load_metrics(a.metrics), a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
