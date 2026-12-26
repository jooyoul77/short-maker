"""텔레그램 /status 본문 + 큐 접수 알림 — 0토큰(LLM 호출 없음). status.json·queue/orders 파일명만 읽는다."""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "output" / "worker" / "status.json"
ORDERS = ROOT / "queue" / "orders"
PROCESSING = ROOT / "queue" / "processing"
SEEN = ROOT / "studio" / ".tg_orders_seen.json"
MAX_LIST = 10
STALE_SEC = 4 * 3600   # 워커 하드 타임아웃(4시간)을 넘긴 processing 파일은 고아로 본다


def ko_name(fname: str) -> str:
    """파일명 → 한글 작업명(내용은 읽지 않는다)."""
    base = re.sub(r"\.(txt|md|json)$", "", fname, flags=re.I)
    m = re.fullmatch(r"claude_task_chat_(\d+)", base)
    if m:
        return f"채팅 지시 #{m.group(1)[-4:]}"
    base = re.sub(r"^claude_task_", "", base)
    base = re.sub(r"_(code|only)\b", "", base)
    return "작업 " + (base.replace("_", " ")[:30] or fname)


def _eta():
    try:
        import task_eta
    except ImportError:
        from tools import task_eta
    return task_eta


def title_of(path: Path, fname: str = "") -> str:
    """파일 첫 1~2줄의 제목줄 → 한글 작업명. 못 읽으면 파일명 기반 ko_name."""
    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            lines = [ln.strip() for ln in (f.readline() for _ in range(6))]
    except OSError:
        return ko_name(fname or path.name)
    for ln in lines[:4]:   # "# title:" 줄이 있으면 우선
        m = re.match(r"#\s*title\s*:\s*(.+)", ln, re.I)
        if m:
            lines = ["# " + m.group(1)]
            break
    for ln in lines[:4]:
        if not ln or re.match(r"#\s*작업\s*\(", ln) or re.match(r"#\s*(lane|route)\s*:", ln, re.I):
            continue
        ln = re.sub(r"\s*#\s*lane\s*:.*$", "", ln)
        ln = re.sub(r"^[#\s]+", "", ln)
        ln = re.sub(r"^(\[[^\]]{1,12}\]\s*)+(?=\[)", "", ln)   # [최우선] 같은 앞 태그 제거
        ln = ln.strip().strip("[]").strip()
        if ln:
            return ln[:50]
    return ko_name(fname or path.name)


def _eta_min(name: str) -> int | None:
    try:
        m = _eta().estimate(name)["median_s"]
    except Exception:  # noqa: BLE001
        return None
    return None if m is None else max(1, round(m / 60))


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
    now = datetime.now()
    free_at = now                                   # 현재 작업이 끝나는 예상 시각
    if cur.get("name"):
        title = title_of(processing / cur["name"], cur["name"])
        el, mins = _elapsed(cur.get("started_at", "")), _eta_min(cur["name"])
        if mins is None:
            left = "남은 시간 미정"
        else:
            try:
                started = datetime.strptime(cur["started_at"], "%Y-%m-%d %H:%M:%S")
            except (ValueError, KeyError, TypeError):
                started = now
            free_at = max(now, started + timedelta(minutes=mins))
            left = f"남은 약 {max(0, round((free_at - now).total_seconds() / 60))}분"
        out.append(f"▶ 실행 중: [{title}] · 경과 {el} · {left}")
    else:
        # 현재 작업 정보가 없을 때: 최근에 갱신된 processing 만 '실행 중', 오래된 고아는 stale 로 따로 표시
        run = _files(processing)
        live = [p for p in run if (time.time() - p.stat().st_mtime) < STALE_SEC]
        stale = [p for p in run if p not in live]
        if live:
            out.append(f"▶ 실행 중: [{title_of(live[-1])}]")
        else:
            out.append("▶ 실행 중: 없음")
        for p in stale:
            h = (time.time() - p.stat().st_mtime) / 3600
            out.append(f"⚠ stale(고아 추정): [{title_of(p)}] · {h:.0f}시간 경과")
    fs = _files(orders)
    out.append(f"⏳ 대기 큐 ({len(fs)}건)")
    t, unknown = free_at, 0
    for i, p in enumerate(fs, 1):
        mins = _eta_min(p.name)
        if mins is None:
            unknown += 1
        else:
            t += timedelta(minutes=mins)
        if i <= MAX_LIST:
            try:
                rcv = f"{datetime.fromtimestamp(p.stat().st_mtime):%H:%M}"
            except OSError:
                rcv = "--:--"
            tail = f"접수 {rcv} → 예상 ~{t:%H:%M} (예상 {mins}분)" if mins else f"접수 {rcv} → 예상 미정"
            out.append(f"{i}. [{title_of(p)}] · {tail}")
    if len(fs) > MAX_LIST:
        out.append(f"… 외 {len(fs) - MAX_LIST}건")
    if fs:
        out.append(f"🏁 전체 완료 예상 ~{t:%H:%M}" + (f" (미정 {unknown}건 제외)" if unknown else ""))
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
    return [f"📥 대기 추가: [{title_of(orders / n, n)}] (대기 {len(cur)}건)" for n in new]
