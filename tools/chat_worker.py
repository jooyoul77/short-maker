import json
import os
import subprocess
import sys
import time

LOCK_PATH = "state/mailbox/chat_worker.lock"
DEFAULT_CURSOR_PATH = "state/mailbox/chat_worker_cursor.json"

WORK_MARK = "[작업필요]"
ALIVE_PATH = "state/mailbox/chat_worker_alive.json"
ALIVE_MAX_AGE = 30.0
INSTRUCTION = ("너는 '대화 워커'다. 피클이나 클로(데스크톱·워커)를 대신해 말하지 않고, 누가 보이는지·무슨 생각인지 대신 답하지 않는다. 너 자신의 상태만 말하고 답은 '대화 워커:'로 시작한다. 반드시 한국어로만 답한다. 모르면 모른다고 한 문장으로 말한다. 너는 대화 전용 도우미다. 도구가 없으므로 파일을 읽겠다거나 명령을 실행하겠다는 말을 쓰지 않는다. 아래 [현재 상태]와 글만 근거로 답한다.  질문·상태 확인은 2문장 이내 한국어로 답한다. 파일·큐·발행을 직접 바꾸지 않는다. "
               "렌더·수정·작성처럼 실제 작업이 필요한 요청이면 답 맨 앞에 [작업필요] 를 붙이고 무엇을 넘기는지 한 문장으로 쓴다.\n\n")

DANGEROUS_WORDS = ["발행", "결제", "로그인", "삭제", "푸시", "push", "업로드", "승인"]


def _get_cursor(cursor_path, msgs):
    if os.path.exists(cursor_path):
        try:
            with open(cursor_path, "r", encoding="utf-8") as f:
                return json.load(f).get("cursor", 0)
        except Exception:
            pass

    max_id = max((m.get("id", 0) for m in msgs), default=0)
    _save_cursor(cursor_path, max_id)
    return max_id


def _save_cursor(cursor_path, cursor):
    d = os.path.dirname(cursor_path)
    if d:
        os.makedirs(d, exist_ok=True)
    temp_path = f"{cursor_path}.tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump({"cursor": cursor}, f)
    os.replace(temp_path, cursor_path)


def clean_reply(text, fallback="지금은 자세한 내용을 확인하지 못했습니다. 상태는 아래 숫자를 봐 주세요."):
    """도구 호출 흉내(<invoke …>)·빈 답이 나오면 안전한 고정 문구로 바꾼다."""
    t = (text or "").strip()
    if not t or "<invoke" in t or "<parameter" in t or "</" in t:
        return fallback
    return t


def status_line(path="output/worker/status.json"):
    """일반 워커 상태 한 줄(읽기 전용). 읽지 못하면 빈 문자열."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        cur = (d.get("worker") or {}).get("current")
        q = d.get("queue") or {}
        work = "작업 없음" if not cur else "작업 중: " + str(cur.get("name", "?"))
        return f"[현재 상태] 일반 워커 {work} · 대기 {q.get('pending', 0)} · 처리 {q.get('processing', 0)}\n\n"
    except Exception:
        return ""


def touch_alive(path=ALIVE_PATH, now=None):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"t": time.time() if now is None else now}, f)


def is_alive(path=ALIVE_PATH, now=None, max_age=ALIVE_MAX_AGE):
    try:
        with open(path, "r", encoding="utf-8") as f:
            t = float(json.load(f).get("t", 0))
    except Exception:
        return False
    return ((time.time() if now is None else now) - t) <= max_age


def select(msgs, cursor):
    res = []
    for m in msgs:
        mid = m.get("id", 0)
        if mid <= cursor:
            continue
        frm = m.get("from", "")
        if frm in ("worker_claude", "system"):
            continue
        to = m.get("to", "")
        text = m.get("text", "")
        is_to_worker = (to == "worker_claude")
        is_owner_call = (frm == "owner" and ("클로" in text or "워커" in text))
        if is_to_worker or is_owner_call:
            res.append(m)
    return res


def needs_tap(text):
    lower = text.lower()
    return any(w.lower() in lower for w in DANGEROUS_WORDS)


def build_prompt(batch):
    lines = []
    for m in batch[:6]:
        mid = m.get("id", 0)
        frm = m.get("from", "")
        body = m.get("text", "")
        if len(body) > 400:
            body = body[:400] + "…"
        lines.append(f"(id {mid} {frm}) {body}")
    return "\n".join(lines)


def run_once(read, ask, post, cursor_path, limit=6, handoff=None):
    msgs = read()
    cursor = _get_cursor(cursor_path, msgs)
    batch = select(msgs, cursor)
    if not batch:
        return False

    batch = batch[:limit]
    last_id = batch[-1].get("id", cursor)

    # needs_tap 체크: 묶음 내 어떤 글이라도 위험 단어가 있으면 고정 답 1회
    has_tap = any(needs_tap(m.get("text", "")) for m in batch)

    if has_tap:
        reply = "주열님 1탭이 필요한 일이라 실행하지 않습니다."
    else:
        prompt = build_prompt(batch)
        try:
            reply = ask(prompt)
        except Exception:
            return False
        if reply.lstrip().startswith(WORK_MARK):          # 실제 작업이 필요한 글만 워커 큐로 넘긴다(위험 단어 글은 위에서 이미 제외)
            reply = reply.lstrip()[len(WORK_MARK):].strip() + " (워커 큐에 작업으로 넘겼습니다)"
            if handoff:
                try:
                    handoff(prompt)
                except Exception:
                    return False

    try:
        post(reply)
    except Exception:
        return False

    _save_cursor(cursor_path, last_id)
    return True


def _default_ask(prompt):
    p = subprocess.run(
        ["claude", "-p", "--model", "haiku", "--tools", "", "--no-session-persistence"],
        input=INSTRUCTION + status_line() + prompt,
        text=True,
        capture_output=True,
        timeout=120,
        encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),     # 검은 창이 깜빡이지 않게
    )
    if p.returncode != 0:
        raise RuntimeError(f"claude error: {p.stderr}")
    return clean_reply(p.stdout)


def _default_post(text):
    from tools import mailbox as mb
    from tools import mini_bridge_api as api
    code, _ = mb.post_msg({"from": "worker_claude", "to": "all", "type": "answer", "text": "[대화워커] " + text},
                          mirror=api._mailbox_mirror)      # 1174방에도 나눠서 올라간다(잘림 없음)
    if code != 200:
        raise RuntimeError(f"post {code}")


def _default_handoff(prompt):
    sys.path.insert(0, "tools")
    import telegram_bridge as tb
    tb.save_direct_task("[대화워커 → 워커 작업 요청] " + prompt, int(time.time()), "1174", session=True)


def _default_read():
    from tools import mailbox as mb
    return mb.read_since(0, limit=10 ** 6)     # 기본 한도(50건)면 새 글을 못 본다


def main():
    d = os.path.dirname(LOCK_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    try:
        fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    except OSError:
        sys.exit(0)

    try:
        while True:
            try:
                touch_alive()
                run_once(_default_read, _default_ask, _default_post, DEFAULT_CURSOR_PATH, handoff=_default_handoff)
            except Exception:
                pass
            time.sleep(5)
    finally:
        if os.path.exists(LOCK_PATH):
            try:
                os.remove(LOCK_PATH)
            except Exception:
                pass


if __name__ == "__main__":
    main()
