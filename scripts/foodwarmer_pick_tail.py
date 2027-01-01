"""v5 음성: 후보 × 말끝 처리로 공식 audio_defects(딱 끊김·말끝 조각)와 STT 를 모두 통과하는 조합만 gate_i.wav 로 확정."""
import sys, json, difflib, re
import numpy as np
from pathlib import Path
from scipy.io import wavfile
sys.path.insert(0, r"D:/shorts-maker")
from ai_gateway import audio_defects as ad, kinetic_subs as ks
from studio.pipeline.number_ko import normalize_tts_text

V = Path(r"D:/shorts-maker/work/foodwarmer_v5/vox")
lines = [l for l in (V / "tts_text.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
norm = lambda s: re.sub(r"[\s,.!?]", "", s)


def shape(a, sr, thr, margin, fade):
    h = int(sr * .005); n = len(a) // h
    r = np.sqrt((a[:n * h].reshape(n, h) ** 2).mean(1))
    sp = np.where(r > thr * r.max())[0]
    end = min(len(a), (int(sp[-1]) + 1) * h + int(margin * sr)) if len(sp) else len(a)
    m = min(int(fade * sr), end)
    y = a.copy(); y[end - m:end] *= np.linspace(1, 0, m) ** 2; y[end:] = 0
    return y


def defects(y, sr):
    z = np.concatenate([y, np.zeros(int(.5 * sr), dtype="float32")])
    return ad.abrupt_cuts(z, sr) + ad.tail_fragments(z, sr)


GRID = [(thr, mg, fd) for thr in (.08, .05, .03) for mg in (.03, .06) for fd in (.04, .06)]
out = []
for i, text in enumerate(lines):
    found = None
    for k in range(9):
        p = V / f"raw_{i}_{k}.wav"
        if not p.exists():
            continue
        sr, a = wavfile.read(str(p)); a = a.astype("float32"); a = a / (32768 if a.dtype == np.int16 else 1) if a.max() > 2 else a
        for thr, mg, fd in GRID:
            y = shape(a, sr, thr, mg, fd)
            if defects(y, sr):
                continue
            tmp = V / "_tmp.wav"; wavfile.write(str(tmp), sr, (np.clip(y, -1, 1) * 32767).astype("int16"))
            words = ks.transcribe_words(str(tmp), model_size="small")
            stt = norm(normalize_tts_text("".join(w["word"] for w in words)))
            ratio = difflib.SequenceMatcher(None, norm(text), stt).ratio()
            if ratio >= 0.85:
                found = (k, thr, mg, fd, ratio, y, sr); break
        if found:
            break
    if not found:
        print("FAIL line", i, text); out.append(dict(i=i, ok=False)); continue
    k, thr, mg, fd, ratio, y, sr = found
    wavfile.write(str(V / f"gate_{i}.wav"), sr, (np.clip(y, -1, 1) * 32767).astype("int16"))
    print(f"line {i} OK k={k} thr={thr} margin={mg} fade={fd} ratio={ratio:.2f} dur={len(y)/sr:.2f}")
    out.append(dict(i=i, ok=True, k=k, thr=thr, margin=mg, fade=fd, ratio=round(ratio, 3)))
json.dump(out, open(V / "pick_report.json", "w"), ensure_ascii=False)
print("all_ok", all(o["ok"] for o in out))
