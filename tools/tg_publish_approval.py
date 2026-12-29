"""텔레그램 1탭 승인·긴급배포·보류 버튼 (본인 전용).

- send_pending(): TG_TOPIC_PUBLISH 방에 대기 큐 항목별 [✅ 승인 발행][🚨 긴급배포][❌ 보류] 인라인 버튼 발송.
- handle_callback(): 기존 telegram_bridge 폴러가 callback_query 를 넘겨준다(새 폴러 없음).
  본인 확인: callback_query.from.id ∈ TELEGRAM_OWNER_USER_ID(비면 전부 거부) · 봇 거부 · 지정 chat 의 메시지만.
  통과하면 approved_publish.approve_tg → verify(TTL 24h·다이제스트·QA 재검증) → exec_entry 1회 → 결과 회신.
  긴급배포 = 승인 발행과 같되 유튜브는 일부공개 1시간 대기 없이 곧바로 공개 전환까지.
- 중복 방지: callback_query.id 와 큐 ID 를 state/approved_publish/tg_callbacks.json 에 먼저 기록(claim)한 뒤 실행.
토큰·chat_id 값은 출력하지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "scripts"))
import telegram_notify as tn  # noqa: E402
import tg_topic_router as tr  # noqa: E402
import approved_publish as ap  # noqa: E402

STATE = ap.BASE / "tg_callbacks.json"
DONE_STAGES = ("unlisted_done", "public_done", "published", "synced", "verified", "deleted", "updated", "taken_down",
               "visibility_set", "purged", "private_done")  # r2 버튼: 완료 뒤 재발송·재실행 방지
ACTS = {"ok": "승인 발행", "urg": "긴급배포", "hold": "보류"}


def _env() -> dict:
    return tn._read_env() | dict(os.environ)


def key_of(entry_id: str) -> str:
    return hashlib.sha1(entry_id.encode("utf-8")).hexdigest()[:12]   # callback_data 64바이트 제한


CH_LABEL = {"naver_blog": "🟢 네이버 블로그", "blogger": "🟠 블로거", "naver_clip": "🎬 네이버 클립", "youtube": "▶️ 유튜브",
            "naver_blog_delete": "🟢 네이버 블로그", "littly_edit": "🔗 리틀리"}
ACT_KO = {"update": "수정", "delete": "삭제", "takedown": "삭제"}


def describe(entry: dict) -> dict:
    """버튼 메시지용 한글 요약: 채널·동작·제목·상태·짧은 ID."""
    kind = entry.get("kind", "")
    if kind in ap.CH_KINDS:
        ch, act, _ = ap.CH_KINDS[kind]
        label, verb = CH_LABEL.get(ch, ch), ACT_KO.get(act, act)
        is_test = str(entry.get("expected_title") or entry.get("title") or "").lstrip().upper().startswith("[TEST]")
        is_draft = entry.get("mode") == "draft" or (isinstance(entry.get("spec"), dict) and entry["spec"].get("mode") == "draft")
        state = ("테스트 글 수정" if is_test else "초안 수정(공개 아님)" if is_draft else "공개 글 수정") if act == "update" \
            else "비공개전환" if ch == "youtube" and act == "visibility" else "테스트 글 삭제" if is_test else "삭제"
        if ch == "youtube" and act == "visibility":
            verb = "비공개전환"
            vis = (entry.get("spec") or {}).get("visibility") if isinstance(entry.get("spec"), dict) else None
            state = {"unlisted": "일부공개로 전환", "private": "비공개로 전환", "public": "공개로 전환"}.get(vis, state)
        elif act == "purge":
            verb, state = "삭제", "영구삭제(비공개+제목일치 시에만)"
    elif kind == "naver_clip_upload":
        label, verb, state = CH_LABEL["naver_clip"], "등록", "임시저장(공개 아님)"
    elif kind == "naver_blog_delete":
        label, verb, state = CH_LABEL[kind], "삭제", "삭제"
    elif kind in ap.YT_KINDS:
        label, verb, state = "▶️ 유튜브 " + str(entry.get("channel", "")).strip(), "등록", \
            "비공개 업로드(공개 안 됨)" if ap.entry_is_test_dummy(entry) else "일부공개→공개 예약"
    elif kind == "littly_edit":
        label, verb, state = CH_LABEL[kind], "수정", "공개"
    elif kind == "blogger":
        label, verb, state = CH_LABEL["blogger"], "등록", "공개"
    else:
        label, verb, state = CH_LABEL.get(kind, kind), "등록", "공개" if entry.get("mode") != "draft" else "임시저장"
    title = entry.get("expected_title") or entry.get("title") or (f"리틀리 [{entry['number']:02d}]" if entry.get("number") else "-")
    ident = str(entry.get("post_id") or entry.get("id", ""))
    return {"label": label.strip(), "verb": verb, "title": str(title), "state": state,
            "id": ident if len(ident) <= 24 else ident[:10] + "…" + ident[-10:]}


def header_text(entry: dict) -> str:
    d = describe(entry)
    return (f"{d['label']} · [{d['verb']}]\n제목: {d['title'][:80]}\n상태: {d['state']}\nID: {d['id']}")


def keyboard(entry_id: str, entry: dict | None = None) -> dict:
    k = key_of(entry_id)
    verb = describe(entry)["verb"] if entry else "발행"
    ok = {"수정": "✅ 수정 실행", "삭제": "🗑 삭제 실행", "비공개전환": "🔒 비공개전환 실행"}.get(verb, "✅ 승인 발행")
    return {"inline_keyboard": [[{"text": ok, "callback_data": f"pub:ok:{k}"},
                                 {"text": "🚨 긴급배포", "callback_data": f"pub:urg:{k}"},
                                 {"text": "❌ 취소", "callback_data": f"pub:hold:{k}"}]]}


def load_state(path: Path | None = None) -> dict:
    d = ap.read_json(path or STATE, {}) or {}
    d.setdefault("seen_cb", [])
    d.setdefault("claimed", {})
    d.setdefault("sent", {})
    return d


def save_state(d: dict, path: Path | None = None) -> None:
    d["seen_cb"] = d["seen_cb"][-500:]
    ap.write_json(path or STATE, d)


def _api(method: str, body: dict) -> dict:
    tok, _ = tn._creds()
    tok = os.environ.get("TELEGRAM_BOT_TOKEN") or tok
    req = urllib.request.Request(tn.API.format(token=tok, method=method), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def publish_thread(env: dict | None = None) -> int | None:
    v = str((env or _env()).get("TG_TOPIC_PUBLISH", "")).strip()
    return int(v) if v.isdigit() else None


def send_text(text: str) -> bool:
    return tn.send_text(text, thread_id=publish_thread())


def send_buttons(entry: dict) -> bool:
    env = _env()
    _, cid = tn._creds()
    body = {"chat_id": os.environ.get("TELEGRAM_CHAT_ID") or cid, "reply_markup": keyboard(entry["id"], entry),
            "text": (header_text(entry) + "\n\n" + "\n".join(ap.plan_lines(entry)) + "\n(" + entry["id"] + ")")[:4000]}
    tid = publish_thread(env)
    if tid:
        body["message_thread_id"] = tid
    try:
        return bool(_api("sendMessage", body).get("ok"))
    except Exception:  # noqa: BLE001
        return False


def pending_entries(queue_dir: Path | None = None, runs_dir: Path | None = None) -> list[dict]:
    out = []
    for e in ap.load_entries(queue_dir=queue_dir):
        rec = ap.read_json(ap.run_path(e["id"], runs_dir), {}) or {}
        if rec.get("stage") not in DONE_STAGES:
            out.append(e)
    return out


def _default_precheck(entry: dict) -> dict:
    from tools import publish_precheck
    return publish_precheck.precheck(entry)


def auto_run(entry: dict, *, send=None, spawn=None, state_path: Path | None = None, executor=None,
             now_fn=ap.now) -> bool:
    """is_safe_auto_test 통과 항목만 버튼 없이 자동 승인→실행→결과 회신. 아니면 False(→ 버튼 발송).
    이미 처리·점유된 항목은 다시 실행하지 않는다."""
    send = send or send_text
    spawn = spawn or _spawn
    if not ap.is_safe_auto_test(entry):
        return False
    st = load_state(state_path)
    if entry["id"] in st["claimed"]:
        return False
    st["claimed"][entry["id"]] = {"act": "auto", "uid": "auto_test", "at": now_fn().strftime(ap.FMT)}  # 실행 전에 먼저 기록
    save_state(st, state_path)
    try:
        ap.approve_auto_test(entry, at=now_fn())
    except PermissionError:
        return False
    _safe(send, f"🤖 [TEST] 자동 승인 {entry['id']} — 버튼 없이 실행합니다")

    def job():
        try:
            _safe(send, run_job(entry, False, executor))
        except Exception as exc:  # noqa: BLE001
            _safe(send, f"❌ 자동 실행 오류 {entry['id']} ({type(exc).__name__})")
    spawn(job)
    return True


def send_pending(only: str | None = None, *, send=send_buttons, state_path: Path | None = None,
                 entries: list[dict] | None = None, precheck=None, auto=None) -> list[str]:
    """아직 버튼을 안 보낸(또는 내용이 바뀐) 대기 항목에만 버튼 발송. 반환: 보낸 큐 ID.
    [TEST] 자동 승인 대상은 버튼 대신 auto_run 으로 처리(실제 발송 경로일 때만 — send 를 바꿔 끼운 테스트는 건드리지 않는다)."""
    use_auto = auto if auto is not None else (send is send_buttons)
    st = load_state(state_path)
    sent = []
    for e in (entries if entries is not None else pending_entries()):
        if only and e["id"] != only:
            continue
        dg = ap.entry_digest(e)
        if e["id"] in st["claimed"] or st["sent"].get(e["id"]) == dg:
            continue
        if use_auto and auto_run(e, state_path=state_path):
            sent.append(e["id"])
            st = load_state(state_path)   # auto_run 이 claimed 를 갱신했다
            continue
        pre = (precheck or _default_precheck)(e)
        if not pre.get("ok"):  # 터질 버튼은 발송 차단(같은 내용이면 재알림 없음)
            if st.setdefault("blocked", {}).get(e["id"]) != dg:
                st["blocked"][e["id"]] = dg
                _safe(send_text, f"🚫 전송 차단: {str((pre.get('problems') or ['원인 불명'])[0])[:200]} ({e['id']})")
            continue
        st.setdefault("blocked", {}).pop(e["id"], None)
        if send(e):
            st["sent"][e["id"]] = dg
            sent.append(e["id"])
    save_state(st, state_path)
    return sent


def result_text(entry_id: str, out: dict, urgent_note: str = "") -> str:
    timing = f"\n⏱ 대기 {out['wait_s']}초 · 실행 {out['run_s']}초" if "wait_s" in out else ""
    if out.get("stage") in ("failed", "public_failed"):
        tail = str(out.get("error_tail") or "").strip()
        where = f"\n오류 위치: {tail[-240:]}" if tail else "\n오류 위치: 기록 없음(logs·run.json 확인)"
        return (f"❌ 발행 실패 {entry_id}\n단계={out.get('stage')} rc={out.get('rc', out.get('public_rc', '?'))}"
                f"{where}{timing}{urgent_note}")
    url = out.get("url") or ""
    return f"✅ 발행 처리 {entry_id}\n단계={out.get('stage')}" + (f"\n{url}" if url else "") + timing + urgent_note


def run_job(entry: dict, urgent: bool, execute=None, public=None) -> str:
    """승인 이후 1회 실행 → 회신 문구. verify 거부도 문구로 돌려준다."""
    execute = execute or ap.exec_entry
    why = ap.verify(entry)
    if why:
        return f"⛔ 거부 {entry['id']}\n" + " / ".join(why)
    out = execute(entry)
    note = ""
    if urgent and entry["kind"] in ap.YT_KINDS and out.get("stage") == "unlisted_done" and not ap.entry_is_test_dummy(entry):
        public = public or (lambda e: ap.exec_econ_public(e, at=ap.now() + timedelta(days=3650)))
        out = public(entry)
        note = "\n🚨 긴급: 1시간 대기 없이 공개 전환 시도"
    return result_text(entry["id"], out, note)


def _spawn(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


def handle_callback(cb: dict, owner_chat: str, users: set[str], *, send=send_text, answer=None,
                    spawn=_spawn, entries: list[dict] | None = None, state_path: Path | None = None,
                    executor=None, public=None, now_fn=ap.now) -> str:
    """반환: 'ignored'|'bad'|'dup'|'hold'|'started'. 본인 아니면 'ignored'(응답·부작용 0)."""
    frm = cb.get("from") or {}
    msg = cb.get("message") or {}
    uid = str(frm.get("id", ""))
    if (not users or not uid or uid not in users or frm.get("is_bot")
            or not owner_chat or str((msg.get("chat") or {}).get("id", "")) != str(owner_chat)):
        return "ignored"
    answer = answer or (lambda t: _api("answerCallbackQuery", {"callback_query_id": cb.get("id"), "text": t[:150]}))
    parts = str(cb.get("data", "")).split(":")
    if len(parts) != 3 or parts[0] != "pub" or parts[1] not in ACTS:
        return "bad"
    act, key = parts[1], parts[2]
    ents = entries if entries is not None else ap.load_entries()
    entry = next((e for e in ents if key_of(e["id"]) == key), None)
    st = load_state(state_path)
    cid = str(cb.get("id", ""))
    if not cid or cid in st["seen_cb"]:
        return "dup"
    st["seen_cb"].append(cid)
    if entry is None:
        save_state(st, state_path)
        _safe(answer, "큐 항목 없음")
        return "bad"
    if entry["id"] in st["claimed"]:
        save_state(st, state_path)
        _safe(answer, "이미 처리됨")
        return "dup"
    rec = ap.read_json(ap.run_path(entry["id"]), {}) or {}
    if act != "hold" and rec.get("stage") in DONE_STAGES:
        st["claimed"][entry["id"]] = "already_" + str(rec.get("stage"))
        save_state(st, state_path)
        _safe(answer, "이미 처리됨")
        return "dup"
    st["claimed"][entry["id"]] = {"act": act, "uid": uid, "at": now_fn().strftime(ap.FMT)}  # 실행 전에 먼저 기록
    save_state(st, state_path)
    if act == "hold":
        _safe(answer, "보류")
        _safe(send, f"❌ 보류 {entry['id']} — 발행하지 않음")
        return "hold"
    try:
        ap.approve_tg(entry, uid, users, at=now_fn())
    except PermissionError:
        return "ignored"
    _safe(answer, f"{ACTS[act]} 접수 — {_queue_hint()}")

    def job():
        try:
            _safe(send, run_job(entry, act == "urg", executor, public))
        except Exception as exc:  # noqa: BLE001
            _safe(send, f"❌ 발행 오류 {entry['id']} ({type(exc).__name__})")
    spawn(job)
    return "started"


def _queue_hint() -> str:
    """접수 토스트(200자 제한 안): 바로 실행인지, 앞 작업을 기다리는지."""
    try:
        from tools import profile_lock as pl
        st = pl.status()
        h = st["holder"]
        if h and h["alive"]:
            n = len(st["waiters"]) + 1
            return f"앞 작업 끝나면 실행(대기 {n}번째, {h['text'][:80]})"
    except Exception:  # noqa: BLE001
        pass
    return "바로 실행 중"


def _safe(fn, *a) -> None:
    try:
        fn(*a)
    except Exception:  # noqa: BLE001
        pass


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    only = a[a.index("--id") + 1] if "--id" in a else None
    ids = send_pending(only)
    print("버튼 발송:", ", ".join(ids) if ids else "없음(이미 발송했거나 대기 없음)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
