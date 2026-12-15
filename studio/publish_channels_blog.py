from __future__ import annotations

import json
import pathlib
import datetime

def blogger_status(*, root: pathlib.Path, now: datetime.datetime) -> dict:
    status_path = root / "blog_auto" / "state" / "status.json"
    
    try:
        with status_path.open() as f:
            slots = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {
            "channel": "blogger",
            "ok": False,
            "state": "none",
            "last": {"at": "", "url": "", "error": "파일을 찾을 수 없거나 형식이 잘못되었습니다."},
            "items": [],
            "pending": 0,
            "error": "파일을 찾을 수 없거나 형식이 잘못되었습니다."
        }
    
    day = str(slots.get("day", ""))
    slot = (slots.get("slots") or {}).get("blogger_0800")
    if slot and day == now.strftime("%Y-%m-%d"):
        state = slot.get("state")
        url = slot.get("url", "")
        error = slot.get("error", "")
        items = [{"slot": "blogger_0800", "state": state, "url": url, "error": error}]
        ok = state == "published"
        last = {"at": day, "url": url, "error": error}
    else:
        items = []
        ok = False
        last = {"at": "", "url": "", "error": "날짜가 일치하지 않습니다."}
    
    try:
        from studio.tools import blogger_indexing as bi
        st = bi.load_state()
        index = {"tracked": len(st)}
    except Exception:
        index = {}
    
    return {
        "channel": "blogger",
        "ok": ok,
        "state": "published" if ok else "failed",
        "last": last,
        "items": items,
        "pending": 0,
        "error": "",
        "index": index
    }

def littly_status(*, root: pathlib.Path, now: datetime.datetime) -> dict:
    report_path = root / "rendered" / "littly_sync_report.json"
    
    try:
        with report_path.open() as f:
            report = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {
            "channel": "littly",
            "ok": False,
            "state": "none",
            "last": {"at": "", "url": "", "error": "리포트 없음"},
            "items": [],
            "pending": 0,
            "error": "리포트 없음"
        }
    
    ok = report.get("ok", False)
    error = report.get("error", "")
    finished_at = report.get("finished_at", "")
    items = [{"number": 1, "title": "샘플 제목", "ok": ok, "error": error}]
    state = "published" if ok else "failed"
    
    return {
        "channel": "littly",
        "ok": ok,
        "state": state,
        "last": {"at": finished_at, "url": "", "error": error},
        "items": items,
        "pending": 0,
        "error": error
    }