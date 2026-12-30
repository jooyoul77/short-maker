"""터미널 명령 실행 + 오류/성공 자동 판별 (표준 라이브러리만, 0토큰).
GUI 로 터미널을 치지 않고 subprocess 직통. 결과는 logs/process_events.jsonl 에 1줄 기록.
action_backend 슬롯 메모: 기본 후보 = 'Cua Driver 0.86' (#8048939904, 0.35초 백그라운드 비간섭).
  연결은 action_backend.BACKENDS 에 ActionBackend 상속 클래스 등록(GUI_AGENT_BACKEND=cua). 터미널 명령은 이 모듈이 담당.
"""
from __future__ import annotations
import json, os, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = Path(os.environ["SM_EVENTS_LOG"]) if os.environ.get("SM_EVENTS_LOG") else HERE / "logs" / "process_events.jsonl"  # 테스트는 임시 파일로
DEFAULT_ACTION_BACKEND = "cua_driver_0.86"  # 메모: #8048939904

BLOCK_PATTERNS = [
    (r"\bformat\s+[a-z]:", "디스크 포맷"),
    (r"\bdiskpart\b|\bmkfs\b", "디스크 파티션/포맷"),
    (r"\brm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)\b", "재귀 강제삭제"),
    (r"\brm\s+(-[a-z]+\s+)*--no-preserve-root", "재귀 강제삭제"),
    (r"\b(rd|rmdir)\s+(/s\b.*|.*\s/s\b)", "재귀 삭제"),
    (r"\bdel\s+.*(/s\b.*/q\b|/q\b.*/s\b)", "재귀 강제삭제"),
    (r"remove-item\b.*-recurse.*-force|remove-item\b.*-force.*-recurse", "재귀 강제삭제"),
    (r"\breg(\.exe)?\s+delete\b|remove-itemproperty\s+.*hk(lm|cu)|\bhk(lm|cu):.*remove-item", "레지스트리 파괴"),
    (r"approved_publish", "approved_publish 우회 쓰기"),
]


def is_blocked(cmd: str):
    low = cmd.lower()
    for pat, why in BLOCK_PATTERNS:
        if re.search(pat, low):
            return why
    return None


def run_cmd(cmd, cwd=None, timeout_s: float = 60, env=None) -> dict:
    """cmd: str(셸) 또는 list. 반환 stdout/stderr/exit_code/elapsed_s (+blocked)."""
    text = cmd if isinstance(cmd, str) else subprocess.list2cmdline(cmd)
    why = is_blocked(text)
    if why:
        return {"cmd": text, "stdout": "", "stderr": f"BLOCKED: {why}", "exit_code": -2,
                "elapsed_s": 0.0, "timed_out": False, "blocked": why}
    e = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    e.update(env or {})
    t0 = time.time()
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, env=e, capture_output=True,
                           timeout=timeout_s, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out, err, code, to = p.stdout, p.stderr, p.returncode, False
    except subprocess.TimeoutExpired as ex:
        out, err, code, to = ex.stdout or b"", ex.stderr or b"", -1, True
    except OSError as ex:
        out, err, code, to = b"", str(ex).encode(), 127, False

    def dec(b):
        if isinstance(b, str):
            return b
        for enc in ("utf-8", "cp949"):
            try:
                return b.decode(enc)
            except UnicodeDecodeError:
                pass
        return b.decode("utf-8", "replace")
    return {"cmd": text, "stdout": dec(out), "stderr": dec(err), "exit_code": code,
            "elapsed_s": round(time.time() - t0, 3), "timed_out": to, "blocked": None}


_RULES = [  # (reason, regex, 추천 조치)
    ("missing_module", r"ModuleNotFoundError|No module named|ImportError: cannot import",
     "해당 venv Python 사용 (예: studio\\.venv\\Scripts\\python.exe) 또는 pip install"),
    ("permission_denied", r"PermissionError|Permission denied|Access is denied|액세스가 거부",
     "권한/파일 점유 확인 (다른 프로세스가 열고 있는지, 경로 쓰기 권한)"),
    ("syntax_error", r"SyntaxError|IndentationError|TabError", "해당 파일·줄의 문법 수정"),
    ("http_403", r"\b403\b.*(Forbidden|error)|HTTP(?: Error)? 403|Forbidden", "로그인/헤더/차단 확인, 우회 말고 사람 확인"),
    ("not_found", r"FileNotFoundError|No such file|not found|is not recognized|cannot find|찾을 수 없|인식되지 않",
     "경로·명령어 철자·PATH 확인"),
]
_KEY = re.compile(r"(Error|Exception|Traceback|denied|not found|No module|Forbidden|찾을 수 없|거부)", re.I)


def classify_result(res: dict) -> dict:
    if res.get("blocked"):
        return {"status": "fail", "reason": "blocked", "key_lines": [res["stderr"]],
                "advice": "안전선에 의해 차단됨 — 사람 확인 필요"}
    err = (res.get("stderr") or "") + "\n" + (res.get("stdout") or "")
    lines = [l.strip() for l in err.splitlines() if l.strip()]
    if res.get("timed_out"):
        return {"status": "fail", "reason": "timeout", "key_lines": lines[-3:],
                "advice": "timeout_s 늘리거나 명령이 입력 대기 중인지 확인"}
    if res.get("exit_code") == 0:
        return {"status": "ok", "reason": "ok", "key_lines": [], "advice": ""}
    reason, advice = "unknown", "출력 확인 후 수동 진단"
    for r, pat, adv in _RULES:
        if re.search(pat, err, re.I):
            reason, advice = r, adv
            break
    keys = [l for l in lines if _KEY.search(l)]
    key_lines = (keys[-3:] if keys else lines[-3:])
    return {"status": "fail", "reason": reason, "key_lines": key_lines, "advice": advice}


def log_event(res: dict, cls: dict):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": datetime.now().isoformat(timespec="seconds"), "event": "terminal_cmd",
               "cmd": res["cmd"][:300], "exit_code": res["exit_code"], "elapsed_s": res["elapsed_s"],
               "status": cls["status"], "reason": cls["reason"], "key_lines": cls["key_lines"], "tokens": 0}
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def run_and_judge(cmd, cwd=None, timeout_s: float = 60) -> dict:
    res = run_cmd(cmd, cwd, timeout_s)
    cls = classify_result(res)
    log_event(res, cls)
    return {**res, **cls}


if __name__ == "__main__":
    r = run_and_judge(" ".join(sys.argv[1:]) or "python --version")
    print(f"status={r['status']} reason={r['reason']} exit={r['exit_code']} {r['elapsed_s']}s")
    for l in r["key_lines"]:
        print("  >", l)
    if r["advice"]:
        print("  추천:", r["advice"])
