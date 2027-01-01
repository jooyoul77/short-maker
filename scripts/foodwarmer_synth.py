import os
import json
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from voxcpm import VoxCPM

sys.path.insert(0, r"D:/shorts-maker")
from studio.pipeline.number_ko import normalize_tts_text

INPUT_PATH = Path(os.environ.get("FW_SCRIPT", r"D:/shorts-maker/work/cupwarmer_foodwarmer/short_script_v3.txt"))
OUT = Path(os.environ.get("FW_WD", r"D:/shorts-maker/work/foodwarmer_v4")) / "vox"
OUT.mkdir(parents=True, exist_ok=True)

REF = r"D:\tools\tts_compare\out\clean_ref.wav"
RT = "한국은행은 기준금리를 영쩜이오퍼센트포인트 올리면, 가계와 기업의 이자 부담이 합쳐서 약 칠조 원 늘어난다고 봅니다."

lines = []
with open(INPUT_PATH, "r", encoding="utf-8") as f:
    for l in f:
        stripped = l.strip()
        if stripped:
            lines.append(stripped)

with open(OUT / "script.txt", "w", encoding="utf-8") as f:
    for l in lines:
        f.write(l + "\n")

tts_lines = [normalize_tts_text(l) for l in lines]
with open(OUT / "tts_text.txt", "w", encoding="utf-8") as f:
    for l in tts_lines:
        f.write(l + "\n")

print("Loading VoxCPM2 model...")
sys.stdout.flush()
m = VoxCPM.from_pretrained("models/VoxCPM2", load_denoiser=False, optimize=False)
sr = m.tts_model.sample_rate

n = len(lines)
import os
ONLY = {int(x) for x in os.environ.get("FW_ONLY", "").split(",") if x}
K0 = int(os.environ.get("FW_K0", "0"))  # 추가 후보용 시작 번호(기본 0)
for i, tts_line in enumerate(tts_lines):
    if ONLY and i not in ONLY:
        continue
    seeds = [1000 * (K0 + j + 1) + i for j in range(3)]
    for j, s in enumerate(seeds):
        k = K0 + j
        torch.manual_seed(s)
        w = np.asarray(
            m.generate(
                text=tts_line + os.environ.get("FW_SUFFIX", ""),
                reference_wav_path=REF,
                prompt_wav_path=REF,
                prompt_text=RT,
                cfg_value=2.0,
                inference_timesteps=10
            ),
            dtype="float32"
        )
        out_file = OUT / f"raw_{i}_{k}.wav"
        sf.write(out_file, w, sr)
    print(f"Processed line {i+1}/{n}")
    sys.stdout.flush()

meta = {"sr": int(sr), "n": n}
with open(OUT / "meta.json", "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)

print("Synthesis complete.")
sys.stdout.flush()
