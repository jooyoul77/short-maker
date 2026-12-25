"""작업 종류별 예상 종료 시간(ETA) — 0토큰. 과거 실제 소요시간(claude_usage.jsonl)의 중앙값만 쓴다.

샘플이 MIN_SAMPLES(3) 미만이면 억지 추정 대신 '예상 미정 (샘플 부족)'.
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USAGE_PATH = ROOT / "output" / "worker" / "claude_usage.jsonl"
MIN_SAMPLES = 3
RECENT = 30          # 종류별 최근 N건만 본다


def task_kind(name: str) -> str:
    """파일명에서 확장자·숫자 토큰(번호·메시지 id)을 떼어 종류 키로 쓴다."""
    base = re.sub(r"\.(txt|md|json)$", "", str(name), flags=re.I)
    toks = [t for t in base.split("_") if t and not t.isdigit()]
    return "_".join(toks) or base


def load_durations(path: Path = USAGE_PATH) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for ln in lines:
        try:
            d = json.loads(ln)
            if d.get("rc") != 0 or float(d["seconds"]) <= 0:
                continue                                  # 실패·0초는 소요시간 표본에서 제외
            out.setdefault(task_kind(d["task"]), []).append(float(d["seconds"]))
        except (ValueError, KeyError, TypeError):
            continue
    return out


def estimate(name: str, path: Path = USAGE_PATH) -> dict:
    samples = load_durations(path).get(task_kind(name), [])[-RECENT:]
    if len(samples) < MIN_SAMPLES:
        return {"kind": task_kind(name), "n": len(samples), "median_s": None}
    return {"kind": task_kind(name), "n": len(samples), "median_s": statistics.median(samples)}


def eta_line(name: str, start: datetime | None = None, path: Path = USAGE_PATH) -> str:
    start = start or datetime.now()
    est = estimate(name, path)
    head = f"시작 {start:%H:%M} · "
    if est["median_s"] is None:
        return head + f"예상 미정 (샘플 부족, 과거 {est['n']}건)"
    mins = max(1, round(est["median_s"] / 60))
    end = start + timedelta(minutes=mins)
    return head + f"예상 약 {mins}분 (종료 ~{end:%H:%M}, 과거 {est['n']}건 기준)"


if __name__ == "__main__":
    import sys
    print(eta_line(sys.argv[1] if len(sys.argv) > 1 else "claude_task_chat_1.txt"))
