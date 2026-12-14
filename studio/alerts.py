"""#295 실패 감지 신호. queue/alerts/latest.json 에 마지막 실패 1건만 남기고, 커밋 메시지에 [ALERT:<kind>] 태그를 붙인다.
어떤 예외도 밖으로 던지지 않는다(워커·blog_auto 를 죽이지 않는다)."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

KINDS = {"dead_letter", "qc_failed", "upload_failed", "pin_fail", "review_failed", "fact_check_failed",
         "publish_failed", "llm_unavailable", "needs_login", "blogger_needs_setup", "preflight_failed"}
HISTORY_MAX = 200


def _dir(root) -> Path:
    if root is None:
        from studio.queue import model
        root = model.ROOT
    return Path(root) / "queue" / "alerts"


def _slug(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z_-]+", "", str(s).replace(" ", "_"))[:40] or "x"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _write(p: Path, text: str) -> None:
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, p)


def _read(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def record(kind, subject, reason, report_path="", *, source, day="", root=None, now=None):
    """새 실패면 latest.json·history.jsonl 에 기록하고 dict, 같은 건이면 None."""
    try:
        kind = kind if kind in KINDS else "other"
        now = now or datetime.now().astimezone()
        day = day or f"{now:%Y-%m-%d}"
        reason = str(reason or "")[:160]
        subject = str(subject or "")
        sig = (kind, subject, _norm(reason))
        aid = f"{now:%Y%m%dT%H%M%S}-{kind}-{_slug(subject)}-{hashlib.sha1(f'{kind}|{subject}|{reason}'.encode()).hexdigest()[:6]}"
        d = _dir(root)
        d.mkdir(parents=True, exist_ok=True)
        latest, hist = d / "latest.json", d / "history.jsonl"
        rows = []
        if hist.is_file():
            for ln in hist.read_text(encoding="utf-8").splitlines():
                try:
                    rows.append(json.loads(ln))
                except ValueError:
                    pass
        cur = _read(latest)
        for r in ([cur] if cur else []) + rows:
            if r.get("id") == aid or (r.get("day") == day and (r.get("kind"), r.get("subject"), _norm(r.get("reason"))) == sig):
                return None
        rec = {"schema": "queue_alert_v1", "id": aid, "at": now.isoformat(timespec="seconds"), "kind": kind, "source": source,
               "subject": subject, "day": day, "reason": reason, "report_path": str(report_path or "").replace("\\", "/")}
        rows.append(rec)
        _write(hist, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[-HISTORY_MAX:]))
        _write(latest, json.dumps({**rec, "tagged": False}, ensure_ascii=False, indent=1))
        return rec
    except Exception as e:
        print(f"[alerts] 기록 실패(무시): {type(e).__name__}", flush=True)
        return None


def take_tag(root=None) -> str:
    try:
        latest = _dir(root) / "latest.json"
        cur = _read(latest)
        if not cur or cur.get("tagged"):
            return ""
        cur["tagged"] = True
        _write(latest, json.dumps(cur, ensure_ascii=False, indent=1))
        return f"[ALERT:{cur.get('kind', 'other')}] "
    except Exception:
        return ""
