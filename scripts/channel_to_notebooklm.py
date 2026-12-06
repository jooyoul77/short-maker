"""유튜브 채널/재생목록 → NotebookLM 복붙용 URL 목록 + 자막 통합 텍스트.

사용:
  python scripts\\channel_to_notebooklm.py "https://www.youtube.com/@채널명" --limit 30
  python scripts\\channel_to_notebooklm.py URL --sort views --include-shorts --no-subs

결과(`output/notebooklm/<채널명>_<날짜>/`): notebooklm_urls.txt, summary.md,
combined_transcripts.txt. URL 목록은 Windows 클립보드에도 복사(실패 시 무시).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_LIMIT = 50
SHORT_SEC = 60


def ytdlp_base() -> list[str]:
    exe = shutil.which("yt-dlp")
    return [exe] if exe else [sys.executable, "-m", "yt_dlp"]


def normalize_source(url: str) -> str:
    """채널 홈(@핸들, /channel/, /c/, /user/)이면 /videos 탭으로 보낸다."""
    u = url.strip().rstrip("/")
    if "list=" in u or "/playlist" in u:
        return u
    if re.search(r"youtube\.com/(@[^/]+|channel/[^/]+|c/[^/]+|user/[^/]+)$", u):
        return u + "/videos"
    return u


def parse_entries(text: str) -> list[dict]:
    """--dump-json 출력(줄마다 JSON)에서 영상 항목만 뽑는다."""
    out: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        vid = d.get("id")
        if not vid or d.get("_type") == "playlist":
            continue
        url = d.get("webpage_url") or d.get("url") or ""
        if not url.startswith("http"):
            url = f"https://www.youtube.com/watch?v={vid}"
        elif "/shorts/" in url:
            url = f"https://www.youtube.com/watch?v={vid}"
        out.append({
            "id": vid,
            "title": d.get("title") or vid,
            "url": url,
            "duration": d.get("duration"),
            "views": d.get("view_count"),
            "channel": d.get("channel") or d.get("uploader") or d.get("playlist_uploader")
            or d.get("playlist_title"),
        })
    return out


def select_videos(entries: list[dict], limit: int, sort: str = "latest",
                  include_shorts: bool = False) -> list[dict]:
    limit = max(1, min(limit, MAX_LIMIT))
    seen, uniq = set(), []
    for e in entries:
        if e["id"] not in seen:
            seen.add(e["id"])
            uniq.append(e)
    if not include_shorts:
        # 길이 미상(None)은 쇼츠 URL 이 아니면 롱폼으로 간주해 남긴다.
        uniq = [e for e in uniq if (e["duration"] or SHORT_SEC + 1) > SHORT_SEC]
    if sort == "views":
        uniq.sort(key=lambda e: e["views"] or 0, reverse=True)
    return uniq[:limit]  # latest: yt-dlp 목록이 이미 최신순


def vtt_to_text(vtt: str) -> str:
    """WebVTT/SRT → 중복 줄 제거한 순수 텍스트."""
    lines, prev = [], ""
    for raw in vtt.splitlines():
        s = raw.strip()
        if (not s or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE"))
                or "-->" in s or s.isdigit()):
            continue
        s = re.sub(r"<[^>]+>", "", s).strip()
        if s and s != prev:
            lines.append(s)
            prev = s
    return " ".join(lines)


def fmt_duration(sec) -> str:
    if not sec:
        return "?"
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def build_summary(name: str, videos: list[dict]) -> str:
    rows = ["| # | 제목 | 조회수 | 길이 | URL |", "|---|---|---|---|---|"]
    for i, v in enumerate(videos, 1):
        title = v["title"].replace("|", "\\|")
        views = f"{v['views']:,}" if v["views"] is not None else "?"
        rows.append(f"| {i} | {title} | {views} | {fmt_duration(v['duration'])} | {v['url']} |")
    return f"# {name} — {len(videos)}편\n\n" + "\n".join(rows) + "\n"


def safe_name(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", s).strip("_") or "channel"


def copy_clipboard(text: str) -> bool:
    try:
        subprocess.run(["clip"], input=text.encode("utf-16le"), check=True, timeout=10)
        return True
    except Exception:
        try:
            import pyperclip  # type: ignore
            pyperclip.copy(text)
            return True
        except Exception:
            return False


def fetch_list(source: str, fetch_n: int) -> list[dict]:
    cmd = ytdlp_base() + ["--flat-playlist", "--dump-json", "--no-warnings",
                          "--playlist-end", str(fetch_n), source]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300)
    if p.returncode != 0 and not p.stdout.strip():
        raise RuntimeError(f"yt-dlp 목록 수집 실패: {p.stderr.strip()[-400:]}")
    return parse_entries(p.stdout)


def fetch_transcript(v: dict, tmp: Path) -> tuple[str, str] | None:
    """(언어, 텍스트). ko 우선, 없으면 en."""
    d = tmp / v["id"]
    d.mkdir(exist_ok=True)
    cmd = ytdlp_base() + ["--skip-download", "--write-subs", "--write-auto-subs",
                          "--sub-langs", "ko,en", "--sub-format", "vtt",
                          "--no-warnings", "-o", str(d / "%(id)s"), v["url"]]
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except Exception:
        return None
    for lang in ("ko", "en"):
        for f in sorted(d.glob(f"*.{lang}*.vtt")):
            txt = vtt_to_text(f.read_text(encoding="utf-8", errors="replace"))
            if txt:
                return lang, txt
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="유튜브 채널/재생목록 → NotebookLM URL 목록 + 자막 통합본")
    ap.add_argument("url", help="채널(@핸들) 또는 재생목록 URL")
    ap.add_argument("--limit", type=int, default=30, help=f"최대 영상 수(기본 30, 최대 {MAX_LIMIT})")
    ap.add_argument("--sort", choices=["latest", "views"], default="latest")
    ap.add_argument("--include-shorts", action="store_true", help="60초 이하 쇼츠 포함")
    ap.add_argument("--no-subs", action="store_true", help="자막 수집 생략(URL 목록만)")
    ap.add_argument("--no-clipboard", action="store_true")
    ap.add_argument("--out", help="출력 폴더 직접 지정")
    a = ap.parse_args(argv)

    limit = max(1, min(a.limit, MAX_LIMIT))
    # 쇼츠·정렬 필터로 줄어들 수 있어 넉넉히 가져온다.
    fetch_n = MAX_LIMIT * 4 if a.sort == "views" else limit * 3 + 10
    entries = fetch_list(normalize_source(a.url), fetch_n)
    videos = select_videos(entries, limit, a.sort, a.include_shorts)
    if not videos:
        print("조건에 맞는 영상이 없습니다.", file=sys.stderr)
        return 1

    channel = next((e["channel"] for e in entries if e.get("channel")), None)
    if not channel:
        m = re.search(r"@([^/?]+)", a.url)
        channel = m.group(1) if m else "channel"
    out = Path(a.out) if a.out else (
        ROOT / "output" / "notebooklm" / f"{safe_name(channel)}_{dt.date.today():%Y%m%d}")
    out.mkdir(parents=True, exist_ok=True)

    urls_txt = "\n".join(v["url"] for v in videos) + "\n"
    (out / "notebooklm_urls.txt").write_text(urls_txt, encoding="utf-8")
    (out / "summary.md").write_text(build_summary(channel, videos), encoding="utf-8")

    got = 0
    if not a.no_subs:
        parts = []
        with tempfile.TemporaryDirectory() as t:
            for i, v in enumerate(videos, 1):
                print(f"[{i}/{len(videos)}] 자막: {v['title'][:40]}", flush=True)
                r = fetch_transcript(v, Path(t))
                if r:
                    got += 1
                    parts.append(f"=== {v['title']} ===\nURL: {v['url']}\n자막({r[0]}):\n{r[1]}\n")
                else:
                    parts.append(f"=== {v['title']} ===\nURL: {v['url']}\n(자막 없음)\n")
        (out / "combined_transcripts.txt").write_text("\n".join(parts), encoding="utf-8")

    clip = False if a.no_clipboard else copy_clipboard(urls_txt)
    print(f"완료: 영상 {len(videos)}편, 자막 {got}편, 클립보드 {'OK' if clip else '생략'}\n→ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
