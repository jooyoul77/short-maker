"""Phase 25: 워커 재시작 시 done/ 에 결과 로그가 없는 번호 task 는 무시하지 않고 실행 대상으로 둔다."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio import worker as W  # noqa: E402

bad = 0


def check(name, ok):
    global bad
    print("PASS" if ok else "FAIL", name)
    bad += not ok


with tempfile.TemporaryDirectory() as t:
    q = Path(t)
    (q / "done").mkdir()
    for n in ("claude_task_16_a.txt", "claude_task_17_b.txt", "claude_task_18_c.txt", "claude_task.txt", "claude_task_v4.txt"):
        (q / n).write_text("x", encoding="utf-8")
    (q / "done" / "20261203-100000_claude_task_18_c_result.log").write_text("ok", encoding="utf-8")
    W.known_tasks = lambda: {"claude_task_16_a.txt", "claude_task_17_b.txt"}   # 예전 재시작이 무시로 기록한 것
    skip, pending = W.startup_task_skip(q)
    check("결과 로그 없는 번호 task(16,17)는 실행 대상", pending == ["claude_task_16_a.txt", "claude_task_17_b.txt"])
    check("실행 대상은 skip 에 없다", not ({"claude_task_16_a.txt", "claude_task_17_b.txt"} & skip))
    check("결과 로그가 있는 task(18)는 무시", "claude_task_18_c.txt" in skip and "claude_task_18_c.txt" not in pending)
    check("번호 없는 옛 파일은 계속 무시", {"claude_task_v4.txt"} <= skip)
sys.exit(1 if bad else 0)
