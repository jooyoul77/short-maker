"""통계 롱폼 렌더러 — FLUX 배경 + 차트 애니메이션 + TTS 내레이션 + 넷플릭스식 자막 + 잔잔한 BGM → 1920×1080 30fps MP4

단계 (각 단계 결과는 output/stats_longform/<ep>/ 에 캐시, 다시 돌리면 바뀐 것만 다시 만든다)
  bg      FLUX.1 schnell(ComfyUI) 배경 8~10장 (1920×1088 → 1080 크롭). ComfyUI 가 꺼져 있으면 네이비 그라데이션 대체 + 경고
  tts     장면(beat)별 edge-tts 내레이션 (문장 경계 시각도 받아 자막 타이밍에 쓴다)
  plan    타임라인: 챕터 카드 → 장면들 → 엔딩 카드. 장면 길이 = 말 + 여백 (차트 장면은 최소 6초)
  video   장면별 프레임(PIL) → h264_nvenc(없으면 libx264) 조각 영상, 여러 프로세스 병렬
  audio   내레이션 트랙 + 로파이 BGM(cozy_lofi 합성기, 드럼 없음) 사이드체인 더킹 → -14 LUFS
  mux     조각 concat(-c copy) + 오디오 → final.mp4, 자막 .srt, 설명란(챕터 타임스탬프) .txt
  thumb   유튜브 썸네일 1280×720 png
  publish shorts-queue/rendered/<ep>.mp4 · <prefix>_thumb.png (+ .srt, 설명란 txt)
  shorts  본편 유입용 9:16 쇼츠 30~45초 (shorts_render.py) → rendered/<prefix>_shorts.mp4 · _shorts_meta.txt

  python stats_longform/longform_render.py --ep stats_01_wealth_gap                # 전체
  python stats_longform/longform_render.py --ep stats_01_wealth_gap --stages bg    # 배경만
  python stats_longform/longform_render.py --ep stats_01_wealth_gap --chapters intro,c1   # 일부 챕터만 (파일럿 확인용)
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
import wave
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (FPS, H, PAL, ROOT, W, ffmpeg_bin, find_queue, font, load_episode, load_script,  # noqa: E402
                    nchars, tts_text, work_dir)

VOICE = "ko-KR-InJoonNeural"
RATE = "+8%"
SR = 48000
LEAD = 0.25            # 장면 시작 → 말 시작
PAD = 0.55             # 말 끝 → 다음 장면
MIN_DUR = {"chart": 6.5, "stat": 4.5, "bg": 3.0}
CARD_SEC = 4.0
END_SEC = 8.0
SUB_SIZE = 54
SUB_Y = 968            # 자막 한 줄 중심 (화면 아래 10%)
SUB_LINE = 16          # 넷플릭스: 한 줄 16자 이내
BGM_GAIN = 0.20        # 로파이(-16 LUFS) → 약 -30 LUFS 바닥, 말할 때 사이드체인으로 더 내려간다
WORKERS = max(2, min(6, (os.cpu_count() or 4) - 2))


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(args: list[str], **kw) -> None:
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if p.returncode != 0:
        raise RuntimeError(f"명령 실패 ({args[0]}):\n{p.stderr[-1500:]}")


def probe(path: Path, entries: str = "format=duration") -> str:
    ffprobe = ffmpeg_bin("ffprobe")
    return subprocess.run([ffprobe, "-v", "error", "-show_entries", entries, "-of", "default=nw=1:nk=1", str(path)],
                          capture_output=True, text=True).stdout.strip()


def has_nvenc() -> bool:
    try:
        p = subprocess.run([ffmpeg_bin(), "-hide_banner", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.1",
                            "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=30)
        return p.returncode == 0
    except Exception:
        return False


# ===================================================================== 1) 배경 (FLUX)
def stage_bg(ep: dict, wd: Path) -> dict[str, Path]:
    d = wd / "bg"
    d.mkdir(exist_ok=True)
    out: dict[str, Path] = {}
    todo = [b for b in ep["backgrounds"] if not (d / f"{b['id']}.png").exists()]
    comfy_ok = False
    if todo:
        try:
            from studio.pipeline import image as img
            img.http_json("/system_stats", timeout=5)
            comfy_ok = img.WORKFLOW.exists()
        except Exception:
            comfy_ok = False
        if not comfy_ok:
            log("[bg] 경고: ComfyUI(8188) 또는 FLUX 워크플로가 없어 네이비 그라데이션 배경으로 대체합니다.")
    for b in ep["backgrounds"]:
        p = d / f"{b['id']}.png"
        if not p.exists():
            t0 = time.time()
            if comfy_ok:
                flux_generate(b["prompt"], b["seed"], p)
                log(f"[bg] {b['id']} FLUX {time.time() - t0:.0f}s")
            else:
                fallback_bg(b["seed"]).save(p)
        out[b["id"]] = p
    if todo and comfy_ok:
        try:
            from studio.pipeline import image as img
            img.free_models()
        except Exception:
            pass
    return out


def flux_generate(prompt: str, seed: int, out: Path) -> None:
    import urllib.parse
    import urllib.request
    from studio.pipeline import image as img
    wf = img.patch_workflow(json.loads(img.WORKFLOW.read_text(encoding="utf-8")), prompt, seed, 1920, 1088)
    for node in wf.values():
        if node.get("class_type") == "SaveImage":
            node["inputs"]["filename_prefix"] = "stats_longform/bg"
    pid = img.http_json("/prompt", {"prompt": wf})["prompt_id"]
    deadline = time.time() + 900
    while time.time() < deadline:
        hist = img.http_json(f"/history/{pid}")
        if pid in hist and hist[pid].get("outputs"):
            break
        time.sleep(1.5)
    else:
        raise RuntimeError("FLUX 배경 생성 시간 초과")
    im = next(i for o in hist[pid]["outputs"].values() for i in o.get("images", []))
    q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
    with urllib.request.urlopen(f"{img.COMFY}/view?{q}", timeout=60) as r:
        raw = r.read()
    tmp = out.with_suffix(".raw.png")
    tmp.write_bytes(raw)
    Image.open(tmp).convert("RGB").resize((W, H + 8), Image.LANCZOS).crop((0, 4, W, H + 4)).save(out)
    tmp.unlink()


def fallback_bg(seed: int) -> Image.Image:
    rng = random.Random(seed)
    from chart_animator import navy_bg
    im = navy_bg().convert("RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(glow)
    for _ in range(40):
        x, y, r = rng.randint(0, W), rng.randint(0, H), rng.randint(20, 120)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*PAL["gold"], rng.randint(15, 50)))
    return Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(30))).convert("RGB")


def grade(im: Image.Image, mode: str = "bg") -> Image.Image:
    """bg: 살짝 어둡게 + 네이비 톤 + 비네트 + 자막 띠 어둡게 / panel: 흐림 + 더 어둡게 (차트·숫자 카드 뒤)."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    navy = np.array(PAL["navy"], np.float32)
    if mode == "panel":
        a = np.asarray(im.filter(ImageFilter.GaussianBlur(16)).convert("RGB")).astype(np.float32)
        a = a * 0.42 * 0.6 + navy * 0.4
    else:
        a = a * 0.80 * 0.85 + navy * 0.15
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = 1 - 0.35 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2
    band = np.clip((yy - 820) / 260, 0, 1) * 0.55
    a = a * v[..., None] * (1 - band[..., None])
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")


# ===================================================================== 2) TTS
def beats_of(sc: dict, chapters: set[str] | None) -> list[dict]:
    out = []
    for ch in sc["chapters"]:
        if chapters and ch["id"] not in chapters:
            continue
        for i, b in enumerate(ch["beats"], 1):
            out.append({"id": f"{ch['id']}_{i:02d}", "chapter": ch["id"], **b})
    return out


async def _tts_one(text: str, mp3: Path, sem, rate: str = RATE, voice: str = VOICE) -> list[tuple[float, float]]:
    import edge_tts
    async with sem:
        for k in range(4):
            try:
                c = edge_tts.Communicate(tts_text(text), voice, rate=rate, boundary="SentenceBoundary")
                sents, buf = [], bytearray()
                async for ch in c.stream():
                    if ch["type"] == "audio":
                        buf += ch["data"]
                    elif ch["type"] in ("SentenceBoundary", "WordBoundary"):
                        sents.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7))
                if not buf:
                    raise RuntimeError("빈 오디오")
                mp3.write_bytes(bytes(buf))
                return sents
            except Exception as e:
                if k == 3:
                    raise RuntimeError(f"edge-tts 실패: {e} / 문장: {text[:40]}") from e
                await asyncio.sleep(2 + 2 * k)
    return []


def stage_tts(beats: list[dict], wd: Path) -> None:
    d = wd / "tts"
    d.mkdir(exist_ok=True)
    jobs = []
    for b in beats:
        key = hashlib.sha1(f"{VOICE}|{RATE}|{tts_text(b['text'])}".encode()).hexdigest()[:10]
        b["wav"] = str(d / f"{b['id']}_{key}.wav")
        b["meta"] = str(d / f"{b['id']}_{key}.json")
        if not Path(b["wav"]).exists():
            jobs.append(b)

    async def go():
        sem = asyncio.Semaphore(6)
        res = await asyncio.gather(*[_tts_one(b["text"], Path(b["wav"]).with_suffix(".mp3"), sem) for b in jobs])
        for b, sents in zip(jobs, res):
            Path(b["meta"]).write_text(json.dumps({"sentences": sents}), encoding="utf-8")
    if jobs:
        log(f"[tts] edge-tts {VOICE} {len(jobs)}개 합성")
        asyncio.run(go())
        for b in jobs:
            mp3 = Path(b["wav"]).with_suffix(".mp3")
            run([ffmpeg_bin(), "-hide_banner", "-y", "-i", str(mp3), "-ac", "1", "-ar", str(SR), str(b["wav"])])
            mp3.unlink()
    for b in beats:
        with wave.open(b["wav"]) as w:
            b["audio_sec"] = w.getnframes() / w.getframerate()
        b["sentences"] = json.loads(Path(b["meta"]).read_text(encoding="utf-8"))["sentences"]


# ===================================================================== 3) 자막 (넷플릭스 한국어 지침)
GLUE = "⁠"   # 단어 잇기(보이지 않음): '5억 9,400만 원' 같은 금액이 자막 두 덩어리로 갈라지지 않게


def glue_numbers(text: str) -> str:
    return re.sub(r"(\d[\d,.]*(?:억|만)?)\s+(?=\d[\d,]*만|원)", lambda m: m.group(1) + GLUE, text)


def sub_chunks(text: str, line_chars: int = SUB_LINE) -> list[str]:
    from studio.pipeline import align
    out = []
    for c in align.chunk_text(glue_numbers(text), smart=True):
        c = align.strip_line_periods(align.wrap_lines(c, max_chars=line_chars, max_lines=2, smart=True))
        out.append(c.replace(GLUE, " "))
    return out


def _speech_weight(s: str) -> float:
    return max(1.0, nchars(tts_text(s)))


def time_chunks(text: str, sentences: list[tuple[float, float]], audio_sec: float,
                line_chars: int = SUB_LINE) -> list[tuple[str, float, float]]:
    """장면 안 자막 덩어리 시각 (말 시작 기준 초). 문장 경계가 대본 문장 수와 맞으면 문장 안에서만 비례 배분."""
    sents_txt = [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]
    spans: list[tuple[str, float, float]] = []
    if sentences and len(sentences) == len(sents_txt):
        for st, (a, b) in zip(sents_txt, sentences):
            spans.append((st, a, b))
    else:
        spans.append((text, 0.05, max(0.5, audio_sec - 0.15)))
    out = []
    for st, a, b in spans:
        ch = sub_chunks(st, line_chars)
        ws = [_speech_weight(c) for c in ch]
        tot, t = sum(ws), a
        for c, w in zip(ch, ws):
            dur = (b - a) * w / tot
            out.append((c, t, t + dur))
            t += dur
    # 이어 붙이기: 각 자막은 다음 자막 직전까지 (읽기 속도 확보), 마지막은 말 끝 + 0.3초
    fixed = []
    for i, (c, s, e) in enumerate(out):
        ne = out[i + 1][1] - 0.04 if i + 1 < len(out) else e + 0.3
        fixed.append((c, s, max(e, ne)))
    return fixed


# ===================================================================== 4) 타임라인
def stage_plan(ep: dict, sc: dict, beats: list[dict], chapters: set[str] | None) -> list[dict]:
    segs: list[dict] = []
    by_ch: dict[str, list[dict]] = {}
    for b in beats:
        by_ch.setdefault(b["chapter"], []).append(b)
    n_card = 0
    for ch in sc["chapters"]:
        if ch["id"] not in by_ch:
            continue
        label = ""
        if ch.get("card"):
            n_card += 1
            label = f"{n_card}장 · {ch['title']}"
            segs.append({"kind": "card", "id": f"{ch['id']}_card", "chapter": ch["id"], "num": n_card,
                         "title": ch["title"], "bg": ch["bg"], "dur": CARD_SEC, "label": ""})
        for b in by_ch[ch["id"]]:
            kind, vid = b["visual"].split(":", 1)
            dur = max(LEAD + b["audio_sec"] + PAD, MIN_DUR[kind])
            seg = {"kind": kind, "id": b["id"], "chapter": ch["id"], "label": label, "text": b["text"],
                   "wav": b["wav"], "audio_sec": b["audio_sec"],
                   "subs": [(c, LEAD + s, LEAD + e) for c, s, e in time_chunks(b["text"], b["sentences"], b["audio_sec"])],
                   "dur": dur}
            if kind in ("chart", "stat") and segs and segs[-1].get("visual") == b["visual"]:
                seg["t0"] = 99.0          # 같은 차트가 연달아 오면 다시 그리지 않고 완성된 상태로 이어 둔다
            seg["visual"] = b["visual"]
            if kind == "chart":
                seg["spec"], seg["bg"] = ep["charts"][vid], ch["bg"]
            elif kind == "stat":
                st = ep["stats"][vid]
                seg["spec"], seg["bg"] = {**st, "type": "stat"}, st.get("bg", ch["bg"])
            else:
                seg["bg"] = vid
            segs.append(seg)
    last_bg = sc["chapters"][-1]["bg"]
    segs.append({"kind": "end", "id": "zz_end", "chapter": "end", "bg": last_bg, "dur": END_SEC, "label": ""})
    f = 0
    for i, s in enumerate(segs):
        s["idx"] = i
        s["nf"] = int(round(s["dur"] * FPS))
        s["f0"] = f
        f += s["nf"]
        last = s["subs"][-1][2] if s.get("subs") else 0
        if last > s["nf"] / FPS:
            s["subs"][-1] = (s["subs"][-1][0], s["subs"][-1][1], s["nf"] / FPS - 0.02)
    return segs


# ===================================================================== 5) 영상 조각
_CACHE: dict = {}


def _bg_img(path: str, mode: str) -> Image.Image:
    k = (path, mode)
    if k not in _CACHE:
        _CACHE[k] = grade(Image.open(path), mode)
    return _CACHE[k]


def _kenburns(im: Image.Image, p: float, seed: int) -> Image.Image:
    rng = random.Random(seed)
    zin = rng.random() < 0.6
    z0, z1 = (1.0, 1.06) if zin else (1.06, 1.0)
    z = z0 + (z1 - z0) * p
    dx, dy = rng.uniform(-1, 1), rng.uniform(-0.5, 0.5)
    mx, my = W / 2 - W / (2 * 1.06), H / 2 - H / (2 * 1.06)       # 줌 최소일 때도 안 넘치는 이동 폭
    cx = W / 2 + dx * mx * (p - 0.5) * 1.6
    cy = H / 2 + dy * my * (p - 0.5) * 1.6
    hw, hh = W / (2 * z), H / (2 * z)
    cx, cy = min(max(cx, hw), W - hw), min(max(cy, hh), H - hh)
    return im.transform((W, H), Image.AFFINE, (1 / z, 0, cx - hw, 0, 1 / z, cy - hh), resample=Image.BILINEAR)


def _sub_layer(text: str) -> tuple[Image.Image, tuple[int, int]]:
    k = ("sub", text)
    if k not in _CACHE:
        lines = text.split("\n")
        f = font(SUB_SIZE, "bold")
        lh = int(SUB_SIZE * 1.28)
        hgt = lh * len(lines) + 30
        im = Image.new("RGBA", (W, hgt), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i, ln in enumerate(lines):
            d.text((W / 2, 15 + lh * i + lh / 2), ln, font=f, fill=(255, 255, 255, 255), anchor="mm",
                   stroke_width=5, stroke_fill=(0, 0, 0, 235))
        y = int(SUB_Y - lh / 2 - 15 - (lh * (len(lines) - 1)) / 2)
        _CACHE[k] = (im, (0, y))
    return _CACHE[k]


def _tag_layer(label: str) -> Image.Image | None:
    if not label:
        return None
    k = ("tag", label)
    if k not in _CACHE:
        im = Image.new("RGBA", (W, 110), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((60, 42, 66, 74), fill=(*PAL["gold"], 255))
        d.text((82, 58), label, font=font(30, "bold"), fill=(*PAL["white"], 225), anchor="lm",
               stroke_width=2, stroke_fill=(0, 0, 0, 160))
        d.text((W - 60, 58), "숫자로 읽는 세상", font=font(28, "bold"), fill=(*PAL["gold"], 220), anchor="rm",
               stroke_width=2, stroke_fill=(0, 0, 0, 160))
        _CACHE[k] = im
    return _CACHE[k]


def _card_frame(seg: dict, bgp: str, t: float) -> Image.Image:
    from chart_animator import ease
    base = _kenburns(_bg_img(bgp, "panel"), t / seg["dur"], seg["idx"]).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a = ease(t / 0.8)
    lw = 520 * ease((t - 0.3) / 1.0)
    d.text((W / 2, 430), f"제{seg['num']}장", font=font(54, "bold"), fill=(*PAL["gold"], int(255 * a)), anchor="mm")
    d.rectangle((W / 2 - lw / 2, 482, W / 2 + lw / 2, 488), fill=(*PAL["gold"], int(255 * a)))
    yy = 570 + 30 * (1 - ease((t - 0.2) / 0.9))
    d.text((W / 2, yy), seg["title"], font=font(96, "black"), fill=(*PAL["white"], int(255 * ease((t - 0.2) / 0.9))),
           anchor="mm")
    fr = Image.alpha_composite(base, ov)
    fade = min(1.0, t / 0.4, (seg["dur"] - t) / 0.4)
    if fade < 1:
        fr = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), fr, max(0.0, fade))
    return fr


def _end_frame(seg: dict, bgp: str, t: float, title: str) -> Image.Image:
    from chart_animator import ease
    base = _kenburns(_bg_img(bgp, "panel"), t / seg["dur"], seg["idx"]).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a = int(255 * ease(t / 0.8))
    d.text((W / 2, 380), "숫자로 읽는 세상", font=font(92, "black"), fill=(*PAL["gold"], a), anchor="mm")
    d.text((W / 2, 500), "숫자 뒤의 이야기를 매주 읽어 드려요", font=font(46, "bold"), fill=(*PAL["white"], a), anchor="mm")
    b = int(255 * ease((t - 0.8) / 0.6))
    d.rounded_rectangle((W / 2 - 270, 600, W / 2 + 270, 690), radius=45, fill=(*PAL["coral"], b))
    d.text((W / 2, 645), "구독하고 다음 숫자 보기", font=font(40, "bold"), fill=(255, 255, 255, b), anchor="mm")
    d.text((W / 2, 780), "통계 원문 출처는 설명란과 고정댓글에 있어요", font=font(34, "regular"),
           fill=(*PAL["muted"], int(255 * ease((t - 1.4) / 0.6))), anchor="mm")
    fr = Image.alpha_composite(base, ov)
    fade = min(1.0, t / 0.5, (seg["dur"] - t) / 1.2)
    if fade < 1:
        fr = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), fr, max(0.0, fade))
    return fr


def render_segment(seg: dict, bgs: dict[str, str], out: str, venc: list[str], title: str) -> str:
    from chart_animator import LayerCache
    p = subprocess.Popen([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *venc, "-pix_fmt", "yuv420p", "-r", str(FPS), out],
                         stdin=subprocess.PIPE)
    kind, bgp = seg["kind"], bgs[seg["bg"]]
    lc = LayerCache(seg["spec"]) if kind in ("chart", "stat") else None
    tag = _tag_layer(seg.get("label", ""))
    still = None
    for i in range(seg["nf"]):
        t = i / FPS
        if kind == "card":
            fr = _card_frame(seg, bgp, t)
        elif kind == "end":
            fr = _end_frame(seg, bgp, t, title)
        else:
            if kind == "bg":
                fr = _kenburns(_bg_img(bgp, "bg"), t / seg["dur"], seg["idx"]).convert("RGBA")
            else:
                if still is None:
                    still = _bg_img(bgp, "panel").convert("RGBA")
                fr = Image.alpha_composite(still, lc.at(t + seg.get("t0", 0.0)))
            if tag is not None:
                fr.alpha_composite(tag, (0, 0))
            for txt, s, e in seg.get("subs", []):
                if s <= t < e:
                    im, xy = _sub_layer(txt)
                    fr.alpha_composite(im, xy)
                    break
        p.stdin.write(fr.convert("RGB").tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"조각 인코딩 실패: {seg['id']}")
    return out


def seg_key(seg: dict, bgs: dict[str, str]) -> str:
    k = {k: seg.get(k) for k in ("kind", "nf", "subs", "spec", "label", "title", "num", "idx", "t0")}
    k["bg"] = bgs[seg["bg"]] + str(os.path.getmtime(bgs[seg["bg"]]))
    k["v"] = 3
    return hashlib.sha1(json.dumps(k, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]


def stage_video(segs: list[dict], bgs: dict[str, Path], wd: Path, title: str) -> list[Path]:
    d = wd / "segments"
    d.mkdir(exist_ok=True)
    venc = (["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "12M", "-maxrate", "20M",
             "-bufsize", "24M", "-g", "60", "-bf", "2"] if has_nvenc()
            else ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-g", "60"])
    bgs_s = {k: str(v) for k, v in bgs.items()}
    outs, jobs = [], []
    for s in segs:
        o = d / f"{s['idx']:03d}_{s['id']}_{seg_key(s, bgs_s)}.mp4"
        outs.append(o)
        if not o.exists():
            jobs.append((s, str(o)))
    log(f"[video] 조각 {len(segs)}개 중 {len(jobs)}개 렌더 (프로세스 {WORKERS}개, {venc[1]})")
    t0 = time.time()
    done = 0
    with ProcessPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(render_segment, s, bgs_s, o + ".tmp.mp4", venc, title): (s, o) for s, o in jobs}
        for f in as_completed(futs):
            s, o = futs[f]
            f.result()
            os.replace(o + ".tmp.mp4", o)
            done += 1
            if done % 10 == 0 or done == len(jobs):
                log(f"[video] {done}/{len(jobs)} ({time.time() - t0:.0f}s)")
    keep = {o.name for o in outs}
    for old in d.glob("*.mp4"):
        if old.name not in keep:
            old.unlink()
    return outs


# ===================================================================== 6) 오디오
def stage_audio(segs: list[dict], wd: Path) -> Path:
    total_f = sum(s["nf"] for s in segs)
    total = total_f / FPS
    nar = np.zeros(int(math.ceil(total * SR)) + SR, np.float32)
    for s in segs:
        if not s.get("wav"):
            continue
        with wave.open(s["wav"]) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        st = int(round((s["f0"] / FPS + LEAD) * SR))
        nar[st:st + len(a)] += a
    nar = nar[:int(round(total * SR))]
    nar_wav = wd / "narration.wav"
    with wave.open(str(nar_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(nar, -1, 1) * 32767).astype(np.int16).tobytes())

    bgm = wd / f"bgm_{int(total // 60) + 1}min.mp3"
    if not bgm.exists():
        log("[audio] 로파이 BGM 합성 (cozy_lofi, 드럼·빗소리·모닥불 없음)")
        run([sys.executable, str(ROOT / "cozy_lofi" / "audio" / "make_lofi_bgm.py"), "--minutes", str(int(total // 60) + 1),
             "--seed", "2612", "--bpm", "70", "--no-drums", "--rain", "0", "--fire", "0", "--vinyl", "0.35",
             "--lufs", "-16", "--out", str(bgm)])
    mix = wd / "mix.wav"
    fc = (f"[1:a]aresample={SR},aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume={BGM_GAIN},"
          f"afade=t=in:d=2,afade=t=out:st={max(0, total - 4):.3f}:d=4[bg];"
          f"[0:a]aformat=channel_layouts=stereo,asplit=2[v][sc];"
          f"[bg][sc]sidechaincompress=threshold=0.02:ratio=4:attack=60:release=700:makeup=1[duck];"
          f"[v][duck]amix=inputs=2:duration=first:normalize=0,"
          f"loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    run([ffmpeg_bin(), "-hide_banner", "-y", "-i", str(nar_wav), "-stream_loop", "-1", "-i", str(bgm),
         "-filter_complex", fc, "-map", "[out]", "-ar", str(SR), "-c:a", "pcm_s16le", str(mix)])
    return mix


# ===================================================================== 7) 합치기 + 자막 파일 + 설명란
def fmt_srt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ts(t: float) -> str:
    t = int(t)
    return f"{t // 60:02d}:{t % 60:02d}" if t < 3600 else f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}"


def stage_mux(segs: list[dict], parts: list[Path], mix: Path, wd: Path, ep: dict, sc: dict) -> dict:
    lst = wd / "concat.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    final = wd / "final.mp4"
    run([ffmpeg_bin(), "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(mix),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
         "-shortest", "-movflags", "+faststart",
         "-metadata", f"title={sc['title']}", "-metadata", "comment=숫자로 읽는 세상 · stats_longform", str(final)])
    # 자막 .srt (업로드용 자막 파일)
    lines, n = [], 0
    for s in segs:
        for txt, a, b in s.get("subs", []):
            n += 1
            t0 = s["f0"] / FPS
            lines.append(f"{n}\n{fmt_srt(t0 + a)} --> {fmt_srt(t0 + b)}\n{txt}\n")
    (wd / "final.srt").write_text("\n".join(lines), encoding="utf-8-sig")
    # 설명란: 챕터 타임스탬프 (유튜브 챕터 규칙: 00:00 시작, 10초 이상)
    marks, seen = [("00:00", "프롤로그")], set()
    for s in segs:
        if s["kind"] == "card" and s["chapter"] not in seen:
            seen.add(s["chapter"])
            marks.append((fmt_ts(s["f0"] / FPS), f"{s['num']}장 {s['title']}"))
        if s["chapter"] == "outro" and "outro" not in seen:
            seen.add("outro")
            marks.append((fmt_ts(s["f0"] / FPS), "에필로그"))
    desc = [sc["title"], "", f"{ep['series']} — {ep['topic']}", "",
            *[f"{a} {b}" for a, b in marks], "",
            f"출처: {ep['source']}",
            "※ '10년 뒤' 그래프는 올해 증가율이 매년 반복된다고 가정한 단순 계산입니다.",
            "※ 투자 권유가 아닌 통계 해설 영상입니다.", "", "#숫자로읽는세상 #자산격차"]
    (wd / "description.txt").write_text("\n".join(desc), encoding="utf-8")
    return {"final": final, "chapters": marks}


# ===================================================================== 8) 썸네일
def stage_thumb(ep: dict, bgs: dict[str, Path], wd: Path) -> Path:
    th = ep["thumb"]
    TW, TH = 1280, 720
    base = Image.open(bgs[th["bg"]]).convert("RGB").resize((TW, TH), Image.LANCZOS)
    if th.get("mirror"):                   # 배경의 주인공(탑 등)을 글자 반대편(오른쪽)으로
        from PIL import ImageOps
        base = ImageOps.mirror(base)
    a = np.asarray(base).astype(np.float32)
    xx = np.linspace(0, 1, TW)[None, :, None]
    a = a * (0.25 + 0.75 * xx) * 0.75 + np.array(PAL["navy"], np.float32) * 0.25 * (1 - xx * 0.5)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 14, TH), fill=(*PAL["gold"], 255))
    d.text((64, 50), th["line1"], font=font(84, "black"), fill=(*PAL["white"], 255), anchor="la",
           stroke_width=6, stroke_fill=(0, 0, 0, 255))
    d.text((50, 120), th["big"], font=font(320, "black"), fill=(*PAL["gold"], 255), anchor="la",
           stroke_width=10, stroke_fill=(0, 0, 0, 255))
    d.text((64, 478), th["line2"], font=font(96, "black"), fill=(*PAL["white"], 255), anchor="la",
           stroke_width=7, stroke_fill=(0, 0, 0, 255))
    tag = th["tag"]
    f = font(36, "bold")
    tw = d.textlength(tag, font=f)
    d.rounded_rectangle((64, 648 - 28, 64 + tw + 44, 648 + 28), radius=28, fill=(*PAL["coral"], 255))
    d.text((64 + 22, 648), tag, font=f, fill=(255, 255, 255, 255), anchor="lm")
    out = wd / "thumb.png"
    im.convert("RGB").save(out)
    return out


# ===================================================================== 검증 / 배포
def verify(final: Path) -> dict:
    v = probe(final, "stream=codec_type,width,height,r_frame_rate").split()
    dur = float(probe(final))
    info = {"duration_sec": round(dur, 2), "streams": v}
    ok = "1920" in v and "1080" in v and "30/1" in v and "audio" in v
    info["ok"] = ok
    return info


def publish(ep_id: str, final: Path, thumb: Path, wd: Path) -> list[Path]:
    q = find_queue()
    if not q:
        log("[publish] shorts-queue 폴더를 찾지 못해 복사를 건너뜁니다.")
        return []
    r = q / "rendered"
    r.mkdir(exist_ok=True)
    prefix = "_".join(ep_id.split("_")[:2])
    pairs = [(final, r / f"{ep_id}.mp4"), (thumb, r / f"{prefix}_thumb.png"),
             (wd / "final.srt", r / f"{ep_id}.srt"), (wd / "description.txt", r / f"{ep_id}_description.txt")]
    out = []
    for a, b in pairs:
        tmp = b.with_name(b.name + ".part")
        shutil.copyfile(a, tmp)
        os.replace(tmp, b)
        out.append(b)
        log(f"[publish] {b}")
    return out


# ===================================================================== main
ALL = ["bg", "tts", "video", "audio", "mux", "thumb", "publish", "shorts"]


def main() -> None:
    ap = argparse.ArgumentParser(description="통계 롱폼 렌더")
    ap.add_argument("--ep", required=True)
    ap.add_argument("--stages", default=",".join(ALL))
    ap.add_argument("--chapters", default=None, help="일부 챕터만 (파일럿 확인용, publish 는 하지 않음)")
    a = ap.parse_args()
    stages = set(a.stages.split(","))
    chapters = set(a.chapters.split(",")) if a.chapters else None
    ep = load_episode(a.ep)
    wd = work_dir(a.ep) if not chapters else work_dir(a.ep) / "partial"
    wd.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    bgs = stage_bg(ep, work_dir(a.ep))
    if stages == {"bg"}:
        return
    sc = load_script(a.ep)
    report: dict = {"ep": a.ep, "title": sc["title"], "voice": VOICE, "llm": sc.get("llm")}
    if "thumb" in stages:
        report["thumb"] = str(stage_thumb(ep, bgs, work_dir(a.ep)))
    if stages <= {"bg", "thumb"}:
        return
    if stages <= {"bg", "thumb", "shorts", "publish"} and "shorts" in stages:   # 쇼츠만 다시 (--stages shorts[,publish])
        import shorts_render
        shorts_render.render(a.ep, do_publish="publish" in stages)
        return
    beats = beats_of(sc, chapters)
    stage_tts(beats, work_dir(a.ep))
    segs = stage_plan(ep, sc, beats, chapters)
    total = sum(s["nf"] for s in segs) / FPS
    report.update(segments=len(segs), planned_sec=round(total, 2), chars=sum(nchars(b["text"]) for b in beats))
    subs = [(t, s, e) for sg in segs for (t, s, e) in sg.get("subs", [])]
    from studio.pipeline import align
    report["subs"] = {"count": len(subs), "max_line_chars": max(len(l.replace(" ", "")) for t, _, _ in subs for l in t.split("\n")),
                      "over_cps12": sum(1 for t, s, e in subs if align.cps(t, s, e) > 12.0)}
    log(f"[plan] 장면 {len(segs)}개, 예상 길이 {total / 60:.1f}분, 자막 {len(subs)}개 "
        f"(줄 최대 {report['subs']['max_line_chars']}자, 초당 12자 초과 {report['subs']['over_cps12']}개)")
    if "video" not in stages:
        return
    parts = stage_video(segs, bgs, wd, sc["title"])
    mix = stage_audio(segs, wd)
    res = stage_mux(segs, parts, mix, wd, ep, sc)
    report["verify"] = verify(res["final"])
    report["chapters"] = res["chapters"]
    if "publish" in stages and not chapters:
        report["published"] = [str(p) for p in publish(a.ep, res["final"], work_dir(a.ep) / "thumb.png", wd)]
    if "shorts" in stages and not chapters:            # 롱폼을 만들 때마다 유입용 세로 쇼츠도 함께
        import shorts_render
        try:
            sr = shorts_render.render(a.ep, do_publish="publish" in stages)
            report["shorts"] = {"verify": sr["verify"], "title": sr["title"], "published": sr.get("published", [])}
        except Exception as e:                           # 쇼츠 실패가 본편 결과를 막지 않게
            log(f"[shorts] 실패: {e}")
            report["shorts"] = {"error": str(e)}
    report["elapsed_sec"] = round(time.time() - t0, 1)
    (wd / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[done] {res['final']} {report['verify']} ({report['elapsed_sec']}s)")


if __name__ == "__main__":
    main()
