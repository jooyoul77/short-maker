"""QA 게이트: 쇼츠(해상도·길이·음량·싱크·금지어) / 블로그(분량·1인칭·금지어·SEO). 재렌더 없음."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from sm.engines import gate as video_gate

BANNED = ["을 통해", "측면에서", "제공합니다", "최고의", "무조건", "100% 보장", "링크 클릭"]


def _banned(text: str) -> list[str]:
    return [f"금지어: {w}" for w in BANNED if w in text]


def _loudnorm(mp4: Path) -> tuple[float | None, list[str]]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return (float(m[-1]) if m else None), []


def check_shorts(adir: Path, meta: dict) -> list[str]:
    mp4 = adir / "video.mp4"
    errs = list(video_gate.check(mp4))
    if errs:
        return errs
    d = video_gate.probe(mp4)
    streams = d.get("streams", [])
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    v = next(s for s in streams if s.get("codec_type") == "video")
    if a is None:
        errs.append("오디오 스트림 없음(음량 검사 불가)")
    else:
        lufs, _ = _loudnorm(mp4)
        if lufs is None or not -24.0 <= lufs <= -8.0:
            errs.append(f"음량 {lufs} LUFS 범위(-24~-8) 밖")
        da, dv = float(a.get("duration") or 0), float(v.get("duration") or 0)
        if da and dv and abs(da - dv) > 0.5:
            errs.append(f"싱크: 오디오 {da:.2f}s vs 영상 {dv:.2f}s")
    if not (adir / "cover.png").is_file():
        errs.append("커버 없음")
    errs += _banned(json.dumps(meta, ensure_ascii=False))
    if not meta.get("title_candidates"):
        errs.append("title_candidates 없음")
    return errs


def check_blog(adir: Path, meta: dict) -> list[str]:
    p = adir / "draft.md"
    if not p.is_file():
        return ["초안 없음"]
    t = p.read_text(encoding="utf-8")
    errs = _banned(t)
    body = re.sub(r"\s+", "", t)
    if len(body) < 200:
        errs.append(f"본문 {len(body)}자 < 200자")
    if not re.search(r"(저는|제가|내가|나는|저의|제 )", t):
        errs.append("1인칭 서술 없음")
    title = meta.get("title", "")
    kw = meta.get("keyword", "")
    if not title or not 10 <= len(title) <= 40:
        errs.append("SEO: 제목 10~40자 아님")
    if kw and kw not in title:
        errs.append("SEO: 제목에 핵심 키워드 없음")
    if kw and kw not in t[:300]:
        errs.append("SEO: 도입부 키워드 없음")
    if not meta.get("disclosure"):
        errs.append("리뷰 게이트: 광고/협찬 고지(disclosure) 없음")
    return errs
