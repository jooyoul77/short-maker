"""#8030531167 us10y v4 6컷 VoxCPM2 풀 합성 + 후처리(30ms 보호·15ms 페이드·-45dB 이하). cwd=D:/tools/tts_compare"""
import json, re, sys, time, torch, numpy as np, soundfile as sf
from voxcpm import VoxCPM
OUT = r"D:/shorts-maker/Test/sian_20261227_econ_gdp_rate/vox"
REF = r"D:\tools\tts_compare\out\clean_ref.wav"
RT = "한국은행은 기준금리를 영쩜이오퍼센트포인트 올리면, 가계와 기업의 이자 부담이 합쳐서 약 칠조 원 늘어난다고 봅니다."
lines = open(r"D:/shorts-maker/Test/sian_20261227_econ_gdp_rate/tts_text_src.txt", encoding="utf-8").read().split("\n")
lines = [l.replace(",", "").replace("  ", " ").strip() for l in lines]
open(OUT + "/tts_text.txt", "w", encoding="utf-8").write("\n".join(lines))

def db(x): return 20 * np.log10(x + 1e-9)
def gate(x, sr, prot_ms=30, fade_ms=15, target=-45.0):
    h = int(sr * .01); n = len(x); nf = n // h
    rms = np.array([np.sqrt(np.mean(x[i*h:(i+1)*h] ** 2) + 1e-12) for i in range(nf)])
    d = db(rms); sp = d > np.percentile(d, 95) - 30
    k = round(prot_ms / 10); prot = sp.copy()
    for s in range(1, k + 1):
        prot[:-s] |= sp[s:]; prot[s:] |= sp[:-s]
    tgt = 10 ** (target / 20) * 0.7
    g = np.where(prot, 1.0, np.minimum(1.0, tgt / rms))
    gs = np.pad(np.repeat(g, h), (0, n - nf * h), constant_values=1.0)
    f = int(sr * fade_ms / 1000); gs = np.convolve(np.pad(gs, (f//2, f//2), mode="edge"), np.ones(f)/f, mode="valid")[:n]
    return x * gs, prot

def floor(x, sr, prot):
    h = int(sr * .01); r = np.array([np.sqrt(np.mean(x[i*h:(i+1)*h] ** 2) + 1e-12) for i in range(len(prot))])
    m = ~prot[:len(r)]
    return float(db(r[m]).max()) if m.any() else None

import os
if os.environ.get('GATE_ONLY'):
    rep={}
    for i in range(len(lines)):
        w,sr=sf.read(f'{OUT}/raw_{i}.wav',dtype='float32'); y,prot=gate(w,sr); sf.write(f'{OUT}/gate_{i}.wav',y,sr)
        rep[i]=dict(sec=len(w)/sr,same_len=len(w)==len(y),floor_before=floor(w,sr,prot),floor_after=floor(y,sr,prot),peak_in=float(np.abs(w).max()),peak_out=float(np.abs(y).max()),prot_frac=float(prot.mean())); print(i,rep[i])
    json.dump(rep,open(OUT+'/gate_report.json','w'),indent=1); sys.exit()
torch.cuda.reset_peak_memory_stats()
m = VoxCPM.from_pretrained("models/VoxCPM2", load_denoiser=False, optimize=False)
sr = m.tts_model.sample_rate; rep = json.load(open(OUT+"/synth_report_v1.json")); rep = {int(k) if k.isdigit() else k: v for k, v in rep.items()}
for i, t in enumerate(lines):
    if i not in (2, 4): continue
    torch.manual_seed(1000 + i); t0 = time.time()
    w = np.asarray(m.generate(text=t, reference_wav_path=REF, prompt_wav_path=REF, prompt_text=RT, cfg_value=2.0, inference_timesteps=10), dtype="float32")
    sf.write(f"{OUT}/raw_{i}.wav", w, sr)
    y, prot = gate(w, sr); sf.write(f"{OUT}/gate_{i}.wav", y, sr)
    rep[i] = dict(sec=len(w)/sr, same_len=len(w) == len(y), gen=time.time()-t0, floor_before=floor(w, sr, prot), floor_after=floor(y, sr, prot), peak_in=float(np.abs(w).max()), peak_out=float(np.abs(y).max()))
    print(i, rep[i], flush=True)
rep["vram_peak_gb"] = torch.cuda.max_memory_allocated() / 1e9
del m; torch.cuda.empty_cache(); rep["vram_after_gb"] = torch.cuda.memory_allocated() / 1e9
json.dump(rep, open(OUT + "/synth_report.json", "w"), indent=1); print(rep)
