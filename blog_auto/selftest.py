"""python -m blog_auto.selftest --no-claude : 실행 경로 소스에 외부 에이전트 호출 문자열이 0건인지 검사."""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import config

NEEDLE = "cl" + "aude"          # 이 파일 자체가 걸리지 않게 쪼개 둔다
EXTS = {".py", ".bat", ".ps1", ".vbs", ".md", ".txt"}


def strip_py_comments(text: str) -> str:
    """주석·독스트링 제외(스펙: 주석·문서는 제외). 완벽한 파서가 아니라 줄 단위 근사."""
    text = re.sub(r'"""[\s\S]*?"""', "", text)
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))


def scan(roots=None) -> list[str]:
    hits = []
    roots = roots or [config.PKG] + [config.ROOT / n for n in ("run_blog_auto.bat", "blog_auto_hidden.vbs", "install_blog_auto_task.ps1",
                                                               "uninstall_blog_auto_task.ps1", "00_blog_auto_dryrun.bat", "00_blog_auto_stop.bat")]
    files = []
    for r in roots:
        r = Path(r)
        if r.is_dir():
            files += [f for f in r.rglob("*") if f.is_file() and f.suffix in EXTS and f.name != "selftest.py"
                      and "prompts" not in f.parts and "state" not in f.parts and "config" not in f.parts and f.suffix != ".md"]
        elif r.exists():
            files.append(r)
    for f in files:
        try:
            t = f.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        if f.suffix == ".py":
            t = strip_py_comments(t)
        elif f.suffix in (".bat", ".ps1", ".vbs"):
            t = "\n".join(ln for ln in t.splitlines() if not re.match(r"\s*(rem\b|::|#|')", ln, re.I))
        for i, ln in enumerate(t.splitlines(), 1):
            if NEEDLE in ln.lower():
                hits.append(f"{f}:{i}: {ln.strip()[:80]}")
    return hits


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if "--no-claude" in a:
        hits = scan()
        print(f"실행 경로 외부 에이전트 문자열 {len(hits)}건")
        for h in hits:
            print(" ", h)
        return 0 if not hits else 1
    print("usage: --no-claude")
    return 2


if __name__ == "__main__":
    sys.exit(main())
