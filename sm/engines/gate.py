"""로컬 렌더 결과 품질 게이트: ffprobe 로 규격(1080x1920·길이·오디오 제외) 확인."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def probe(mp4: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
                       capture_output=True, text=True, encoding="utf-8")
    return json.loads(r.stdout or "{}")


def check(mp4: Path, min_sec: float = 3.0, max_sec: float = 60.0) -> list[str]:
    mp4 = Path(mp4)
    if not mp4.is_file() or mp4.stat().st_size == 0:
        return ["파일 없음/빈 파일"]
    d = probe(mp4)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        return ["영상 스트림 없음"]
    errs = []
    if (v.get("width"), v.get("height")) != (1080, 1920):
        errs.append(f"해상도 {v.get('width')}x{v.get('height')} != 1080x1920")
    dur = float(d.get("format", {}).get("duration", 0) or 0)
    if not min_sec <= dur <= max_sec:
        errs.append(f"길이 {dur:.1f}s 범위 밖")
    if mp4.stat().st_size > 50 * 1024 * 1024:
        errs.append("50MB 초과")
    return errs
