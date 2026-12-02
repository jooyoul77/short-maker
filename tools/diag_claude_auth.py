"""claude -p 가 작업 스케줄러(숨김) 환경에서 'Not logged in' 이 되는 원인을 찾는 진단 스크립트.

  python tools/diag_claude_auth.py <태그>   ->  output/worker/diag_claude_<태그>.log
같은 스크립트를 (1) 탐색기 더블클릭(대화형)과 (2) 스케줄러 숨김 실행에서 각각 돌려 환경 차이를 비교한다.
인증 파일 '내용'은 절대 출력하지 않고 존재·크기·시각만 적는다.
"""
from __future__ import annotations

import getpass
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
tag = sys.argv[1] if len(sys.argv) > 1 else "run"
out = ROOT / "output" / "worker"
out.mkdir(parents=True, exist_ok=True)
fh = open(out / f"diag_claude_{tag}.log", "w", encoding="utf-8")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def w(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    fh.write(s + "\n"); fh.flush()


def sh(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NOWIN, shell=isinstance(cmd, str))
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return -1, f"{type(e).__name__}: {e}"


def stat(p: Path) -> str:
    try:
        s = p.stat()
        kind = "dir" if p.is_dir() else f"{s.st_size}B"
        return f"있음 ({kind}, {datetime.fromtimestamp(s.st_mtime):%Y-%m-%d %H:%M})"
    except OSError:
        return "없음"


w(f"== claude 인증 진단 [{tag}] {datetime.now():%Y-%m-%d %H:%M:%S}")
w("python:", sys.executable)
w("getpass.getuser():", getpass.getuser())
for k in ("USERNAME", "USERDOMAIN", "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA",
          "TEMP", "SESSIONNAME", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH", "XDG_CONFIG_HOME"):
    w(f"env {k} =", os.environ.get(k, "(없음)"))
for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK"):
    w(f"env {k} =", "설정됨(값 비공개)" if os.environ.get(k) else "(없음)")
w("Path.home():", Path.home())
w("os.path.expanduser('~'):", os.path.expanduser("~"))
home = Path.home()
for rel in (".claude", ".claude/.credentials.json", ".claude.json", ".claude/settings.json"):
    w(f"  ~/{rel}:", stat(home / rel))
prof = os.environ.get("USERPROFILE")
if prof and Path(prof) != home:
    for rel in (".claude", ".claude/.credentials.json", ".claude.json"):
        w(f"  USERPROFILE/{rel}:", stat(Path(prof) / rel))
for d in sorted(Path("C:/Users").glob("*")) if os.name == "nt" else []:
    c = d / ".claude" / ".credentials.json"
    if c.exists():
        w(f"  [다른 프로필에도 있음] {c}: {stat(c)}")
w("which claude:", shutil.which("claude"), "| claude.cmd:", shutil.which("claude.cmd"))
rc, o = sh("whoami /user /fo list") if os.name == "nt" else (0, "")
w("whoami:", o.replace("\n", " | "))
rc, o = sh("whoami /groups /fo csv /nh") if os.name == "nt" else (0, "")
w("무결성 수준:", [x.split('","')[0].strip('"') for x in o.splitlines() if "Mandatory Label" in x])
rc, o = sh(["claude", "--version"], 30)
w("claude --version:", rc, o[:200])
rc, o = sh(["claude", "auth", "status"], 30)
w("claude auth status:", rc, o[:400])
rc, o = sh(["claude", "-p", "OK 라고만 답해", "--max-turns", "1"], 120)
w("claude -p 결과:", rc, o[:400])
w("== 끝")
