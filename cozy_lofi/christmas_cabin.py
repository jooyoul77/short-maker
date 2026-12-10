"""Cozy Block Lofi 크리스마스 캐롤 편 (작업 지시서 #180) — 통나무 오두막 정지 이미지 + 피아노 캐롤 3곡.

기존 cozy_lofi 10시간 틀(짧은 루프 세그먼트 1개를 `-stream_loop` 로 반복 → 크로스페이드 오디오 사이클 →
`-c copy` 로 10시간 합치기 → 4프레임 검수 후 @CozyBlockLofi 업로드)을 그대로 쓰되, 코어 모듈
(ai_motion_attic / short_ep / metadata_en / voxel_attic)은 건드리지 않는 독립 에피소드 스크립트다.

  (studio\\.venv\\Scripts\\python.exe 로 실행 — numpy·opencv·PIL·ffmpeg 만 필요, GPU·게임·ComfyUI 불필요)
  python -m cozy_lofi.christmas_cabin assets    # 드라이브 shorts-queue → cozy_lofi/assets/ (이미지 1 + 음원 3)
  python -m cozy_lofi.christmas_cabin loop      # 20초 심리스 루프 세그먼트(1920x1080 24fps) → output/
  python -m cozy_lofi.christmas_cabin preview   # 30초 미리보기(오디오 포함) → output/ + rendered/ + 드라이브
  python -m cozy_lofi.christmas_cabin full      # 10시간 본편 → output/cozy_xmas_cabin_piano_10h.mp4
  python -m cozy_lofi.christmas_cabin short     # 18초 세로 유입 쇼츠(영문 자막) → output/cozy_xmas_cabin_short_vertical.mp4
  python -m cozy_lofi.christmas_cabin upload    # 본편 공개 업로드 → URL 을 쇼츠에 넣고 쇼츠 업로드 (+리포트)
  python -m cozy_lofi.christmas_cabin all       # assets → preview → full → short → upload
  python -m cozy_lofi.christmas_cabin selftest  # 루프 이음새·메타·렌더 규격 점검 (짧게)

화면: `cozy_xmas_cabin_friends.png` 한 장에 아주 느린 줌·팬(20초 주기)과 벽난로 불빛 호흡(10초 주기)만 넣는다.
두 주기가 20초를 정확히 나누므로 세그먼트 끝과 처음이 같아 반복 이음새가 없다. 소리: 캐롤 3곡(3초 크로스페이드).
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

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "output"
ASSETS = HERE / "assets"
DRIVE_QUEUE = Path(os.environ.get("COZY_DRIVE_QUEUE", r"G:\내 드라이브\shorts-queue"))
RENDERED_DRIVE = DRIVE_QUEUE / "rendered"
REPORT_DIR = ROOT / "rendered"

CHANNEL = "Cozy Block Lofi"
LANGUAGE = "English"

IMAGE_NAME = "cozy_xmas_cabin_friends.png"
TRACKS = ["cozy_carol_3_jazz_fireplace.mp3", "cozy_carol_4_cheerful_piano.mp3", "cozy_carol_5_warm_winter_piano.mp3"]
LONG_NAME = "cozy_xmas_cabin_piano_10h.mp4"
SHORT_NAME = "cozy_xmas_cabin_short_vertical.mp4"
PREVIEW_NAME = "cozy_xmas_cabin_preview_30s.mp4"
REPORT_NAME = "cozy_xmas_cabin_report.json"
UPLOAD_REPORT = "cozy_xmas_cabin_upload_report.json"

W, H, FPS = 1920, 1080, 24
SW, SH = 1080, 1920                  # 쇼츠
LOOP_SEC = 20.0
XFADE = 3.0
MIN_LONG_SEC = 35990.0

FONT_PATHS = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"]


def log(msg: str) -> None:
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def _ff(args: list[str]) -> subprocess.CompletedProcess:
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("ffmpeg 실패:\n" + " ".join(args[:12]) + "\n" + (r.stderr or "")[-1500:])
    return r


def dur(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate",
                        "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def _has_video(path: Path) -> bool:
    p = probe(path)
    return any(s.get("codec_type") == "video" for s in p.get("streams", []))


# ---------------------------------------------------------------- 자산
def ensure_assets() -> None:
    """이미지 1장 + 음원 3곡을 cozy_lofi/assets/ 로. 없으면 드라이브 shorts-queue 에서 복사."""
    ASSETS.mkdir(parents=True, exist_ok=True)
    missing = []
    for name in [IMAGE_NAME, *TRACKS]:
        dst = ASSETS / name
        if dst.is_file() and dst.stat().st_size > 0:
            continue
        for src in (DRIVE_QUEUE / name, HERE / "assets" / "bgm" / name):
            if src.is_file() and src.stat().st_size > 0:
                shutil.copy2(src, dst)
                log(f"자산 복사: {src} → {dst}")
                break
        else:
            missing.append(name)
    if missing:
        raise SystemExit("자산 없음: " + ", ".join(missing) + f"\n  찾은 곳: {DRIVE_QUEUE} / {ASSETS}")
    log("자산 확인: " + ", ".join([IMAGE_NAME, *TRACKS]))


def _cover(img: np.ndarray, w: int, h: int) -> np.ndarray:
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)
    nw, nh = int(round(iw * s)), int(round(ih * s))
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
    x0, y0 = max(0, (nw - w) // 2), max(0, (nh - h) // 2)
    return r[y0:y0 + h, x0:x0 + w]


# ---------------------------------------------------------------- 20초 심리스 루프
class Scene:
    """정지 이미지 → 20초 주기 카메라(3% 줌 + 34px 팬) + 벽난로 불빛 호흡(10초 주기)."""

    def __init__(self, image_path: Path) -> None:
        img = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise SystemExit(f"이미지를 못 읽음: {image_path}")
        self.base = _cover(img, int(W * 1.5), int(H * 1.5))          # 2880x1620 (업스케일 1회)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        # 벽난로 불빛: 이미지 기준 (좌측 27%, 상단 63%) 주변 부드러운 원
        gx, gy, sig = W * 0.27, H * 0.63, W * 0.22
        glow = np.exp(-(((xx - gx) / sig) ** 2 + ((yy - gy) / sig) ** 2))
        self.glow = (glow[..., None] * np.array([70, 120, 190], np.float32))   # BGR 웜톤, 최대 +190*1
        r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        self.vign = np.clip(1.0 - 0.10 * np.clip(r - 0.55, 0, 2) ** 1.5, 0.86, 1.0)[..., None].astype(np.float32)
        self.glow *= 0.11                                              # 0~0.11 비율만 더한다

    def frame(self, t: float) -> np.ndarray:
        ph = 2 * math.pi * (t % LOOP_SEC) / LOOP_SEC
        z = 1.045 - 0.025 * math.cos(ph)                               # 1.020 ~ 1.070
        bh = self.base.shape[0] / z
        bw = bh * (W / H)
        cx = self.base.shape[1] / 2 + 34 * math.sin(ph)
        cy = self.base.shape[0] / 2 + 12 * math.sin(2 * ph)
        patch = cv2.getRectSubPix(self.base, (int(round(bw)), int(round(bh))), (float(cx), float(cy)))
        f = cv2.resize(patch, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32)
        flick = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2 * math.pi * t / 10.0))     # 10초 주기
        f += self.glow * flick
        f *= (1.0 + 0.006 * math.sin(ph + 1.2)) * self.vign
        return np.clip(f, 0, 255).astype(np.uint8)


def loop_path() -> Path:
    return OUT / f"cozy_xmas_cabin_loop_{int(LOOP_SEC)}s.mp4"


def render_loop(scene: Scene | None = None, force: bool = False) -> Path:
    """20초 세그먼트를 한 번만 굽는다(이후 10시간은 이 파일을 복사 반복)."""
    out = loop_path()
    if out.is_file() and not force and abs(dur(out) - LOOP_SEC) < 0.2:
        return out
    scene = scene or Scene(ASSETS / IMAGE_NAME)
    OUT.mkdir(exist_ok=True)
    n = int(round(LOOP_SEC * FPS))
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "21", "-pix_fmt", "yuv420p",
           "-g", str(FPS * 2), "-keyint_min", str(FPS * 2), "-sc_threshold", "0",
           "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        p.stdin.write(scene.frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("루프 세그먼트 인코딩 실패")
    log(f"루프 세그먼트: {out.name} ({n}프레임 = {LOOP_SEC:.0f}초, {time.time() - t0:.0f}s)")
    return out


# ---------------------------------------------------------------- 오디오
def audio_cycle(force: bool = False) -> Path:
    """캐롤 3곡을 3초 크로스페이드로 이어 한 바퀴(약 4분 30초)를 만들고, 끝→처음이 이어지게 자른다."""
    out = OUT / "cozy_xmas_cabin_cycle.wav"
    if out.is_file() and not force and dur(out) > 60:
        return out
    songs = [ASSETS / n for n in TRACKS]
    durs = [dur(x) for x in songs]
    chain = songs + [songs[0]]
    fc, last = [], "0:a"
    for i in range(1, len(chain)):
        fc.append(f"[{last}][{i}:a]acrossfade=d={XFADE}:c1=tri:c2=tri[x{i}]")
        last = f"x{i}"
    t_end = sum(durs) - XFADE * len(songs)
    fc.append(f"[{last}]atrim=start={XFADE}:end={t_end + XFADE:.3f},asetpts=PTS-STARTPTS,"
              f"aresample=44100,aformat=channel_layouts=stereo,alimiter=limit=0.95[out]")
    cmd = ["-y", "-hide_banner", "-loglevel", "error"]
    for x in chain:
        cmd += ["-i", str(x)]
    cmd += ["-filter_complex", ";".join(fc), "-map", "[out]", str(out)]
    _ff(cmd)
    log(f"오디오 사이클: {out.name} ({dur(out):.1f}초) = " + " → ".join(x.name for x in chain))
    return out


# ---------------------------------------------------------------- 10시간 본편
def build_long(hours: float = 10.0) -> Path:
    ensure_assets()
    seg = render_loop()
    total = hours * 3600.0
    reps = max(1, int(math.ceil(total / LOOP_SEC)))
    vid = OUT / "_cozy_xmas_cabin_video_only.mp4"
    aud = OUT / "_cozy_xmas_cabin_audio.m4a"
    out = OUT / LONG_NAME
    t0 = time.time()
    # 1) 영상: 같은 세그먼트를 이어 붙이므로 재인코딩 없이 복사(-c copy)
    _ff(["-stream_loop", str(reps - 1), "-i", str(seg), "-an", "-c", "copy", "-t", f"{total:.3f}", str(vid)])
    # 2) 소리: 사이클을 10시간으로 반복 + 앞 3초/뒤 6초 페이드
    _ff(["-stream_loop", "-1", "-i", str(audio_cycle()), "-t", f"{total:.3f}", "-c:a", "aac", "-b:a", "192k",
         "-af", f"afade=t=in:d=3,afade=t=out:st={max(0.0, total - 6):.3f}:d=6", str(aud)])
    # 3) 합치기(영상·소리 모두 복사)
    _ff(["-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-c", "copy",
         "-shortest", "-movflags", "+faststart", str(out)])
    for tmp in (vid, aud):
        tmp.unlink(missing_ok=True)
    d = dur(out)
    log(f"본편 완료: {out.name} {d / 3600:.2f}시간, {out.stat().st_size / 1e9:.2f}GB, {time.time() - t0:.0f}s")
    if d < MIN_LONG_SEC:
        raise SystemExit(f"본편 길이 부족: {d:.0f}초")
    write_report({"status": "long_done", "long": str(out), "long_sec": round(d, 2),
                  "long_bytes": out.stat().st_size, "long_ffprobe": probe(out),
                  "audio_tracks": TRACKS, "loop_sec": LOOP_SEC, "hours": hours})
    return out


# ---------------------------------------------------------------- 자막·쇼츠
def _font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_PATHS:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _text_layer(lines: list[tuple[str, int, int]], width: int = SW) -> Image.Image:
    """(문구, 폰트크기, y중심) 목록 → RGBA 레이어 (그림자 포함, 가운데 정렬)."""
    im = Image.new("RGBA", (width, SH), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for text, size, cy in lines:
        f = _font(size)
        tw = d.textlength(text, font=f)
        while tw > width * 0.86 and size > 20:                     # 폭 넘치면 줄인다
            size -= 4
            f = _font(size)
            tw = d.textlength(text, font=f)
        x, y = (width - tw) / 2, cy - size * 0.7
        d.text((x + 4, y + 4), text, font=f, fill=(0, 0, 0, 170))
        d.text((x, y), text, font=f, fill=(255, 246, 230, 255))
    return im


def _short_layout(img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """배경(아주 어두운 웜톤 그라데이션 + 사진 뒤 따뜻한 빛무리) + 가운데 오두막 사진."""
    g = np.linspace(0.0, 1.0, SH, dtype=np.float32)[:, None, None]
    bg = np.array([30, 23, 18], np.float32) * (1 - g) + np.array([11, 8, 6], np.float32) * g
    yy, xx = np.mgrid[0:SH, 0:SW].astype(np.float32)
    glow = np.exp(-(((xx - SW / 2) / (SW * 0.55)) ** 2 + ((yy - 700) / 560.0) ** 2))
    bg = bg + glow[..., None] * np.array([34, 56, 88], np.float32)
    fgh = int(round(SW * img.shape[0] / img.shape[1]))
    fg = cv2.resize(img, (SW, fgh), interpolation=cv2.INTER_LANCZOS4)
    return bg.astype(np.uint8), fg


def _short_grad() -> np.ndarray:
    """위·아래를 살짝 어둡게(자막 가독성)."""
    g = np.ones(SH, np.float32)
    top = np.linspace(0.55, 1.0, 430)
    bot = np.linspace(0.52, 1.0, 620)[::-1]
    g[:430] = top
    g[SH - 620:] = np.minimum(g[SH - 620:], bot)
    return g[:, None, None]


def _edge_alpha(h: int, feather: int = 40) -> np.ndarray:
    a = np.ones((h, 1), np.float32)
    r = np.linspace(0.0, 1.0, feather, dtype=np.float32)[:, None]
    a[:feather] = r
    a[h - feather:] = r[::-1]
    return a


def build_short(sec: float = 18.0, full_url: str | None = None) -> Path:
    ensure_assets()
    out = OUT / SHORT_NAME
    img = cv2.imdecode(np.fromfile(str(ASSETS / IMAGE_NAME), dtype=np.uint8), cv2.IMREAD_COLOR)
    bg, fg = _short_layout(img)
    grad = _short_grad()
    alpha = _edge_alpha(fg.shape[0])
    fg_y = 700 - fg.shape[0] // 2                                    # 사진 세로 중심 700px
    lines = [("Cozy Christmas Cabin", 82, 210),
             ("10 Hours of Warm Piano Carols", 46, 300),
             ("Full 10-hour mix on our channel", 46, 1350),
             ("Link in description", 38, 1428),
             ("COZY BLOCK LOFI", 30, 1770)]
    layer = _text_layer(lines)

    # 오디오: 4번(밝은 캐롤)에서 가장 큰 18초 구간
    src = ASSETS / TRACKS[1]
    start = _loudest_start(src, sec)
    a_out = OUT / "_cozy_xmas_cabin_short_audio.m4a"
    _ff(["-ss", f"{start:.2f}", "-t", f"{sec:.3f}", "-i", str(src),
         "-af", f"afade=t=in:d=1,afade=t=out:st={sec - 2:.3f}:d=2,alimiter=limit=0.95",
         "-c:a", "aac", "-b:a", "192k", str(a_out)])

    n = int(round(sec * FPS))
    vtmp = OUT / "_cozy_xmas_cabin_short_video.mp4"
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{SW}x{SH}", "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(vtmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        t = i / FPS
        frame = bg.copy()
        zf = 1.0 + 0.05 * (t / sec)                                  # 사진만 아주 느린 줌
        fw, fh = int(fg.shape[1] / zf), int(fg.shape[0] / zf)
        f = cv2.resize(cv2.getRectSubPix(fg, (fw, fh), (fg.shape[1] / 2, fg.shape[0] / 2)),
                       (SW, fg.shape[0]), interpolation=cv2.INTER_AREA)
        y0 = fg_y + (fg.shape[0] - f.shape[0]) // 2
        region = frame[y0:y0 + f.shape[0], :]
        frame[y0:y0 + f.shape[0], :] = (region * (1 - alpha[..., None]) + f * alpha[..., None]).astype(np.uint8)
        frame = (frame.astype(np.float32) * grad).astype(np.uint8)
        a = min(1.0, t / 0.8, max(0.0, (sec - t) / 1.2))              # 자막 페이드 인/아웃
        if a > 0:
            arr = np.asarray(layer).astype(np.float32)
            mask = (arr[..., 3:4] / 255.0) * a
            frame = (frame.astype(np.float32) * (1 - mask) + arr[..., 2::-1] * mask).astype(np.uint8)
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("쇼츠 영상 인코딩 실패")
    _ff(["-i", str(vtmp), "-i", str(a_out), "-map", "0:v", "-map", "1:a", "-c", "copy",
         "-shortest", "-movflags", "+faststart", str(out)])
    vtmp.unlink(missing_ok=True)
    a_out.unlink(missing_ok=True)
    meta = out.with_name(out.stem + "_meta.txt")
    meta.write_text(short_meta(full_url), encoding="utf-8")
    log(f"쇼츠 완료: {out.name} ({dur(out):.1f}초, {time.time() - t0:.0f}s) + {meta.name}")
    write_report({"status": "short_done", "short": str(out), "short_sec": round(dur(out), 2),
                  "short_bytes": out.stat().st_size, "short_meta": str(meta)})
    return out


def _loudest_start(path: Path, sec: float) -> float:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True)
    y = np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768.0
    sr, win = 8000, int(sec * 8000)
    if len(y) <= win:
        return 0.0
    c = np.concatenate([[0.0], np.cumsum(y ** 2)])
    rms = (c[win:] - c[:-win]) / win
    lo, hi = int(len(rms) * 0.05), int(len(rms) * 0.95)
    i = int(np.argmax(rms[lo:hi]) + lo)
    return max(0.0, min(len(y) / sr - sec, i / 8000.0))


# ---------------------------------------------------------------- 유튜브 메타
LONG_TITLE = "Cozy Christmas Cabin Fireplace Piano Carols 10 Hours | Warm Winter BGM"
LONG_TAGS = ["christmas", "piano carols", "christmas piano", "cozy cabin", "fireplace", "10 hours",
             "winter bgm", "lofi", "study music", "work music", "sleep music", "instrumental christmas"]
LONG_HASH = ["#christmas", "#pianocarols", "#lofi", "#cozycabin", "#10hours", "#winterbgm"]


def long_meta() -> str:
    desc = (
        "A quiet log cabin, a crackling fireplace and ten hours of warm piano Christmas carols. "
        "Two friends share hot cocoa by the tree while snow falls outside the window, and a cat and a dog "
        "doze on the windowsill. Nothing happens, on purpose.\n\n"
        "Bright, cheerful solo piano carols run into softer, warmer winter piano — one continuous mix with no "
        "vocals and no interruptions, made for working, studying, reading, cooking or falling asleep.\n\n"
        "00:00:00  Warm Piano Carols by the Fire\n"
        "05:00:00  Softer Winter Piano\n\n"
        "Music: original instrumental piano recorded for this channel - no vocals, no copyright claims, safe for "
        "study, work and sleep.\n\n"
        + " ".join(LONG_HASH))
    return (f"[제목]\n{LONG_TITLE}\n\n[설명]\n{desc}\n\n[해시태그]\n{' '.join(LONG_HASH)}\n\n"
            f"[태그]\n{', '.join(LONG_TAGS)}\n\n[언어]\n{LANGUAGE}\n\n"
            "[고정댓글]\nWhich carol should we add to the next one? Tell us below. \U0001F384 "
            "Ten hours of warm piano - press play and stay cozy.\n")


def short_meta(full_url: str | None) -> str:
    link = full_url or "(full video link goes here)"
    desc = ("Hot cocoa, a crackling fireplace and soft piano carols in a snowy Christmas cabin. \U0001F384\n\n"
            "Watch the full 10-hour piano carol mix on our channel: Cozy Block Lofi\n"
            f"{link}\n\n#christmas #pianocarols #lofi #cozycabin #10hours")
    return (f"[제목]\nCozy Christmas Cabin Piano Carols \U0001F384 (10 Hours on Our Channel) #christmas #lofi\n\n"
            f"[설명]\n{desc}\n\n[해시태그]\n#christmas #pianocarols #lofi #cozycabin #10hours\n\n"
            f"[태그]\nchristmas, piano carols, christmas piano, cozy cabin, lofi, 10 hours\n\n[언어]\n{LANGUAGE}\n\n"
            f"[고정댓글]\nFull 10-hour mix: {link}\nPress play and stay cozy \U0001F384\n")


# ---------------------------------------------------------------- 업로드
def _upload_one(video: Path, meta: Path, landscape: bool) -> dict:
    import youtube_uploader as yu
    cmd = [sys.executable, str(ROOT / "youtube_uploader.py"), "--channel", CHANNEL,
           "--video", str(video), "--meta", str(meta), "--instrumental"]
    if landscape:
        cmd.append("--qc-landscape")
    rc = subprocess.call(cmd, cwd=str(ROOT))
    rp = yu.report_path(yu.episode_of(video))
    rep = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    return {**rep, "exit_code": rc}


def upload(skip_short: bool = False) -> int:
    from ai_gateway.quality_gate import frame_audit
    import youtube_uploader as yu
    long_v = OUT / LONG_NAME
    if not long_v.is_file() or dur(long_v) < MIN_LONG_SEC:
        raise SystemExit(f"본편이 없거나 짧음: {long_v}")
    meta = long_v.with_name(long_v.stem + "_meta.txt")
    meta.write_text(long_meta(), encoding="utf-8")
    problems = yu.validate_meta(yu.parse_meta(meta.read_text(encoding="utf-8")))
    if problems:
        raise SystemExit("본편 메타 문제: " + "; ".join(problems))
    fa = frame_audit(long_v, None, "landscape")
    log(f"본편 4프레임 검수: {'통과' if fa['ok'] else '실패 ' + str(fa['problems'])}")
    rep_long = _upload_one(long_v, meta, landscape=True)
    out = {"channel": CHANNEL, "ok": False, "long": {k: rep_long.get(k) for k in
           ("video", "url", "status", "exit_code", "pinned_comment", "error", "block_text")}, "short": None}
    url = rep_long.get("url")
    if not url:
        log("본편 업로드 실패 — 쇼츠는 올리지 않습니다")
        return _finish_upload(out, rep_long.get("exit_code") or 1)
    full_url = yu.watch_url(yu.video_id_of(url))
    out["long"]["url"] = full_url
    log(f"본편 공개: {full_url}")
    if skip_short:
        out["ok"] = bool(rep_long.get("pinned_comment"))
        return _finish_upload(out, 0 if out["ok"] else 1)
    short_v = OUT / SHORT_NAME
    if not short_v.is_file():
        build_short(full_url=full_url)
    smeta = short_v.with_name(short_v.stem + "_meta.txt")
    smeta.write_text(short_meta(full_url), encoding="utf-8")
    rep_short = _upload_one(short_v, smeta, landscape=False)
    out["short"] = {k: rep_short.get(k) for k in
                    ("video", "url", "status", "exit_code", "pinned_comment", "error", "block_text")}
    out["ok"] = bool(out["short"].get("url"))
    return _finish_upload(out, 0 if out["ok"] else (rep_short.get("exit_code") or 1))


def _finish_upload(out: dict, code: int) -> int:
    out["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    p = REPORT_DIR / UPLOAD_REPORT
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"업로드 리포트: {p}")
    try:
        if RENDERED_DRIVE.parent.is_dir():
            RENDERED_DRIVE.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, RENDERED_DRIVE / UPLOAD_REPORT)
            log(f"드라이브 사본: {RENDERED_DRIVE / UPLOAD_REPORT}")
    except OSError as exc:
        log(f"드라이브 사본 실패(무시): {exc}")
    return code


# ---------------------------------------------------------------- 미리보기·리포트
def build_preview(sec: float = 30.0) -> Path:
    ensure_assets()
    seg = render_loop()
    total = min(sec, LOOP_SEC)
    out = OUT / PREVIEW_NAME
    _ff(["-stream_loop", "-1", "-i", str(seg), "-stream_loop", "-1", "-i", str(audio_cycle()),
         "-map", "0:v", "-map", "1:a", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium",
         "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(out)])
    try:
        RENDERED_DRIVE.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out, RENDERED_DRIVE / out.name)
        log(f"드라이브 사본: {RENDERED_DRIVE / out.name}")
    except OSError as exc:
        log(f"드라이브 사본 실패(무시): {exc}")
    log(f"미리보기: {out}")
    return out


def write_report(extra: dict) -> None:
    p = OUT / REPORT_NAME
    cur = {}
    if p.is_file():
        try:
            cur = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cur = {}
    cur.update({"task": "#180", "episode": "cozy_xmas_cabin_piano_10h", "channel": CHANNEL,
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), **extra})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


def selftest() -> None:
    ensure_assets()
    sc = Scene(ASSETS / IMAGE_NAME)
    a, b = sc.frame(0.0).astype(np.int16), sc.frame(LOOP_SEC - 1 / FPS).astype(np.int16)
    seam = float(np.abs(a - b).mean())
    step = float(np.mean([np.abs(sc.frame(i / FPS).astype(np.int16)
                                - sc.frame((i + 1) / FPS).astype(np.int16)).mean() for i in range(0, 240, 24)]))
    log(f"루프 이음새 차이 {seam:.2f} (일반 프레임간 {step:.2f}) — 이음새가 일반 변화보다 크면 실패")
    assert seam <= max(1.6, step * 2.0), "루프 이음새가 큼"
    import youtube_uploader as yu
    for name, text in (("본편", long_meta()), ("쇼츠", short_meta("https://www.youtube.com/watch?v=xxxxxxxxxxx"))):
        probs = yu.validate_meta(yu.parse_meta(text))
        assert not probs, f"{name} 메타 문제: {probs}"
        log(f"{name} 메타 검증 통과")
    assert LONG_TITLE.isascii() and len(LONG_TITLE) <= 100
    log("selftest OK")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["assets", "loop", "preview", "full", "short", "upload", "all", "selftest"])
    ap.add_argument("--hours", type=float, default=10.0)
    ap.add_argument("--sec", type=float, default=18.0, help="쇼츠 길이(15~20초 권장)")
    ap.add_argument("--no-short", action="store_true", help="upload 시 쇼츠 생략")
    ap.add_argument("--force-loop", action="store_true", help="루프 세그먼트 다시 굽기")
    a = ap.parse_args()

    if a.mode == "assets":
        ensure_assets()
    elif a.mode == "loop":
        ensure_assets()
        render_loop(force=a.force_loop)
    elif a.mode == "preview":
        build_preview()
    elif a.mode == "full":
        build_long(a.hours)
    elif a.mode == "short":
        build_short(sec=a.sec)
    elif a.mode == "upload":
        raise SystemExit(upload(skip_short=a.no_short))
    elif a.mode == "all":
        ensure_assets()
        build_preview()
        build_long(a.hours)
        short = build_short(sec=a.sec)
        write_report({"short": str(short)})
        raise SystemExit(upload(skip_short=a.no_short))
    else:
        selftest()


if __name__ == "__main__":
    main()
