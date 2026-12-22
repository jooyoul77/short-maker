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
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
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


def build(qdir: Path) -> dict:
    return {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "env": "Test",
        "alive": liveness(),
        "logs": {k: log_info(v) for k, v in LOGS.items()},
        "recent_results": recent_results(qdir),
    }


def to_md(s: dict, llm: str = "") -> str:
    L = [f"# 진단 스냅샷 ({s['generated']})", ""]
    if llm:
        L += ["## 요약(로컬 LLM)", llm, ""]
    L += ["## 생존"] + [f"- {k}: {'살아있음' if v else '꺼짐'}" for k, v in s["alive"].items()]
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
    a = ap.parse_args()
    print(run(a.llm, not a.no_write, Path(a.queue_dir) if a.queue_dir else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
