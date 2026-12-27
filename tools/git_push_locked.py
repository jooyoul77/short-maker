"""공통 push 락 안에서 커밋·push (#333). 사용: python tools/git_push_locked.py -m "메시지" [--repo 경로]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from studio import gitlock  # noqa: E402


def git(repo: Path, *args: str, timeout: float = 120) -> int:
    return gitlock.run_git(args, repo, timeout=timeout).returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="git add(queue 제외)·commit·push 를 git_push.lock 안에서 한다")
    ap.add_argument("-m", "--message", required=True, help="커밋 메시지")
    ap.add_argument("--repo", default=str(ROOT), help="저장소 경로(기본: 이 저장소)")
    ap.add_argument("--push-only", action="store_true", help="add·commit 생략, 이미 있는 커밋만 push(백업용)")
    a = ap.parse_args(argv)
    repo = Path(a.repo)
    if not a.push_only:
        if git(repo, "add", "-A", "--", ".", ":(exclude)queue") != 0:
            return 1
        if git(repo, "diff", "--cached", "--quiet") != 0 and git(repo, "commit", "-m", a.message) != 0:
            return 1
    with gitlock.push_lock(ROOT):
        if git(repo, "fetch", "origin", "main") != 0:
            return 1
        if git(repo, "rebase", "origin/main") != 0:
            git(repo, "rebase", "--abort")
            return 1
        return git(repo, "push", "origin", "HEAD:main")


if __name__ == "__main__":
    sys.exit(main())
