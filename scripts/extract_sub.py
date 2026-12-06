#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extract_sub.py - 유튜브 URL -> 자막(.vtt) 다운로드 -> 깔끔한 순수 텍스트(.txt)

사용법:
    python extract_sub.py <유튜브URL>
    python extract_sub.py <유튜브URL> --browser chrome     # 봇 확인/로그인 필요 시
    python extract_sub.py <유튜브URL> --out "G:\\내 드라이브\\shorts-queue\\rendered"
    python extract_sub.py <유튜브URL> --keep-vtt           # 원본 .vtt도 같이 보관

결과:
    <out>/sub_<영상ID>.txt   (기본 out = G:\\내 드라이브\\shorts-queue\\rendered)

필요: Python 3.8+, yt-dlp (pip install -U yt-dlp)
"""
import argparse
import collections
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_OUT = r"G:\내 드라이브\shorts-queue\rendered"
LANG_ORDER = ("ko", "en")  # 우선순위: 한국어 -> 영어

ID_PATTERNS = (
    r"youtu\.be/([A-Za-z0-9_-]{11})",
    r"[?&]v=([A-Za-z0-9_-]{11})",
    r"youtube\.com/(?:shorts|embed|live|v)/([A-Za-z0-9_-]{11})",
)

TS_RE = re.compile(r"^\s*(?:\d+:)?\d{1,2}:\d{2}[.,]\d{3}\s*-->")
TAG_RE = re.compile(r"<[^>]*>")
SOUND_RE = re.compile(r"^\s*[\[\(（【].{0,20}[\]\)）】]\s*$")  # [음악] [Music] 등
STOPWORDS = set(
    """the a an and or but to of in on for with is are was were be been it this that
    you i we they he she as at by from not have has had do does so if then than
    there their our your my me his her its just about like what which who how
    이 그 저 것 수 등 및 더 좀 잘 뭐 이거 그거 저거 그리고 그래서 그런데 하지만 근데
    있는 있고 있어요 합니다 해요 하는 하고 해서 하면 이제 그냥 진짜 정말 약간 이렇게 그렇게 저렇게
    """.split()
)


def video_id(url: str) -> str:
    for pat in ID_PATTERNS:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url.strip()):
        return url.strip()
    raise ValueError("유튜브 영상 ID를 URL에서 찾지 못했습니다: " + url)


def ytdlp_cmd():
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    return [sys.executable, "-m", "yt_dlp"]


def fetch_meta(url: str, browser: str):
    cmd = ytdlp_cmd() + [
        "--skip-download", "--no-warnings",
        "--print", "%(title)s\t%(channel)s\t%(duration_string)s", url,
    ]
    if browser:
        cmd += ["--cookies-from-browser", browser]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90)
        line = (r.stdout or "").strip().splitlines()
        if line:
            parts = line[0].split("\t")
            parts += [""] * (3 - len(parts))
            return parts[0], parts[1], parts[2]
    except Exception:
        pass
    return "", "", ""


def download_vtt(url: str, tmp: Path, browser: str) -> int:
    cmd = ytdlp_cmd() + [
        "--write-auto-subs", "--write-subs",
        "--sub-langs", ",".join(LANG_ORDER),
        "--sub-format", "vtt",
        "--skip-download", "--no-warnings",
        "-o", str(tmp / "%(id)s.%(ext)s"),
        url,
    ]
    if browser:
        cmd += ["--cookies-from-browser", browser]
    r = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace")
    return r.returncode


def pick_vtt(tmp: Path, vid: str):
    files = list(tmp.glob(vid + ".*.vtt")) or list(tmp.glob("*.vtt"))
    if not files:
        return None, None
    for lang in LANG_ORDER:
        for f in sorted(files):
            # 예: ID.ko.vtt, ID.ko-orig.vtt
            tail = f.name[len(vid) + 1:-4] if f.name.startswith(vid) else f.stem
            if tail == lang or tail.startswith(lang + "-"):
                return f, lang
    return sorted(files)[0], "?"


def clean_vtt(raw: str) -> str:
    """타임스탬프, 큐 번호, 헤더, HTML/VTT 태그, 중복 줄 제거 -> 문단 텍스트."""
    kept = []
    recent = collections.deque(maxlen=6)  # 자동자막의 롤링 중복 방지
    in_note = False
    for line in raw.splitlines():
        s = line.strip().lstrip("\ufeff")
        if not s:
            in_note = False
            continue
        if in_note:
            continue
        if s.startswith(("WEBVTT", "Kind:", "Language:", "STYLE", "REGION")):
            continue
        if s.startswith("NOTE"):
            in_note = True
            continue
        if TS_RE.match(s) or re.fullmatch(r"\d+", s):
            continue
        s = TAG_RE.sub("", s)          # <c>, <00:00:01.000>, <i> 등
        s = html.unescape(s)           # &amp; &gt; &nbsp; ...
        s = s.replace("\u00a0", " ")
        s = re.sub(r"\s+", " ", s).strip()
        if not s or SOUND_RE.match(s):
            continue
        if s in recent:
            continue
        recent.append(s)
        kept.append(s)

    text = " ".join(kept)
    text = re.sub(r"\s+([,.?!])", r"\1", text)
    # 문장 끝(. ? ! 다.)마다 줄바꿈, 너무 긴 줄은 120자 부근에서 분리
    text = re.sub(r"([.?!])\s+", r"\1\n", text)
    out = []
    for para in text.split("\n"):
        while len(para) > 160:
            cut = para.rfind(" ", 80, 160)
            if cut == -1:
                cut = 160
            out.append(para[:cut].strip())
            para = para[cut:].strip()
        if para:
            out.append(para)
    return "\n".join(out)


def top_words(text: str, n: int = 12):
    words = re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}", text.lower())
    cnt = collections.Counter(w for w in words if w not in STOPWORDS)
    return cnt.most_common(n)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(description="유튜브 자막 -> 순수 텍스트")
    ap.add_argument("url")
    ap.add_argument("--out", default=DEFAULT_OUT, help="저장 폴더")
    ap.add_argument("--browser", default="", help="쿠키를 가져올 브라우저 (chrome, edge, firefox 등)")
    ap.add_argument("--keep-vtt", action="store_true", help="원본 .vtt도 저장")
    args = ap.parse_args()

    try:
        vid = video_id(args.url)
    except ValueError as e:
        print("[오류]", e)
        return 2

    out_dir = Path(args.out)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print("[오류] 저장 폴더를 만들 수 없습니다 (Google Drive가 실행 중인지 확인):", e)
        return 2

    canonical = "https://www.youtube.com/watch?v=" + vid
    print("[1/3] 영상 정보/자막 받는 중:", canonical)
    title, channel, duration = fetch_meta(canonical, args.browser)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        rc = download_vtt(canonical, tmp, args.browser)
        vtt, lang = pick_vtt(tmp, vid)
        if vtt is None:
            print("[오류] 자막을 받지 못했습니다 (yt-dlp 종료코드 %s)." % rc)
            print("  - 이 영상에 ko/en 자막이 없을 수 있습니다.")
            print("  - 'HTTP 429' 또는 봇 확인 문구면: --browser chrome 으로 다시 시도하거나 잠시 후 재시도")
            print("  - yt-dlp 갱신: pip install -U yt-dlp")
            return 1

        print("[2/3] 자막 정리 중 (%s)" % vtt.name)
        raw = vtt.read_text(encoding="utf-8", errors="replace")
        text = clean_vtt(raw)
        if args.keep_vtt:
            shutil.copy2(vtt, out_dir / ("sub_%s.%s.vtt" % (vid, lang)))

    if not text.strip():
        print("[오류] 정리 후 텍스트가 비었습니다.")
        return 1

    header = "\n".join([
        "제목: " + (title or "(알 수 없음)"),
        "채널: " + (channel or "(알 수 없음)"),
        "길이: " + (duration or "(알 수 없음)"),
        "URL: " + canonical,
        "자막 언어: " + lang,
        "-" * 40,
        "",
    ])
    out_path = out_dir / ("sub_%s.txt" % vid)
    out_path.write_text(header + text + "\n", encoding="utf-8")

    lines = text.count("\n") + 1
    print("[3/3] 저장 완료:", out_path)
    print()
    print("=" * 50)
    print("제목 :", title or "-")
    print("채널 :", channel or "-", "| 길이:", duration or "-", "| 언어:", lang)
    print("분량 : %d자, %d줄" % (len(text), lines))
    kw = top_words(text)
    if kw:
        print("자주 나온 단어:", ", ".join("%s(%d)" % kv for kv in kw))
    print("-" * 50)
    print("앞부분 미리보기:")
    print(text[:500] + (" ..." if len(text) > 500 else ""))
    print("=" * 50)
    print("Drive 동기화 후 Claude에게 'sub_%s.txt 분석해줘' 라고 말하면 됩니다." % vid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
