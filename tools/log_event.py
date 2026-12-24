"""process_events.jsonl 실행 기록기 + 병목 요약기 (표준 라이브러리만, LLM 토큰 0).

사용:
  python tools/log_event.py append --task-id 8047 --track econ --stage render \
      --result fail --reason-code gpu_busy --elapsed-s 120 --est-cost-usd 0 --model sonnet
  # reason_code 는 docs/reason_codes.md 표준 12종 권장(자유 문구도 허용)
  python tools/log_event.py summary --days 7 [--file 경로]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "logs" / "process_events.jsonl"
TRACKS = ("econ", "livingpick", "blog", "deskdive", "3d", "infra")
STAGES = ("fetch", "script", "fact_gate", "tts", "render", "qa", "publish", "unknown")
RESULTS = ("pass", "fail", "blocked", "paused")
FIELDS = ("ts", "task_id", "track", "stage", "result", "reason_code",
          "elapsed_s", "est_cost_usd", "model")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def append_event(file=DEFAULT_FILE, **kw) -> dict:
    """1줄 이벤트를 안전하게 추가. 잘못된 enum 값은 ValueError."""
    ev = {
        "ts": kw.get("ts") or _now(),
        "task_id": str(kw.get("task_id", "")),
        "track": kw.get("track", ""),
        "stage": kw.get("stage", ""),
        "result": kw.get("result", ""),
        "reason_code": kw.get("reason_code", "") or "",
        "elapsed_s": float(kw.get("elapsed_s") or 0),
        "est_cost_usd": float(kw.get("est_cost_usd") or 0),
        "model": kw.get("model", "") or "",
    }
    for key, allowed in (("track", TRACKS), ("stage", STAGES), ("result", RESULTS)):
        if ev[key] not in allowed:
            raise ValueError(f"{key}={ev[key]!r} 는 {allowed} 중 하나여야 함")
    p = Path(file)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(ev, ensure_ascii=False) + "\n"
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(line)
    return ev


def load_events(file=DEFAULT_FILE, days: float | None = None, now: datetime | None = None) -> list[dict]:
    p = Path(file)
    if not p.exists():
        return []
    cutoff = None
    if days is not None:
        n = now or datetime.now(timezone.utc)
        cutoff = n - timedelta(days=days)
    out = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            ev = json.loads(raw)
            if cutoff is not None:
                t = datetime.fromisoformat(ev["ts"])
                if t.tzinfo is None:
                    t = t.astimezone()
                if t < cutoff:
                    continue
        except (ValueError, KeyError, TypeError):
            continue  # 깨진 줄은 건너뛴다
        out.append(ev)
    return out


def _rate(ok: int, n: int) -> str:
    return f"{100 * ok / n:.0f}%" if n else "-"


def _fmt_s(s: float) -> str:
    return f"{s / 60:.1f}분" if s >= 60 else f"{s:.0f}초"


def summarize(events: list[dict]) -> str:
    if not events:
        return "기록 없음"
    n = len(events)
    ok = sum(e.get("result") == "pass" for e in events)
    total_s = sum(float(e.get("elapsed_s") or 0) for e in events)
    cost = sum(float(e.get("est_cost_usd") or 0) for e in events)
    lines = [f"총 {n}건 | 성공률 {_rate(ok, n)} | 소요 {_fmt_s(total_s)} | 가상비용 ${cost:.2f}"]

    for label, key in (("트랙", "track"), ("단계", "stage")):
        g = defaultdict(lambda: [0, 0])
        for e in events:
            g[e.get(key, "?")][0] += 1
            g[e.get(key, "?")][1] += e.get("result") == "pass"
        parts = [f"{k} {v[1]}/{v[0]}({_rate(v[1], v[0])})" for k, v in sorted(g.items())]
        lines.append(f"{label}별 성공률: " + " · ".join(parts))

    # 병목: (단계, 사유) 별 비성공 건수 + 낭비 시간
    b = defaultdict(lambda: [0, 0.0])
    for e in events:
        if e.get("result") != "pass":
            k = (e.get("stage", "?"), e.get("reason_code") or e.get("result", "?"))
            b[k][0] += 1
            b[k][1] += float(e.get("elapsed_s") or 0)
    lines.append("병목 Top 3 (단계/사유 · 건수 · 소요):")
    top = sorted(b.items(), key=lambda kv: (-kv[1][0], -kv[1][1]))[:3]
    if not top:
        lines.append("  (없음)")
    for i, ((stage, reason), (c, s)) in enumerate(top, 1):
        lines.append(f"  {i}. {stage}/{reason} · {c}건 · {_fmt_s(s)}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--file", default=str(DEFAULT_FILE))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("append")
    a.add_argument("--task-id", required=True)
    a.add_argument("--track", required=True, choices=TRACKS)
    a.add_argument("--stage", required=True, choices=STAGES)
    a.add_argument("--result", required=True, choices=RESULTS)
    a.add_argument("--reason-code", default="")
    a.add_argument("--elapsed-s", type=float, default=0)
    a.add_argument("--est-cost-usd", type=float, default=0)
    a.add_argument("--model", default="")
    s = sub.add_parser("summary")
    s.add_argument("--days", type=float, default=7)
    args = ap.parse_args(argv)
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if args.cmd == "append":
        ev = append_event(args.file, task_id=args.task_id, track=args.track, stage=args.stage,
                          result=args.result, reason_code=args.reason_code,
                          elapsed_s=args.elapsed_s, est_cost_usd=args.est_cost_usd, model=args.model)
        print(json.dumps(ev, ensure_ascii=False))
    else:
        print(summarize(load_events(args.file, days=args.days)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
