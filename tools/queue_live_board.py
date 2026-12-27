"""텔레그램 큐 실시간 보드 — 0토큰(LLM 없음).

- 고정 메시지 1개를 제자리 수정(editMessageText): 실행 중·대기 큐·오늘 집계 (`tg_status.status_text` 재사용).
- 큐 이동이 있을 때마다 한 줄 알림: 📥 대기 추가 / ▶ 시작 / ✅ 완료 / ❌ 실패 / 🗑 대기에서 빠짐. 작업명은 `title_of`.
- 방: `TG_TOPIC_QUEUE`(환경변수 또는 studio/.env) → 없으면 `TG_TOPIC_OPS` → 기본 방.
- 실행: `python tools/queue_live_board.py` (루프, 15초) / `--once` 한 번만 / `--selftest`.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import tg_status as ts  # noqa: E402

Q = ROOT / "queue"
DIRS = {"orders": Q / "orders", "processing": Q / "processing", "done": Q / "done", "dead": Q / "dead_letter"}
STATE = ROOT / "logs" / "queue_live_board.json"
POLL_SEC = 15
BOARD_EVERY = 30          # 보드 본문 갱신 최소 간격(초) — 텔레그램 편집 한도 보호


def snapshot(dirs: dict[str, Path] = DIRS) -> dict[str, list[str]]:
    snap = {k: sorted(p.name for p in ts._files(d)) for k, d in dirs.items() if k != "dead"}
    try:   # dead_letter 는 .error.json 짝 파일이 섞여 있어 원본 지시서만
        snap["dead"] = sorted(p.name for p in ts._files(dirs["dead"]) if not p.name.endswith(".error.json"))
    except OSError:
        snap["dead"] = []
    return snap


def diff_events(prev: dict[str, list[str]], cur: dict[str, list[str]], dirs: dict[str, Path] = DIRS) -> list[str]:
    """이전·현재 스냅샷 차이 → 알림 문구. 파일이 어디로 갔는지(processing/done/dead)로 '빠짐' 이유를 구분."""
    def title(name: str, *where: str) -> str:
        for w in where:
            p = dirs[w] / name
            if p.exists():
                return ts.title_of(p, name)
        return ts.ko_name(name)

    P = {k: set(v) for k, v in prev.items()}
    C = {k: set(v) for k, v in cur.items()}
    out: list[str] = []
    for n in sorted(C["orders"] - P["orders"]):
        out.append(f"📥 대기 추가: [{title(n, 'orders')}] (대기 {len(C['orders'])}건)")
    for n in sorted(C["processing"] - P["processing"]):
        out.append(f"▶ 시작: [{title(n, 'processing')}] (대기 {len(C['orders'])}건 남음)")
    for n in sorted(C["done"] - P["done"]):
        out.append(f"✅ 완료: [{title(n, 'done')}]")
    for n in sorted(C["dead"] - P["dead"]):
        out.append(f"❌ 실패(dead_letter): [{title(n, 'dead')}]")
    gone = (P["orders"] - C["orders"]) - C["processing"] - C["done"] - C["dead"]
    for n in sorted(gone):
        out.append(f"🗑 대기에서 빠짐(취소·이동): [{ts.ko_name(n)}]")
    return out


# ---------- 텔레그램 ----------
def _tn():
    spec = importlib.util.spec_from_file_location("telegram_notify", ROOT / "tools" / "telegram_notify.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def thread_id(tn) -> int | None:
    env = tn._read_env()
    for k in ("TG_TOPIC_QUEUE", "TG_TOPIC_OPS"):
        v = os.environ.get(k) or env.get(k, "")
        if str(v).strip().isdigit():
            return int(v)
    return None


def _api(tn, method: str, body: dict) -> dict:
    tok, _ = tn._creds()
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def post_board(tn, text: str, tid: int | None, state: dict) -> None:
    """보드 메시지: 있으면 수정, 없거나 수정 실패하면 새로 보내 message_id 저장."""
    _, cid = tn._creds()
    text = ("📺 큐 실시간 보드\n" + text)[:4000]
    mid = state.get("board_mid")
    if mid:
        try:
            _api(tn, "editMessageText", {"chat_id": cid, "message_id": mid, "text": text})
            return
        except Exception as e:  # noqa: BLE001 — "not modified"(400)는 정상, 그 외엔 새로 보냄
            if "not modified" in str(getattr(e, "read", lambda: b"")()).lower():
                return
    body = {"chat_id": cid, "text": text, **({"message_thread_id": tid} if tid else {})}
    try:
        state["board_mid"] = _api(tn, "sendMessage", body)["result"]["message_id"]
        _api(tn, "pinChatMessage", {"chat_id": cid, "message_id": state["board_mid"], "disable_notification": True})
    except Exception:  # noqa: BLE001 — 핀 권한 없음 등은 무시
        pass


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(s: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")


def tick(tn, state: dict, force_board: bool = False) -> int:
    cur = snapshot()
    tid = thread_id(tn)
    events = diff_events(state["snap"], cur) if "snap" in state else []   # 첫 실행은 기준선만
    if events:
        tn.send_text("\n".join(events), thread_id=tid)
    state["snap"] = cur
    if force_board or events or time.time() - state.get("board_ts", 0) >= BOARD_EVERY:
        post_board(tn, ts.status_text(), tid, state)
        state["board_ts"] = time.time()
    save_state(state)
    return len(events)


def selftest() -> int:
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        d = {k: Path(t) / k for k in DIRS}
        for p in d.values():
            p.mkdir()
        (d["orders"] / "a.txt").write_text("# 작업 A", encoding="utf-8")
        (d["orders"] / "b.txt").write_text("# 작업 B", encoding="utf-8")
        s0 = snapshot(d)
        (d["orders"] / "a.txt").rename(d["processing"] / "a.txt")
        (d["orders"] / "b.txt").unlink()
        (d["orders"] / "c.txt").write_text("# 작업 C", encoding="utf-8")
        ev = diff_events(s0, snapshot(d), d)
        assert any(e.startswith("▶ 시작") for e in ev), ev
        assert any(e.startswith("🗑") for e in ev), ev
        assert any(e.startswith("📥") for e in ev), ev
        s1 = snapshot(d)
        (d["processing"] / "a.txt").rename(d["done"] / "a.txt")
        ev2 = diff_events(s1, snapshot(d), d)
        assert any(e.startswith("✅") for e in ev2), ev2
    print("selftest OK")
    return 0


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if "--selftest" in a:
        return selftest()
    tn, state = _tn(), load_state()
    if "--once" in a:
        print(f"events={tick(tn, state, force_board=True)}")
        return 0
    while True:
        try:
            tick(tn, state)
        except Exception as e:  # noqa: BLE001 — 한 번 실패로 보드가 죽지 않게
            print("tick error:", type(e).__name__)
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    raise SystemExit(main())
