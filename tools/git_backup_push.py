"""매일 05:00 백업 push (작업 스케줄러 shorts-git-backup-0500). 사용: python tools/git_backup_push.py [--dry-run]
- 커밋하지 않는다(작업 전 snapshot 커밋이 이미 로컬에 있음). 실제 push 는 tools/git_push_locked.py --push-only(공통 락·rebase, --force 없음).
- 실패(충돌·거부·락 타임아웃)하면 재시도 없이 텔레그램 OPS 알림 후 종료 코드 1.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


LOG = ROOT / "logs" / "git_backup_push.log"


def _log(msg: str) -> None:
    """단계별 로그(비차단). logs/git_backup_push.log 에 시각과 함께 추가."""
    import time
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


def notify(summary: str) -> None:
    try:
        import event_router
        event_router.emit_ops("git-backup-0500", summary)
    except Exception as e:  # 알림 실패는 비차단
        print(f"[notify 실패] {type(e).__name__}: {e}")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    dry = "--dry-run" in argv
    r = subprocess.run(["git", "rev-list", "--count", "origin/main..HEAD"], cwd=str(ROOT), capture_output=True, text=True)
    ahead = r.stdout.strip() or "?"
    _log(f"start ahead={ahead} dry={dry} rev-list rc={r.returncode}")
    if dry:
        print(f"[dry-run] push 대상 커밋 {ahead}개 (push 안 함)")
        return 0
    try:
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "git_push_locked.py"), "--push-only", "-m", "backup"],
                           cwd=str(ROOT), timeout=1500, capture_output=True, text=True, encoding="utf-8", errors="replace")
        rc = p.returncode
        if rc != 0:
            tail = (p.stderr or "").strip().splitlines()
            _log(f"push FAIL rc={rc} stderr_last={tail[-1] if tail else ''}")
    except subprocess.TimeoutExpired:
        rc = 124
        _log("push FAIL rc=124 timeout 1500s")
    _log(f"done rc={rc}")
    notify(f"git 백업 push {'완료' if rc == 0 else '실패·정지(수동 확인 필요, rc=%d)' % rc} (직전 ahead={ahead})")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
