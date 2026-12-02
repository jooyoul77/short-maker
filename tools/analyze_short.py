"""유튜브 쇼츠/릴스 벤치마킹 분석기.

  python tools/analyze_short.py <URL 또는 로컬 영상 파일> [--out 폴더] [--scene-th 0.3] [--no-download]

1) yt-dlp 로 영상(mp4)·오디오(m4a)·자막(vtt/srt, 있을 때만)을 내려받는다 (로컬 파일을 주면 건너뜀).
2) ffmpeg scene detection 으로 컷 전환 시각을 찾고 첫 컷 시각/평균 컷 길이/분당 컷 수를 계산한다.
3) 자막 파일이 있으면 큐 수·초당 글자수·큐 길이를 계산한다 (VTT 의 line/position 값이 있으면 위치도).
4) 자막이 영상에 번인된 경우를 위해 프레임을 샘플링해 '흰 글자 띠'의 세로 위치(화면 높이 대비 %)를 추정한다.
5) 길이·해상도·fps·음량을 모아 <out>/summary.json 으로 저장한다.

표준 라이브러리 + yt-dlp(다운로드 시) + ffmpeg/ffprobe 만 필요하다. 저작권이 있는 영상은 분석용으로만 쓰고 재배포하지 마세요.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} 실패(코드 {r.returncode}): {(r.stderr or r.stdout)[-600:]}")
    return r


def need(tool: str) -> None:
    if shutil.which(tool) is None:
        raise SystemExit(f"[오류] {tool} 를 찾을 수 없습니다. (ffmpeg: winget install Gyan.FFmpeg / yt-dlp: pip install yt-dlp)")


# ------------------------------------------------------------------ 다운로드
def download(url: str, out: Path) -> dict:
    ytdlp = shutil.which("yt-dlp")
    cmd = [ytdlp] if ytdlp else [sys.executable, "-m", "yt_dlp"]
    if not ytdlp:
        try:
            import yt_dlp  # noqa: F401
        except ImportError:
            raise SystemExit("[오류] yt-dlp 가 없습니다. 'pip install yt-dlp' 후 다시 실행하세요.")
    out.mkdir(parents=True, exist_ok=True)
    base = ["--no-playlist", "-o", str(out / "src.%(ext)s")]
    # 영상(+오디오 병합) / 오디오만 / 자막(수동+자동, 한국어·영어). 자막이 없으면 그냥 건너뛴다.
    run([*cmd, *base, "-f", "bv*[height<=1920]+ba/b", "--merge-output-format", "mp4", url])
    run([*cmd, "--no-playlist", "-o", str(out / "audio.%(ext)s"), "-f", "ba/b", "-x", "--audio-format", "m4a", url], check=False)
    run([*cmd, *base, "--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "ko.*,en.*,ko,en",
         "--convert-subs", "vtt", url], check=False)
    info = run([*cmd, "--no-playlist", "-J", "--skip-download", url], check=False)
    meta = {}
    try:
        j = json.loads(info.stdout)
        meta = {k: j.get(k) for k in ("id", "title", "uploader", "duration", "view_count", "like_count", "upload_date", "webpage_url")}
    except (json.JSONDecodeError, TypeError):
        pass
    return meta


def find_video(out: Path) -> Path:
    for f in sorted(out.glob("src.*")):
        if f.suffix.lower() in VIDEO_EXT:
            return f
    raise SystemExit(f"[오류] 내려받은 영상을 찾지 못했습니다: {out}")


# ------------------------------------------------------------------ 영상 정보
def probe(video: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
             "-of", "json", str(video)])
    j = json.loads(r.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    num, den = (v.get("r_frame_rate") or "0/1").split("/")
    return {"width": v.get("width"), "height": v.get("height"), "fps": round(int(num) / max(int(den), 1), 2),
            "duration": round(float(j["format"]["duration"]), 3), "has_audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def loudness(video: Path) -> dict:
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-af", "volumedetect", "-vn", "-f", "null", "-"], check=False)
    m = {k: float(v) for k, v in re.findall(r"(mean_volume|max_volume): (-?[\d.]+) dB", r.stderr)}
    return {"mean_db": m.get("mean_volume"), "max_db": m.get("max_volume")}


# ------------------------------------------------------------------ 씬 컷 (ffprobe scene detection)
def detect_cuts(video: Path, th: float) -> list[float]:
    src = str(video).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
    r = run(["ffprobe", "-v", "error", "-f", "lavfi", "-i", f"movie='{src}',select=gt(scene\\,{th})",
             "-show_entries", "frame=pts_time", "-of", "csv=p=0"], check=False)
    cuts = []
    for line in r.stdout.splitlines():
        try:
            cuts.append(round(float(line.strip().split(",")[0]), 3))
        except ValueError:
            continue
    return sorted(set(cuts))


def tempo(cuts: list[float], duration: float) -> dict:
    edges = [0.0, *cuts, duration]
    lens = [b - a for a, b in zip(edges, edges[1:]) if b - a > 0.05]
    if not lens:
        return {}
    lens_sorted = sorted(lens)
    return {"cut_count": len(cuts), "first_cut_at": cuts[0] if cuts else None,
            "avg_shot_len": round(sum(lens) / len(lens), 2), "median_shot_len": round(lens_sorted[len(lens) // 2], 2),
            "min_shot_len": round(lens_sorted[0], 2), "max_shot_len": round(lens_sorted[-1], 2),
            "cuts_per_minute": round(len(cuts) / duration * 60, 1) if duration else None,
            "shots_over_4s": sum(1 for x in lens if x > 4.0)}


# ------------------------------------------------------------------ 자막 파일 (vtt/srt)
TS = re.compile(r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)\s*-->\s*(?:(\d+):)?(\d+):(\d+)[.,](\d+)(.*)")


def _sec(h, m, s, ms) -> float:
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000


def parse_subs(path: Path) -> list[dict]:
    cues, cur = [], None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = TS.search(raw)
        if m:
            if cur and cur["text"]:
                cues.append(cur)
            cur = {"start": _sec(*m.group(1, 2, 3, 4)), "end": _sec(*m.group(5, 6, 7, 8)), "text": "", "settings": m.group(9).strip()}
        elif cur is not None:
            t = re.sub(r"<[^>]+>", "", raw).strip()
            if t and not t.isdigit():
                cur["text"] = (cur["text"] + " " + t).strip()
            elif not t and cur["text"]:
                cues.append(cur); cur = None
    if cur and cur["text"]:
        cues.append(cur)
    out, last = [], None          # 자동자막은 같은 줄이 겹쳐 반복되므로 연속 중복 제거
    for c in cues:
        if c["text"] != last:
            out.append(c)
        last = c["text"]
    return out


def sub_stats(cues: list[dict], duration: float) -> dict:
    if not cues:
        return {}
    chars = sum(len(re.sub(r"\s", "", c["text"])) for c in cues)
    lens = [c["end"] - c["start"] for c in cues]
    shown = sum(lens)
    pos = [re.findall(r"(?:line|position):(\d+)%", c["settings"]) for c in cues]
    flat = [int(x) for p in pos for x in p]
    return {"cues": len(cues), "chars": chars, "chars_per_sec_on_screen": round(chars / shown, 2) if shown else None,
            "avg_cue_len": round(sum(lens) / len(lens), 2), "coverage": round(min(shown / duration, 1.0), 2) if duration else None,
            "cues_per_minute": round(len(cues) / duration * 60, 1) if duration else None,
            "vtt_position_values_pct": sorted(set(flat))[:6] if flat else None,
            "sample": [c["text"][:40] for c in cues[:3]]}


# ------------------------------------------------------------------ 번인 자막 위치 추정 (프레임 샘플링)
def burned_subtitle_band(video: Path, duration: float, samples: int = 40) -> dict:
    """1/ (duration/samples)fps 로 216x384 흑백 프레임을 뽑아, 흰 픽셀(>=205)이 몰린 가로 띠의 세로 위치를 센다.

    번인 자막은 '흰 글자 + 검정 외곽선'이라 흰 픽셀이 가로로 길게 몰린다. 밝은 배경도 있으므로
    각 프레임에서 '흰 픽셀 비율은 낮지만(<35%) 행 안에서 흑/백 전환이 많은' 행만 센다.
    """
    W, H = 216, 384
    fps = max(samples / max(duration, 1.0), 0.2)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(video), "-vf", f"fps={fps:.4f},scale={W}:{H},format=gray",
                        "-f", "rawvideo", "-"], capture_output=True)
    data = r.stdout
    n = len(data) // (W * H)
    if n == 0:
        return {}
    hist = [0] * H
    for f in range(n):
        fr = data[f * W * H:(f + 1) * W * H]
        for y in range(int(H * 0.35), int(H * 0.95)):       # 상단 35% 는 제목/훅이 많아 제외
            row = fr[y * W:(y + 1) * W]
            white = sum(1 for p in row if p >= 205)
            if not (4 <= white <= W * 0.35):
                continue
            trans = sum(1 for a, b in zip(row, row[1:]) if (a >= 205) != (b >= 205))
            dark = sum(1 for p in row if p <= 60)
            if trans >= 8 and dark >= 6:
                hist[y] += 1
    total = sum(hist)
    if total < n:                      # 거의 안 잡히면 번인 자막이 없다고 본다
        return {"detected": False}
    # 가장 많이 잡힌 행 주변(±12행)을 띠로 본다
    peak = max(range(H), key=lambda y: sum(hist[max(0, y - 6):y + 7]))
    band = [y for y in range(max(0, peak - 12), min(H, peak + 13)) if hist[y] >= max(1, hist[peak] * 0.3)]
    top, bot = min(band), max(band)
    return {"detected": True, "center_pct": round((top + bot) / 2 / H * 100, 1), "top_pct": round(top / H * 100, 1),
            "bottom_pct": round(bot / H * 100, 1), "frames_sampled": n,
            "hint": "ASS 기준 margin_v ≈ 화면높이 × (100 - bottom_pct)/100"}


# ------------------------------------------------------------------ 메인
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="쇼츠/릴스 벤치마킹 분석 -> summary.json")
    ap.add_argument("source", help="유튜브 쇼츠/릴스 URL 또는 로컬 영상 파일")
    ap.add_argument("--out", default=None, help="저장 폴더 (기본: output/benchmarks/<이름>)")
    ap.add_argument("--scene-th", type=float, default=0.3, help="scene detection 임계값 (낮을수록 컷을 많이 잡음)")
    ap.add_argument("--no-download", action="store_true", help="이미 --out 에 내려받은 파일이 있으면 다운로드 생략")
    a = ap.parse_args(argv)
    need("ffmpeg"); need("ffprobe")

    local = Path(a.source)
    is_file = local.is_file()
    root = Path(__file__).resolve().parent.parent
    name = re.sub(r"[^\w.-]+", "_", local.stem if is_file else a.source.rstrip("/").split("/")[-1].split("?")[0])[:40] or "short"
    out = Path(a.out) if a.out else root / "output" / "benchmarks" / name
    out.mkdir(parents=True, exist_ok=True)

    meta: dict = {}
    if is_file:
        video = local
    else:
        if not a.no_download:
            print("다운로드 중 (yt-dlp)...")
            meta = download(a.source, out)
        video = find_video(out)
    info = probe(video)
    print(f"영상: {info['width']}x{info['height']} {info['fps']}fps {info['duration']}s")

    cuts = detect_cuts(video, a.scene_th)
    subs = sorted(out.glob("src*.vtt")) + sorted(out.glob("src*.srt")) if not is_file else \
        [f for ext in ("vtt", "srt") for f in video.parent.glob(f"{video.stem}*.{ext}")]
    cues = parse_subs(subs[0]) if subs else []
    summary = {
        "source": a.source if not is_file else str(local), "meta": meta, "video": info, "audio": loudness(video),
        "scene_threshold": a.scene_th, "cuts": cuts, "tempo": tempo(cuts, info["duration"]),
        "subtitle_file": subs[0].name if subs else None, "subtitles": sub_stats(cues, info["duration"]),
        "burned_subtitle": burned_subtitle_band(video, info["duration"]),
        "first_2s": {"cuts_in_first_2s": sum(1 for c in cuts if c <= 2.0), "first_cut_at": cuts[0] if cuts else None},
    }
    f = out / "summary.json"
    f.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    t = summary["tempo"]
    print(f"컷 {t.get('cut_count', 0)}개, 평균 샷 {t.get('avg_shot_len')}s, 분당 {t.get('cuts_per_minute')}컷 | 저장: {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
