import sys, numpy as np
sys.path.insert(0, r"D:/shorts-maker/Test/audio_utils")
import auto_debreath as ad
from pathlib import Path
def prof(i,a,b,step=.02):
    x, sr = ad.read_wav(Path("fix")/f"r{i}.wav"); h=int(sr*step)
    s=int(a*sr); n=int((b-a)/step)
    print(i,a,b," ".join(f"{20*np.log10(np.sqrt((x[s+k*h:s+(k+1)*h]**2).mean())+1e-9):.0f}" for k in range(n)))
for i in (0,3,4): prof(i,0.0,1.0)
prof(1,7.7,8.8); prof(2,6.2,7.0); prof(4,4.1,4.8); prof(5,7.5,8.5)
for i in (1,2,3,4): prof(i,0.4,0.9)
