"""텔레그램 → 로컬 큐 0토큰 브리지 (GitHub 호출 0회).

- TELEGRAM_CHAT_ID(주열님 본인)와 일치하는 메시지만 처리, 나머지 chat_id 는 무시.
- /status  → tg_status.status_text(status.json+queue/orders, LLM 호출 없음). 신규 주문은 TG_TOPIC_OPS 에 '📥 대기 추가' 1줄.
- CHAT 토픽 → 피클 직통만(회신 없음) / WARROOM 토픽 → 로컬 warroom / 그 외 → queue/orders/ 파일 저장(회신 없음).
- update_id 오프셋을 파일에 영속 저장(재시작·중복 방지). 단일 인스턴스(포트 락)로 409 Conflict 방지.

  python tools/telegram_bridge.py once    # 1회 폴링(테스트용)
  python tools/telegram_bridge.py run     # 상주(롱폴링)
토큰·chat_id 값은 출력하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import telegram_notify as tn  # noqa: E402
import tg_topic_router as tr  # noqa: E402
import tg_pickle_direct as pd  # noqa: E402
import tg_status as ts  # noqa: E402
import tg_warroom as tw  # noqa: E402
import tg_muse as tm  # noqa: E402
import tg_publish_approval as tpa  # noqa: E402
from tools import bridge_version as bv  # noqa: E402
from tools import tg_three_word as tw3  # noqa: E402


def ack_preview(text: str, limit: int = 400) -> str:
    """접수 회신용 미리보기. `# route:`·`# lane:` 같은 헤더 줄은 빼고 본문을 limit 자까지(넘으면 …)."""
    body = [ln for ln in str(text or "").splitlines() if not re.match(r"^\s*#\s*[\w-]+\s*:", ln)]
    flat = " ".join(" ".join(body).split()) or " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[:limit].rstrip() + f"… (+{len(flat) - limit}자)"

LOADED_HASH = bv.code_hash()  # 이 프로세스가 메모리에 올린 코드의 해시(import 시점)

OFFSET_PATH = ROOT / "studio" / ".telegram_bridge_offset.json"
LOCK_PORT = 47461
TAG = "[텔레그램]"
POLL_TIMEOUT = 25


def read_creds() -> tuple[str, str]:
    """.env.local 이 있으면 우선, 없으면 studio/.env."""
    tok, cid = tn._creds()
    local = tn._read_env(ROOT / ".env.local")
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or local.get("TELEGRAM_BOT_TOKEN") or tok,
            os.environ.get("TELEGRAM_CHAT_ID") or local.get("TELEGRAM_CHAT_ID") or cid)


def load_offset(path: Path = OFFSET_PATH) -> int:
    try:
        return int(json.loads(path.read_text(encoding="utf-8")).get("offset", 0))
    except (OSError, ValueError, AttributeError, TypeError):
        return 0


def save_offset(offset: int, path: Path = OFFSET_PATH) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"offset": int(offset)}), encoding="utf-8")
    os.replace(tmp, path)


PICKLE_MENTION = re.compile(r"@피클")
CLAUDE_MENTION = re.compile(r"^@클로\s*")
PICKLE_SHORT = re.compile(r"^ㅍ\s+(?=\S)")  # 166번 합동방 한 글자 단축키("ㅍ 본문")


def status_lines(n: int = 3) -> str:
    """diag_snapshot.py 출력에서 의미 있는 앞 n줄."""
    try:
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "diag_snapshot.py"), "--no-write"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60, cwd=ROOT,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
        lines = [ln.strip().lstrip("- ").strip() for ln in r.stdout.splitlines() if not ln.lstrip().startswith("#")]
        lines = [ln for ln in lines if ln][:n]
        return "\n".join(lines) or "상태 출력 없음"
    except Exception as exc:  # noqa: BLE001
        return f"상태 확인 실패: {type(exc).__name__}"


def notify_new_orders(send=None) -> int:
    """신규 queue/orders 파일 → TG_TOPIC_OPS 토픽에 1줄씩(폴러 재사용, 새 getUpdates 없음)."""
    tid = tr.topic_map(tn._read_env() | dict(os.environ))
    ops = next((int(k) for k, v in tid.items() if v == "ops"), None)
    send = send or (lambda t: tn.send_text(t, thread_id=ops))
    msgs = ts.new_order_notices()
    for m in msgs:
        send(m)
    return len(msgs)


def save_order(text: str, update_id: int | None = None, orders: Path | None = None) -> Path:
    """일반 작업 지시 → 로컬 queue/orders/ 파일 1개. 네트워크 호출 없음."""
    d = orders or (ROOT / "queue" / "orders")
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"claude_task_tg_{update_id if update_id is not None else int(time.time() * 1000)}.txt"
    f.write_text(f"# 텔레그램 작업\n\n{text}\n", encoding="utf-8")
    return f


def start_typing(owner_chat, topic_id, task_file, *, api=None, max_s: int = 1800) -> bool:
    """답이 올 때까지 텔레그램에 '입력 중…' 표시를 4초마다 갱신해 실시간 대화처럼 보이게 한다.
    끝 판정: 큐 done 폴더에 결과 파일이 생기면(또는 max_s 초과). 실패해도 대화는 그대로 진행."""
    import threading
    if not isinstance(task_file, Path) or os.environ.get("PYTEST_CURRENT_TEST"):
        return False
    api = api or tpa._api
    done = ROOT / "queue" / "done" / (task_file.name + ".result.json")

    def loop():
        end = time.time() + max_s
        while time.time() < end and not done.exists():
            body = {"chat_id": owner_chat, "action": "typing"}
            if str(topic_id).isdigit():
                body["message_thread_id"] = int(topic_id)
            try:
                api("sendChatAction", body)
            except Exception:  # noqa: BLE001
                return
            time.sleep(4)
    threading.Thread(target=loop, daemon=True).start()
    return True


def save_direct_task(text: str, update_id: int | None, topic_id: str, orders: Path | None = None,
                     session: bool = False) -> Path:
    """🛠️ 클로 직통 → 클로드 큐 직행 주문(lane side). 완료 요약은 worker 가 `# reply_topic` 방으로 회신."""
    d = orders or (ROOT / "queue" / "orders")
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"claude_task_tg_direct_{update_id if update_id is not None else int(time.time() * 1000)}.txt"
    title = " ".join(text.split())[:40]
    import claude_direct_history as _hist
    # 연속 세션(1174)은 --resume 이 맥락을 들고 있으므로 3턴 히스토리 첨부·기록(direct_q)을 쓰지 않는다.
    ctx = "" if session else _hist.prompt_block(_hist.HISTORY if orders is None else d / "_hist.json")
    q = " ".join(text.split())[:500]
    sess = "# resume_session: pickle_claude\n" if session else ""
    dq = "" if session else f"# direct_q: {q}\n"
    f.write_text(f"# route: claude\n# lane: side\n# reply_topic: {topic_id}\n{sess}{dq}# title: {title}\n\n{ctx}{text}\n",
                 encoding="utf-8")
    return f


def handle_update(upd: dict, owner_chat: str, reply, save=save_order, status=ts.status_text) -> str:
    """update 1건 처리. 반환: 'ignored'|'status'|'saved'|'error'|'skip'."""
    if upd.get("callback_query"):  # 승인/긴급배포/보류 버튼 — 본인 확인은 tpa 가 엄격 검증
        if bv.code_hash() != LOADED_HASH:  # 옛 코드로 버튼 실행하면 터진다 → 실행 안 함
            reply("⚠️ 코드 갱신됨 — 브리지 자동 재기동 중(버튼은 재기동 후 다시 눌러 주세요)")
            return "stale"
        users = tr.owner_users(tn._read_env() | dict(os.environ))
        return tpa.handle_callback(upd["callback_query"], owner_chat, users)
    msg = upd.get("message")
    if not msg:
        return "skip"
    if not owner_chat or str(msg.get("chat", {}).get("id")) != str(owner_chat):
        return "ignored"
    text = (msg.get("text") or "").strip()
    if not text:
        return "skip"
    if text.split()[0].split("@")[0].lower() == "/version":
        d = bv.code_hash()
        reply(f"running {LOADED_HASH[:10]} / disk {d[:10]} / {'OK' if d == LOADED_HASH else 'STALE'}")
        return "status"
    if str(owner_chat).startswith("-"):  # 토픽 그룹: chat+from 이중 화이트리스트 + 방별 라우팅
        return handle_topic(msg, owner_chat, reply, save, status, update_id=upd.get("update_id"))
    if text.split()[0].split("@")[0].lower() == "/status":
        reply(status())
        return "status"
    if tw3.parse(text):  # 올려/시안 다시/지워 줘 — 1탭 버튼 생성까지만
        return _three(text, reply, save)
    try:
        save(text, upd.get("update_id"))
    except Exception as exc:  # noqa: BLE001
        reply(f"저장 실패 ({type(exc).__name__})")
        return "error"
    return "saved"


def _three(text: str, reply, save) -> str:
    try:
        tw3.handle(text, reply, save)
    except Exception as exc:  # noqa: BLE001
        reply(f"🚫 전송 차단: 3마디 처리 실패 ({type(exc).__name__})")
    return "three_word"


def log_owner_to_mailbox(text: str) -> bool:
    """1174방에서 주열님이 쓴 글을 공용 우체통에 owner 로 남긴다(피클·워커 클로가 같은 맥락을 잇도록). 실패해도 대화는 계속.
    shortcut: pytest 중에는 건너뜀(실제 우체통 오염 방지), 업그레이드 시점은 테스트 전용 경로 주입이 필요해질 때."""
    if os.environ.get("MAILBOX", "1") == "0" or "PYTEST_CURRENT_TEST" in os.environ:
        return False
    try:
        from tools import mailbox as _mb
        rec = _mb.append({"from": "owner", "to": "all", "type": "note", "text": text[:2000]},
                         path=ROOT / "state" / "mailbox" / "mailbox.jsonl")
        return int(rec["id"])          # 저장된 우체통 id(0 보다 큼). 실패·건너뜀은 False
    except Exception:  # noqa: BLE001
        return False


_LAST_PERIODIC = [0.0]
PICKLE_CURSOR = ROOT / "state" / "mailbox" / "delivery_pickle.json"
_FLUSH_LOCK = threading.Lock()
_FLUSH_WARNED = [0]


def flush_pickle() -> dict | None:
    """우체통의 주열님 글 중 피클 창에 아직 못 넣은 것을 순서대로 넣는다(재시도 3회·5초, 커서 저장, 재기동 후에도 이어서).
    한 번에 하나만 돈다. 3회 모두 실패하면 1174방에 경고를 같은 글당 1번만 올린다. pytest 중·PICKLE_FLUSH=0 이면 안 한다."""
    if os.environ.get("PICKLE_FLUSH", "1") == "0" or "PYTEST_CURRENT_TEST" in os.environ or not pd.enabled():
        return None
    if not _FLUSH_LOCK.acquire(blocking=False):
        return None
    try:
        from tools import mailbox as _mb
        from tools import pickle_delivery as _pdl
        msgs = _mb.read_since(0, path=ROOT / "state" / "mailbox" / "mailbox.jsonl", limit=10 ** 6)
        _pdl.seed_cursor_if_missing(msgs, PICKLE_CURSOR)      # 처음 켤 때 과거 글을 다시 밀어 넣지 않는다
        res = _pdl.flush(msgs, PICKLE_CURSOR, lambda t: pd._child_type(pd.line_for("pickle_claude", t)))
        fid = res.get("failed_id")
        if fid and _FLUSH_WARNED[0] != fid:
            _FLUSH_WARNED[0] = fid
            tn.send_text(f"⚠️ 피클 창에 입력이 안 됩니다(우체통 id {fid}, 3회 재시도). 피클이 답변 생성 중이면 끝나는 대로 자동으로 다시 넣고, 창이 없으면 창을 확인해 주세요.",
                         thread_id=tr_thread_for_1174())
        return res
    except Exception:  # noqa: BLE001
        return None
    finally:
        _FLUSH_LOCK.release()


def tr_thread_for_1174():
    v = str((tn._read_env() | dict(os.environ)).get("TG_TOPIC_PICKLE_CLAUDE", "")).strip()
    return int(v) if v.isdigit() else None


def flush_pickle_async() -> None:
    threading.Thread(target=flush_pickle, daemon=True).start()


def chat_worker_alive() -> bool:
    if "PYTEST_CURRENT_TEST" in os.environ:
        return False
    try:
        from tools import chat_worker as _cw
        return _cw.is_alive(str(ROOT / _cw.ALIVE_PATH))
    except Exception:  # noqa: BLE001
        return False


_LAST_WAKE = [None]


def decide_wake(text: str):
    """1174방 일반 글이 워커 클로에게 온 말인지 판정(docs/specs/worker_wake.md). pytest 중에는 항상 거짓."""
    from tools import worker_wake as ww
    if "PYTEST_CURRENT_TEST" in os.environ:
        return ww.Wake(False, "test")
    now = time.time()
    box = ROOT / "state" / "mailbox" / "mailbox.jsonl"
    r = ww.should_wake(text, now=now, last_wake_ts=_LAST_WAKE[0], last_worker_msg_ts=ww.last_worker_msg_ts(box))
    if r.ok:
        _LAST_WAKE[0] = now
        r = ww.Wake(True, "ok", ww.gpu_busy())
    return r


def handle_topic(msg: dict, owner_chat: str, reply, save=save_order, status=ts.status_text,
                 users: set | None = None, tmap: dict | None = None, pickle=tr.write_pickle,
                 update_id: int | None = None, direct=pd.send, warroom=tw.start, muse=tm.start,
                 direct_save=save_direct_task, mailbox_log=log_owner_to_mailbox, wake=decide_wake,
                 pickle_flush=flush_pickle_async, chat_alive=None) -> str:
    """그룹 토픽 답장 1건. 'ignored'|'status'|'saved'|'dryrun'|'error'. publish 방은 메모만(승인 없음)."""
    users = tr.owner_users(tn._read_env() | dict(os.environ)) if users is None else users
    if not tr.is_allowed(msg, owner_chat, users):
        return "ignored"
    text = (msg.get("text") or "").strip()
    if text.split()[0].split("@")[0].lower() == "/status":
        reply(status())
        return "status"
    r = tr.route(msg, tr.topic_map(tn._read_env() | dict(os.environ)) if tmap is None else tmap)
    if not tr.live(tn._read_env() | dict(os.environ)):  # dry-run: 부작용 0, 로그에는 값 없이 라우팅 결과만
        print(f"[dry-run] topic={r['topic']} tag={r['tag']} len={len(text)}")
        return "dryrun"
    if tw3.parse(text):  # 3마디: 모든 방 공통, 정확히 일치할 때만
        return _three(text, reply, save)
    if r["topic"] == "pickle_claude":  # 🤝 3자 방: 일반=피클 창 전달, @클로=클로 큐 + 같은 방 회신
        m = CLAUDE_MENTION.match(text)
        import tg_claude_session as _sess
        if _sess.is_reset(text[m.end():].strip(" ,:") if m else text):  # /reset·/new·초기화 → 새 세션
            _sess.clear()
            reply(f"{_sess.TAG} 🧹 새 세션으로 시작합니다")
            return "claude_direct"
        if chat_alive is None:
            chat_alive = chat_worker_alive
        mid = mailbox_log(text)   # 주열님 글만 여기까지 온다(is_allowed 통과) — 우체통에 owner 로 기록
        if not m:
            if mid:
                pickle_flush()    # 우체통 기준 전달(재시도·커서·순서). 창 입력이 실패해도 글이 증발하지 않는다
            elif update_id is not None:
                direct("pickle_claude", text, int(update_id))
            w = wake(text)
            if w.ok and mid and chat_alive():
                return "chat_worker"       # 대화 워커가 우체통에서 먼저 받아 답한다(작업 필요분만 워커 큐로 넘김)
            if w.ok:   # 피클을 거치지 않고 워커 클로도 바로 깨운다(주열님 승인 2026-12-31, 우체통 id 36)
                from tools import worker_wake as _ww
                try:
                    f = direct_save(_ww.wake_body(text, gpu_lock=w.gpu_lock), update_id, str(msg.get("message_thread_id")), session=True)
                    start_typing(owner_chat, msg.get("message_thread_id"), f)
                except Exception:  # noqa: BLE001
                    return "pickle"
                return "pickle_wake"
            return "pickle"
        body = text[m.end():].strip(" ,:") or text
        if mid and chat_alive():
            return "chat_worker"
        try:
            f = direct_save(body, update_id, str(msg.get("message_thread_id")), session=True)
            start_typing(owner_chat, msg.get("message_thread_id"), f)
        except Exception as exc:  # noqa: BLE001
            reply(f"등록 실패 ({type(exc).__name__})")
            return "error"
        return "claude_direct"   # 접수 회신 없음(주열님 2026-12-29: 실시간 대화에 불필요) — 답변만 돌려준다
    if r["topic"] == "claude_direct":  # 🛠️ 클로 직통: 피클 창 0토큰, 클로드 큐로 직행 + 접수 1줄
        tid = msg.get("message_thread_id")
        import claude_direct_history as _hist
        import tg_claude_session as _sess  # 1174 와 동일한 연속 세션(pickle_claude) 공유
        if _hist.is_reset(text) or _sess.is_reset(text):
            _hist.clear()
            _sess.clear()
            reply("🧹 대화 맥락을 초기화했습니다")
            return "claude_direct"
        try:
            f = direct_save(text, update_id, str(tid), session=True)
            start_typing(owner_chat, tid, f)
        except Exception as exc:  # noqa: BLE001
            reply(f"등록 실패 ({type(exc).__name__})")
            return "error"
        return "claude_direct"   # 접수 회신 없음(주열님 2026-12-29) — 답변만 돌려준다
    if r["topic"] == "warroom":  # 편집국 토픽: 백그라운드 라운드 실행 → 같은 토픽에 결론 카드. 승인·발행 경로 없음
        if PICKLE_MENTION.search(text) or PICKLE_SHORT.match(text):  # @피클·"ㅍ " → 피클 창 직통(chat 접두어), 편집국 라운드 없음
            body = PICKLE_SHORT.sub("", PICKLE_MENTION.sub("", text)).strip(" ,:") or text
            if update_id is not None:
                direct("warroom", body, int(update_id))
            return "pickle"
        if tm.is_muse(text):  # @뮤즈 멘션 → S10+ 뮤즈 ADB 브릿지, [뮤즈] 회신
            muse(text, reply, update_id)
            return "muse"
        warroom(text, reply)
        return "warroom"
    try:
        if r["topic"] != "chat":  # 채팅방은 피클 직통만(파일·회신 없음)
            save(r["comment"], update_id)
        if r["pickle"]:
            pickle(text)
        if update_id is not None:  # publish 등은 direct 가 skip — 자동 승인/발행 경로 없음
            direct(r["topic"], text, int(update_id))
    except Exception as exc:  # noqa: BLE001
        reply(f"등록 실패 ({type(exc).__name__})")
        return "error"
    if r["notice"]:
        reply(r["notice"])
    return "saved"


def get_updates(tok: str, offset: int, timeout: int = POLL_TIMEOUT) -> list[dict]:
    url = (tn.API.format(token=tok, method="getUpdates")
           + f"?offset={offset}&timeout={timeout}&allowed_updates=%5B%22message%22%2C%22callback_query%22%5D")
    with urllib.request.urlopen(url, timeout=timeout + 15) as r:
        return json.loads(r.read()).get("result", [])


def poll_once(tok: str, owner: str, offset_path: Path = OFFSET_PATH, fetch=get_updates,
              reply=None, **kw) -> int:
    """한 번 폴링. 처리한 update 수. 오프셋은 update 처리 직후마다 저장."""
    custom = reply
    off = load_offset(offset_path)
    n = 0
    for upd in fetch(tok, off):
        uid = int(upd["update_id"])
        if uid < off:
            continue
        save_offset(uid + 1, offset_path)  # 먼저 저장 → 크래시 시에도 중복 처리 없음
        off = uid + 1
        tid = (upd.get("message") or {}).get("message_thread_id")  # 같은 토픽으로 답장
        handle_update(upd, owner, custom or (lambda t, _t=tid: tn.send_text(t, thread_id=_t)), **kw)
        n += 1
    return n


def acquire_lock() -> socket.socket | None:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
        s.listen(1)
        return s
    except OSError:
        return None


def note_duplicate(path: Path | None = None) -> None:
    """중복 기동 알림은 /logs tail 을 덮지 않게 별도 파일에만 남긴다(텔레그램 브리지 로그 오염 방지)."""
    f = path or (ROOT / "logs" / "telegram_bridge_dup.log")
    try:
        f.parent.mkdir(exist_ok=True)
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 이미 브리지가 실행 중입니다.\n")
    except OSError:
        pass


RESTART_COOLDOWN = 60.0
RESTART_MAX = 2
RESTART_STATE = ROOT / "state" / "bridge_restart.json"


def should_self_restart(loaded: str, disk: str, state_path: Path = RESTART_STATE, now: float | None = None) -> bool:
    """해시 불일치 + 쿨다운 60초 + 같은 디스크 해시 기준 최대 2회 가드. 허용 시 기록 후 True."""
    if loaded == disk:
        return False
    now = time.time() if now is None else now
    try:
        st = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("disk") != disk:
        st = {"disk": disk, "count": 0, "last": 0.0}
    if st["count"] >= RESTART_MAX or now - float(st.get("last", 0)) < RESTART_COOLDOWN:
        return False
    st["count"] += 1
    st["last"] = now
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(st), encoding="utf-8")
    except OSError:
        pass
    return True


def spawn_self() -> None:
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS|NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "run"], cwd=str(ROOT),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags)


def run_forever() -> int:
    tok, owner = read_creds()
    if not tok or not owner:
        print("TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID 가 없습니다.")
        return 1
    lock = acquire_lock()
    if lock is None:
        note_duplicate()
        return 0
    bv.write_running()
    conflicts = 0
    while True:
        try:
            poll_once(tok, owner)
            conflicts = 0
            notify_new_orders()
            if time.time() - _LAST_PERIODIC[0] >= 10:     # 재기동·실패 뒤 못 넣은 주열님 글을 10초마다 다시 시도(대기 글이 없으면 창을 건드리지 않는다)
                _LAST_PERIODIC[0] = time.time()
                flush_pickle_async()
            if should_self_restart(LOADED_HASH, bv.code_hash()):  # 유휴(poll 직후) 자가 재기동
                print("코드 해시 불일치 — 자동 재기동")
                lock.close()
                spawn_self()
                return 0
        except urllib.error.HTTPError as e:
            if e.code == 409:  # 다른 곳이 getUpdates 사용 중
                conflicts += 1
                print(f"409 Conflict ({conflicts})")
                if conflicts >= 5:
                    print("다른 폴러와 충돌 — 종료합니다.")
                    return 2
            time.sleep(10)
        except Exception as exc:  # noqa: BLE001
            print(f"poll 오류: {type(exc).__name__}")
            time.sleep(10)


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "run" and sys.stdout is None:  # pythonw 무창: 콘솔 없음 → 로그 파일로 (값 출력 없음)
        (ROOT / "logs").mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open(ROOT / "logs" / "telegram_bridge.log", "a", encoding="utf-8", buffering=1)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if cmd == "once":
        tok, owner = read_creds()
        print("handled:", poll_once(tok, owner) if tok and owner else "no creds")
        return 0
    return run_forever()


if __name__ == "__main__":
    sys.exit(main())
