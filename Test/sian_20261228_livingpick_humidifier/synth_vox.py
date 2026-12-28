import json, sys, numpy as np, soundfile as sf, torch
sys.path.insert(0, r"D:/shorts-maker/Test/sian_20261227_econ_gdp_rate")
from voxcpm import VoxCPM
OUT = r"D:/shorts-maker/Test/sian_20261228_livingpick_humidifier"
REF = r"D:\tools\tts_compare\out\clean_ref.wav"
RT = "한국은행은 기준금리를 영쩜이오퍼센트포인트 올리면, 가계와 기업의 이자 부담이 합쳐서 약 칠조 원 늘어난다고 봅니다."
lines = [l.strip() for l in open(OUT + "/tts_text.txt", encoding="utf-8") if l.strip()]
m = VoxCPM.from_pretrained("models/VoxCPM2", load_denoiser=False, optimize=False)
sr = m.tts_model.sample_rate; segs = []; times = []
gap = np.zeros(int(sr * 0.25), dtype="float32"); t = 0.0
for i, l in enumerate(lines):
    torch.manual_seed(1000 + i)
    w = np.asarray(m.generate(text=l, reference_wav_path=REF, prompt_wav_path=REF, prompt_text=RT, cfg_value=2.0, inference_timesteps=10), dtype="float32")
    times.append([round(t, 2), round(t + len(w) / sr, 2)]); t += len(w) / sr + 0.25
    segs += [w, gap]; print(i, times[-1], flush=True)
y = np.concatenate(segs); sf.write(OUT + "/voice.wav", y, sr)
json.dump({"times": times, "total": len(y) / sr}, open(OUT + "/times.json", "w")); print("total", len(y) / sr)
