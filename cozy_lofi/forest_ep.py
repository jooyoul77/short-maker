"""Cozy Block Lofi — 안개 낀 판타지 숲 오솔길 편 (작업 지시서 #353).

이미 만들어 둔 자산만 조립한다(새 이미지·영상 생성 없음, GPU·ComfyUI 불필요).
  1) `#317` 8.083초 숲길 I2V 루프  `cozy_lofi/output/cozy317/cozy317_forest_loop_8s.mp4`
  2) `#329` DiffRhythm 두 곡        `cozy_lofi/audio/samples/cozy_sample_diffrhythm_tuned_[12].mp3` (리포에 커밋됨)
  3) `#317` 썸네일                  `cozy_lofi/output/cozy317/cozy317_thumb.png` (자동 업로드 미지원 → 수동 지정용)

만드는 것
  - 이음새 없는 루프 유닛 45.5초 (8.083초 클립 6번 + 0.5초 크로스페이드, 끝↔처음을 접어 붙임)
  - 두 곡 크로스페이드 사이클 846초 (285+285+285 - 3×3, 끝↔처음 접음)
  - 90분 본편(영상은 유닛 복사 반복이라 재인코딩 없음) + 30초 미리보기 + 15초 세로 쇼츠 3편
  - @CozyBlockLofi 공개 업로드(본편 먼저 → URL 을 쇼츠 3편에 넣어 업로드)

  studio\\ .venv\\Scripts\\python.exe -m cozy_lofi.forest_ep assets|unit|cycle|preview|full|short|upload|all|selftest
  옵션: --minutes 90(기본) --sec 15 --shorts 3 --force-unit --no-short

종료 코드: 0 완료 / 2 인자·import 오류 / 3 자산 없음 / 4 ffmpeg 실패 / 5 업로드 실패
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "output"
DRIVE_QUEUE = Path(os.environ.get("COZY_DRIVE_QUEUE", r"G:\내 드라이브\shorts-queue"))
REPORT_DIR = ROOT / "rendered"

CHANNEL = "Cozy Block Lofi"
LANGUAGE = "English"

SRC_LOOP = OUT / "cozy317" / "cozy317_forest_loop_8s.mp4"
SRC_THUMB = OUT / "cozy317" / "cozy317_thumb.png"
DRIVE_LOOP = DRIVE_QUEUE / "cozy_317_preview"
TRACKS = [HERE / "audio" / "samples" / "cozy_sample_diffrhythm_tuned_1.mp3",
          HERE / "audio" / "samples" / "cozy_sample_diffrhythm_tuned_2.mp3"]
DRIVE_TRACKS = DRIVE_QUEUE / "cozy_audio_compare"

UNIT = OUT / "cozy_forest_path_unit_45s.mp4"
CYCLE = OUT / "cozy_forest_path_cycle.wav"
PREVIEW_NAME = "cozy_forest_path_preview_30s.mp4"
LONG_NAME = "cozy_forest_path_90min.mp4"
SHORT_NAME = "cozy_forest_path_short{i}_vertical.mp4"
REPORT_NAME = "cozy_forest_path_report.json"

W, H, FPS = 1920, 1080, 24
SW, SH = 1080, 1920
CROP_W = 607                      # 1080 * 9/16 — 세로 리프레임(상하 잘림 없음)
XFADE = 0.5                       # 영상 크로스페이드(초)
XFADE_A = 3.0                     # 곡 크로스페이드(초)
UNIT_COPIES = 6                   # 유닛 = 클립 6번 + 접기용 1번

FONT_PATHS = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def log(msg: str) -> None:
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def _ff(args: list[str]) -> subprocess.CompletedProcess:
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        log("ffmpeg 실패: " + " ".join(args[:10]))
        log((r.stderr or "")[-1500:])
        raise SystemExit(4)
    return r


def dur(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate",
                        "-of", "json", str(path)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {}


# ---------------------------------------------------------------- 자산
def ensure_assets() -> Path:
    """#317 루프를 찾는다. 출력 폴더 → 드라이브 → cozy_lofi/assets 순. #329 곡은 리포에 이미 있다."""
    for name in TRACKS:
        if not (name.is_file() and name.stat().st_size > 0):
            alt = DRIVE_TRACKS / name.name
            if alt.is_file() and alt.stat().st_size > 0:
                name.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(alt, name)
                log(f"곡 복사: {alt} → {name}")
            else:
                raise SystemExit(f"곡 없음(3): {name} (드라이브 {DRIVE_TRACKS} 도 없음)")
    if SRC_LOOP.is_file() and SRC_LOOP.stat().st_size > 0:
        return SRC_LOOP
    for alt in (DRIVE_LOOP / SRC_LOOP.name, HERE / "assets" / SRC_LOOP.name):
        if alt.is_file() and alt.stat().st_size > 0:
            SRC_LOOP.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(alt, SRC_LOOP)
            log(f"루프 복사: {alt} → {SRC_LOOP}")
            return SRC_LOOP
    raise SystemExit(f"루프 없음(3): {SRC_LOOP} (드라이브 {DRIVE_LOOP} 도 없음)")


# ---------------------------------------------------------------- 45.5초 이음새 없는 유닛
def build_unit(force: bool = False) -> Path:
    """8.083초 클립을 6번 이어 0.5초 크로스페이드하고, 끝→처음을 접어 붙여 반복 이음새를 지운다."""
    src = ensure_assets()
    d = dur(src)
    if d <= 1:
        raise SystemExit(f"루프 길이를 못 읽음(4): {src}")
    unit_sec = round(UNIT_COPIES * (d - XFADE), 6)
    if UNIT.is_file() and not force and abs(dur(UNIT) - unit_sec) < 0.2:
        log(f"유닛 재사용: {UNIT.name} ({dur(UNIT):.2f}초)")
        return UNIT
    n = UNIT_COPIES
    cmd = [*(["-i", str(src)] * (n + 1))]
    fc, last = [], "0:v"
    for i in range(1, n + 1):
        fc.append(f"[{last}][{i}:v]xfade=transition=fade:duration={XFADE}"
                  f":offset={i * (d - XFADE):.6f}[x{i}]")
        last = f"x{i}"
    end = n * (d - XFADE) + XFADE            # 마지막 크로스페이드가 끝나는 지점
    fc.append(f"[{last}]trim=start={XFADE}:end={end:.6f},setpts=PTS-STARTPTS,format=yuv420p[v]")
    t0 = time.time()
    _ff([*cmd, "-filter_complex", ";".join(fc), "-map", "[v]", "-r", str(FPS), "-an",
         "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-g", str(FPS * 2),
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(UNIT)])
    log(f"유닛 완료: {UNIT.name} {dur(UNIT):.3f}초 (클립 {d:.3f}초 ×{n}, {time.time() - t0:.0f}s)")
    return UNIT


# ---------------------------------------------------------------- 곡 사이클
def audio_cycle(force: bool = False) -> Path:
    """두 곡 + 첫 곡을 한 번 더 이어 3초 크로스페이드하고, 끝→처음을 접어 846초 사이클로 만든다."""
    if CYCLE.is_file() and not force and dur(CYCLE) > 600:
        return CYCLE
    chain_files = [TRACKS[0], TRACKS[1], TRACKS[0]]
    durs = [dur(x) for x in chain_files]
    if min(durs) <= 1:
        raise SystemExit("곡 길이를 못 읽음(4): " + ", ".join(x.name for x in chain_files))
    n = len(chain_files)
    # 마지막 크로스페이드가 끝나는 지점 = 마지막 클립이 시작하는 지점 + XFADE
    fade_end = sum(durs[:-1]) - (n - 1) * XFADE_A + XFADE_A
    cmd, fc, last = [], [], "0:a"
    for x in chain_files:
        cmd += ["-i", str(x)]
    for i in range(1, n):
        fc.append(f"[{last}][{i}:a]acrossfade=d={XFADE_A}:c1=tri:c2=tri[x{i}]")
        last = f"x{i}"
    fc.append(f"[{last}]atrim=start={XFADE_A}:end={fade_end:.3f},asetpts=PTS-STARTPTS,"
              "aresample=44100,aformat=channel_layouts=stereo[out]")
    _ff([*cmd, "-filter_complex", ";".join(fc), "-map", "[out]", str(CYCLE)])
    log(f"곡 사이클: {CYCLE.name} {dur(CYCLE):.1f}초 (곡 {durs[0]:.1f}+{durs[1]:.1f}초)")
    return CYCLE


# ---------------------------------------------------------------- 본편
def build_long(minutes: float = 90.0) -> Path:
    unit = build_unit()
    total = round(minutes * 60.0, 3)
    reps = max(1, int(math.ceil(total / dur(unit))))
    out = OUT / LONG_NAME
    vid = OUT / "_cozy_forest_video_only.mp4"
    aud = OUT / "_cozy_forest_audio.m4a"
    t0 = time.time()
    _ff(["-stream_loop", str(reps - 1), "-i", str(unit), "-an", "-c", "copy",
         "-t", f"{total:.3f}", str(vid)])
    _ff(["-stream_loop", "-1", "-i", str(audio_cycle()), "-t", f"{total:.3f}",
         "-c:a", "aac", "-b:a", "192k",
         "-af", f"afade=t=in:d=3,afade=t=out:st={max(0.0, total - 6):.3f}:d=6", str(aud)])
    _ff(["-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-c", "copy",
         "-shortest", "-movflags", "+faststart", str(out)])
    for tmp in (vid, aud):
        tmp.unlink(missing_ok=True)
    d = dur(out)
    log(f"본편 완료: {out.name} {d / 60:.2f}분, {out.stat().st_size / 1e9:.2f}GB, {time.time() - t0:.0f}s")
    if d < total - 5:
        raise SystemExit(f"본편 길이 부족(4): {d:.0f}초 / 목표 {total:.0f}초")
    write_report({"status": "long_done", "long": str(out), "long_sec": round(d, 2),
                  "long_bytes": out.stat().st_size, "long_ffprobe": probe(out),
                  "minutes": minutes})
    return out


def build_preview(sec: float = 30.0) -> Path:
    unit = build_unit()
    out = OUT / PREVIEW_NAME
    _ff(["-stream_loop", "-1", "-i", str(unit), "-stream_loop", "-1", "-i", str(audio_cycle()),
         "-map", "0:v", "-map", "1:a", "-t", f"{sec:.2f}", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(out)])
    _copy_drive(out)
    log(f"미리보기: {out}")
    return out


# ---------------------------------------------------------------- 쇼츠 3편
SHORT_TEXTS = [
    (("The Quiet Forest Path", 330), ("90-minute cozy loop on our channel", 1600)),
    (("Can't focus?", 250), ("One foggy path, 90 minutes, no talking", 1600)),
    (("A cat, some fireflies,", 250), ("90 minutes of quiet forest lofi", 1600)),
]
SHORT_LAYOUT = ["wide", "square", "pan"]     # wide 16:9 통째 / square 고양이 크롭 / pan 좌→우
SHORT_TRACK = [0, 1, 0]
SHORT_START = [0.0, 15.0, 30.0]
_FG_Y = {"wide": 656, "square": 420, "pan": 420}      # 앞면이 놓이는 y
_CAT_X = 420                                            # 고양이 크롭 시작 x (1920 좌표계)


def _font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_PATHS:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def make_text_png(lines, path: Path) -> Path:
    """((문구, y중심), (문구, y중심)) → 1080x1920 투명 레이어."""
    im = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for (text, cy), size in zip(lines, (84, 46)):
        f = _font(size)
        while d.textlength(text, font=f) > SW * 0.86 and size > 24:
            size -= 4
            f = _font(size)
        tw = d.textlength(text, font=f)
        x, y = (SW - tw) / 2, cy - size * 0.7
        d.text((x + 4, y + 4), text, font=f, fill=(0, 0, 0, 185))
        d.text((x, y), text, font=f, fill=(255, 248, 235, 255))
    im.save(path)
    return path


def _layout_filter(kind: str, sec: float) -> str:
    """앞면(선명) + 블러 배경(9:16 채우기) 합성. wide=16:9 통째, square/pan=정사각 창."""
    bg = ("[b]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
          "gblur=sigma=28,eq=brightness=-0.10:saturation=0.85,setsar=1[bg]")
    if kind == "wide":
        fg = "[a]scale=1080:608:flags=lanczos,setsar=1[fg]"
    elif kind == "square":
        fg = f"[a]crop=1080:1080:x={_CAT_X}:y=0,scale=1080:1080:flags=lanczos,setsar=1[fg]"
    else:
        x = f"max(0\\,min(iw-ow\\,(iw-ow)*t/{sec:.3f}))"
        fg = f"[a]crop=1080:1080:x='{x}':y=0,scale=1080:1080:flags=lanczos,setsar=1[fg]"
    y = _FG_Y[kind]
    return (f"[0:v]split=2[a][b];{fg};{bg};[bg][fg]overlay=0:{y}[v1];"
            "[v1][1:v]overlay=0:0[v]")


def _loudest_start(path: Path, sec: float) -> float:
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000",
                        "-f", "s16le", "-"], capture_output=True)
    y = np.frombuffer(r.stdout, np.int16).astype("float32") / 32768.0
    sr, win = 8000, int(sec * 8000)
    if len(y) <= win:
        return 0.0
    c = np.concatenate([[0.0], np.cumsum(y ** 2)])
    rms = (c[win:] - c[:-win]) / win
    lo, hi = int(len(rms) * 0.05), int(len(rms) * 0.95)
    i = int(np.argmax(rms[lo:hi]) + lo)
    return max(0.0, min(len(y) / sr - sec - 0.2, i / 8000.0))


def build_short(idx: int, sec: float = 15.0, force: bool = False) -> Path:
    unit = build_unit()
    out = OUT / SHORT_NAME.format(i=idx)
    if out.is_file() and not force and abs(dur(out) - sec) < 1.0:
        return out
    k = idx - 1
    text = make_text_png(SHORT_TEXTS[k], OUT / f"_forest_short{idx}_text.png")
    track = TRACKS[SHORT_TRACK[k]]
    start = _loudest_start(track, sec)
    seg = SHORT_START[k]
    fc = _layout_filter(SHORT_LAYOUT[k], sec)
    _ff(["-ss", f"{seg:.3f}", "-i", str(unit), "-loop", "1", "-i", str(text),
         "-ss", f"{start:.3f}", "-t", f"{sec:.3f}", "-i", str(track),
         "-filter_complex", fc, "-map", "[v]", "-map", "2:a", "-t", f"{sec:.3f}",
         "-af", f"afade=t=in:d=0.8,afade=t=out:st={sec - 1.5:.3f}:d=1.5,alimiter=limit=0.95",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)])
    log(f"쇼츠 {idx}: {out.name} {dur(out):.2f}초")
    write_report({"status": f"short{idx}_done", f"short{idx}": str(out),
                  f"short{idx}_sec": round(dur(out), 2)})
    return out


# ---------------------------------------------------------------- 유튜브 메타
LONG_TITLE = "The Quiet Forest Path at Daybreak | Cozy Voxel Ambience for Focus and Sleep"
LONG_TAGS = ["lofi", "forest lofi", "cozy ambience", "sleep music", "study music", "focus music",
             "ambient music", "voxel art", "lo-fi beats", "relax music", "cat lofi", "quiet forest"]
LONG_HASH = ["#lofi", "#sleepmusic", "#forestlofi", "#cozyambience", "#studymusic", "#ambient"]


def long_meta() -> str:
    desc = (
        "A foggy path curls through a quiet voxel forest at daybreak. Light drifts between the trees, "
        "fireflies blink in the mist, and a small cat sits very still at the edge of the road. "
        "Nothing happens, on purpose.\n\n"
        "About this video\n"
        "One seamless loop of a single voxel forest scene, made for long, quiet listening. "
        "No cuts, no talking, no sudden sounds.\n\n"
        "What you'll experience\n"
        "- Morning fog moving slowly between the trees\n"
        "- Sunbeams and fireflies drifting over the path\n"
        "- A soft cat that stays beside the road\n"
        "- Lo-fi beats that loop without a break\n\n"
        "Best for\n"
        "Studying, deep work, reading, falling asleep, or a quiet room on a slow morning.\n\n"
        "Music: original instrumental lo-fi, composed and mixed in-house for this channel. "
        "No vocals, no third-party tracks, no copyright claims.\n\n"
        "AI disclosure: the scene and the music were made with AI tools and shaped by hand.\n\n"
        "cozy ambience, forest lofi, sleep music, study music, focus music, lofi cat, foggy forest, "
        "voxel art, ambient music, relax music, quiet forest, lo-fi beats\n\n"
        + " ".join(LONG_HASH))
    return (f"[제목]\n{LONG_TITLE}\n\n[설명]\n{desc}\n\n[해시태그]\n{' '.join(LONG_HASH)}\n\n"
            f"[태그]\n{', '.join(LONG_TAGS)}\n\n[언어]\n{LANGUAGE}\n\n"
            "[고정댓글]\nWhich scene should we build next: a glass greenhouse in the rain, "
            "or an old observatory library? Tell us below. 🌲\n"
            "Press play and stay a while.\n")


SHORT_METAS = [
    {"title": "The Quiet Forest Path 🌲 (90-Minute Cozy Loop on Our Channel) #lofi #sleepmusic",
     "desc": ("Fog between the trees, fireflies over the path and a small cat at the edge of the road. "
              "A quiet forest loop for sleep, study and slow mornings.\n\n"
              "Full 90-minute loop on our channel: Cozy Block Lofi\n{FULL}\n\n"
              "#lofi #sleepmusic #forestlofi #cozyambience #shorts"),
     "tags": "lofi, sleep music, forest lofi, cozy ambience, ambient",
     "pinned": "Full 90-minute loop: {FULL}\nPress play and stay a while 🌲"},
    {"title": "Can't Focus? Follow the Fog 🌫️ (90-Minute Forest Lofi) #lofi #focusmusic",
     "desc": ("When the room is too loud, put on one foggy forest path and let the lo-fi beats do the rest. "
              "No talking, no cuts, just 90 minutes of quiet.\n\n"
              "Full 90-minute loop on our channel: Cozy Block Lofi\n{FULL}\n\n"
              "#lofi #focusmusic #studymusic #forestlofi #shorts"),
     "tags": "lofi, focus music, study music, forest lofi, ambient",
     "pinned": "Full 90-minute loop: {FULL}\nSet a timer and go 🌫️"},
    {"title": "A Cat, Some Fireflies and 90 Minutes of Quiet 🌙 #lofi #sleepmusic",
     "desc": ("A small cat waits at the edge of a foggy forest path while fireflies drift by. "
              "Soft lo-fi beats, no vocals, no interruptions.\n\n"
              "Full 90-minute loop on our channel: Cozy Block Lofi\n{FULL}\n\n"
              "#lofi #sleepmusic #catlofi #cozyambience #shorts"),
     "tags": "lofi, sleep music, cat lofi, cozy ambience, forest lofi",
     "pinned": "Full 90-minute loop: {FULL}\nSweet dreams 🌙"},
]


def short_meta(idx: int, full_url: str | None) -> str:
    m = SHORT_METAS[idx - 1]
    link = full_url or "(full video link goes here)"
    desc = m["desc"].format(FULL=link)
    pinned = m["pinned"].format(FULL=link)
    return (f"[제목]\n{m['title']}\n\n[설명]\n{desc}\n\n[태그]\n{m['tags']}\n\n"
            f"[언어]\n{LANGUAGE}\n\n[고정댓글]\n{pinned}\n")


# ---------------------------------------------------------------- 업로드
def _upload_one(video: Path, meta: Path, landscape: bool) -> dict:
    import youtube_uploader as yu
    cmd = [sys.executable, str(ROOT / "youtube_uploader.py"), "--channel", CHANNEL,
           "--video", str(video), "--meta", str(meta), "--instrumental"]
    if landscape:
        cmd.append("--qc-landscape")
    rc = subprocess.call(cmd, cwd=str(ROOT))
    rp = yu.report_path(yu.episode_of(video))
    rep = {}
    if rp.is_file():
        try:
            rep = json.loads(rp.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            rep = {}
    return {**rep, "exit_code": rc}


def upload(short_count: int = 3) -> int:
    import youtube_uploader as yu
    long_v = OUT / LONG_NAME
    if not long_v.is_file() or dur(long_v) < 3000:
        raise SystemExit(f"본편이 없거나 짧음(3): {long_v}")
    meta = long_v.with_name(long_v.stem + "_meta.txt")
    meta.write_text(long_meta(), encoding="utf-8")
    problems = yu.validate_meta(yu.parse_meta(meta.read_text(encoding="utf-8")))
    if problems:
        raise SystemExit("본편 메타 문제(2): " + "; ".join(problems))
    thumb = _place_thumb()
    rep_long = _upload_one(long_v, meta, landscape=True)
    out: dict = {"channel": CHANNEL, "ok": False, "thumbnail": str(thumb) if thumb else None,
                 "thumbnail_note": "업로더가 썸네일 지정을 지원하지 않는다 — 유튜브 스튜디오에서 수동 지정",
                 "long": {k: rep_long.get(k) for k in ("video", "url", "status", "exit_code",
                                                       "pinned_comment", "error", "block_text")},
                 "shorts": []}
    url = rep_long.get("url")
    if not url:
        log("본편 업로드 실패 — 쇼츠는 올리지 않습니다")
        return _finish_upload(out, rep_long.get("exit_code") or 1)
    full_url = yu.watch_url(yu.video_id_of(url))
    out["long"]["url"] = full_url
    log(f"본편 공개: {full_url}")
    for idx in range(1, short_count + 1):
        sv = build_short(idx)
        smeta = sv.with_name(sv.stem + "_meta.txt")
        smeta.write_text(short_meta(idx, full_url), encoding="utf-8")
        sprobs = yu.validate_meta(yu.parse_meta(smeta.read_text(encoding="utf-8")))
        if sprobs:
            out["shorts"].append({"index": idx, "error": "meta: " + "; ".join(sprobs)})
            continue
        rep_s = _upload_one(sv, smeta, landscape=False)
        out["shorts"].append({"index": idx, **{k: rep_s.get(k) for k in
                             ("video", "url", "status", "exit_code", "pinned_comment", "error")}})
        log(f"쇼츠 {idx}: {rep_s.get('url') or rep_s.get('error') or 'URL 없음'}")
    out["ok"] = all(s.get("url") for s in out["shorts"]) and bool(out["long"].get("url"))
    return _finish_upload(out, 0 if out["ok"] else 5)


def _place_thumb() -> Path | None:
    src = SRC_THUMB if SRC_THUMB.is_file() else (DRIVE_LOOP / "cozy317_thumb.png")
    if not (src.is_file() and src.stat().st_size > 0):
        log("썸네일 없음 — 건너뜀")
        return None
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    dst = REPORT_DIR / "cozy_forest_path_thumb.png"
    shutil.copy2(src, dst)
    _copy_drive(dst)
    log(f"썸네일 사본: {dst} (스튜디오에서 수동 지정)")
    return dst


def _finish_upload(out: dict, code: int) -> int:
    out["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "cozy_forest_path_upload_report.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    _copy_drive(p)
    log(f"업로드 리포트: {p}")
    return code


def _copy_drive(path: Path) -> None:
    try:
        d = DRIVE_QUEUE / "rendered"
        if DRIVE_QUEUE.is_dir():
            d.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, d / path.name)
            log(f"드라이브 사본: {d / path.name}")
    except OSError as exc:
        log(f"드라이브 사본 실패(무시): {exc}")


def write_report(extra: dict) -> None:
    p = OUT / REPORT_NAME
    cur = {}
    if p.is_file():
        try:
            cur = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cur = {}
    cur.update({"task": "#353", "episode": "cozy_forest_path", "channel": CHANNEL,
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), **extra})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- 자체 점검
def selftest() -> None:
    import numpy as np
    src = ensure_assets()
    d = dur(src)
    assert d > 7.5, f"클립 길이 이상: {d}"
    assert TRACKS[0].is_file() and TRACKS[1].is_file(), "곡 파일 없음"
    unit = build_unit()
    assert abs(dur(unit) - UNIT_COPIES * (d - XFADE)) < 0.2, "유닛 길이 불일치"

    def frame(path: Path, t: float) -> "np.ndarray":
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(path),
                            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                           capture_output=True)
        return np.frombuffer(r.stdout, np.uint8).astype(np.float32)

    u = dur(unit)
    first, second = frame(unit, 0.05), frame(unit, 0.05 + 1 / FPS)
    seam = float(np.abs(frame(unit, u - 1.5 / FPS) - first).mean())
    step = float(np.abs(second - first).mean())
    log(f"유닛 이음새 차이 {seam:.2f} · 일반 프레임간 {step:.2f}")
    assert seam <= max(2.5, step * 3.0), f"유닛 이음새가 큼 ({seam:.2f})"

    cyc = audio_cycle()
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(cyc), "-ac", "1", "-ar", "8000",
                        "-f", "s16le", "-"], capture_output=True)
    y = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768.0
    med = float(np.median(np.abs(np.diff(y))))
    jump = float(abs(y[0] - y[-1]))
    log(f"사이클 길이 {dur(cyc):.1f}초 · 끝↔처음 샘플 차이 {jump:.4f} (샘플간 중간값 {med:.4f})")
    assert jump < max(0.01, med * 12), f"곡 사이클 이음새가 큼 ({jump:.4f} / {med:.4f})"

    import youtube_uploader as yu
    for name, text in (("본편", long_meta()), *[(f"쇼츠{i}", short_meta(i, "https://www.youtube.com/watch?v=xxxxxxxxxxx"))
                                                for i in (1, 2, 3)]):
        probs = yu.validate_meta(yu.parse_meta(text))
        assert not probs, f"{name} 메타 문제: {probs}"
        log(f"{name} 메타 검증 통과")
    assert LONG_TITLE.isascii() and len(LONG_TITLE) <= 100
    png = make_text_png(SHORT_TEXTS[0], OUT / "_selftest_text.png")  # noqa: E501
    with Image.open(png) as im:
        assert im.size == (SW, SH)
    png.unlink(missing_ok=True)
    log("selftest OK")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["assets", "unit", "cycle", "preview", "full", "short",
                                     "upload", "all", "selftest"])
    ap.add_argument("--minutes", type=float, default=90.0)
    ap.add_argument("--sec", type=float, default=15.0, help="쇼츠 길이(15초)")
    ap.add_argument("--shorts", type=int, default=3, help="업로드할 쇼츠 편수(1~3)")
    ap.add_argument("--force-unit", action="store_true")
    ap.add_argument("--no-short", action="store_true", help="upload 시 쇼츠 생략")
    a = ap.parse_args()

    if a.mode == "assets":
        ensure_assets()
        log("자산 확인 완료")
    elif a.mode == "unit":
        build_unit(force=a.force_unit)
    elif a.mode == "cycle":
        ensure_assets()
        audio_cycle(force=True)
    elif a.mode == "preview":
        build_preview()
    elif a.mode == "full":
        build_long(a.minutes)
    elif a.mode == "short":
        ensure_assets()
        for i in range(1, min(3, max(1, a.shorts)) + 1):
            build_short(i, sec=a.sec)
    elif a.mode == "upload":
        raise SystemExit(upload(short_count=0 if a.no_short else min(3, max(1, a.shorts))))
    elif a.mode == "all":
        ensure_assets()
        build_preview()
        build_long(a.minutes)
        for i in range(1, min(3, max(1, a.shorts)) + 1):
            build_short(i, sec=a.sec)
        raise SystemExit(upload(short_count=min(3, max(1, a.shorts))))
    else:
        selftest()


if __name__ == "__main__":
    main()
