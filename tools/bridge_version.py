"""브리지 메모리 코드 해시 vs 디스크 해시 — 옛 프로세스가 버튼 받아 터지는 것 차단."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state" / "bridge_version.json"
FILES = ("tools/telegram_bridge.py", "tools/tg_publish_approval.py", "tools/channel_ops.py",
         "tools/mode_contract.py", "tools/publish_precheck.py", "tools/channel_current.py", "tools/tg_three_word.py",
         "scripts/approved_publish.py",
         # 브릿지 프로세스 안에서 실제로 import 되는 실행 모듈(2026-12-29: 빠져 있어 수정 후에도 옛 코드로 돌았다)
         "tools/blogger_blog_ops.py", "tools/naver_blog_ops.py", "tools/update_blogger_post.py",
         "tools/google_official_api.py", "tools/profile_lock.py", "blog_auto/publish_blogger.py",
         "studio/uploaders/naver_clip_uploader.py")


def code_hash(files=None, root=None) -> str:
    root = Path(root or ROOT)
    h = hashlib.sha256()
    for f in (FILES if files is None else files):
        h.update(str(f).encode())
        try:
            h.update((root / f).read_bytes())
        except OSError:
            h.update(b"<missing>")
    return h.hexdigest()


def write_running(path=None, files=None, root=None) -> dict:
    rec = {"pid": os.getpid(), "hash": code_hash(files, root), "at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S")}
    p = Path(path or STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec), encoding="utf-8")
    return rec


def check(path=None, files=None, root=None) -> dict:
    disk = code_hash(files, root)
    try:
        run = json.loads(Path(path or STATE).read_text(encoding="utf-8")).get("hash")
    except (OSError, ValueError):
        return {"ok": False, "running": None, "disk": disk}
    return {"ok": run == disk, "running": run, "disk": disk}


if __name__ == "__main__":
    r = check()
    print("OK" if r["ok"] else "STALE", (r["running"] or "-")[:10], r["disk"][:10])
    sys.exit(0 if r["ok"] else 1)
