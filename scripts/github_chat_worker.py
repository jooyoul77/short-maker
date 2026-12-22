"""GitHub 공용 작업 채팅방 폴링 워커 (#454).

주열님(폰)·금떵이·집 PC 클로드가 GitHub Issue 한 곳에서 대화한다.
- 설정: chat/room.json (issue 번호·허용 작성자·폴링 간격)
- 상태: chat/.state.json (마지막 처리 댓글 id·ETag, 커밋 안 함)
- 토큰: 환경변수 GH_TOKEN/GITHUB_TOKEN 또는 git 자격증명 관리자(파일에 쓰지 않음, 로그에 안 찍음)
- 응답: 기본=로컬 LLM(ollama) / `[클로드]`=claude -p(읽기 전용 도구) / `[작업]`=queue/orders 지시서로 접수
- 루프 방지: 워커 댓글은 숨김 표식 MARK 를 달고, 표식 댓글·이미 처리한 id·허용 외 작성자는 무시한다.

실행: python scripts/github_chat_worker.py            (상주)
      python scripts/github_chat_worker.py --once     (1회 확인)
      python scripts/github_chat_worker.py --say "내용" [--image 파일] [--who "집 PC 클로드"]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHAT = ROOT / "chat"
ROOM = CHAT / "room.json"
STATE = CHAT / ".state.json"
LOG = CHAT / "worker.log"
MARK = "<!-- gh-chat-worker -->"
MAX_REPLY = 1900
LOCK_PORT = 47454
API = "https://api.github.com"

LLM_MODEL = os.environ.get("GH_CHAT_MODEL", "qwen3:14b")
CLAUDE_MODEL = os.environ.get("GH_CHAT_CLAUDE_MODEL", "sonnet")
SYSTEM = ("너는 주열님의 쇼츠 제작 작업방 도우미다. 쉬운 한국어 구어체로 3문장 이내로 짧게 답한다. "
          "모르면 모른다고 하고, 코드·작업 지시는 `[클로드]` 또는 `[작업]` 머리말로 다시 보내라고 안내한다.")


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    try:
        CHAT.mkdir(exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def load_room() -> dict:
    return json.loads(ROOM.read_text(encoding="utf-8"))


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(st: dict) -> None:
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")


_token: str | None = None


def token() -> str:
    global _token
    if _token:
        return _token
    t = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not t:
        r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, cwd=ROOT, timeout=30)
        m = re.search(r"^password=(.+)$", r.stdout, re.M)
        t = m.group(1).strip() if m else ""
    if not t:
        raise RuntimeError("GitHub 토큰을 찾지 못했습니다 (GH_TOKEN 또는 git 자격증명)")
    _token = t
    return t


def api(method: str, path: str, body: dict | None = None, etag: str | None = None):
    """(status, json, etag) 반환. 304 면 json=None."""
    h = {"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
         "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "shorts-chat-worker"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h["Content-Type"] = "application/json"
    if etag:
        h["If-None-Match"] = etag
    req = urllib.request.Request(API + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "null"), r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, None, etag
        raise


def post_comment(room: dict, text: str, who: str) -> None:
    text = text.strip()
    if len(text) > MAX_REPLY:
        text = text[:MAX_REPLY - 1].rstrip() + "…"
    body = f"{text}\n\n— {who}\n{MARK}"
    api("POST", f"/repos/{room['repo']}/issues/{room['issue']}/comments", {"body": body})


# ---------- 답변 생성 ----------
def ask_local_llm(text: str) -> str:
    payload = {"model": LLM_MODEL, "stream": False, "think": False, "keep_alive": "5m",
               "options": {"num_ctx": 4096, "num_predict": 400, "temperature": 0.5},
               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]}
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(payload).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.loads(r.read().decode("utf-8"))["message"]["content"]
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()
    return out or "(빈 답변)"


def ask_claude(text: str) -> str:
    exe = shutil.which("claude") or shutil.which("claude.cmd")
    if not exe:
        raise RuntimeError("claude CLI 없음")
    prompt = ("GitHub 공용 채팅방에서 주열님이 보낸 메시지다. 쉬운 한국어로 1500자 이내로 답한다. "
              "파일은 읽기만 가능하다(수정·실행 금지). 작업이 필요하면 `[작업] 내용` 으로 다시 보내라고 안내한다.\n\n"
              f"메시지:\n{text}")
    cmd = [exe, "-p", "--model", CLAUDE_MODEL, "--max-turns", "8", "--allowedTools", "Read", "Grep", "Glob", "--", prompt]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=420,
                       env=dict(os.environ, PYTHONUTF8="1"))
    out = (r.stdout or "").strip()
    if r.returncode != 0 or not out:
        raise RuntimeError(f"claude 실패 rc={r.returncode} {(r.stderr or '')[-200:]}")
    return out


def queue_task(room: dict, cid: int, text: str) -> str:
    name = f"claude_task_chat_{cid}.txt"
    p = ROOT / "queue" / "orders" / name
    p.write_text(f"# 작업 (GitHub 채팅방 댓글 #{cid}에서 접수)\n\n{text}\n\n"
                 f"완료하면 결과 요약을 `python scripts/github_chat_worker.py --say \"요약\"` 으로 채팅방에 남긴다.\n",
                 encoding="utf-8", newline="\n")
    rel = f"queue/orders/{name}"
    g = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=120)
    g("add", rel)
    g("commit", "-m", f"[chat] 작업 접수 {name}", "--", rel)
    g("pull", "--rebase", "--autostash", "origin", "main")
    r = g("push", "origin", "main")
    ok = r.returncode == 0
    return f"작업으로 접수했습니다: `{name}`" + ("" if ok else " (push 실패 — 로컬에만 저장됨)")


def run_diag() -> str:
    """[진단]·상태 질문: 클로드 대신 tools/diag_snapshot.py(+로컬 LLM 3줄 요약)로 0토큰 답변."""
    sys.path.insert(0, str(ROOT / "tools"))
    import diag_snapshot
    return diag_snapshot.run(llm=True, write=True)


def strip_tags(body: str) -> str:
    return re.sub(r"^\s*\[금떵이\]\s*", "", body.strip())


def handle(room: dict, c: dict) -> None:
    body = (c.get("body") or "").strip()
    text = strip_tags(body)
    cid = c["id"]
    try:
        if re.search(r"\[진단\]", text) or re.match(r"\s*(상태|현황)\s*(확인|좀)?[?？\s]*$", text):
            reply, who = run_diag(), "진단 스크립트(0토큰)"
        elif re.search(r"\[작업\]", text):
            task = re.sub(r"\[작업\]", "", text, count=1).strip()
            reply, who = queue_task(room, cid, task), "집 PC 클로드"
        elif re.search(r"\[클로드\]", text):
            reply, who = ask_claude(re.sub(r"\[클로드\]", "", text, count=1).strip()), "집 PC 클로드"
        else:
            reply, who = ask_local_llm(text), "로컬 LLM"
    except Exception as e:  # noqa: BLE001 — 실패해도 워커는 계속 돈다
        log(f"처리 실패 id={cid}: {type(e).__name__}: {str(e)[:200]}")
        reply, who = f"지금은 답하지 못했어요 ({type(e).__name__}). 잠시 뒤 다시 보내 주세요.", "집 PC 워커"
    post_comment(room, reply, who)
    log(f"답글 완료 id={cid} ({who})")


# ---------- 폴링 ----------
def poll_once(room: dict, st: dict) -> int:
    path = f"/repos/{room['repo']}/issues/{room['issue']}/comments?per_page=100"
    if st.get("since"):
        path += f"&since={st['since']}"
    code, data, etag = api("GET", path, etag=st.get("etag"))
    if code == 304:
        return 0
    allowed = set(room.get("allowed_authors", []))
    last = st.get("last_id", 0)
    if not st.get("last_id") and not st.get("init"):   # 첫 실행: 기존 대화는 처리하지 않고 기준선만 잡는다
        st["last_id"] = max([c["id"] for c in data], default=0)
        st["init"] = True
        st["etag"] = etag
        save_state(st)
        log(f"기준선 설정 last_id={st['last_id']}")
        return 0
    n = 0
    for c in sorted(data, key=lambda x: x["id"]):
        if c["id"] <= last:
            continue
        last = c["id"]
        st["since"] = c["created_at"]
        if MARK in (c.get("body") or "") or c["user"]["login"] not in allowed:
            continue
        st["last_id"] = last          # 답하기 전에 먼저 기록 → 재시작해도 같은 댓글에 두 번 답하지 않는다
        save_state(st)
        handle(room, c)
        n += 1
    st["last_id"] = last
    st["etag"] = etag
    save_state(st)
    return n


def singleton() -> socket.socket:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        log("이미 실행 중입니다. 종료합니다.")
        sys.exit(0)
    return s


def run_forever() -> None:
    _lock = singleton()  # noqa: F841 — 소켓을 살려 둔다
    room = load_room()
    st = load_state()
    log(f"채팅 워커 시작 repo={room['repo']} issue=#{room['issue']} 간격={room.get('poll_sec', 25)}s")
    fails = 0
    while True:
        try:
            poll_once(room, st)
            fails = 0
        except Exception as e:  # noqa: BLE001
            fails += 1
            log(f"폴링 오류({fails}): {type(e).__name__}: {str(e)[:160]}")
        base = room.get("poll_sec", 25)
        time.sleep(min(base * (2 ** min(fails, 4)), 300) + random.uniform(0, 3))


def upload_image(path: Path) -> str:
    """이미지를 chat/media 에 커밋·push 하고 raw URL 반환."""
    media = CHAT / "media"
    media.mkdir(exist_ok=True)
    dst = media / f"{int(time.time())}_{path.name}"
    shutil.copyfile(path, dst)
    rel = dst.relative_to(ROOT).as_posix()
    g = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, timeout=120)
    g("add", rel)
    g("commit", "-m", f"[chat] 이미지 {dst.name}", "--", rel)
    g("pull", "--rebase", "--autostash", "origin", "main")
    g("push", "origin", "main")
    room = load_room()
    return f"https://raw.githubusercontent.com/{room['repo']}/main/{rel}"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--say")
    ap.add_argument("--image")
    ap.add_argument("--who", default="집 PC 클로드")
    a = ap.parse_args()
    if a.say:
        text = a.say
        if a.image:
            text += f"\n\n![{Path(a.image).name}]({upload_image(Path(a.image))})"
        post_comment(load_room(), text, a.who)
        return 0
    if a.once:
        print(poll_once(load_room(), load_state()))
        return 0
    run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
