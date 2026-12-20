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


def check_sian_contract(contract: dict | Path | str) -> list[str]:
    """시안 계약서(sian_contract.json) 검사. 빈 리스트=PASS, 하나라도 있으면 QA_FAILED.

    - renderer == 'StoryGenNews', character_allowed == false
    - required_per_cut(chart·real_media) 이 모든 컷에 있어야 함. 실사는 source 가 채워져야 함.
    """
    if not isinstance(contract, dict):
        try:
            contract = json.loads(Path(contract).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return [f"QA_FAILED: 계약서 읽기 실패({e})"]
    errs = []
    if contract.get("renderer") != "StoryGenNews":
        errs.append(f"renderer {contract.get('renderer')!r} != 'StoryGenNews'")
    if contract.get("character_allowed") is not False:
        errs.append("character_allowed 는 false 여야 함")
    cuts = contract.get("cuts") or []
    if not cuts:
        errs.append("cuts 없음")
    need = contract.get("required_per_cut") or ["chart", "real_media"]
    for c in cuts:
        cid = c.get("id", "?")
        if "chart" in need and not (c.get("chart") or {}).get("type"):
            errs.append(f"{cid}: 차트 누락")
        if "real_media" in need:
            rm = c.get("real_media") or {}
            if not rm.get("slot") or not rm.get("source"):
                errs.append(f"{cid}: 실사 누락(source 없음)")
    return [f"QA_FAILED: {e}" for e in errs]
