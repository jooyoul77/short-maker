"""4-7 워치독 로그(watchdog.log). 줄 형식: '[시각] ok: 정상' 또는 '[시각] stall: 대기 작업이 안 집혀 갑니다: ...'.
줄 끝이 깨져 있을 수 있어 errors='replace' 로 읽는다."""
from __future__ import annotations

import re
from datetime import timedelta

from util import mask_secrets, parse_ts, tail_lines

RE = re.compile(r"^\[(?P<ts>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]\s*(?P<kind>[A-Za-z_]+):\s*(?P<msg>.*)$")


def read(path, now) -> dict:
    parsed = []
    for ln in tail_lines(path, 131072):
        m = RE.match(ln)
        if m:
            parsed.append((parse_ts(m["ts"]), m["kind"].lower(), m["msg"]))
    if not parsed:
        raise ValueError("형식 불일치(인식되는 줄이 없음)")
    last_ts, last_kind, last_msg = parsed[-1]
    since = now - timedelta(hours=24)
    stalls = sum(1 for ts, k, _ in parsed if k == "stall" and ts and ts >= since)
    return {
        "ok": True,
        "last_ts": last_ts.strftime("%Y-%m-%d %H:%M:%S") if last_ts else None,
        "last_kind": last_kind,
        "last_msg": mask_secrets(" ".join(last_msg.split()))[:200],
        "stall_24h": stalls,
    }
