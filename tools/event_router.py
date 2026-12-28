"""실시간 이벤트 관제탑 v1 (Prod 승격 2026-12-26). 워커가 emit_event() 로 호출한다.

사용:
  python tools/event_router.py emit event.json [--adapters telegram,github] [--dry]
  python tools/event_router.py smoke            # 가짜 스모크 1건 실발송
텔레그램: type=info(단순 접수 로그)는 제외, done/error/stuck/smoke 만. GitHub #1 은 전부 영구 기록.
토픽 방 분리: TG_TOPIC_ALERTS/PREVIEW/PUBLISH/OPS/CHAT(숫자 thread id, 구 SYSTEM/VIDEO/REVENUE/S10 호환). 미설정이면 기본 방.
생성·매핑: python scripts/tg_topic_setup.py [--create]
표준 이벤트: event_id, ts, source, type, task_id, summary_3lines, artifacts, suggested_next
어댑터별 중복 차단(dedup_state.json). 모든 외부 실패는 예외 없이 결과 dict 로 반환.
텔레그램 자격은 tools/telegram_notify.py 가 읽는다(이 파일은 값을 다루지 않는다).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEDUP_PATH = ROOT / "logs" / "event_router_dedup.json"
STUCK_MIN = 45            # 이 시간(분) 이상 도는 task 는 stuck 이벤트
# 토픽 키 자리(값은 환경변수 또는 텔레그램 설정 파일, 비어 있으면 기본 방)
TOPIC_ENV = {"alerts": "TG_TOPIC_ALERTS", "preview": "TG_TOPIC_PREVIEW",
             "publish": "TG_TOPIC_PUBLISH", "ops": "TG_TOPIC_OPS", "chat": "TG_TOPIC_CHAT",
             # 구 키(호환)
             "system": "TG_TOPIC_SYSTEM", "video": "TG_TOPIC_VIDEO",
             "revenue": "TG_TOPIC_REVENUE", "s10": "TG_TOPIC_S10"}
# 키가 설정 안 됐을 때 대신 시도할 키(없으면 기본 방)
TOPIC_FALLBACK = {"video": "preview", "revenue": "publish", "s10": "ops", "system": "ops"}
TELEGRAM_SKIP_TYPES = {"info"}
# 타입 → 기본 토픽(ev["topic"] 명시가 우선)
TYPE_TOPIC = {"error": "alerts", "stuck": "alerts", "warn": "alerts", "preview": "preview",
              "publish": "publish", "ops": "ops", "smoke": "ops", "done": "chat"}
# PC 피클 0초 직통: 토픽 alerts → [EVENT_ALERT], publish → [EVENT_DONE] (그 외는 직통 없음)
PICKLE_TAG = {"alerts": "EVENT_ALERT", "publish": "EVENT_DONE"}
PICKLE_DIR = ROOT / "logs" / "pickle_ping"
FLOOD_SEC = 600           # 같은 task·type·내용이 이 시간 안에 또 오면 폭주로 보고 차단

REQUIRED = ("event_id", "ts", "source", "type", "task_id", "summary_3lines", "artifacts", "suggested_next")
TYPES = {"done", "error", "stuck", "info", "smoke", "preview", "publish", "ops", "warn"}
MIN_FILE_BYTES = 1


class SchemaError(ValueError):
    pass


def validate_event(ev) -> dict:
    if not isinstance(ev, dict):
        raise SchemaError("event must be object")
    missing = [k for k in REQUIRED if k not in ev]
    if missing:
        raise SchemaError(f"missing: {','.join(missing)}")
    for k in ("event_id", "ts", "source", "type", "task_id"):
        if not isinstance(ev[k], str) or not ev[k].strip():
            raise SchemaError(f"{k} must be non-empty string")
    if ev["type"] not in TYPES:
        raise SchemaError(f"type must be one of {sorted(TYPES)}")
    s = ev["summary_3lines"]
    if isinstance(s, str):
        s = s.splitlines()
    if not isinstance(s, list) or not (1 <= len(s) <= 3) or not all(isinstance(x, str) for x in s):
        raise SchemaError("summary_3lines must be 1~3 strings")
    if not isinstance(ev["artifacts"], list) or not all(isinstance(x, str) for x in ev["artifacts"]):
        raise SchemaError("artifacts must be list[str]")
    if not isinstance(ev["suggested_next"], str):
        raise SchemaError("suggested_next must be string")
    try:
        datetime.fromisoformat(ev["ts"])
    except ValueError:
        raise SchemaError("ts must be ISO8601")
    return {**ev, "summary_3lines": s}


# ---------- 0원 1차 판단 ----------
_HUMAN = ("login", "로그인", "2fa", "2단계", "captcha", "결제", "payment", "permission", "권한")
_CLAUDE = ("traceback", "assert", "logic", "설계", "design", "refactor", "syntaxerror", "typeerror", "keyerror")
_LOCAL = ("timeout", "timed out", "connection", "network", "429", "503", "rate limit", "oom", "busy", "lock", "일시")


def classify_failure(ev: dict) -> str:
    text = " ".join(ev["summary_3lines"]).lower()
    if any(k in text for k in _HUMAN):
        return "need_human"
    if any(k in text for k in _LOCAL):
        return "retryable_local"
    if any(k in text for k in _CLAUDE):
        return "need_claude"
    return "need_claude" if ev["type"] == "stuck" else "retryable_local"


def check_artifacts(paths: list[str]) -> dict:
    rows = []
    for p in paths:
        pp = Path(p)
        ok = pp.is_file() and pp.stat().st_size >= MIN_FILE_BYTES
        rows.append({"path": p, "exists": pp.exists(), "size": pp.stat().st_size if pp.is_file() else 0, "ok": ok})
    return {"verdict": "PASS" if rows and all(r["ok"] for r in rows) else "FAIL", "files": rows}


def first_judgement(ev: dict) -> dict:
    t = ev["type"]
    if t == "done" and ev["artifacts"]:
        return {"kind": "artifact_check", **check_artifacts(ev["artifacts"])}
    if t in ("error", "stuck"):
        return {"kind": "triage", "tag": classify_failure(ev)}
    return {"kind": "none"}


def render_text(ev: dict, judgement: dict) -> str:
    lines = [f"[{ev['type'].upper()}] {ev['task_id']} ({ev['source']})", *ev["summary_3lines"]]
    if judgement.get("kind") == "artifact_check":
        lines.append(f"산출물 점검: {judgement['verdict']}")
    elif judgement.get("kind") == "triage":
        lines.append(f"분류: {judgement['tag']}")
    if ev["suggested_next"]:
        lines.append(f"다음: {ev['suggested_next']}")
    lines.append(f"id={ev['event_id']}")
    return "\n".join(lines)


# ---------- 어댑터 ----------
def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def topic_name(ev: dict) -> str:
    n = str(ev.get("topic") or "").lower()
    return n or TYPE_TOPIC.get(ev.get("type"), "chat")


def topic_thread_id(ev: dict, tn=None) -> int | None:
    """토픽 결정 → TG_TOPIC_* 숫자. 미설정/오류면 None=기본 방(폴백).
    ev['topic'] 명시 우선(alerts|preview|publish|ops|chat, 구 system|video|revenue|s10).
    없으면 error/stuck→alerts, smoke→ops, 그 외(done)→chat."""
    name = str(ev.get("topic") or "").lower()
    if not name:
        name = TYPE_TOPIC.get(ev.get("type"), "chat")
    seen = set()
    while name and name not in seen and name in TOPIC_ENV:
        seen.add(name)
        key = TOPIC_ENV[name]
        val = os.environ.get(key, "")
        if not val and tn is not None:
            try:
                val = tn._read_env().get(key, "")
            except Exception:
                val = ""
        if str(val).strip().isdigit():
            return int(val)
        name = TOPIC_FALLBACK.get(name, "")
    return None


def telegram_adapter(ev: dict, text: str) -> dict:
    """기존 tools/telegram_notify.py 재사용. 이미지 산출물이 있으면 사진/문서로, 없으면 텍스트."""
    if ev["type"] in TELEGRAM_SKIP_TYPES:
        return {"ok": False, "skipped": True, "error": "type_excluded"}
    tn = _load(ROOT / "tools" / "telegram_notify.py", "telegram_notify")
    tid = topic_thread_id(ev, tn)
    img = next((a for a in ev["artifacts"] if Path(a).suffix.lower() in (".png", ".jpg", ".jpeg")
                and Path(a).is_file()), None)
    if img:
        info = tn.send_video_verbose(img, caption=text, thread_id=tid)
        return {"ok": info["ok"], "error": info["error"] or (None if info["ok"] else info["description"])}
    ok = tn.send_text(text, thread_id=tid)
    return {"ok": ok, "error": None if ok else "send_failed"}


def github_adapter(ev: dict, text: str) -> dict:
    """채팅방 이슈(#1) 영구 기록. 기존 github_chat_worker 재사용."""
    try:
        w = _load(ROOT / "scripts" / "github_chat_worker.py", "github_chat_worker")
        w.post_comment(w.load_room(), f"📡 이벤트\n{text}", "event_router")
        return {"ok": True, "error": None}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}


def pickle_webhook_adapter(ev: dict, text: str) -> dict:
    """PC 피클 0초 직통. alerts→[EVENT_ALERT], publish→[EVENT_DONE] 줄을 logs/pickle_ping/ 에 즉시 기록하고,
    PICKLE_WEBHOOK_URL 이 있으면 같은 줄을 POST 한다. 직통 대상이 아닌 토픽은 skipped."""
    tag = PICKLE_TAG.get(topic_name(ev))
    if not tag:
        return {"ok": False, "skipped": True, "error": "not_direct_topic"}
    if ev.get("type") in ("error", "stuck") and ev.get("auto_diag_pending"):
        return {"ok": False, "skipped": True, "error": "auto_diag_first_pass_silent"}
    line =f"[{tag}] {ev['event_id']} {ev['task_id']} | " + " / ".join(ev["summary_3lines"])
    url = os.environ.get("PICKLE_WEBHOOK_URL", "").strip()
    try:
        PICKLE_DIR.mkdir(parents=True, exist_ok=True)
        with open(PICKLE_DIR / "latest.log", "a", encoding="utf-8") as f:
            f.write(f"{ev['ts']} {line}\n")
        if not url:
            return {"ok": True, "error": None, "via": "file"}
        body = json.dumps({**ev, "tag": tag, "line": line}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return {"ok": 200 <= r.status < 300, "error": None, "via": "webhook"}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}


ADAPTERS = {"telegram": telegram_adapter, "github": github_adapter, "pickle_webhook": pickle_webhook_adapter}


# ---------- 중복 차단 ----------
def load_dedup(path: Path = DEDUP_PATH) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_dedup(d: dict, path: Path = DEDUP_PATH) -> None:
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def dispatch(ev: dict, adapters: dict | None = None, dedup_path: Path = DEDUP_PATH) -> dict:
    """검증→1차 판단→어댑터별 발송. 성공한 (event_id, adapter) 쌍만 dedup 에 기록."""
    ev = validate_event(ev)
    adapters = ADAPTERS if adapters is None else adapters
    judgement = first_judgement(ev)
    text = render_text(ev, judgement)
    state = load_dedup(dedup_path)
    fkey = "_flood:" + hashlib.sha1(f"{ev['task_id']}|{ev['type']}|{'/'.join(ev['summary_3lines'])}".encode("utf-8")).hexdigest()[:16]
    now = time.time()
    if ev["type"] in ("error", "stuck", "warn") and now - float(state.get(fkey, 0) or 0) < FLOOD_SEC \
            and ev["event_id"] not in state:
        return {"event_id": ev["event_id"], "judgement": judgement,
                "results": {"flood": {"ok": False, "skipped": True, "error": "flood_suppressed"}}}
    done = set(state.get(ev["event_id"], []))
    results: dict = {}
    for name, fn in adapters.items():
        if name in done:
            results[name] = {"ok": False, "skipped": True, "error": "duplicate"}
            continue
        try:
            r = fn(ev, text)
        except Exception as e:  # 한 어댑터 실패가 다른 어댑터를 막지 않는다
            r = {"ok": False, "error": type(e).__name__}
        results[name] = r
        if r.get("ok"):
            done.add(name)
    if done:
        state[ev["event_id"]] = sorted(done)
        state[fkey] = now
        for k in [k for k, v in state.items() if k.startswith("_flood:") and now - float(v or 0) > 86400]:
            del state[k]
        save_dedup(state, dedup_path)
    return {"event_id": ev["event_id"], "judgement": judgement, "results": results}


def emit_event(type_: str, task_id: str, summary: list[str], source: str = "worker", *,
               artifacts: list[str] | None = None, suggested_next: str = "", topic: str = "",
               event_id: str | None = None, wait: bool = False,
               adapters: tuple = ("telegram", "github", "pickle_webhook")) -> None:
    """워커용 한 줄 진입점. 예외를 던지지 않고, 기본은 데몬 스레드로 비차단 발송."""
    def _go():
        try:
            ev = {"event_id": event_id or f"{task_id}_{type_}", "ts": datetime.now().isoformat(timespec="seconds"),
                  "source": source, "type": type_, "task_id": str(task_id), "summary_3lines": summary[:3] or ["-"],
                  "artifacts": artifacts or [], "suggested_next": suggested_next, "topic": topic}
            dispatch(ev, {k: ADAPTERS[k] for k in adapters})
        except Exception:
            pass
    if wait:
        _go()
    else:
        import threading
        threading.Thread(target=_go, daemon=True, name="event_router").start()


def emit_alert(task_id, summary, **kw):      # 실패·오류·중단·보안/캡차 → ALERTS + 피클 [EVENT_ALERT]
    emit_event("error", task_id, summary, topic="alerts", **kw)


def emit_preview(task_id, summary, artifacts=None, **kw):   # 영상/스틸 미리보기 완료 → PREVIEW
    emit_event("preview", task_id, summary, artifacts=artifacts, topic="preview", **kw)


def emit_publish(task_id, summary, **kw):    # 발행 완료·승인 큐 등록 → PUBLISH + 피클 [EVENT_DONE]
    emit_event("publish", task_id, summary, topic="publish", **kw)


def emit_ops(task_id, summary, **kw):        # 운영 로그·전환 추적·워커 상태 → OPS
    emit_event("ops", task_id, summary, topic="ops", **kw)


def smoke_event() -> dict:
    return {"event_id": "smoke_20261225_001", "ts": datetime.now().isoformat(timespec="seconds"),
            "source": "event_router_test", "type": "smoke", "task_id": "8069316993",
            "summary_3lines": ["event_router v1 라이브 스모크", "가짜 이벤트 1건(텔레그램+GitHub #1)", "정상 도착하면 PASS"],
            "artifacts": [], "suggested_next": "Test 검증 후 Prod 승격 검토"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("emit")
    e.add_argument("file")
    e.add_argument("--adapters", default="")
    e.add_argument("--dry", action="store_true")
    sub.add_parser("smoke")
    a = ap.parse_args(argv)
    if a.cmd == "smoke":
        ev, ad = smoke_event(), {k: ADAPTERS[k] for k in ("telegram", "github")}
    else:
        ev = json.loads(Path(a.file).read_text(encoding="utf-8-sig"))
        names = [n for n in a.adapters.split(",") if n] or list(ADAPTERS)
        ad = {n: ADAPTERS[n] for n in names}
        if a.dry:
            ad = {n: (lambda _e, _t: {"ok": True, "dry": True}) for n in ad}
    out = dispatch(ev, ad)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if all(r.get("ok") or r.get("skipped") for r in out["results"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
