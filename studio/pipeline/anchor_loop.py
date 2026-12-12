"""작업 지시서 #185 — 실사 뉴스 앵커 5초 아이들 루프(말하지 않음) + 쇼츠 오프닝/우하단 PIP.

  python -m studio.pipeline.anchor_loop --make-loop --src assets/anchor/anchor_real_desk_9x16.png --out rendered/anchor_real_desk_loop_5s.mp4
  python -m studio.pipeline.anchor_loop --preview --loop <mp4> --out rendered/anchor_185_preview.mp4
  python -m studio.pipeline.anchor_loop --metrics <mp4>
  (--make-loop 에 --i2v 를 더하면 ComfyUI I2V 를 먼저 시도하고, 안 되면 PIL 루프)

루프는 PIL 서브픽셀 아핀이다. zoompan 은 크롭 좌표가 정수라 계단이 생기고, 역재생 핑퐁은 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib import request

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from stats_longform.common import PAL, font  # noqa: E402
from studio.pipeline.ffmpeg import ensure_tools, probe_duration, probe_has_audio, probe_video  # noqa: E402

W, H, FPS = 1080, 1920, 30
MAX_OPENING_SEC = 4.0          # STANDARDS.md §7 (한 화면 정지 4.0초 초과 FAIL)
CHANNEL = "숫자로 읽는 세상"
DEFAULT_SRC = ROOT / "assets" / "anchor" / "anchor_real_desk_9x16.png"
DEFAULT_LOOP = ROOT / "rendered" / "anchor_real_desk_loop_5s.mp4"
SERIOUS_SRC = ROOT / "assets" / "anchor" / "anchor_real_desk_serious_9x16.png"
SERIOUS_LOOP = ROOT / "rendered" / "anchor_real_desk_serious_loop_5s.mp4"


def loop_for(mood: str = "default") -> tuple[Path, Path]:
    """표정 → (원본 이미지, 루프 mp4). serious 만 진지, 나머지는 기본(미소)."""
    return (SERIOUS_SRC, SERIOUS_LOOP) if mood == "serious" else (DEFAULT_SRC, DEFAULT_LOOP)


I2V_PROMPT = ("photorealistic Korean female news anchor in navy blazer seated at a glass studio desk, hands folded on papers, "
              "subtle natural blink, gentle breathing, faint warm smile, lips closed and still (not speaking), static camera, "
              "no head turn, no zoom, soft broadcast studio lighting, consistent appearance")
_PAD = 8                       # 흔들림이 화면 밖을 비추지 않게 가장자리 복제 여백


def _log(m: str) -> None:
    print(f"[anchor] {m}", flush=True)


def _ff(args: list) -> None:
    ensure_tools()
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(f"ffmpeg 실패: {r.stderr[-1500:]}")


def _encoder(size, fps, out: Path, crf=17, preset="slow") -> subprocess.Popen:
    ensure_tools()
    out.parent.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", preset,
         "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)


def _close(proc: subprocess.Popen) -> None:
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg 인코딩 실패")


def _frames(path, vf: str, size, pix_fmt="rgb24"):
    """영상을 raw 프레임(numpy)으로 하나씩 읽는다."""
    ensure_tools()
    ch = 1 if pix_fmt == "gray" else 3
    n = size[0] * size[1] * ch
    pr = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-vf", vf,
                           "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"], stdout=subprocess.PIPE)
    try:
        while True:
            buf = pr.stdout.read(n)
            if len(buf) < n:
                break
            yield np.frombuffer(buf, np.uint8).reshape((size[1], size[0]) + ((ch,) if ch > 1 else ()))
    finally:
        pr.stdout.close()
        pr.wait()


def _info(path) -> tuple[int, int, float]:
    v = probe_video(path)
    num, den = v["r_frame_rate"].split("/")
    return v["width"], v["height"], (float(num) / float(den) if float(den) else FPS)


# ---------------------------------------------------------------- 루프
def loop_metrics(path) -> dict:
    v = probe_video(path)
    size = (v["width"], v["height"])
    first = prev = None
    diffs = []
    frames = 0
    for fr in _frames(path, "null", size, "gray"):
        cur = fr.astype(np.int16)
        if prev is None:
            first = cur
        else:
            diffs.append(float(np.abs(cur - prev).mean()))
        prev = cur
        frames += 1
    if not frames:
        raise RuntimeError(f"프레임을 읽지 못함: {path}")
    return {"frames": frames,
            "consec_mean": round(float(np.mean(diffs)), 4) if diffs else 0.0,
            "consec_max": round(float(np.max(diffs)), 4) if diffs else 0.0,
            "dups": sum(1 for d in diffs if d < 0.005),
            "seam": round(float(np.abs(first - prev).mean()), 4)}


def make_loop(src, out, *, seconds: float = 5.0, fps: int = FPS, size=(W, H), z_amp: float = 0.011,
              sway=(0.0016, 0.0010)) -> dict:
    src, out = Path(src), Path(out)
    w, h = size
    base = Image.open(src).convert("RGB").resize((w, h), Image.LANCZOS)
    base = base.transform((w, h), Image.AFFINE, (1, 0, 0, 0, 1, 0), resample=Image.BICUBIC)
    base = Image.fromarray(np.pad(np.asarray(base), ((_PAD, _PAD), (_PAD, _PAD), (0, 0)), mode="edge"))
    n = int(round(seconds * fps))
    cx, cy = w / 2, h / 2
    enc = _encoder((w, h), fps, out)
    for i in range(n):
        ph = 2 * math.pi * i / n
        z = 1 + z_amp * (0.5 - 0.5 * math.cos(ph))
        dx = sway[0] * math.sin(ph) * w
        dy = sway[1] * math.sin(2 * ph) * h
        coef = (1 / z, 0, cx - cx / z + dx + _PAD, 0, 1 / z, cy - cy / z + dy + _PAD)
        enc.stdin.write(base.transform((w, h), Image.AFFINE, coef, resample=Image.BICUBIC).tobytes())
    _close(enc)
    m = loop_metrics(out)
    return {"out": str(out), "frames": m["frames"], "seconds": seconds, "fps": fps, "size": [w, h],
            "motion": {"z_amp": z_amp, "sway": list(sway), "consec_mean": m["consec_mean"],
                       "consec_max": m["consec_max"], "dups": m["dups"]},
            "seam": m["seam"], "source": "pil"}


def try_i2v(src, out, *, timeout: int = 900, server: str = "127.0.0.1:8188") -> dict | None:
    """ComfyUI 가 떠 있을 때만 I2V 루프. 실패·타임아웃이면 None(예외 없음)."""
    try:
        with request.urlopen(f"http://{server}/system_stats", timeout=1.8) as r:
            r.read()
    except Exception as e:  # noqa: BLE001
        _log(f"ComfyUI 프로브 실패({server}) → PIL 폴백: {e}")
        return None
    out = Path(out)
    try:
        with tempfile.TemporaryDirectory() as td:
            raw = Path(td) / "i2v.mp4"
            r = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "comfy_i2v.py"), "--image", str(Path(src).resolve()),
                 "--prompt", I2V_PROMPT, "--workflow", str(ROOT / "tools" / "ltxv_i2v_api.json"), "--length", "121",
                 "--width", "576", "--height", "1024", "--strength", "1.0", "--server", server,
                 "--timeout", str(timeout), "--out", str(raw)],
                cwd=ROOT, timeout=timeout, capture_output=True, text=True, encoding="utf-8", errors="replace")
            got = next((p for p in Path(td).glob("i2v.*")), None)
            if r.returncode or got is None:
                _log(f"경고: I2V 실패(code {r.returncode}): {(r.stderr or r.stdout)[-400:]}")
                return None
            out.parent.mkdir(parents=True, exist_ok=True)
            head = f"fps={FPS},scale={W}:{H}:flags=lanczos,setsar=1,format=yuv420p"
            # 마지막 0.5초를 첫 프레임으로 크로스페이드해 이음매를 없앤다(길이 5초 유지)
            _ff(["-i", got, "-filter_complex",
                 f"[0:v]{head},split[a][b];[a]trim=duration=5,setpts=PTS-STARTPTS[m];"
                 f"[b]trim=end_frame=1,loop=loop={FPS // 2}:size=1,setpts=N/{FPS}/TB,fps={FPS}[f];"
                 f"[m][f]xfade=transition=fade:duration=0.5:offset=4.5[v]",
                 "-map", "[v]", "-t", "5", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                 "-pix_fmt", "yuv420p", out])
        return {"out": str(out), **loop_metrics(out), "source": "i2v"}
    except Exception as e:  # noqa: BLE001
        _log(f"경고: I2V 실패: {e}")
        return None


# ---------------------------------------------------------------- 레이어
def opening_layer(hook_text: str | None, sub_text: str | None, chip: str | None = None) -> Image.Image:
    """오프닝 위에 얹는 1080x1920 RGBA: 상단 6% 그라디언트·채널 태그 + 하단 뉴스 로어서드."""
    a = np.zeros((H, W, 4), np.uint8)
    gh = int(H * 0.06)
    a[:gh, :, 3] = np.linspace(150, 0, gh).astype(np.uint8)[:, None]
    im = Image.fromarray(a, "RGBA")
    d = ImageDraw.Draw(im)
    d.rectangle((60, 92, 68, 132), fill=(*PAL["gold"], 255))
    d.text((84, 112), CHANNEL, font=font(38, "bold"), fill=(*PAL["gold"], 255), anchor="lm",
           stroke_width=2, stroke_fill=(0, 0, 0, 255))
    if not hook_text:
        return im
    d.rectangle((40, 1382, 1040, 1704), fill=(*PAL["navy"], 232))
    d.rectangle((40, 1382, 56, 1704), fill=(*PAL["gold"], 255))
    size = 78
    while size > 30 and font(size, "bold").getlength(hook_text) > 900:
        size -= 4
    d.text((92, 1525), hook_text, font=font(size, "bold"), fill=(255, 255, 255, 255), anchor="lm")
    if sub_text:
        d.text((92, 1630), sub_text, font=font(40, "bold"), fill=(*PAL["gold2"], 255), anchor="lm")
    if chip:
        f = font(34, "bold")
        tw = d.textlength(chip, font=f)
        d.rounded_rectangle((1010 - tw - 44, 1402, 1010, 1458), radius=28, fill=(*PAL["gold"], 255))
        d.text((1010 - 22 - tw, 1430), chip, font=f, fill=(*PAL["ink"], 255), anchor="lm")
    return im


def _default_crop(w: int, h: int) -> tuple[int, int, int]:
    side = int(round(0.56 * w))
    return (w - side) // 2, int(round(0.10 * h)), side


def pip_sprite(face: Image.Image, d: int) -> Image.Image:
    """정사각 얼굴 크롭 → 원형 d x d + 4px 흰 링."""
    s = 4
    im = face.resize((d, d), Image.LANCZOS).convert("RGBA")
    ring = Image.new("RGBA", (d * s, d * s), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((0, 0, d * s - 1, d * s - 1), outline=(255, 255, 255, 255), width=4 * s)
    im.alpha_composite(ring.resize((d, d), Image.LANCZOS))
    mask = Image.new("L", (d * s, d * s), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d * s - 1, d * s - 1), fill=255)
    im.putalpha(mask.resize((d, d), Image.LANCZOS))
    return im


def _pip_sprites(loop, d: int, crop, fps: float) -> list[Image.Image]:
    v = probe_video(loop)
    x, y, side = crop or _default_crop(v["width"], v["height"])
    vf = f"fps={fps:.6f},format=rgb24,crop={side}:{side}:{x}:{y}"      # yuv 에서 자르면 홀수 크기가 짝수로 깎여 프레임이 밀린다
    out = [pip_sprite(Image.fromarray(fr), d) for fr in _frames(loop, vf, (side, side))]
    if not out:
        raise RuntimeError(f"루프에서 프레임을 읽지 못함: {loop}")
    return out


# ---------------------------------------------------------------- 합성
def prepend_opening(video, loop, out, *, opening_seconds: float = 3.6, hook_text: str | None = None,
                    sub_text: str | None = None, audio_delay: bool = True) -> dict:
    """루프 앞 opening_seconds 를 video 앞에 붙이고 원본 오디오를 그만큼 늦춘다. out 은 video 와 같아도 된다."""
    if not 0 < opening_seconds <= MAX_OPENING_SEC:
        raise ValueError(f"opening_seconds 는 0 초과 {MAX_OPENING_SEC} 이하: {opening_seconds}")
    video, loop, out = Path(video), Path(loop), Path(out)
    if probe_duration(loop) + 0.05 < opening_seconds:
        raise ValueError(f"루프가 오프닝보다 짧음: {loop}")
    w, h, fps = _info(video)
    frames = int(round(opening_seconds * fps))
    sec = frames / fps
    total = probe_duration(video) + sec
    audio = probe_has_audio(video)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        layer = Path(td) / "layer.png"
        opening_layer(hook_text, sub_text).resize((w, h), Image.LANCZOS).save(layer)
        tail = f"fps={fps:.6f},setsar=1,format=yuv420p"
        fc = (f"[1:v]fps={fps:.6f},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
              f"trim=end_frame={frames},setpts=PTS-STARTPTS[l];[l][2:v]overlay=0:0,{tail}[o];"
              f"[0:v]{tail}[m];[o][m]concat=n=2:v=1:a=0[v]")
        maps = ["-map", "[v]"]
        if audio:
            delay = f"adelay={int(round(sec * 1000))}:all=1," if audio_delay else ""
            # ffmpeg 9.1: 모노 + 앞 무음 + -b:a 192k 조합은 인코딩이 멈춘다 → 스테레오로 맞춘다
            fc += f";[0:a]aformat=channel_layouts=stereo,{delay}apad=whole_dur={total:.3f}[a]"
            maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
        tmp = Path(td) / "out.mp4"
        _ff(["-i", video, "-i", loop, "-i", layer, "-filter_complex", fc, *maps, "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-pix_fmt", "yuv420p", "-t", f"{total:.3f}", "-movflags", "+faststart", tmp])
        tmp.replace(out)
    return {"out": str(out), "opening_seconds": sec, "duration": round(probe_duration(out), 3),
            "audio_offset": sec if audio and audio_delay else 0.0}


def visible_windows(start: float, end: float, hide=None) -> list[tuple[float, float]]:
    """[start,end) 에서 hide 구간들을 뺀 나머지 구간 목록. PIP 를 잠깐 가리는 데 쓴다(#243)."""
    wins = [(max(0.0, float(start)), float(end))]
    for span in hide or ():
        a, b = (float(span[0]), float(span[1]))
        nxt = []
        for s, e in wins:
            if b <= s or a >= e:
                nxt.append((s, e))
                continue
            if a > s:
                nxt.append((s, a))
            if b < e:
                nxt.append((b, e))
        wins = nxt
    return [(s, e) for s, e in wins if e - s > 0.05]


def compose_pip(video, loop, out, *, start: float = 0.0, end: float | None = None, d: int = 340,
                margin_r: int = 60, bottom: int = 1400, crop=None, hide=None) -> dict:
    """video 우하단에 루프의 얼굴 원형 PIP 를 얹는다. crop=(x, y, 한 변) 은 루프 픽셀. 오디오는 그대로 복사.

    hide=[(s,e), …] 는 PIP 를 잠깐 숨기는 구간이다(예: 3초 그래프 컷이 숫자를 가리면 안 될 때, #243).
    """
    video, loop, out = Path(video), Path(loop), Path(out)
    w, _, fps = _info(video)
    dur = probe_duration(video)
    end = dur if end is None else end
    ox, oy = w - d - margin_r, bottom - d
    sprites = [s.tobytes() for s in _pip_sprites(loop, d, crop, fps)]
    wins = visible_windows(start, end, hide)
    enable = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in wins) if wins else "0"
    out.parent.mkdir(parents=True, exist_ok=True)
    ensure_tools()
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td) / "out.mp4"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(video),
               "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{d}x{d}", "-r", f"{fps:.6f}", "-i", "-",
               "-filter_complex",
               f"[0:v][1:v]overlay={ox}:{oy}:format=auto:shortest=1:enable='{enable}'[v]",
               "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(tmp)]
        pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        try:
            for i in range(int(math.ceil(dur * fps))):
                pr.stdin.write(sprites[i % len(sprites)])
            pr.stdin.close()
        except (BrokenPipeError, OSError):
            pass                                   # 본 영상이 끝나면 ffmpeg 가 먼저 닫는다
        if pr.wait():
            raise RuntimeError("PIP 합성 실패")
        tmp.replace(out)
    return {"out": str(out), "pos": [ox, oy], "d": d, "start": start, "end": round(end, 3),
            "crop": list(crop) if crop else None, "windows": [[round(s, 3), round(e, 3)] for s, e in wins]}


# ---------------------------------------------------------------- 프리뷰
def make_preview(loop, out, *, seconds: float = 12.0) -> dict:
    """TTS·GPU 없이 도는 무음 프리뷰: 3.6초 오프닝 + 카드·자막·PIP 본문."""
    from stats_longform import shorts_02 as s2
    loop, out = Path(loop), Path(out)
    opening, d = 3.6, 340
    n, n_open = int(round(seconds * FPS)), int(round(opening * FPS))
    layer = opening_layer(" ".join(s2.HOOK), f"{CHANNEL} · 실사 앵커 루프 테스트", chip="5초 루프")
    t = np.linspace(0, 1, H)[:, None, None]
    grad = np.array(PAL["navy"], np.float32) * (1 - t) + np.array(PAL["navy2"], np.float32) * t
    bg = Image.fromarray(np.repeat(grad, W, axis=1).astype(np.uint8)).convert("RGBA")
    card = ("체크 2", "3.75~4.00%", "현재 정책금리 목표 범위")
    subs = s2.chunk_subs([{"text": "둘. 지금 금리는 3.75퍼센트에서 4.00퍼센트예요.", "start": opening, "end": seconds - 0.15}])
    sprites = _pip_sprites(loop, d, None, FPS)
    pos = (W - d - 60, 1400 - d)
    enc = _encoder((W, H), FPS, out, crf=18, preset="medium")
    full = _frames(loop, f"fps={FPS},scale={W}:{H},trim=end_frame={n_open}", (W, H))
    for i in range(n):
        T = i / FPS
        if i < n_open:
            fr = Image.fromarray(next(full)).convert("RGBA")
            fr.alpha_composite(layer)
        else:
            fr = bg.copy()
            fr.alpha_composite(s2.top_layer(min((T - opening) / 1.2, 1.0)))
            fr.alpha_composite(s2.card_layer(card, T - opening + 0.05))
            for ln, s, e in subs:
                if s <= T < e:
                    fr.alpha_composite(s2.sub_layer(ln))
                    break
            fr.alpha_composite(sprites[i % len(sprites)], pos)
        enc.stdin.write(np.asarray(fr.convert("RGB")).tobytes())
    full.close()
    _close(enc)
    return {"out": str(out), "seconds": seconds, "opening_seconds": opening, "pip": {"pos": list(pos), "d": d},
            "subs": [ln for ln, _, _ in subs]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="실사 앵커 아이들 루프 (#185)")
    ap.add_argument("--make-loop", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--i2v", action="store_true", help="ComfyUI I2V 를 먼저 시도(실패하면 PIL 루프)")
    ap.add_argument("--metrics", metavar="MP4")
    ap.add_argument("--src", default=str(DEFAULT_SRC))
    ap.add_argument("--loop", default=str(DEFAULT_LOOP))
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.metrics:
        res = loop_metrics(a.metrics)
    elif a.preview:
        res = make_preview(a.loop, a.out or ROOT / "rendered" / "anchor_185_preview.mp4")
    elif a.make_loop or a.i2v:
        out = a.out or DEFAULT_LOOP
        res = (try_i2v(a.src, out) if a.i2v else None) or make_loop(a.src, out)
    else:
        ap.print_help()
        return 2
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
