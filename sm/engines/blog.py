"""blog_auto 어댑터(테스트계): 로컬 초안 드라이런만. 발행은 항상 차단(--publish/--approve 금지)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = {"--publish", "--approve", "--force"}


def build_cmd(slot: str, preflight: bool = False) -> list[str]:
    cmd = [sys.executable, "-m", "blog_auto.run", "--slot", slot, "--dry-run"]
    if preflight:
        cmd.append("--preflight")
    assert not FORBIDDEN & set(cmd)
    return cmd


def dry_run(slot: str, preflight: bool = False, timeout: int = 900) -> int:
    return subprocess.run(build_cmd(slot, preflight), cwd=ROOT, timeout=timeout).returncode
