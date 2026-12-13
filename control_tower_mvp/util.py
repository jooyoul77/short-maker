"""공용 도우미. 표준 라이브러리만 쓴다. 원본 파일은 읽기만 한다."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path

TS_FMT = "%Y-%m-%d %H:%M:%S"


def parse_ts(s):
    """'2026-12-13 23:49:49' / '2026-12-13T22:49:34' / '2026-12-13 23:49' -> datetime(KST 로컬, naive). 실패하면 None."""
    if not s or not isinstance(s, str):
        return None
    t = s.strip().replace("T", " ")
    for fmt, n in ((TS_FMT, 19), ("%Y-%m-%d %H:%M", 16)):
        try:
            return datetime.strptime(t[:n], fmt)
        except ValueError:
            continue
    return None


def fmt_ts(dt) -> str:
    return dt.strftime(TS_FMT) if dt else ""


def age_sec(now, dt):
    return None if dt is None else max(0.0, (now - dt).total_seconds())


def fmt_dur(sec) -> str:
    if sec is None:
        return "알 수 없음"
    sec = int(sec)
    if sec < 60:
        return f"{sec}초"
    if sec < 3600:
        return f"{sec // 60}분 {sec % 60}초" if sec % 60 else f"{sec // 60}분"
    if sec < 86400:
        return f"{sec // 3600}시간 {(sec % 3600) // 60}분"
    return f"{sec // 86400}일 {(sec % 86400) // 3600}시간"


# ---- 비밀값 가리기: 화면·DB·로그에 키/토큰이 남지 않게 한다 -------------------------------------------
_KV = re.compile(r"(?i)\b(api[_-]?key|token|secret|password|passwd|authorization)\b(\s*[=:]\s*)[\"']?(?:bearer\s+)?[^\s\"',}]{6,}")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{6,}")
_KNOWN = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\bsk-[0-9A-Za-z_\-]{16,}"),
    re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}"),
    re.compile(r"\bxox[abprs]-[0-9A-Za-z\-]{10,}"),
]
_LONG = re.compile(r"[A-Za-z0-9_\-]{32,}")


def _long_token(m):
    t = m.group(0)
    # 대소문자와 숫자가 모두 섞인 긴 문자열만 토큰으로 본다(작업 파일 이름은 소문자+밑줄이라 해당 없음)
    if t.count("_") <= 2 and re.search(r"[a-z]", t) and re.search(r"[A-Z]", t) and re.search(r"\d", t):
        return "***"
    return t


def mask_secrets(text) -> str:
    s = "" if text is None else str(text)
    s = _KV.sub(lambda m: f"{m.group(1)}{m.group(2)}***", s)
    s = _BEARER.sub("Bearer ***", s)
    for p in _KNOWN:
        s = p.sub("***", s)
    return _LONG.sub(_long_token, s)


# ---- 안전한 읽기 ---------------------------------------------------------------------------------------
def read_json(path, retries: int = 2):
    """쓰는 도중 읽어서 JSON 이 깨져 보일 수 있으니 짧게 재시도한다. 파일이 없으면 FileNotFoundError."""
    last = None
    for _ in range(retries + 1):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            last = e
            time.sleep(0.3)
    raise last


def tail_lines(path, max_bytes: int = 262144) -> list[str]:
    """파일 끝부분의 줄들. 깨진 글자는 대체 문자로 읽는다."""
    p = Path(path)
    size = p.stat().st_size
    with open(p, "rb") as f:
        if size > max_bytes:
            f.seek(size - max_bytes)
        data = f.read()
    lines = data.decode("utf-8", errors="replace").splitlines()
    if size > max_bytes and lines:
        lines = lines[1:]  # 잘린 첫 줄 버림
    return lines
