"""경쟁 쇼츠 영상 3축(hook·pacing·packaging 0~1) 로컬 측정: yt-dlp(저화질 임시 다운로드) + ffmpeg 장면 전환 검출.

- 측정 항목: 길이, 컷 수·평균 컷 길이(템포), 첫 컷 시각(훅 속도), 화면 비율(구도), 자막 밀도(자동자막이 있으면 초당 글자수).
- 영상 파일은 임시 폴더에서만 쓰고 분석 직후 삭제한다(저장·재배포 없음). 실패는 예외 대신 None + 경고.
- 외부 의존: 현재 파이썬의 yt_dlp 모듈, PATH 의 ffmpeg/ffprobe. 둘 중 하나라도 없으면 메타(제목·길이·조회수) 기반 축으로 대체한다.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_SHORT_SEC = 61
SCENE = 0.3
TOP_N = 2


def _clamp(x: float) -> float:
    return round(max(0.0, min(1.0, x)), 2)


def axes_from_stats(st: dict) -> dict:
    """측정치 → 3축. hook=첫 컷이 빠를수록, pacing=평균 컷이 짧을수록, packaging=세로 구도+자막 밀도+제목 숫자·태그."""
    first = st.get("first_cut_sec")
    hook = _clamp(1 - (first - 1.0) / 3.0) if first is not None else 0.5
    avg = st.get("avg_cut_sec")
    pacing = _clamp(1 - (avg - 1.0) / 4.0) if avg else 0.5
    pk = 0.0
    if st.get("aspect_vertical"):
        pk += 0.4
    cps = st.get("caption_cps")
    if cps:
        pk += 0.3 if 5 <= cps <= 14 else 0.15
    if re.search(r"\d|#", st.get("title", "")):
        pk += 0.3
    return {"hook": hook, "pacing": pacing, "packaging": _clamp(pk)}


def detect_cuts(mp4: Path, ffmpeg: str = "ffmpeg") -> list[float]:
    r = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", str(mp4), "-vf", f"select='gt(scene,{SCENE})',showinfo", "-an", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr)]


def probe(mp4: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(mp4)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    d = json.loads(r.stdout or "{}")
    s = (d.get("streams") or [{}])[0]
    return {"w": int(s.get("width") or 0), "h": int(s.get("height") or 0), "duration": float((d.get("format") or {}).get("duration") or 0)}


def stats_from(mp4: Path, title: str = "", caption_chars: int = 0) -> dict:
    pr = probe(mp4)
    cuts = detect_cuts(mp4)
    dur = pr["duration"] or 0.0
    bounds = [0.0] + [c for c in cuts if 0 < c < dur] + [dur]
    n = max(len(bounds) - 1, 1)
    st = {"title": title, "duration": round(dur, 1), "cuts": n, "avg_cut_sec": round(dur / n, 2) if dur else None,
          "first_cut_sec": round(bounds[1], 2) if len(bounds) > 2 else None,
          "aspect_vertical": pr["h"] > pr["w"] > 0, "resolution": f"{pr['w']}x{pr['h']}",
          "caption_cps": round(caption_chars / dur, 1) if dur and caption_chars else None}
    st["cut_times"] = [round(c, 1) for c in cuts[:20]]
    return st


def _download(video_id: str, tmp: Path) -> Path | None:
    cmd = [sys.executable, "-m", "yt_dlp", "-q", "--no-warnings", "--no-playlist", "--max-filesize", "40M",
           "-f", "bv*[height<=480]/bv*[height<=720]/b[height<=720]/w", "--write-auto-subs", "--sub-langs", "ko", "--sub-format", "vtt",
           "-o", str(tmp / "v.%(ext)s"), f"https://www.youtube.com/watch?v={video_id}"]
    subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    vids = [p for p in tmp.glob("v.*") if p.suffix in (".mp4", ".webm", ".mkv")]
    return vids[0] if vids else None


def _caption_chars(tmp: Path) -> int:
    n = 0
    for p in tmp.glob("*.vtt"):
        for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if "-->" in ln or ln.startswith(("WEBVTT", "Kind:", "Language:")) or not ln.strip():
                continue
            n += len(re.sub(r"<[^>]+>|\s+", "", ln))
    return n // 2 if n else 0  # 자동자막은 줄이 중복돼 대략 2배로 잡힌다


def measure(video: dict, warnings: list[str] | None = None) -> dict | None:
    """video{video_id,title,...} → {stats, axes} 또는 None(도구 없음·다운로드 실패)."""
    warnings = warnings if warnings is not None else []
    vid = video.get("video_id")
    if not vid:
        return None
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        warnings.append("ffmpeg/ffprobe 없음 — 영상 컷 분석 생략")
        return None
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        warnings.append("yt_dlp 없음 — 영상 컷 분석 생략")
        return None
    with tempfile.TemporaryDirectory(prefix="sm_va_") as t:
        tmp = Path(t)
        try:
            mp4 = _download(vid, tmp)
            if not mp4:
                warnings.append(f"영상 {vid} 다운로드 실패 — 분석 생략")
                return None
            st = stats_from(mp4, video.get("title", ""), _caption_chars(tmp))
        except Exception as e:
            warnings.append(f"영상 {vid} 분석 실패({type(e).__name__})")
            return None
    return {"stats": st, "axes": axes_from_stats(st)}


def analyze_top(videos: list[dict], top: int = TOP_N, warnings: list[str] | None = None, measure_fn=measure) -> list[dict]:
    """조회수 상위 쇼츠(길이 ≤61초, 없으면 길이 불명 포함) top 편을 측정해 video 에 analysis·axes 를 붙인다."""
    shorts = [v for v in videos if v.get("video_id") and (v.get("is_short") or 0 < (v.get("duration") or 0) <= MAX_SHORT_SEC)]
    picks = shorts[:top]
    for v in picks:
        r = measure_fn(v, warnings)
        if r:
            v["analysis"], v["axes"] = r["stats"], r["axes"]
    if not picks and warnings is not None:
        warnings.append("분석할 쇼츠(≤61초) 없음")
    return videos


def summarize(videos: list[dict]) -> dict | None:
    """분석된 영상들의 평균: 컷 길이·첫 컷·자막 밀도·구도 → L1~L6 시안에 반영할 스타일."""
    got = [v["analysis"] for v in videos if v.get("analysis")]
    if not got:
        return None
    avg = lambda k: (round(sum(g[k] for g in got if g.get(k) is not None) / max(sum(1 for g in got if g.get(k) is not None), 1), 2))  # noqa: E731
    return {"n": len(got), "avg_cut_sec": avg("avg_cut_sec"), "first_cut_sec": avg("first_cut_sec"),
            "duration": avg("duration"), "caption_cps": avg("caption_cps") if any(g.get("caption_cps") for g in got) else None,
            "vertical": all(g.get("aspect_vertical") for g in got),
            "axes": {k: round(sum(v["axes"][k] for v in videos if v.get("analysis")) / len(got), 2) for k in ("hook", "pacing", "packaging")},
            "titles": [g["title"][:40] for g in got]}
