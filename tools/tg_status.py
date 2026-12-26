"""텔레그램 /status 본문 + 큐 접수 알림 — 0토큰(LLM 호출 없음). status.json·queue/orders 파일명만 읽는다."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "output" / "worker" / "status.json"
ORDERS = ROOT / "queue" / "orders"
PROCESSING = ROOT / "queue" / "processing"
SEEN = ROOT / "studio" / ".tg_orders_seen.json"
MAX_LIST = 10


def ko_name(fname: str) -> str:
    """파일명 → 한글 작업명(내용은 읽지 않는다)."""
    base = re.sub(r"\.(txt|md|json)$", "", fname, flags=re.I)
    m = re.fullmatch(r"claude_task_chat_(\d+)", base)
    if m:
        return f"채팅 지시 #{m.group(1)[-4:]}"
    base = re.sub(r"^claude_task_", "", base)
    base = re.sub(r"_(code|only)\b", "", base)
    return "작업 " + (base.replace("_", " ")[:30] or fname)


def _files(d: Path) -> list[Path]:
    try:
        fs = [p for p in d.iterdir() if p.is_file() and p.suffix.lower() in (".txt", ".md", ".json")
              and p.name.lower() != "readme.md" and not p.name.startswith(".")]
    except OSError:
        return []
    return sorted(fs, key=lambda p: p.stat().st_mtime)


def pending(orders: Path = ORDERS) -> list[str]:
    return [p.name for p in _files(orders)]


def _elapsed(start: str) -> str:
    try:
        sec = int((datetime.now() - datetime.strptime(start, "%Y-%m-%d %H:%M:%S")).total_seconds())
    except (ValueError, TypeError):
        return "-"
    return f"{sec // 60}분" if sec >= 60 else f"{max(sec, 0)}초"


def status_text(status_path: Path = STATUS, orders: Path = ORDERS, processing: Path = PROCESSING) -> str:
    try:
        st = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    cur = (st.get("worker") or {}).get("current") or {}
    out = []
    if cur.get("name"):
        try:
            import task_eta
            eta = task_eta.eta_line(cur["name"], datetime.strptime(cur["started_at"], "%Y-%m-%d %H:%M:%S"))
        except Exception:  # noqa: BLE001
            eta = "예상 미정"
        out.append(f"▶ 실행 중: {ko_name(cur['name'])} · 경과 {_elapsed(cur.get('started_at', ''))} · {eta}")
    else:
        run = [p.name for p in _files(processing)]
        out.append(f"▶ 실행 중: {ko_name(run[0])}" if run else "▶ 실행 중: 없음")
    q = pending(orders)
    out.append(f"⏳ 대기 큐 ({len(q)}건)")
    out += [f"{i}. {ko_name(n)}" for i, n in enumerate(q[:MAX_LIST], 1)]
    if len(q) > MAX_LIST:
        out.append(f"… 외 {len(q) - MAX_LIST}건")
    qs, today = st.get("queue") or {}, ((st.get("claude") or {}).get("today") or {})
    out.append(f"📊 오늘: 완료 {qs.get('done_today', 0)}건 · 실패 {qs.get('failed', 0)}건 · ${today.get('cost_usd', 0):.2f}")
    return "\n".join(out)


def new_order_notices(orders: Path = ORDERS, seen_path: Path = SEEN) -> list[str]:
    """아직 알리지 않은 신규 주문 → '📥 대기 추가' 문구 목록. 첫 실행은 기존 큐를 기준선으로만 저장(알림 폭주 방지)."""
    cur = pending(orders)
    try:
        seen = set(json.loads(seen_path.read_text(encoding="utf-8")))
        first = False
    except (OSError, ValueError):
        seen, first = set(), True
    new = [n for n in cur if n not in seen]
    tmp = seen_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    tmp.replace(seen_path)
    if first:
        return []
    return [f"📥 대기 추가: [{ko_name(n)}] (대기 {len(cur)}건)" for n in new]
