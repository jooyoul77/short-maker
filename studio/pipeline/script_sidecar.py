"""#123 — 렌더가 끝난 mp4 옆에 '실제로 발화된 대본'을 남긴다.

재업로드·재검수 때 작업 폴더의 script.json 이 나중에 고쳐져 있어도, 그 영상이 실제로 읽은
대본으로 STT 게이트를 돌리게 하는 것이 목적이다(대본 불일치로 인한 오탐·통과 방지).

  rendered\\x.mp4 옆 → rendered\\x.script.txt (한 줄 텍스트, 게이트가 우선 사용)
                      rendered\\x_script.json (이름·시각·게이트 결과 메타)
"""
from __future__ import annotations

import json
import time
from pathlib import Path

GRACE_SEC = 60          # mp4 보다 이만큼 넘게 오래된 대본 파일은 '옛 대본'으로 본다


def txt_path(video) -> Path:
    return Path(video).with_suffix(".script.txt")


def json_path(video) -> Path:
    v = Path(video)
    return v.with_name(f"{v.stem}_script.json")


def write(video, script: str, **extra) -> Path:
    """mp4 옆에 발화 대본을 남긴다. script 는 숫자가 한글 읽기로 바뀐 '최종 TTS 대본'이어야 한다."""
    v = Path(video)
    body = (script or "").strip()
    txt, js = txt_path(v), json_path(v)
    txt.parent.mkdir(parents=True, exist_ok=True)
    txt.write_text(body + "\n", encoding="utf-8")
    js.write_text(json.dumps({"video": v.name, "script": body, "made_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                              **extra}, ensure_ascii=False, indent=2), encoding="utf-8")
    return txt


def read(video) -> str | None:
    """mp4 옆 발화 대본(없거나 mp4 가 나중에 다시 만들어졌으면 None)."""
    v = Path(video)
    p = txt_path(v)
    if not p.exists():
        return None
    try:
        if p.stat().st_mtime + GRACE_SEC < v.stat().st_mtime:
            return None
    except OSError:
        pass
    return p.read_text(encoding="utf-8-sig").strip() or None
