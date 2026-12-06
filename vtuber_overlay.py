"""`숫자로 읽는 세상` 고정 버튜버 진행자 오버레이 (음량 연동 립싱크 + 눈 깜빡임 + 호흡 바운스).

스프라이트 4장(assets/vtuber/: mouth_closed·mouth_half·mouth_open·eyes_closed, tools/vtuber_make_sprites.py 로 생성)을
TTS wav 의 프레임별 RMS 로 전환해 영상 위에 합성한다. 파이프라인 마지막 단계에서 한 줄로 부른다:

    from vtuber_overlay import apply_overlay
    apply_overlay(final_mp4, narration_wav, out_mp4, layout="longform")   # 16:9 → 우측 하단
    apply_overlay(final_mp4, narration_wav, out_mp4, layout="shorts")     # 9:16 → 자막 위 우측 여백

CLI:
    python vtuber_overlay.py --video in.mp4 --wav narr.wav --out out.mp4 [--layout auto|longform|shorts]
    python vtuber_overlay.py --test            # rendered/vtuber_overlay_test.mp4 (10초 샘플)
"""
from __future__ import annotations

import argparse
import math
import random
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
SPRITES = ROOT / "assets" / "vtuber"
SR = 16000
STATES = ("mouth_closed", "mouth_half", "mouth_open")

# 레이아웃: h=스프라이트 높이(px), margin_r=오른쪽 여백, bottom=스프라이트 하단 y(None=화면 하단에 붙임)
# 쇼츠 자막은 하단 MarginV 330~420(→ y≈1500~1590 이상)이라 그 위 y≤1340 까지만 쓴다.
LAYOUTS = {
    "longform": {"h": 430, "margin_r": 28, "bottom": None},
    "shorts": {"h": 470, "margin_r": 16, "bottom": 1340},
}
# --vtuber-pip(기본 OFF): 우측 하단 둥근 앵커 창. d=지름, margin_r=우측 여백, bottom=창 하단 y(자막 영역 y≈1450 위), crop_top=스프라이트 상단 잘라낼 높이 비율
PIP = {"d": 360, "margin_r": 60, "bottom": 1400, "border": 5, "bg": (34, 52, 86), "ring": (255, 255, 255), "shift_y": -10}
PIP_LONGFORM = {"d": 300, "margin_r": 40, "margin_b": 40}   # 16:9 롱폼 PIP (작업 지시서 #91)
# 입 전환 임계값: 말하는 구간 RMS 의 95퍼센타일(ref) 대비 비율
TH_HALF, TH_OPEN = 0.31, 0.80   # 감도 약 80%(기존 0.25/0.65 → 입 벌림 과하지 않게)
SILENCE_REL = 0.12              # ref 의 12% 미만 = 무음·숨 고르기 → 반드시 closed
BLINK_DUR = (0.12, 0.18)        # 눈 감는 시간(초) 무작위
BOUNCE_PX = 3        # 호흡 바운스 진폭(px, 0~3)
BREATH_PERIOD = 3.0  # 초(2.5~3.5)


def overlay_in_place(video: Path, wav: Path, layout: str = "auto", pip: bool = False) -> dict:
    """파이프라인 마지막 단계용: video 를 버튜버가 입혀진 파일로 제자리 교체(임시 파일 → replace).
    pip=True 면 경제 채널 기본 둥근 앵커 PIP(작업 지시서 #91)."""
    video = Path(video)
    tmp = video.with_name(video.stem + "_vt_tmp.mp4")
    info = apply_overlay(video, wav, tmp, layout, pip=pip)
    tmp.replace(video)
    info["out"] = str(video)
    return info


def _ffmpeg() -> str:
    try:
        from stats_longform.common import ffmpeg_bin
        return ffmpeg_bin()
    except Exception:
        return shutil.which("ffmpeg") or "ffmpeg"


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-1500:])
    return r


# ── 1) 음량 → 입 모양 ─────────────────────────────────────────────
def read_mono(wav: Path) -> np.ndarray:
    """어떤 wav/mp3 든 16kHz mono float32 로 읽는다(ffmpeg)."""
    r = _run([_ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", str(wav), "-ac", "1", "-ar", str(SR),
              "-f", "f32le", "-"])
    return np.frombuffer(r.stdout, dtype=np.float32)


def frame_rms(x: np.ndarray, fps: float, n_frames: int) -> np.ndarray:
    """영상 프레임마다 그 프레임 길이(+앞뒤 약간 겹침) 구간의 RMS."""
    hop = SR / fps
    out = np.zeros(n_frames, np.float32)
    win = int(hop * 1.5)
    for i in range(n_frames):
        c = int((i + 0.5) * hop)
        seg = x[max(0, c - win // 2): c + win // 2]
        if seg.size:
            out[i] = float(np.sqrt(np.mean(seg * seg)))
    return out


def mouth_states(rms: np.ndarray, th_half=TH_HALF, th_open=TH_OPEN, min_hold: int = 2) -> np.ndarray:
    """0=닫음 1=반 2=크게. 기준(ref)=발화 프레임 RMS 95퍼센타일, 히스테리시스 + 최소 유지 프레임으로 떨림 방지."""
    n = len(rms)
    if n == 0:
        return np.zeros(0, np.int8)
    floor = max(float(np.percentile(rms, 20)) * 1.5, 1e-4)
    voiced = rms[rms > floor]
    ref = float(np.percentile(voiced, 95)) if voiced.size else 1.0
    r = rms / max(ref, 1e-6)
    st = np.zeros(n, np.int8)
    cur = 0
    for i in range(n):
        v = r[i]
        if rms[i] <= floor or v < SILENCE_REL:
            tgt = 0
        elif v >= th_open or (cur == 2 and v >= th_open * 0.78):
            tgt = 2
        elif v >= th_half or (cur >= 1 and v >= th_half * 0.7):
            tgt = 1
        else:
            tgt = 0
        cur = tgt
        st[i] = cur
    # 최소 유지: 1프레임짜리 깜빡임 제거(앞 상태에 합침)
    i = 0
    while i < n:
        j = i
        while j < n and st[j] == st[i]:
            j += 1
        if j - i < min_hold and i > 0:
            st[i:j] = st[i - 1]
        i = j
    return st


def blink_frames(n_frames: int, fps: float, seed: int = 7) -> np.ndarray:
    """3~5초 무작위 간격마다 0.12~0.18초 눈 감기 (불리언 배열)."""
    rng = random.Random(seed)
    b = np.zeros(n_frames, bool)
    t = rng.uniform(1.2, 2.5)
    while t * fps < n_frames:
        s = int(t * fps)
        dur = max(1, round(rng.uniform(*BLINK_DUR) * fps))
        b[s: s + dur] = True
        t += rng.uniform(3.0, 5.0)
    return b


def bounce_px(n_frames: int, fps: float) -> np.ndarray:
    """호흡 바운스: 0~BOUNCE_PX 정수 px(위로 올라간 만큼). 사인 파형."""
    t = np.arange(n_frames) / fps
    return np.round((np.sin(2 * math.pi * t / BREATH_PERIOD) * 0.5 + 0.5) * BOUNCE_PX).astype(np.int8)


# ── 2) 스프라이트 ────────────────────────────────────────────────
def load_sprites(h: int) -> dict[str, Image.Image]:
    out = {}
    for k in (*STATES, "eyes_closed"):
        p = SPRITES / f"{k}.png"
        if not p.exists():
            raise FileNotFoundError(f"{p} 없음 — python tools/vtuber_make_sprites.py 로 먼저 만드세요")
        im = Image.open(p).convert("RGBA")
        w = round(im.width * h / im.height)
        out[k] = im.resize((w, h), Image.LANCZOS)
    # 말하는 중에도 깜빡이도록: 눈 감은 시트와 입 닫은 시트의 차이 영역(=눈)만 입 모양 시트에 덧붙인 블링크 변형
    base, eyes = out["mouth_closed"], out["eyes_closed"]
    diff = np.abs(np.asarray(base, np.int16) - np.asarray(eyes, np.int16)).sum(axis=2) > 30
    ys, xs = np.nonzero(diff)
    if ys.size:
        box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
        for k in STATES:
            v = out[k].copy()
            v.paste(eyes.crop(box), box[:2])
            out["blink_" + k] = v
    else:
        for k in STATES:
            out["blink_" + k] = out[k]
    return out


def _canvas_bytes(sp: Image.Image, pad: int) -> dict[int, bytes]:
    """스프라이트를 (w, h+2*pad) 투명 캔버스에 dy=0..BOUNCE_PX 만큼 위로 올려 놓은 raw RGBA 바이트."""
    res = {}
    for dy in range(BOUNCE_PX + 1):
        c = Image.new("RGBA", (sp.width, sp.height + 2 * pad), (0, 0, 0, 0))
        c.paste(sp, (0, pad + BOUNCE_PX - dy))
        res[dy] = c.tobytes()
    return res


def _pip_bytes(sp_full: Image.Image, d: int | None = None) -> dict[int, bytes]:
    """원본 스프라이트를 폭=지름으로 줄여 상반신(머리~스카프)이 원 안에 오도록 앉히고, 원형 마스크+얇은 테두리를 씌운 raw RGBA(dy=0..BOUNCE_PX)."""
    from PIL import ImageDraw
    d, bw = d or PIP["d"], PIP["border"]
    sc = d / sp_full.width
    sp = sp_full.resize((d, round(sp_full.height * sc)), Image.LANCZOS)
    mask = Image.new("L", (d * 4, d * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d * 4 - 1, d * 4 - 1), fill=255)
    mask = mask.resize((d, d), Image.LANCZOS)
    res = {}
    for dy in range(BOUNCE_PX + 1):
        c = Image.new("RGBA", (d, d), PIP["bg"] + (255,))
        c.alpha_composite(sp, (0, PIP["shift_y"] + BOUNCE_PX - dy))
        ring = Image.new("RGBA", (d * 4, d * 4), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse((0, 0, d * 4 - 1, d * 4 - 1), outline=PIP["ring"] + (255,), width=bw * 4)
        c.alpha_composite(ring.resize((d, d), Image.LANCZOS))
        c.putalpha(mask)
        res[dy] = c.tobytes()
    return res


def probe_video(p: Path) -> dict:
    import json
    ffprobe = str(Path(_ffmpeg()).with_name("ffprobe.exe")) if Path(_ffmpeg()).with_name("ffprobe.exe").exists() \
        else (shutil.which("ffprobe") or "ffprobe")
    r = _run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
              "stream=width,height,r_frame_rate,nb_frames:format=duration", "-of", "json", str(p)])
    j = json.loads(r.stdout)
    s = j["streams"][0]
    a, b = s["r_frame_rate"].split("/")
    return {"w": int(s["width"]), "h": int(s["height"]), "fps": float(a) / float(b), "dur": float(j["format"]["duration"])}


# ── 3) 합성 ──────────────────────────────────────────────────────
def apply_overlay(video: Path, wav: Path, out: Path, layout: str = "auto", fps: float | None = None,
                  start: float = 0.0, pip: bool = False) -> dict:
    """video 위에 버튜버를 입혀 out 으로 저장(오디오는 video 의 것을 그대로 복사). 반환: 요약 dict."""
    video, wav, out = Path(video), Path(wav), Path(out)
    info = probe_video(video)
    W, H, fps = info["w"], info["h"], fps or info["fps"]
    if layout == "auto":
        layout = "shorts" if H > W else "longform"
    cfg = LAYOUTS[layout]
    n = int(math.ceil(info["dur"] * fps))

    x = read_mono(wav)
    if start:
        x = np.concatenate([np.zeros(int(start * SR), np.float32), x])
    rms = frame_rms(x, fps, n)
    st = mouth_states(rms)
    bl = blink_frames(n, fps)
    bo = bounce_px(n, fps)

    if pip:
        full = load_sprites(690)           # 원본 높이 그대로(480x690)
        if layout == "longform":           # 16:9 → 지름 300, 우측 하단 모서리 여백 40
            cw = ch = PIP_LONGFORM["d"]
            ox, oy = W - cw - PIP_LONGFORM["margin_r"], H - ch - PIP_LONGFORM["margin_b"]
        else:
            cw = ch = PIP["d"]
            ox, oy = W - cw - PIP["margin_r"], PIP["bottom"] - ch
        cache = {k: _pip_bytes(v, cw) for k, v in full.items()}
    else:
        sp = load_sprites(cfg["h"])
        pad = BOUNCE_PX
        cache = {k: _canvas_bytes(v, pad) for k, v in sp.items()}
        cw, ch = sp["mouth_closed"].size[0], sp["mouth_closed"].size[1] + 2 * pad
        ox = W - cw - cfg["margin_r"]
        bottom = cfg["bottom"] if cfg["bottom"] is not None else H
        oy = bottom - cfg["h"] - pad                   # 스프라이트 몸통 하단이 bottom 에 닿는다(바운스 시 위로만 이동)

    cmd = [_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(video),
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{cw}x{ch}", "-r", f"{fps:.6f}", "-i", "-",
           "-filter_complex", f"[0:v][1:v]overlay={ox}:{oy}:format=auto:shortest=1[v]",
           "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "copy", "-movflags", "+faststart", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(n):
            key = ("blink_" if bl[i] else "") + STATES[st[i]]
            p.stdin.write(cache[key][int(bo[i])])
        p.stdin.close()
        err = p.stderr.read().decode("utf-8", "replace")
        if p.wait():
            raise RuntimeError(err[-1500:])
    except BrokenPipeError:
        raise RuntimeError(p.stderr.read().decode("utf-8", "replace")[-1500:])
    return {"layout": layout, "pip": pip, "frames": n, "fps": fps, "pos": [ox, oy], "sprite": [cw, ch],
            "mouth_open_pct": round(float((st == 2).mean() * 100), 1), "mouth_half_pct": round(float((st == 1).mean() * 100), 1),
            "blinks": int(((bl[1:] & ~bl[:-1])).sum() + int(bl[0])), "out": str(out)}


# ── 4) 시험 클립 ─────────────────────────────────────────────────
def make_test(out: Path, layout: str = "longform", wav: Path | None = None, seconds: float = 10.0) -> dict:
    """10초 시험: 단색 배경 + 자막 자리 표시 + 합성 음성(또는 지정 wav). 16:9 / 9:16 모두 가능."""
    W, H = (1920, 1080) if layout == "longform" else (1080, 1920)
    work = ROOT / "work" / "vtuber_test"
    work.mkdir(parents=True, exist_ok=True)
    if wav is None:
        wav = work / "test_voice.wav"
        _make_test_voice(wav, seconds)
    bg = work / f"bg_{layout}.mp4"
    sub_y = H - 120 if layout == "longform" else H - 420
    sub_h = 80
    sub_w = 960 if layout == "longform" else 900
    draw = (f"drawbox=x={(W - sub_w) // 2}:y={sub_y - sub_h}:w={sub_w}:h={sub_h}:color=white@0.85:t=fill")
    _run([_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
          f"color=c=0x1b2a41:s={W}x{H}:r=30:d={seconds}", "-i", str(wav), "-vf", draw + ",format=yuv420p",
          "-t", str(seconds), "-c:v", "libx264", "-c:a", "aac", "-shortest", str(bg)])
    out.parent.mkdir(parents=True, exist_ok=True)
    return apply_overlay(bg, wav, out, layout=layout)


def _make_test_voice(path: Path, seconds: float) -> None:
    """말소리 비슷한 진폭 변조 음(음절 리듬 + 문장 사이 쉼). edge-tts 가 있으면 실제 음성 사용."""
    import wave
    try:
        import asyncio, edge_tts  # type: ignore
        txt = "숫자로 읽는 세상입니다. 오늘은 우리나라 가계의 자산 격차를 쉽게 알려드릴게요. 끝까지 보시면 도움이 됩니다."
        mp3 = path.with_suffix(".mp3")
        asyncio.run(edge_tts.Communicate(txt, "ko-KR-SunHiNeural").save(str(mp3)))
        x = read_mono(mp3)
    except Exception:
        t = np.arange(int(seconds * SR)) / SR
        rng = np.random.default_rng(3)
        syl = np.abs(np.sin(2 * np.pi * 4.2 * t + rng.uniform(0, 6))) ** 1.5
        gate = (np.sin(2 * np.pi * t / 3.3) > -0.35).astype(np.float32)
        x = (np.sin(2 * np.pi * 180 * t) + .5 * np.sin(2 * np.pi * 360 * t)).astype(np.float32) * syl * gate * 0.35
    n = int(seconds * SR)
    x = np.pad(x, (0, max(0, n - len(x))))[:n]
    pk = float(np.abs(x).max()) or 1.0
    pcm = (x / pk * 0.8 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video"); ap.add_argument("--wav"); ap.add_argument("--out")
    ap.add_argument("--layout", default="auto", choices=["auto", "longform", "shorts"])
    ap.add_argument("--start", type=float, default=0.0, help="wav 가 영상보다 늦게 시작하면 초 단위 오프셋")
    ap.add_argument("--vtuber-pip", action="store_true", help="우측 하단 둥근 앵커 창(PIP, 지름 360) 모드 (기본 OFF)")
    ap.add_argument("--test", action="store_true", help="10초 시험 클립 → rendered/vtuber_overlay_test.mp4")
    ap.add_argument("--test-layout", default="longform", choices=["longform", "shorts"])
    a = ap.parse_args(argv)
    if a.test:
        out = Path(a.out) if a.out else ROOT / "rendered" / "vtuber_overlay_test.mp4"
        print(make_test(out, a.test_layout, Path(a.wav) if a.wav else None))
        return 0
    if not (a.video and a.wav and a.out):
        ap.error("--video --wav --out 이 필요합니다 (또는 --test)")
    print(apply_overlay(Path(a.video), Path(a.wav), Path(a.out), a.layout, start=a.start, pip=a.vtuber_pip))
    return 0


if __name__ == "__main__":
    sys.exit(main())
