"""롤링/토큰 한도 소진 시 실패 처리 대신 paused_quota/ 에 보존 → 리셋 후 자동 재투입."""
from __future__ import annotations
import json, re, shutil, time
from datetime import datetime, timedelta
from pathlib import Path

PAT = re.compile(r"rate.?limit|usage limit|limit reached|quota|resets? at|\b429\b|too many requests", re.I)
RESET = re.compile(r"resets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", re.I)
MAX_RETRY, DEFAULT_WAIT = 2, timedelta(minutes=15)


def is_quota_error(text: str) -> bool:
    return bool(PAT.search(text or ""))


def parse_resume_at(text: str, now: datetime | None = None) -> datetime:
    """'resets at 3:10am' 류 파싱. 실패하면 now+15분."""
    now = now or datetime.now()
    m = RESET.search(text or "")
    try:
        if m:
            h, mi, ap = int(m[1]), int(m[2] or 0), (m[3] or "").lower()
            if ap == "pm" and h < 12:
                h += 12
            elif ap == "am" and h == 12:
                h = 0
            t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
            if t <= now:
                t += timedelta(days=1)
            return t + timedelta(minutes=1)
    except ValueError:
        pass
    return now + DEFAULT_WAIT


def park(q: Path, f: Path, err: str, now: datetime | None = None) -> Path:
    """f(원본 주문) 를 paused_quota/ 로 옮기고 메타(.meta.json)를 남긴다."""
    now = now or datetime.now()
    d = Path(q) / "paused_quota"
    d.mkdir(parents=True, exist_ok=True)
    meta = d / (f.name + ".meta.json")
    retry = json.loads(meta.read_text("utf-8")).get("retry", 0) + 1 if meta.exists() else 0
    if retry > MAX_RETRY:
        return f  # 재시도 초과: 호출측이 일반 실패 처리
    shutil.move(str(f), str(d / f.name))
    meta.write_text(json.dumps({"origin": f.parent.name, "parked_at": now.isoformat(),
                                "resume_at": parse_resume_at(err, now).isoformat(), "retry": retry,
                                "err": err[:200]}, ensure_ascii=False), "utf-8")
    return d / f.name


def resume_due(q: Path, now: datetime | None = None, inbox: str | None = None) -> list[str]:
    """resume_at<=now 인 항목을 원래 폴더(또는 inbox)로 되돌린다. 락 파일로 중복 실행 방지."""
    now = now or datetime.now()
    d = Path(q) / "paused_quota"
    lock, out = d / ".resume.lock", []
    if not d.is_dir():
        return out
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime < 60:
            return out
        lock.write_text(str(time.time()))
        for meta in d.glob("*.meta.json"):
            m = json.loads(meta.read_text("utf-8"))
            src = d / meta.name[: -len(".meta.json")]
            if not m.get("resumed") and datetime.fromisoformat(m["resume_at"]) <= now and src.exists():
                dst = Path(q) / (inbox or m.get("origin") or "inbox")
                dst.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst / src.name))
                m["resumed"] = True  # retry 횟수는 유지, 재투입 표시
                meta.write_text(json.dumps(m, ensure_ascii=False), "utf-8")
                out.append(src.name)
    finally:
        lock.unlink(missing_ok=True)
    return out
