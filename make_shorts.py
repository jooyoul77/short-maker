#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_shorts.py - 제품 쇼츠 자동 생성 (edge-tts + faster-whisper + FFmpeg)

폴더 구조 (이 스크립트가 있는 폴더 기준, 예: C:\\shorts-maker\\)
  input\\    제품 사진(jpg/png/webp) + Flow 영상(mp4/mov) 3~4개
  bgm\\      무료 BGM 1개 (mp3/wav/m4a)
  output\\   결과물 (shorts_final.mp4)
  script.json  제품명 + 나레이션 대본 (Claude가 써 준 것)

실행:  python make_shorts.py
옵션:  python make_shorts.py --help
"""
import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

W, H, FPS = 1080, 1920, 30
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VID_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
AUD_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


# ----------------------------------------------------------------- 공통 유틸
def run(cmd, cwd=None):
    """명령 실행. 실패하면 stderr 마지막 줄들을 보여 주고 종료."""
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = "\n".join(p.stderr.strip().splitlines()[-15:])
        sys.exit(f"[오류] 명령 실패: {' '.join(map(str, cmd[:3]))} ...\n{tail}")
    return p


def media_duration(path):
    p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)])
    return float(p.stdout.strip())


def _find_winget_ffmpeg():
    """winget으로 방금 설치한 FFmpeg는 PATH에 아직 없을 수 있어서 직접 찾아 PATH에 추가."""
    import glob
    roots = [os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")]
    pats = []
    for r in roots:
        if r:
            pats += [os.path.join(r, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "**", "bin", "ffmpeg.exe"),
                     os.path.join(r, "Microsoft", "WinGet", "Links", "ffmpeg.exe")]
    for pat in pats:
        hits = glob.glob(pat, recursive=True)
        if hits:
            os.environ["PATH"] = os.path.dirname(hits[0]) + os.pathsep + os.environ.get("PATH", "")
            return True
    return False


def check_tools():
    if shutil.which("ffmpeg") is None:
        _find_winget_ffmpeg()
    for t in ("ffmpeg", "ffprobe"):
        if shutil.which(t) is None:
            sys.exit(f"[오류] {t} 를 찾을 수 없습니다. "
                     "PowerShell에서 'winget install Gyan.FFmpeg' 후 "
                     "PowerShell을 새로 열어 주세요.")


# ----------------------------------------------------------------- 1) TTS
async def _tts(text, voice, rate, out):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def make_narration(text, voice, rate, out):
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        sys.exit("[오류] pip install edge-tts 를 먼저 실행해 주세요.")
    print(f"[1/5] 나레이션 생성 (edge-tts, {voice}, 속도 {rate})")
    asyncio.run(_tts(text, voice, rate, out))


# ----------------------------------------------------------------- 2) Whisper
def _add_cuda_dlls():
    """pip으로 설치한 nvidia-cublas/cudnn DLL 경로를 Windows에 등록."""
    if os.name != "nt":
        return
    for mod in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            m = __import__(mod, fromlist=["x"])
            for base in list(getattr(m, "__path__", [])):
                b = Path(base) / "bin"
                if b.exists():
                    os.add_dll_directory(str(b))
                    os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")
        except Exception:
            pass


def whisper_words(audio, model_size):
    """faster-whisper(CUDA 우선, 실패하면 CPU)로 단어 타임스탬프 추출."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("[오류] pip install faster-whisper 를 먼저 실행해 주세요.")
    _add_cuda_dlls()

    def go(device, ctype):
        model = WhisperModel(model_size, device=device, compute_type=ctype)
        segs, _ = model.transcribe(str(audio), language="ko",
                                   word_timestamps=True, vad_filter=False)
        words = []
        for s in segs:
            for w in (s.words or []):
                words.append((w.word.strip(), w.start, w.end))
        return words

    print(f"[2/5] 음성 인식 (faster-whisper {model_size}, CUDA 시도)")
    try:
        return go("cuda", "float16")
    except Exception as e:  # CUDA 라이브러리 누락 등
        print(f"      CUDA 사용 실패 → CPU로 재시도 ({str(e)[:80]})")
        return go("cpu", "int8")


def char_times(words):
    """공백 제외 글자 하나하나의 (시작, 끝) 시각."""
    out = []
    for text, s, e in words:
        chars = [c for c in text if not c.isspace()]
        n = len(chars)
        for i in range(n):
            out.append((s + (e - s) * i / n, s + (e - s) * (i + 1) / n))
    return out


# ----------------------------------------------------------------- 3) 자막
def split_phrases(text, max_chars=14):
    """대본을 자막 한 줄 단위로 분할 (문장부호, 길이 기준)."""
    parts = re.split(r"(?<=[,.!?~…])\s+|\n+", text.strip())
    phrases = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        cur = ""
        for w in p.split(" "):
            if cur and len(cur) + 1 + len(w) > max_chars:
                phrases.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        if cur:
            phrases.append(cur)
    return phrases


def phrase_timings(phrases, ctimes, total):
    """자막 문구별 (시작, 끝). Whisper 글자 타임라인에 대본 글자수를 비례 매핑."""
    counts = [len(re.sub(r"\s", "", p)) for p in phrases]
    ns = max(1, sum(counts))
    nw = len(ctimes)
    res, pos = [], 0
    for n in counts:
        a, b = pos, pos + n
        pos = b
        if nw:
            i0 = min(nw - 1, int(a * nw / ns))
            i1 = min(nw - 1, max(i0, int(b * nw / ns) - 1))
            st, en = ctimes[i0][0], ctimes[i1][1]
        else:  # Whisper 없이 → 글자수 비례
            st, en = total * a / ns, total * b / ns
        res.append([st, en])
    for i in range(len(res) - 1):  # 깜빡임 방지: 다음 자막 시작까지 이어 붙이기
        res[i][1] = min(res[i + 1][0], max(res[i][1], res[i][1] + 0.35))
        if res[i][1] <= res[i][0]:
            res[i][1] = res[i][0] + 0.2
    res[-1][1] = min(total, res[-1][1] + 0.3)
    return res


def ass_time(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def write_ass(path, phrases, times, font, size):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,8,2,2,60,60,540,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for p, (s, e) in zip(phrases, times):
        txt = p.rstrip(",.").replace("{", "(").replace("}", ")")
        lines.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e)},Default,,0,0,0,,{txt}")
    Path(path).write_text(head + "\n".join(lines) + "\n", encoding="utf-8-sig")


# ----------------------------------------------------------------- 4) 타이틀 바
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\malgun.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]


def make_title_png(path, title):
    from PIL import Image, ImageDraw, ImageFont
    fpath = next((f for f in FONT_CANDIDATES if Path(f).exists()), None)
    img = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 30, W - 40, 170), radius=36, fill=(18, 18, 18, 215))
    size = 76
    font = ImageFont.truetype(fpath, size) if fpath else ImageFont.load_default()
    while fpath and d.textlength(title, font=font) > W - 160 and size > 36:
        size -= 4
        font = ImageFont.truetype(fpath, size)
    tw = d.textlength(title, font=font)
    d.text(((W - tw) / 2, 100), title, font=font, fill=(255, 255, 255, 255), anchor="lm")
    img.save(path)


# ----------------------------------------------------------------- 5) 영상 조립
def plan_segments(media, total):
    """컷 구성: 첫 영상은 자연 속도로 최대 5초 재생, 이후는 사진을 3.5초 간격으로 교차 전환.
    길이는 나레이션 총 길이에 맞추되 첫 영상은 4~6초 범위를 유지한다.
    반환: [(kind, src, dur), ...]"""
    vids = [m for m in media if m[0] == "vid"]
    imgs = [m for m in media if m[0] == "img"]
    plan = []
    remain = total
    if vids:
        vd = min(media_duration(vids[0][1]), 5.0)
        vd = max(4.0, min(vd, 6.0, total))
        plan.append(("vid", vids[0][1], vd))
        remain -= vd
    if imgs and remain > 0:
        t, i = 0.0, 0
        while remain - t > 0.05:
            d = min(3.5, remain - t)
            if remain - t - d < 1.5:  # 마지막 조각이 너무 짧으면 앞 컷에 합침
                d = remain - t
            plan.append(("img", imgs[i % len(imgs)][1], d))
            t += d
            i += 1
    elif plan:  # 사진이 없으면 영상 길이를 늘림
        plan[0] = (plan[0][0], plan[0][1], total)
    return plan


def build_segment(kind, src, dur, idx, work, nvenc):
    out = work / f"seg_{idx:02d}.mp4"
    frames = max(2, round(dur * FPS))
    enc = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20"] if nvenc else \
          ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]
    if kind == "vid":
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},fps={FPS},setsar=1,format=yuv420p")
        cmd = ["ffmpeg", "-y", "-i", str(src), "-t", f"{dur:.3f}",
               "-vf", vf, "-an", *enc, "-pix_fmt", "yuv420p", str(out)]
    else:  # 사진: 부드러운 줌인 (매 컷 1.0 -> 1.15)
        z = f"1+0.15*on/{frames}"
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"scale={int(W*3)}:{int(H*3)}:flags=lanczos,"
              f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
              f"d={frames}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p")
        cmd = ["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-frames:v", str(frames),
               "-an", *enc, "-pix_fmt", "yuv420p", str(out)]
    run(cmd)
    return out


def assemble(segs, narration, bgm, total, work, out_path, nvenc, bgm_vol):
    # 이어 붙이기
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
         "-c", "copy", "concat.mp4"], cwd=work)

    # 최종: 타이틀 바 + 자막 + 음성 + BGM  (필터 경로 이스케이프 문제를 피하려고 work 폴더에서 상대경로 사용)
    inputs = ["-i", "concat.mp4", "-i", narration.name]
    if bgm:
        inputs += ["-stream_loop", "-1", "-i", str(bgm)]
        bgm_idx, title_idx = 2, 3
    else:
        title_idx = 2
    # 타이틀 PNG는 반복 입력(-loop 1)으로 넣어야 최신 FFmpeg에서도 영상 끝까지 유지됨
    inputs += ["-loop", "1", "-framerate", str(FPS), "-i", "title.png"]

    fc = f"[0:v][{title_idx}:v]overlay=0:70[v1];[v1]ass=subs.ass[v]"
    if bgm:
        fade_st = max(0, total - 1.5)
        fc += (f";[1:a]volume=1.0[a1];"
               f"[{bgm_idx}:a]volume={bgm_vol},afade=t=out:st={fade_st:.2f}:d=1.5[a2];"
               f"[a1][a2]amix=inputs=2:duration=first:dropout_transition=0,volume=2,"
               f"alimiter=limit=0.95[a]")
        amap = "[a]"
    else:
        amap = "1:a"
    enc = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19"] if nvenc else \
          ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", fc,
           "-map", "[v]", "-map", amap, "-t", f"{total:.3f}",
           *enc, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", str(out_path)]
    run(cmd, cwd=work)


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="제품 쇼츠 자동 생성")
    ap.add_argument("--base", default=str(Path(__file__).resolve().parent),
                    help="작업 폴더 (기본: 이 스크립트가 있는 폴더)")
    ap.add_argument("--script", default="script.json", help="대본 파일 (json 또는 txt)")
    ap.add_argument("--name", help="제품명 (txt 대본을 쓸 때 지정)")
    ap.add_argument("--voice", help="TTS 목소리 (기본: script.json의 voice 또는 ko-KR-SunHiNeural)")
    ap.add_argument("--rate", default="+15%", help="TTS 속도 (기본 +15%%)")
    ap.add_argument("--whisper-model", default="small", help="tiny/base/small/medium (기본 small)")
    ap.add_argument("--no-whisper", action="store_true", help="Whisper 없이 글자수 비례로 자막 타이밍")
    ap.add_argument("--nvenc", action="store_true", help="NVIDIA 하드웨어 인코더(h264_nvenc) 사용")
    ap.add_argument("--bgm-volume", type=float, default=0.12, help="BGM 볼륨 (기본 0.12 = 12%%)")
    ap.add_argument("--sub-font", default="Malgun Gothic", help="자막 폰트 이름 (ASS)")
    ap.add_argument("--sub-size", type=int, default=84, help="자막 크기")
    ap.add_argument("--out", default="shorts_final.mp4", help="출력 파일명")
    ap.add_argument("--test-audio", help="(테스트용) TTS 건너뛰고 이 음성 파일 사용")
    ap.add_argument("--keep", action="store_true", help="임시 폴더(work) 유지")
    a = ap.parse_args()

    check_tools()
    base = Path(a.base)
    in_dir, bgm_dir, out_dir = base / "input", base / "bgm", base / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 대본 읽기
    sp = base / a.script if not Path(a.script).is_absolute() else Path(a.script)
    if not sp.exists():
        sys.exit(f"[오류] 대본 파일이 없습니다: {sp}")
    if sp.suffix.lower() == ".json":
        data = json.loads(sp.read_text(encoding="utf-8"))
        product, narration_text = data["product"], data["narration"]
        voice = a.voice or data.get("voice", "ko-KR-SunHiNeural")
    else:
        product = a.name or sp.stem
        narration_text = sp.read_text(encoding="utf-8")
        voice = a.voice or "ko-KR-SunHiNeural"
    narration_text = narration_text.strip()
    if not narration_text:
        sys.exit("[오류] 대본이 비어 있습니다.")

    # 소재 수집
    media = []
    for f in sorted(in_dir.glob("*")):
        ext = f.suffix.lower()
        if ext in VID_EXT:
            media.append(("vid", f))
        elif ext in IMG_EXT:
            media.append(("img", f))
    if not media:
        sys.exit(f"[오류] {in_dir} 에 제품 사진/영상이 없습니다.")
    bgm_files = sorted(f for f in bgm_dir.glob("*") if f.suffix.lower() in AUD_EXT) \
        if bgm_dir.exists() else []
    bgm = bgm_files[0] if bgm_files else None
    print(f"제품: {product} | 소재 {len(media)}개 | BGM: {bgm.name if bgm else '없음'}")

    work = base / "work"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()

    # 1) 나레이션
    narr = work / "narration.mp3"
    if a.test_audio:
        run(["ffmpeg", "-y", "-i", a.test_audio, "-ar", "44100", "-ac", "1", str(narr)])
    else:
        make_narration(narration_text, voice, a.rate, narr)
    total = media_duration(narr) + 0.4  # 끝에 여유
    print(f"      나레이션 길이 {total:.1f}초")
    if total > 60:
        print("      [주의] 60초가 넘습니다. 쇼츠는 대본을 줄이는 게 좋아요.")

    # 2) 자막 타이밍
    phrases = split_phrases(narration_text)
    if a.no_whisper:
        print("[2/5] 음성 인식 건너뜀 (글자수 비례 타이밍)")
        ctimes = []
    else:
        words = whisper_words(narr, a.whisper_model)
        ctimes = char_times(words)
    times = phrase_timings(phrases, ctimes, total - 0.4)

    # 3) 자막 + 타이틀
    print("[3/5] 자막(.ass)과 타이틀 바 생성")
    write_ass(work / "subs.ass", phrases, times, a.sub_font, a.sub_size)
    make_title_png(work / "title.png", product)

    # 4) 클립 만들기
    print("[4/5] 클립 구성 (첫 영상 자연 속도, 사진 줌인 3~4초 교차)")
    plan = plan_segments(media, total)
    segs = []
    for i, (kind, src, d) in enumerate(plan):
        print(f"      {i+1}/{len(plan)} {src.name} ({'영상' if kind=='vid' else '사진'}, {d:.1f}초)")
        segs.append(build_segment(kind, src, d, i, work, a.nvenc))

    # 5) 최종 조립
    print("[5/5] 최종 조립 (타이틀 바 + 자막 + 음성 + BGM)")
    out_path = out_dir / a.out
    assemble(segs, narr, bgm, total, work, out_path.resolve(), a.nvenc, a.bgm_volume)

    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    print(f"\n완료: {out_path}")


if __name__ == "__main__":
    main()
