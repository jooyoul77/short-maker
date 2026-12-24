"""커밋 직전 스테이징 파일 중 50MB 이상을 차단한다. 설치: python tools/check_large_files.py --install"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

LIMIT = 50 * 1024 * 1024


def staged_large(limit: int = LIMIT, root: Path | None = None) -> list[tuple[int, str]]:
    root = root or Path(__file__).resolve().parents[1]
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=AM", "-z"], cwd=root,
                         capture_output=True).stdout.decode("utf-8", "replace")
    big = []
    for name in filter(None, out.split("\0")):
        p = root / name
        try:
            if p.is_file() and p.stat().st_size > limit:
                big.append((p.stat().st_size, name))
        except OSError:
            pass
    return big


def main(argv: list[str]) -> int:
    root = Path(__file__).resolve().parents[1]
    if "--install" in argv:
        hook = root / ".git" / "hooks" / "pre-commit"
        hook.write_text('#!/bin/sh\nexec python tools/check_large_files.py\n', encoding="utf-8", newline="\n")
        print(f"설치: {hook}")
        return 0
    big = staged_large(root=root)
    for size, name in big:
        print(f"[차단] {size / 1048576:.0f}MB {name}", file=sys.stderr)
    if big:
        print("50MB 이상 파일은 커밋 불가: 스테이지에서 빼고 .gitignore 에 추가", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
