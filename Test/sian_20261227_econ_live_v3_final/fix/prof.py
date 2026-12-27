import sys, numpy as np
sys.path.insert(0, r"D:/shorts-maker/Test/audio_utils")
import auto_debreath as ad
from pathlib import Path
for i in range(6):
    x, sr = ad.read_wav(Path("fix")/f"r{i}.wav")
    h = int(sr*.05); n = len(x)//h
    seg = x[:n*h].reshape(n,h)
    db = 20*np.log10(np.sqrt((seg**2).mean(1))+1e-9)
    zc = (np.abs(np.diff(np.sign(seg),axis=1))>0).mean(1)
    print(i, "peak", round(db.max(),1))
    print(" head", " ".join(f"{d:.0f}/{z:.2f}" for d,z in zip(db[:14],zc[:14])))
    print(" tail", " ".join(f"{d:.0f}/{z:.2f}" for d,z in zip(db[-8:],zc[-8:])))
