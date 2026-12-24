"""#8023796797 us10y v4 음성 단독 정밀 수정(14·27·36·47초). mp4 없음.
컷 1~4 를 여러 시드로 재합성(36초 컷은 '건' 앞뒤를 분절+100ms 휴지) → Whisper medium 1:1 + 드롭아웃 점수로 선택 → 합본 wav/mp3.
사용: python scripts/us10y_v4_audio_fix.py [--measure]"""
import json, re, subprocess, sys, wave, difflib
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "scripts")]
import render_us10y_cnn_v4 as V
from ai_gateway.tts_numbers import to_spoken_tts
from ai_gateway import audio_defects as AD, kinetic_subs as ks
SRC = Path(r"D:/shorts_preview/econ_us10y_20261224_audio_only")
OUT = Path(r"D:/shorts_preview/econ_us10y_20261224_cnn_v4_audio_only")
CAND = R / "work/us10y_v4/audiofix"; CAND.mkdir(parents=True, exist_ok=True)
SEEDS = (2101, 2202, 2303, 2404)
WIN = [(13, 16), (26, 29), (35, 38), (46, 49)]
norm = lambda s: re.sub(r"[^0-9가-힣a-zA-Z]", "", s)


def pcm(f):
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "quiet", "-i", str(f), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout, "<i2") / 32768


def measure(f):
    x = pcm(f); res = []
    for a, b in WIN:
        s = x[a * 16000:b * 16000]; h = 1600; n = len(s) // h
        r = 20 * np.log10(np.sqrt((s[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)
        res.append(f"{a}-{b}s RMS {20*np.log10(np.sqrt((s**2).mean())+1e-9):.1f}dB 최저100ms {r.min():.1f}dB 무음(<-50)빈 {int((r<-50).sum())}개")
    return res


def trim(x, sr, tail=.25):
    h = int(sr * .01); n = len(x) // h
    r = np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)); on = np.flatnonzero(r >= 1e-3)
    s0 = max(0, (on[0] - 5) * h) if len(on) else 0
    e0 = min(len(x), (on[-1] + 1) * h + int(sr * tail)) if len(on) else len(x)
    y = x[s0:e0].copy(); f = int(sr * .015); y[-f:] *= np.linspace(1, 0, f); return y


def dropout(x, sr):
    h = int(sr * .01); n = len(x) // h
    r = 20 * np.log10(np.sqrt((x[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)
    on = np.flatnonzero(r > -40)
    if not len(on): return 99
    low = r[on[0]:on[-1]] < -55; sc = run = 0
    for v in list(low) + [False]:
        if v: run += 1
        else:
            if 3 <= run <= 25: sc += 1
            run = 0
    return sc


def write(p, y, sr):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())


def stt(p):
    return " ".join(w["word"].strip() for w in ks.transcribe_words(str(p), model_size="medium"))


def main():
    if "--measure" in sys.argv:
        print("\n".join(measure(SRC / "econ_us10y_20261224_audio_only.mp3"))); return
    sp = [to_spoken_tts(t) for t in V.LINES]
    sp[1:2] = [sp[1]]
    # 컷별 합성 단위(segments). 36초 컷: '건' 으로 끝나는 분절 + 100ms 휴지
    units = {1: [sp[1]], 2: [sp[2]], 4: [sp[4]]}
    c3 = re.sub(r"껀,?\s*", "건 ", sp[3])  # 껀 표기 제거 → 정상 '건'
    parts = re.split(r"(?<=건) ", c3)
    units[3] = [p.strip() for p in parts]
    print("cut3 분절:", units[3])
    items = []
    for c, us in units.items():
        for si, sd in enumerate(SEEDS):
            for ui, u in enumerate(us):
                items.append({"text": u, "out": str(CAND / f"c{c}_s{si}_u{ui}.wav"), "seed": sd})
    from ai_gateway import econ_tts as et
    jf = CAND / "jobs.json"
    jf.write_text(json.dumps({"language": "Korean", "ref_audio": str(et.REF_WAV), "ref_text": et.REF_TXT.read_text(encoding="utf-8-sig").strip(), "items": items}, ensure_ascii=False), encoding="utf-8")
    subprocess.run([str(R / "tts_venv/Scripts/python.exe"), str(R / "tools/qwen3_tts_clone_worker.py"), "--jobs", str(jf), "--force"], check=True)
    OUT.mkdir(parents=True, exist_ok=True)
    chosen = {}; log = []
    for c, us in units.items():
        best = None
        for si in range(len(SEEDS)):
            ys = []
            for ui in range(len(us)):
                x, sr = AD.read_mono(CAND / f"c{c}_s{si}_u{ui}.wav")
                ys.append(trim(x, sr, .25 if ui == len(us) - 1 else .06))
                if ui < len(us) - 1: ys.append(np.zeros(int(sr * .10)))
            y = np.concatenate(ys); p = CAND / f"cut{c}_s{si}.wav"; write(p, y, sr)
            t = stt(p); ratio = difflib.SequenceMatcher(None, norm(V.LINES[c]), norm(t)).ratio(); d = dropout(y, sr)
            sc = (1 - ratio) * 100 + d * 2
            log.append(f"cut{c} seed#{si}: 일치 {ratio:.3f} 드롭아웃 {d} 점수 {sc:.1f} | {t}")
            if best is None or sc < best[0]: best = (sc, p, t, ratio, d)
        chosen[c] = best
    print("\n".join(log))
    fin = []
    for i in range(6):
        if i in chosen: fin.append(chosen[i][1])
        else: fin.append(SRC / f"cut_{i}.wav")
    sil = OUT / "gap.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "0.35", str(sil)], check=True, capture_output=True)
    ins = []
    for p in fin: ins += ["-i", str(p), "-i", str(sil)]
    fc = "".join(f"[{k}:a]aresample=48000,aformat=channel_layouts=mono[a{k}];" for k in range(12)) + "".join(f"[a{k}]" for k in range(12)) + "concat=n=12:v=0:a=1[o]"
    full = OUT / "econ_us10y_20261224_cnn_v4_audio_only.wav"
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *ins, "-filter_complex", fc, "-map", "[o]", str(full)], check=True, capture_output=True)
    mp3 = full.with_suffix(".mp3")
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(full), "-af", "loudnorm=I=-16:TP=-2", "-b:a", "192k", str(mp3)], check=True, capture_output=True)
    print("전:", *measure(SRC / "econ_us10y_20261224_audio_only.mp3"), sep="\n  ")
    print("후:", *measure(mp3), sep="\n  ")
    t = stt(full); (OUT / "whisper_medium_full.txt").write_text(t, encoding="utf-8")
    print("합본 STT:", t)
    print("합본 일치율", difflib.SequenceMatcher(None, norm(" ".join(V.LINES)), norm(t)).ratio())
    print("OUT", mp3)


main()
