"""경쟁 리빙 쇼츠 URL → 컷 전환·훅·당위성(why_need)·활용 장면(use_scene)·CTA 구간 분해 (rea-video / claude-video 패턴의 로컬 간이판).

  python -m sm.analyzers.ref_breakdown URL [--json out.json]

- 컷 전환·길이는 video_axes(yt-dlp+ffmpeg)로 잰다. 영상은 임시 폴더에서만 쓰고 분석 뒤 지운다.
- 자동자막(vtt)이 있으면 구간별 문장을 키워드로 역할 분류한다. 없으면 시간 비율로만 나눈다.
- 순수 함수(`parse_vtt`·`segment`·`breakdown`)는 네트워크 없이 테스트된다. 실패는 예외 대신 warnings.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from sm.analyzers import video_axes as va

HOOK_SEC = 3.0
CTA_RATIO = 0.12
WHY_WORDS = re.compile(r"왜|지금|필요|안 하면|모르면|손해|장마|겨울|여름|매번|계속|스트레스|고민|때문")
USE_WORDS = re.compile(r"세탁|빨래|보관|수납|정리|꺼내|넣어|사용|쓰면|써보|돌리|걸어|놓으면|올려")
CTA_WORDS = re.compile(r"설명란|고정\s?댓글|구독|팔로우|좋아요|링크|쿠팡")
_ID = re.compile(r"(?:youtu\.be/|shorts/|[?&]v=)([\w-]{11})")
_TS = re.compile(r"(\d+):(\d+):(\d+)[.,](\d+)|(\d+):(\d+)[.,](\d+)")


def video_id(url: str) -> str | None:
    m = _ID.search(url or "")
    return m.group(1) if m else (url if re.fullmatch(r"[\w-]{11}", url or "") else None)


def _sec(ts: str) -> float:
    m = _TS.fullmatch(ts.strip())
    if not m:
        return 0.0
    if m.group(1) is not None:
        h, mi, s, ms = (int(m.group(i)) for i in (1, 2, 3, 4))
        return h * 3600 + mi * 60 + s + ms / 1000
    mi, s, ms = (int(m.group(i)) for i in (5, 6, 7))
    return mi * 60 + s + ms / 1000


def parse_vtt(text: str) -> list[dict]:
    """vtt → [{start,end,text}] (자동자막의 중복 줄·태그 제거)."""
    out: list[dict] = []
    cur: dict | None = None
    for ln in text.splitlines():
        if "-->" in ln:
            a, _, b = ln.partition("-->")
            cur = {"start": _sec(a), "end": _sec(b.split()[0] if b.split() else ""), "text": ""}
            out.append(cur)
        elif cur is not None and ln.strip() and not ln.startswith(("WEBVTT", "Kind:", "Language:")):
            t = re.sub(r"<[^>]+>", "", ln).strip()
            cur["text"] = (cur["text"] + " " + t).strip()
    seen, res = set(), []
    for c in out:
        if c["text"] and c["text"] not in seen:
            seen.add(c["text"])
            res.append(c)
    return res


def segment(duration: float, cuts: list[float]) -> list[dict]:
    """컷 경계 → 구간 [{i,start,end,sec}]."""
    b = [0.0] + [c for c in sorted(cuts) if 0 < c < duration] + [duration]
    return [{"i": i, "start": round(b[i], 2), "end": round(b[i + 1], 2), "sec": round(b[i + 1] - b[i], 2)}
            for i in range(len(b) - 1)]


def _role(seg: dict, lines: list[dict], duration: float) -> str:
    text = " ".join(l["text"] for l in lines if l["start"] < seg["end"] and l["end"] > seg["start"])
    kw = USE_WORDS.search(text) or WHY_WORDS.search(text)
    if seg["i"] == 0 or (seg["start"] < HOOK_SEC and not kw):
        return "hook"
    if CTA_WORDS.search(text) or seg["start"] >= duration * (1 - CTA_RATIO):
        return "cta"
    if USE_WORDS.search(text):
        return "use_scene"
    if WHY_WORDS.search(text):
        return "why_need"
    return "body"


def breakdown(duration: float, cuts: list[float], lines: list[dict] | None = None, title: str = "") -> dict:
    """구조 분해. why_need/use_scene 가 없으면 has_* False 로 표시(참고 영상에 그 컷이 없다는 뜻)."""
    lines = lines or []
    segs = segment(duration, cuts)
    for s in segs:
        s["role"] = _role(s, lines, duration)
        s["text"] = " ".join(l["text"] for l in lines if l["start"] < s["end"] and l["end"] > s["start"])[:80]
    roles = [s["role"] for s in segs]
    n = max(len(segs), 1)
    first = next((s for s in segs if s["role"] != "hook"), None)
    return {"schema": "ref_breakdown_v1", "title": title, "duration": round(duration, 1), "cuts": len(segs),
            "avg_cut_sec": round(duration / n, 2) if duration else None,
            "hook": {"first_cut_sec": segs[0]["sec"] if segs else None,
                     "hook_cuts": sum(1 for r in roles if r == "hook"),
                     "text": " ".join(s["text"] for s in segs if s["role"] == "hook").strip()},
            "has_why_need": "why_need" in roles, "has_use_scene": "use_scene" in roles, "has_cta": "cta" in roles,
            "why_need_at": next((s["start"] for s in segs if s["role"] == "why_need"), None),
            "use_scene_at": next((s["start"] for s in segs if s["role"] == "use_scene"), None),
            "body_starts_at": first["start"] if first else None,
            "order_pattern": _collapse(roles), "segments": segs,
            "suggest": {"why_need": next((s["text"] for s in segs if s["role"] == "why_need" and s["text"]), ""),
                        "use_scene": next((s["text"] for s in segs if s["role"] == "use_scene" and s["text"]), "")}}


def _collapse(roles: list[str]) -> list[str]:
    out: list[str] = []
    for r in roles:
        if not out or out[-1] != r:
            out.append(r)
    return out


def analyze_url(url: str, warnings: list[str] | None = None) -> dict | None:
    warnings = warnings if warnings is not None else []
    vid = video_id(url)
    if not vid:
        warnings.append("유튜브 URL/ID 를 읽지 못했습니다")
        return None
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        warnings.append("ffmpeg/ffprobe 없음 — 분해 생략")
        return None
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        warnings.append("yt_dlp 없음 — 분해 생략")
        return None
    with tempfile.TemporaryDirectory(prefix="sm_rb_") as t:
        tmp = Path(t)
        try:
            mp4 = va._download(vid, tmp)
            if not mp4:
                warnings.append(f"영상 {vid} 다운로드 실패")
                return None
            pr, cuts = va.probe(mp4), va.detect_cuts(mp4)
            lines: list[dict] = []
            for p in tmp.glob("*.vtt"):
                lines += parse_vtt(p.read_text(encoding="utf-8", errors="replace"))
            return breakdown(pr["duration"], cuts, lines)
        except Exception as e:  # noqa: BLE001
            warnings.append(f"영상 {vid} 분해 실패({type(e).__name__})")
            return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    warns: list[str] = []
    res = analyze_url(a.url, warns)
    for w in warns:
        print(f"[ref_breakdown] {w}", file=sys.stderr)
    if not res:
        return 1
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if a.json:
        Path(a.json).write_text(txt, encoding="utf-8")
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
