import sys, json
sys.path.insert(0, r"D:/shorts-maker/Test/audio_utils")
import auto_debreath as ad
from pathlib import Path
V = Path("vox"); out = {}
for i in range(6):
    p = Path("fix")/f"r{i}.wav"; ad._ffmpeg_to_wav(V/f"raw_{i}.wav", p)
    x, sr = ad.read_wav(p)
    words = ad.transcribe_words(p, "small")
    out[i] = {"sr": sr, "dur": len(x)/sr, "words": words}
    print(i, round(len(x)/sr,2), " ".join(f"{w['word']}[{w['start']:.2f}-{w['end']:.2f}]" for w in words), flush=True)
json.dump(out, open("fix/words_raw.json", "w"), ensure_ascii=False)
