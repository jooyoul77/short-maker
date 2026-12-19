"""아티팩트 레일 CLI: build-shorts|build-blog|qa|approve|publish|show <id>."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sm.artifacts import pipeline as p
from sm.artifacts.store import Artifact


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sm-artifact")
    ap.add_argument("cmd", choices=["build-shorts", "build-blog", "build-news", "build-brief", "build-blog-brief", "qa", "approve", "publish", "show"])
    ap.add_argument("id")
    ap.add_argument("--src")
    ap.add_argument("--by", default="mock")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build-shorts":
            d = p.build_shorts(a.id, a.src)
        elif a.cmd == "build-news":
            d = p.build_news(a.id, Path(a.src))
        elif a.cmd == "build-brief":
            d = p.build_brief(a.id, a.src)
        elif a.cmd == "build-blog-brief":
            d = p.build_blog_brief(a.id, a.src)
        elif a.cmd == "build-blog":
            d = p.build_blog(a.id, a.src)
        elif a.cmd == "qa":
            d = p.qa(a.id)
        elif a.cmd == "approve":
            d = p.approve(a.id, a.by)
        elif a.cmd == "publish":
            d = p.publish(a.id, a.dry_run)
        else:
            d = Artifact(a.id).data
    except (PermissionError, RuntimeError, ValueError, FileNotFoundError) as e:
        print(f"BLOCKED/FAIL: {e}")
        return 3 if isinstance(e, PermissionError) else 1
    print(a.id, d["state"], d.get("bundle_sha", "")[:12])
    return 0


if __name__ == "__main__":
    sys.exit(main())
