"""초안 시안을 드라이브(shorts-queue/rendered/blog_drafts/{YYYYMMDD_slot}/)에 복사 — 원격 저장소와 무관하게 검수.
manuscript.md(또는 blogger.html) + 사용 이미지 썸네일. 실패해도 본 흐름을 막지 않는다."""
from __future__ import annotations

import shutil
from pathlib import Path

from . import config

LOCAL_DRAFTS = Path(r"D:\shorts_preview\blog_drafts")   # 기본: 로컬 검수 폴더
DRIVE_DRAFTS = config.ROOT / "shorts-queue" / "rendered" / "blog_drafts"   # 구글 드라이브: 기본 OFF(BLOG_DRIVE_COPY=1 일 때만, 수동)
THUMB_W = 480


def _thumb(src: Path, dst: Path) -> None:
    try:
        from PIL import Image
        with Image.open(src) as im:
            im.thumbnail((THUMB_W, THUMB_W * 4))
            im.convert("RGB").save(dst.with_suffix(".jpg"), quality=70)
    except Exception:
        shutil.copy2(src, dst)


def copy_draft(manuscript, files, day: str, slot: str, root: Path | None = None) -> Path | None:
    """-> 대상 폴더 또는 None(드라이브 폴더 없음/실패)."""
    import os
    base = Path(root) if root else (DRIVE_DRAFTS if os.environ.get("BLOG_DRIVE_COPY") == "1" else LOCAL_DRAFTS)
    if root is None and base is DRIVE_DRAFTS and not base.parent.parent.exists():
        return None
    try:
        dest = base / f"{day.replace('-', '')}_{slot}"
        (dest / "thumbs").mkdir(parents=True, exist_ok=True)
        ms = Path(manuscript)
        if ms.exists():
            shutil.copy2(ms, dest / ms.name)
        for _k, p in files or []:
            p = Path(p)
            if p.exists():
                _thumb(p, dest / "thumbs" / p.name)
        return dest
    except OSError:
        return None
