"""plugins/context_mode — mksglu/context-mode(SQLite FTS5 컨텍스트 압축) 연결. 없으면 None/False 반환(기능 영향 없음).

실험용(테스트계). 프로덕션 경로에서 호출하지 않는다. rtk(명령 출력 압축)와 역할이 달라 공존:
rtk = 명령 stdout 즉시 요약, context_mode = 긴 로그/파일을 색인해 필요한 조각만 검색.
라이선스 Elastic-2.0(내부 비상업 사용). 설치: tmp_ctxmode 에서 `npm i context-mode`.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

_LOCAL = Path(__file__).resolve().parents[2] / "tmp_ctxmode" / "node_modules" / ".bin"


def binary() -> Optional[str]:
    env = os.environ.get("CONTEXT_MODE_BIN")
    if env and Path(env).exists():
        return env
    for name in ("context-mode.cmd", "context-mode"):
        p = _LOCAL / name
        if p.exists():
            return str(p)
    return shutil.which("context-mode")


def available() -> bool:
    return binary() is not None


def _run(args: list[str], project: Path | str, timeout: int = 60) -> Optional[str]:
    exe = binary()
    if not exe:
        return None
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def index(path: Path | str, project: Path | str) -> bool:
    return _run(["index", str(path), "--project", str(project)], project) is not None


def search(query: str, project: Path | str) -> Optional[str]:
    out = _run(["search", query, "--project", str(project)], project)
    if out is None:
        return None
    # DB/Project 메타 줄 제외, 본문만
    return "\n".join(l for l in out.splitlines() if not l.startswith(("DB:", "Project:"))).strip()
