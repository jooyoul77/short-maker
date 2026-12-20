"""Stop 훅 게이트 (Test 워크트리 전용). exit 2 = 중단 차단 후 Claude 에게 사유 전달.

- stop_hook_active 이거나 같은 세션에서 2회 이상 막았으면 통과(무한루프 방지)
- diff 에 .py 변경이 없으면 통과
- 변경된 파일에 대응하는 tests/test_<stem>.py + check_sian_contract 테스트를 pytest 120초 제한으로 실행
"""
from __future__ import annotations
import json, subprocess, sys, tempfile
from pathlib import Path

MAX_BLOCKS = 2
PY = Path(r"D:\shorts-maker\studio\.venv\Scripts\python.exe")
ALWAYS = ["tests/test_sm_sian_still_gate.py"]  # check_sian_contract 포함


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except Exception:
        data = {}
    if data.get("stop_hook_active"):
        return 0
    sid = str(data.get("session_id", "nosession"))
    counter = Path(tempfile.gettempdir()) / f"stop_gate_{sid}.count"
    n = int(counter.read_text()) if counter.exists() else 0
    if n >= MAX_BLOCKS:
        return 0
    root = Path(data.get("cwd") or ".")
    diff = subprocess.run(["git", "diff", "--name-only", "HEAD"], cwd=root,
                          capture_output=True, text=True, encoding="utf-8").stdout.split()
    changed = [f for f in diff if f.endswith(".py")]
    if not changed:
        return 0
    tests = {f"tests/test_{Path(f).stem}.py" for f in changed if not f.startswith("tests/")}
    tests |= {f for f in changed if f.startswith("tests/")}
    tests |= set(ALWAYS)
    tests = sorted(t for t in tests if (root / t).exists())
    if not tests:
        return 0
    py = str(PY) if PY.exists() else sys.executable
    try:
        r = subprocess.run([py, "-m", "pytest", "-q", "-x", *tests], cwd=root,
                           capture_output=True, text=True, encoding="utf-8", timeout=120)
    except subprocess.TimeoutExpired:
        return 0  # 120초 초과는 막지 않는다
    if r.returncode == 0:
        counter.unlink(missing_ok=True)
        return 0
    counter.write_text(str(n + 1))
    sys.stderr.write("pytest 실패 — 고친 뒤 끝내세요:\n" + (r.stdout + r.stderr)[-1500:])
    return 2


if __name__ == "__main__":
    sys.exit(main())
