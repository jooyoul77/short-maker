"""버튜버 PIP 1분 테스트 영상 (Phase 81, 작업 지시서 #80) — 업로드 없음.

대본(숫자·사실 주장 없음) → Qwen3-TTS 소희 문장별 합성 → 아나운서 마스터링 → 경제 인포 배경 + 16자 자막(Pillow) →
vtuber_overlay.apply_overlay(pip=True) 로 우측 하단 둥근 앵커 창 합성 → 프레임 3장(입 closed/half/open) 캡처.

    python tools/vtuber_pip_test.py [--reuse-audio] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import vtuber_overlay as vo  # noqa: E402
from stats_longform.common import ECON_TTS_SPEED, econ_atempo, ffmpeg_bin, find_queue, font  # noqa: E402

W, H, FPS, SR = 1080, 1920, 30, 24000
GAP, LEAD, TAIL = 0.35, 0.4, 1.0
WORK = ROOT / "work" / "vtuber_pip_test"

# (대사, 화면 키워드, 단계)  단계: 0=훅 1=차이 개념 2=예시 3=주의/정리
SCRIPT = [
    ("금리 발표 날, 숫자만 보고 계시죠?", "숫자만 보면?", 0),
    ("사실 시장은 숫자 자체엔 별로 안 놀라요.", "숫자 자체는 NO", 0),
    ("진짜 보는 건 딱 하나, 예상과의 차이예요.", "예상과의 차이", 1),
    ("시험 점수랑 똑같아요.", "시험 점수처럼", 2),
    ("평소 잘 보던 학생이 점수가 떨어지면 실망이고, 걱정했는데 잘 나오면 기쁘죠.", "기대 대비 기쁨·실망", 2),
    ("금리도 그래요. 올렸는지 내렸는지보다, 다들 뭘 기대했는지가 먼저예요.", "기대가 먼저", 1),
    ("그래서 발표 전엔 예상치부터 확인하세요.", "먼저 예상치", 1),
    ("발표가 예상보다 높으면 놀라움이 커지고, 낮으면 안도감이 생겨요.", "높으면 놀람 · 낮으면 안도", 1),
    ("같은 인상이어도 다들 예상했다면, 시장은 조용할 수 있어요.", "예상된 소식은 조용", 2),
    ("단점도 있어요. 전망치도 틀릴 수 있어서, 차이만으로 방향을 단정하면 안 돼요.", "전망도 틀릴 수 있어요", 3),
    ("정리할게요. 숫자는 결과고, 차이가 소식이에요.", "숫자=결과 · 차이=소식", 3),
    ("발표 전엔 예상치를 메모하고, 발표 후엔 차이만 비교해 보세요.", "메모 → 비교", 3),
    ("더 쉬운 설명은 설명란과 고정댓글에 있어요.", "설명란 · 고정댓글", 3),
]
TITLE = "금리 발표 전, 숫자 읽는 법"
INSTRUCT = "차분하고 또렷한 경제 뉴스 아나운서 톤으로, 약간 빠르게"


# ── 음성 ─────────────────────────────────────────────
def synth(d: Path) -> list[Path]:
    d.mkdir(parents=True, exist_ok=True)
    import hashlib
    items = [{"text": t, "out": str(d / f"h{hashlib.sha1(t.encode()).hexdigest()[:8]}.wav")} for t, _, _ in SCRIPT]
    jobs = d / "jobs.json"
    jobs.write_text(json.dumps({"speaker": "Sohee", "language": "Korean", "instruct": INSTRUCT, "items": items},
                               ensure_ascii=False), encoding="utf-8")
    if not all(Path(i["out"]).exists() for i in items):
        r = subprocess.run([str(ROOT / "tts_venv" / "Scripts" / "python.exe"), str(ROOT / "tools" / "qwen3_tts_batch_worker.py"),
                            "--jobs", str(jobs)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r.stdout[-600:])
        if r.returncode:
            raise RuntimeError("TTS 실패: " + r.stdout[-400:] + r.stderr[-400:])
    return [Path(i["out"]) for i in items]


def read_wav(p: Path) -> np.ndarray:
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-i", str(p), "-af", econ_atempo(),   # v3: 말속도 1.15~1.2배
                        "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    x = np.frombuffer(r.stdout, np.float32)
    nz = np.where(np.abs(x) > 0.01)[0]                       # 앞뒤 무음 다듬기
    return x[max(0, nz[0] - int(0.03 * SR)): nz[-1] + int(0.08 * SR)] if nz.size else x


def build_audio(wavs: list[Path], out: Path) -> list[tuple[float, float]]:
    segs, pos, parts = [], LEAD, [np.zeros(int(LEAD * SR), np.float32)]
    for p in wavs:
        a = read_wav(p)
        segs.append((pos, pos + len(a) / SR))
        parts += [a, np.zeros(int(GAP * SR), np.float32)]
        pos += len(a) / SR + GAP
    parts.append(np.zeros(int((TAIL - GAP) * SR), np.float32))
    x = np.concatenate(parts)
    raw = out.with_name("narration_raw.wav")
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    from ai_gateway.audio_mastering import master_announcer_voice
    master_announcer_voice(raw, out)
    return segs


def dur(p: Path) -> float:
    r = subprocess.run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


# ── 자막 (한 줄 16자 이내, 줄 끝 마침표 없음) ──────────────
def split_subs(text: str, a: float, b: float) -> list[tuple[str, float, float]]:
    import re
    chunks: list[str] = []
    for sent in re.split(r"(?<=[.?!,])\s+", text):
        sent = sent.strip()
        while len(sent) > 16:
            cut = sent.rfind(" ", 0, 17)
            cut = cut if cut > 4 else 16
            chunks.append(sent[:cut].strip()); sent = sent[cut:].strip()
        if sent:
            chunks.append(sent)
    # 너무 짧은 조각은 앞과 합침
    merged: list[str] = []
    for c in chunks:
        if merged and len(c) < 5 and len(merged[-1]) + 1 + len(c) <= 16:
            merged[-1] += " " + c
        else:
            merged.append(c)
    tot = sum(len(c) for c in merged)
    out, t = [], a
    for c in merged:
        d = (b - a) * len(c) / tot
        out.append((c.rstrip(".?!,") if c.endswith(".") else c, t, t + d)); t += d
    return out


# ── 배경 프레임 ───────────────────────────────────────
NAVY, NAVY2 = (14, 24, 48), (24, 44, 84)
GOLD, CORAL, WHITE, MUTE = (255, 205, 70), (255, 107, 107), (255, 255, 255), (150, 170, 205)


def base_bg() -> Image.Image:
    arr = np.zeros((H, W, 3), np.uint8)
    t = np.linspace(0, 1, H)[:, None]
    for k in range(3):
        arr[:, :, k] = (NAVY[k] * (1 - t) + NAVY2[k] * t).astype(np.uint8)
    im = Image.fromarray(arr)
    d = ImageDraw.Draw(im)
    for y in range(560, 1100, 90):                                  # 옅은 격자
        d.line((60, y, W - 60, y), fill=(255, 255, 255, 0) if False else (36, 58, 100), width=2)
    d.text((W // 2, 150), "숫자로 읽는 세상", font=font(44, "bold"), fill=MUTE, anchor="mm")
    d.text((W // 2, 260), TITLE, font=font(84, "black"), fill=WHITE, anchor="mm")
    d.rounded_rectangle((W // 2 - 70, 330, W // 2 + 70, 338), 4, fill=GOLD)
    return im


def ease(x: float) -> float:
    x = min(1, max(0, x))
    return 1 - (1 - x) ** 3


def draw_card(bg: Image.Image, kw: str, stage: int, t_in: float, t: float) -> Image.Image:
    im = bg.copy()
    d = ImageDraw.Draw(im)
    p = ease(t_in / 0.35)
    # 키워드 카드
    cy = 470 + int((1 - p) * 30)
    d.rounded_rectangle((70, cy, W - 70, cy + 150), 36, fill=(30, 52, 96), outline=(70, 100, 160), width=3)
    col = GOLD if stage in (1, 3) else WHITE
    f = font(66, "black")
    while d.textlength(kw, font=f) > W - 180:
        f = font(f.size - 4, "black")
    d.text((W // 2, cy + 75), kw, font=f, fill=col, anchor="mm")
    # 예상 vs 발표 차이 도식 (도형만, 숫자 없음) — 호흡하듯 발표 막대가 움직임
    gy = 760
    d.text((110, gy - 20), "예상", font=font(40, "bold"), fill=MUTE, anchor="lm")
    d.text((110, gy + 190), "발표", font=font(40, "bold"), fill=MUTE, anchor="lm")
    exp_w = 560
    d.rounded_rectangle((270, gy - 50, 270 + exp_w, gy + 10), 18, fill=(110, 140, 200))
    swing = np.sin(t * 1.3) * 0.5 + 0.5
    act_w = int(exp_w + (-1 if stage == 3 else 1) * (120 + 70 * swing) * ease(t_in / 0.8))
    d.rounded_rectangle((270, gy + 160, 270 + act_w, gy + 220), 18, fill=CORAL if act_w > exp_w else (96, 200, 160))
    x0, x1 = sorted((270 + exp_w, 270 + act_w))
    if x1 - x0 > 6:                                                      # 차이 브래킷
        d.rounded_rectangle((x0, gy + 20, x1, gy + 150), 14, outline=GOLD, width=5)
        d.text(((x0 + x1) // 2, gy + 85), "차이", font=font(40, "black"), fill=GOLD, anchor="mm")
    d.line((270 + exp_w, gy - 60, 270 + exp_w, gy + 230), fill=(255, 255, 255), width=3)
    d.text((W // 2, 1008), "결과가 아니라 '기대와의 차이'가 소식", font=font(38, "bold"), fill=MUTE, anchor="mm")
    return im


def sub_layer(text: str) -> Image.Image:
    lay = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f = font(62, "black")
    tw = d.textlength(text, font=f)
    d.rounded_rectangle((W / 2 - tw / 2 - 34, 40, W / 2 + tw / 2 + 34, 150), 28, fill=(0, 0, 0, 150))
    d.text((W / 2, 95), text, font=f, fill=WHITE, anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
    return lay


def render_bg(segs, total: float, out: Path) -> list[tuple[str, float, float]]:
    subs: list[tuple[str, float, float]] = []
    for (t, _, _), (a, b) in zip(SCRIPT, segs):
        subs += split_subs(t, a, b)
    bg = base_bg()
    n = int(round(total * FPS))
    cmd = [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    sub_cache: dict[str, Image.Image] = {}
    for i in range(n):
        t = i / FPS
        k = next((j for j, (a, b) in enumerate(segs) if a - 0.1 <= t < (segs[j + 1][0] - 0.1 if j + 1 < len(segs) else 1e9)), 0)
        _, kw, stage = SCRIPT[k]
        im = draw_card(bg, kw, stage, t - segs[k][0] + 0.1, t).convert("RGBA")
        for s, a, b in subs:
            if a <= t < b + 0.02:
                im.alpha_composite(sub_cache.setdefault(s, sub_layer(s)), (0, 1490 - 40))
                break
        p.stdin.write(im.convert("RGB").tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("배경 인코딩 실패")
    return subs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    q = find_queue()
    out = Path(a.out) if a.out else (q / "rendered" / "vtuber_1min_test_v3.mp4")
    print(f"말속도 x{ECON_TTS_SPEED}")
    WORK.mkdir(parents=True, exist_ok=True)
    wavs = synth(WORK / "tts")
    nar = WORK / "narration.wav"
    segs = build_audio(wavs, nar)
    total = dur(nar)
    print(f"음성 길이(ffprobe) {total:.2f}s")
    bg = WORK / "bg.mp4"
    render_bg(segs, total, bg)
    nobg = WORK / "bg_audio.mp4"
    subprocess.run([ffmpeg_bin(), "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(bg), "-i", str(nar), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-ar", "44100", "-b:a", "192k", "-shortest", str(nobg)], check=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    info = vo.apply_overlay(nobg, nar, out, layout="shorts", pip=True)
    print(info)

    # 프레임 3장: closed / half / open 시점
    x = vo.read_mono(nar)
    n = int(np.ceil(total * FPS))
    st = vo.mouth_states(vo.frame_rms(x, FPS, n))
    bl = vo.blink_frames(n, FPS)
    fr_dir = out.with_name(out.stem + "_frames")
    fr_dir.mkdir(exist_ok=True)
    picks = {}
    for name, s in (("closed", 0), ("half", 1), ("open", 2)):
        idx = [i for i in range(FPS, n - FPS) if st[i] == s and (s != 0 or not bl[i]) and all(st[i - 2:i + 3] == s)]
        if s == 0:      # closed 는 말하는 중 쉼이 아니라 문장 사이 쉼 중에서 하나
            idx = [i for i in idx if any(b < i / FPS < nxt for (_, b), (nxt, _) in zip(segs, segs[1:]))] or idx
        picks[name] = idx[len(idx) // 2]
        subprocess.run([ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{picks[name] / FPS:.3f}", "-i", str(out),
                        "-frames:v", "1", str(fr_dir / f"{name}.png")], check=True)
    info["frames_at_sec"] = {k: round(v / FPS, 2) for k, v in picks.items()}
    (WORK / "result.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    print(info["frames_at_sec"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
