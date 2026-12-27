"""숨소리 근본해결: 원본 VoxCPM2 raw 컷 → 에너지 기반 숨소리 구간 mute-only(길이 불변) + 전/후 Whisper 글자 일치 게이트(실패 시 보호마진 확장 재시도)."""
import sys, json, re, subprocess
import numpy as np
sys.path.insert(0, r"D:/shorts-maker/Test/audio_utils")
import auto_debreath as ad
from pathlib import Path
HERE = Path(__file__).parent; V = HERE.parent/"vox"; SR = 48000
OUT_MP3 = Path(r"D:/shorts_preview/econ_20261227_voice_solved.mp3")
OUT_JSON = Path(r"D:/shorts_preview/econ_20261227_voice_solved.json")

def load(p):
    t = HERE/(Path(p).stem+"_48k.wav"); ad._ffmpeg_to_wav(Path(p), t, SR); return ad.read_wav(t)[0]

def trim_idx(g):  # 제작 때(trim_audio.py)와 동일한 컷 자르기 인덱스 (gate_i 기준)
    h = int(SR*.01); n = len(g)//h
    rms = np.array([np.sqrt(np.mean(g[k*h:(k+1)*h]**2)+1e-12) for k in range(n)]); db = 20*np.log10(rms)
    act = np.where(db > db.max()-38)[0]
    return max(0, act[0]*h-int(.12*SR)), min(len(g), (act[-1]+1)*h+int(.30*SR))

def plan(x, guard_on, min_run=0.12, rel=26.0, guard_off=0.03):
    """말소리 임계(T=p99-rel dB) 미만이 min_run 이상 이어지는 구간 = 숨소리/무음 → 시작 guard_off, 끝 guard_on 만큼 보호하고 mute."""
    h = int(SR*.01); n = len(x)//h
    db = 20*np.log10(np.sqrt((x[:n*h].reshape(n, h)**2).mean(1))+1e-9)
    T = np.percentile(db, 99)-rel; low = db < T
    segs = []; k = 0
    while k < n:
        if low[k]:
            j = k
            while j < n and low[j]: j += 1
            if (j-k)*.01 >= min_run:
                a = k*.01+(guard_off if k > 0 else 0); b = j*.01-(guard_on if j < n else 0)
                if b > a: segs.append({"start": round(a, 3), "end": round(b, 3), "kind": "breath"})
                sb = max(b, a)
                if j < n and j*.01-.05 > sb+.02: segs.append({"start": round(sb, 3), "end": round(j*.01-.05, 3), "kind": "soft"})
            k = j
        else: k += 1
    return segs, float(T)

def apply_plan(x, segs, g=0.05, fade=0.015):
    y = ad.apply_silence(x, SR, ad.merge([s for s in segs if s["kind"] != "soft"]))
    G = np.ones(len(x), dtype=np.float32); f = int(fade*SR)
    for s in segs:
        if s["kind"] != "soft": continue
        a, b = int(s["start"]*SR), int(s["end"]*SR)
        G[a:b] = np.minimum(G[a:b], g)
        G[max(0, a-f):a] = np.minimum(G[max(0, a-f):a], np.linspace(1, g, a-max(0, a-f), dtype=np.float32))
        G[b:b+f] = np.minimum(G[b:b+f], np.linspace(g, 1, len(G[b:b+f]), dtype=np.float32))
    return y*G

def norm(s): return re.sub(r"[^0-9A-Za-z가-힣]", "", s)
def whisper(x, tag):
    p = HERE/f"w_{tag}.wav"; ad.write_wav(p, x, SR)
    return norm("".join(w["word"] for w in ad.transcribe_words(p, "small")))
def residual(x, T):  # 숨소리 잔류: 말소리 임계 아래·-70dB 위 에너지가 120ms+ 이어지는 곳
    h = int(SR*.01); n = len(x)//h
    db = 20*np.log10(np.sqrt((x[:n*h].reshape(n, h)**2).mean(1))+1e-9); m = (db < T) & (db > -70)
    best = run = 0
    for v in m: run = run+1 if v else 0; best = max(best, run)
    return best*10

LADDER = (0.06, 0.10, 0.14, 0.20)
raws = []
for i in range(6):
    raw = load(V/f"raw_{i}.wav"); gate = load(V/f"gate_{i}.wav"); a, b = trim_idx(gate); raws.append(raw[a:b])
F0 = [whisper(r, f"b{i}") for i, r in enumerate(raws)]
for floor_g in LADDER:
    base, res, rep_cuts = [], [], []
    for i in range(6):
        raw, f0 = raws[i], F0[i]
        for guard in [g for g in LADDER if g >= floor_g]:
            segs, T = plan(raw, guard)
            y = apply_plan(raw, segs)
            f1 = whisper(y, f"a{i}")
            ok = (f0 == f1) and len(y) == len(raw)
            print(floor_g, i, "guard", guard, "mute", len(segs), "OK" if ok else f"FAIL", flush=True)
            if ok: break
        base.append(raw); res.append(y)
        rep_cuts.append({"cut": i, "guard_on": guard, "segments": segs, "note": "breath=0볼륨, soft=-26dB(보호마진 안쪽 잔여 숨꼬리)", "T_db": round(T, 1), "whisper_before": f0, "whisper_after": f1,
                         "gate_pass": ok, "residual_before_ms": residual(raw, T), "residual_after_ms": residual(y, T)})
    if whisper(np.concatenate(base), "Ball") == whisper(np.concatenate(res), "Rall") and all(c["gate_pass"] for c in rep_cuts): break
    print("전체 이어붙인 Whisper 불일치 → 보호 마진 확장", flush=True)
B, R = np.concatenate(base), np.concatenate(res)
ad.write_wav(HERE/"base.wav", B, SR); ad.write_wav(HERE/"res.wav", R, SR)
LN = "loudnorm=I=-16:TP=-2"
for n, o in (("base", HERE/"base.mp3"), ("res", OUT_MP3)):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(HERE/f"{n}.wav"), "-af", LN, "-b:a", "192k", str(o)], check=True)
dur = lambda p: float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).decode())
db_, dr_ = dur(HERE/"base.mp3"), dur(OUT_MP3)
# 전체 이어붙인 결과 전/후 Whisper (경계 포함) 최종 게이트
fb, fr = whisper(B, "Ball"), whisper(R, "Rall")
rep = {"source": "vox/raw_0..5.wav (VoxCPM2 원본 컷, 제작 trim 인덱스 동일)", "method": "mute-only(에너지 기반 숨소리 구간 0 덮기, 20ms 페이드, 길이 불변)",
       "base_len_sec": round(db_, 3), "result_len_sec": round(dr_, 3), "len_diff_sec": round(abs(dr_-db_), 3),
       "production_voice_final_sec": round(dur(HERE.parent/"voice_final.mp3"), 3),
       "whisper_all_before": fb, "whisper_all_after": fr, "whisper_all_match": fb == fr,
       "cuts": rep_cuts, "pass": fb == fr and abs(dr_-db_) <= .05 and all(c["gate_pass"] for c in rep_cuts)}
OUT_JSON.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: rep[k] for k in ("base_len_sec", "result_len_sec", "len_diff_sec", "production_voice_final_sec", "whisper_all_match", "pass")}, ensure_ascii=False))
print([(c["cut"], c["guard_on"], c["residual_before_ms"], c["residual_after_ms"]) for c in rep_cuts])
