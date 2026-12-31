"""공용 읽기 전용 상태/로그 스냅샷 (0토큰, 모든 모델 공용).

생존(worker/chat worker/ComfyUI) · 로그 마지막 시각과 최근 에러/완료 줄 · 최근 done 결과 5건을 모아
docs/reports/diag_snapshot_latest.json / .md 로 쓴다. 아무것도 수정·실행하지 않는다(읽기만).
민감값(API 키·토큰)은 마스킹한다.

  python tools/diag_snapshot.py            # 파일 생성 + md 출력
  python tools/diag_snapshot.py --llm      # 로컬 LLM(qwen3) 3줄 요약 추가
  python tools/diag_snapshot.py --queue-dir X --no-write   # 테스트용
"""
from __future__ import annotations

import argparse
import json
import re
import socket
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "reports"
LOGS = {
    "worker.log": ROOT / "output" / "worker" / "worker.log",
    "chat/worker.log": ROOT / "chat" / "worker.log",
    "queue_watchdog.log": ROOT / "output" / "worker" / "queue_watchdog.log",
}
ERR_RE = re.compile(r"error|fail|traceback|exception|실패|오류|에러|needs_login", re.I)
DONE_RE = re.compile(r"done|완료|PASS|성공", re.I)

_SECRET = [
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"),
    re.compile(r"\b(?:ghp|gho|ghs|github_pat|sk|gsk|AIza|xox[bp]|hf|nvapi)[_\-]?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)((?:api[_-]?key|token|secret|password|passwd|authorization|cookie)\s*[=:]\s*)\S+"),
    re.compile(r"\b(?=[A-Za-z0-9\-]*\d)(?=[A-Za-z0-9\-]*[A-Za-z])[A-Za-z0-9\-]{40,}\b"),
]


def mask(s: str) -> str:
    s = _SECRET[0].sub(r"\1***", s)
    s = _SECRET[1].sub("***", s)
    s = _SECRET[2].sub(r"\1***", s)
    return _SECRET[3].sub("***", s)


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.5):
            return True
    except OSError:
        return False


def cmdlines() -> list[str]:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process | Where-Object {$_.CommandLine} | ForEach-Object {$_.CommandLine}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))     # 콘솔 깜빡임·포커스 뺏김 방지
        return r.stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []


def liveness() -> dict:
    cl = cmdlines()
    has = lambda pat: any(re.search(pat, c) for c in cl)
    return {
        "studio.worker": has(r"studio\.worker"),
        "github_chat_worker": port_open(47454) or has(r"github_chat_worker"),
        "ComfyUI": port_open(8188) or has(r"ComfyUI[\\/]main\.py"),
    }


def tail_lines(p: Path, n: int = 400) -> list[str]:
    try:
        size = p.stat().st_size
        with p.open("rb") as f:
            f.seek(max(0, size - 60000))
            data = f.read().decode("utf-8", errors="replace")
        return data.splitlines()[-n:]
    except OSError:
        return []


def log_info(p: Path) -> dict:
    if not p.exists():
        return {"exists": False}
    lines = [l for l in tail_lines(p) if l.strip()]
    mtime = datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    errs = [mask(l.strip()[:200]) for l in lines if ERR_RE.search(l)][-3:]
    dones = [mask(l.strip()[:200]) for l in lines if DONE_RE.search(l)][-2:]
    return {"exists": True, "modified": mtime, "last_line": mask(lines[-1].strip()[:200]) if lines else "",
            "recent_errors": errs, "recent_done": dones}


def _pick(d: dict, *keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def recent_results(qdir: Path, n: int = 5) -> list[dict]:
    files = sorted(list(qdir.glob("*_result.log")) + list(qdir.glob("*result.json")),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:n]
    out = []
    for p in files:
        item = {"file": p.name, "finished": datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")}
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            out.append(item)
            continue
        d = None
        if p.suffix == ".json":
            try:
                d = json.loads(raw)
            except ValueError:
                d = None
        if isinstance(d, dict):
            item["task_id"] = _pick(d, "task_id", "id", "task", "name") or re.sub(r"\.txt.*$", "", p.name)
            item["exit_code"] = _pick(d, "exit_code", "returncode", "rc", "code")
            item["seconds"] = _pick(d, "duration_sec", "elapsed_sec", "duration", "elapsed", "seconds")
            msg = _pick(d, "summary", "result", "message", "error", "stderr", "stdout") or ""
            item["summary"] = mask(" ".join(str(msg).split())[:200])
        else:
            m = re.search(r"exit[_ ]?code\D{0,3}(-?\d+)", raw, re.I)
            item["task_id"] = re.sub(r"(_result)?\.log$", "", p.name)
            item["exit_code"] = int(m.group(1)) if m else None
            tail = [l.strip() for l in raw.splitlines() if l.strip()][-2:]
            item["summary"] = mask(" / ".join(tail)[:200])
        out.append(item)
    return out


# ── 데몬 3단 판정 (HEALTHY / STALLED / DEAD) ──────────────────────────
STALL_MIN = {"studio.worker": 15, "github_chat_worker": 10}   # 분
DAEMON_LOG = {"studio.worker": "worker.log", "github_chat_worker": "chat/worker.log"}
ORDERS = ROOT / "queue" / "orders"
ALERT_STATE = ROOT / "output" / "worker" / "diag_alert_state.json"
ALERT_COOLDOWN_MIN = 60


def pending_counts(orders: Path | None = None) -> dict:
    """대기 중 주문서 수. chat 접수(claude_task_chat_*)는 chat worker, 나머지는 worker."""
    files = [p.name for p in (orders or ORDERS).glob("*.txt")] if (orders or ORDERS).exists() else []
    chat = sum(1 for n in files if "_chat_" in n)
    return {"studio.worker": len(files) - chat, "github_chat_worker": chat}


def classify(alive: bool, pending: int, idle_min: float | None, limit_min: float) -> tuple[str, str]:
    """(상태, 사유). idle_min: 로그가 마지막으로 갱신된 뒤 경과 분(없으면 None)."""
    if not alive:
        return "DEAD", "프로세스 없음"
    if pending > 0 and (idle_min is None or idle_min >= limit_min):
        shown = "로그 없음" if idle_min is None else f"로그 {int(idle_min)}분째 무갱신"
        return "STALLED", f"대기 {pending}건인데 {shown}(임계 {int(limit_min)}분)"
    return "HEALTHY", ""


def daemon_status(alive: dict, logs: dict, pending: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    out = {}
    for name, limit in STALL_MIN.items():
        lg = logs.get(DAEMON_LOG[name], {})
        idle = None
        if lg.get("exists"):
            idle = (now - datetime.strptime(lg["modified"], "%Y-%m-%d %H:%M:%S")).total_seconds() / 60
        st, why = classify(bool(alive.get(name)), pending.get(name, 0), idle, limit)
        out[name] = {"state": st, "pending": pending.get(name, 0),
                     "idle_min": None if idle is None else round(idle, 1),
                     "needs_escalation": st != "HEALTHY",
                     "escalation_reason": f"{name} {st}: {why}" if why else ""}
    return out


def maybe_alert(daemons: dict, send=None, state_path: Path | None = None, now: datetime | None = None,
                cooldown_min: int = ALERT_COOLDOWN_MIN, restart: bool = False) -> list[str]:
    """STALLED/DEAD 1줄 텔레그램 경보. 같은 (데몬,상태)는 쿨다운 동안 재전송 안 함. 보낸 줄 목록 반환.
    restart 는 옵션(기본 꺼짐): 지금은 경보만, 자동 재시작은 구현하지 않고 표시만 한다."""
    now = now or datetime.now()
    sp = state_path or ALERT_STATE
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    sent = []
    for name, d in daemons.items():
        key = f"{name}:{d['state']}"
        if d["state"] == "HEALTHY":
            st = {k: v for k, v in st.items() if not k.startswith(name + ":")}  # 회복 → 다음 장애 즉시 경보
            continue
        last = st.get(key)
        if last and (now - datetime.fromisoformat(last)).total_seconds() < cooldown_min * 60:
            continue
        line = mask(f"[진단] {d['escalation_reason']}" + (" (자동재시작 옵션 켜짐·미구현)" if restart else ""))
        if send is None:
            from tools.telegram_notify import send_text as send  # noqa: PLC0415
        if send(line):
            st[key] = now.isoformat(timespec="seconds")
            sent.append(line)
    try:
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return sent


ON_DEMAND = {"ComfyUI"}   # 필요할 때만 켜지는 프로세스: 꺼짐은 정상(DEAD/STALLED 아님)


def alive_label(name: str, alive: bool) -> str:
    if name in ON_DEMAND:
        return "살아있음(사용 중/유휴 대기)" if alive else "ON_DEMAND(대기 중/꺼짐 정상)"
    return "살아있음" if alive else "꺼짐"


def build(qdir: Path) -> dict:
    alive, logs = liveness(), {k: log_info(v) for k, v in LOGS.items()}
    daemons = daemon_status(alive, logs, pending_counts())
    esc = [d["escalation_reason"] for d in daemons.values() if d["needs_escalation"]]
    return {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "env": "Test",
        "alive": alive,
        "daemons": daemons,
        "needs_escalation": bool(esc),
        "escalation_reason": " | ".join(esc),
        "logs": logs,
        "recent_results": recent_results(qdir),
    }


def to_md(s: dict, llm: str = "") -> str:
    L = [f"# 진단 스냅샷 ({s['generated']})", ""]
    if llm:
        L += ["## 요약(로컬 LLM)", llm, ""]
    L += ["## 생존"] + [f"- {k}: {alive_label(k, v)}" for k, v in s["alive"].items()]
    L += ["", "## 데몬 상태(3단)"]
    for k, d in s.get("daemons", {}).items():
        L.append(f"- {k}: {d['state']} (대기 {d['pending']}건, 로그 무갱신 {d['idle_min']}분)"
                 + (f" ⚠ {d['escalation_reason']}" if d["needs_escalation"] else ""))
    L += ["", "## 로그"]
    for k, v in s["logs"].items():
        if not v.get("exists"):
            L.append(f"- {k}: 파일 없음")
            continue
        L.append(f"- {k}: 마지막 {v['modified']} | {v['last_line'][:90]}")
        L += [f"  - 에러: {e[:110]}" for e in v["recent_errors"]]
        L += [f"  - 완료: {e[:110]}" for e in v["recent_done"][-1:]]
    L += ["", "## 최근 결과 5건"]
    for r in s["recent_results"]:
        L.append(f"- {r.get('task_id')} | exit={r.get('exit_code')} | {r.get('seconds')}s | "
                 f"{r['finished']} | {r.get('summary', '')[:100]}")
    if not s["recent_results"]:
        L.append("- (없음)")
    return "\n".join(L) + "\n"


def llm_summary(s: dict) -> str:
    """로컬 LLM(0토큰) 3줄 요약. 실패하면 빈 문자열."""
    prompt = ("아래 시스템 상태 JSON 을 쉬운 한국어 3줄로 요약해. 꺼진 것·최근 에러·실패 작업을 우선.\n"
              + json.dumps(s, ensure_ascii=False)[:5000])
    payload = {"model": "qwen3:14b", "stream": False, "think": False, "keep_alive": "5m",
               "options": {"num_ctx": 4096, "num_predict": 300, "temperature": 0.2},
               "messages": [{"role": "user", "content": prompt}]}
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(payload).encode("utf-8"),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            out = json.loads(r.read().decode("utf-8"))["message"]["content"]
        return mask(re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip())
    except Exception:  # noqa: BLE001
        return ""


def run(llm: bool = False, write: bool = True, queue_dir: Path | None = None) -> str:
    s = build(queue_dir or ROOT / "queue" / "done")
    md = to_md(s, llm_summary(s) if llm else "")
    if write:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "diag_snapshot_latest.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
        (OUT_DIR / "diag_snapshot_latest.md").write_text(md, encoding="utf-8", newline="\n")
    return md


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--queue-dir")
    ap.add_argument("--alert", action="store_true", help="STALLED/DEAD 면 텔레그램 1줄 경보(쿨다운 60분)")
    ap.add_argument("--auto-restart", action="store_true", help="옵션(기본 꺼짐, 현재 미구현·표시만)")
    a = ap.parse_args()
    qd = Path(a.queue_dir) if a.queue_dir else None
    print(run(a.llm, not a.no_write, qd))
    if a.alert:
        s = build(qd or ROOT / "queue" / "done")
        for line in maybe_alert(s["daemons"], restart=a.auto_restart):
            print("ALERT:", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
