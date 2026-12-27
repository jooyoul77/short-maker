import sys, json, wave, subprocess, numpy as np, soundfile as sf
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R))
from ai_gateway import kinetic_subs as ks
D = Path(__file__).parent; V = D/"vox"
PAD_HEAD, PAD_TAIL = 0.12, 0.30
segs=[]; info=[]
for i in range(6):
    w, sr = sf.read(V/f"gate_{i}.wav", dtype="float32")
    h = int(sr*.01); n = len(w)//h
    rms = np.array([np.sqrt(np.mean(w[k*h:(k+1)*h]**2)+1e-12) for k in range(n)]); db = 20*np.log10(rms)
    act = np.where(db > db.max()-38)[0]
    a = max(0, act[0]*h - int(PAD_HEAD*sr)); b = min(len(w), (act[-1]+1)*h + int(PAD_TAIL*sr))
    y = w[a:b].copy(); f=int(.012*sr); y[:f]*=np.linspace(0,1,f); y[-f:]*=np.linspace(1,0,f)
    sf.write(V/f"trim_{i}.wav", y, sr); info.append(dict(cut=i, raw=len(w)/sr, trimmed=len(y)/sr))
    print(info[-1])
(V/"list_trim.txt").write_text("".join(f"file 'trim_{i}.wav'\n" for i in range(6)))
subprocess.run(["ffmpeg","-hide_banner","-y","-f","concat","-safe","0","-i",str(V/"list_trim.txt"),"-af","loudnorm=I=-16:TP=-2","-b:a","192k",str(D/"voice_final.mp3")],check=True,capture_output=True)
SC=[0.0]
for i in range(6): SC.append(SC[-1]+info[i]["trimmed"])
words=[]
for i in range(6):
    ws = ks.transcribe_words(str(V/f"trim_{i}.wav"), model_size="small")
    for x in ws: words.append(dict(cut=i, word=x["word"].strip(), s=round(SC[i]+x["start"],2), e=round(SC[i]+x["end"],2)))
json.dump(dict(SC=[round(s,2) for s in SC], words=words), open(D/"timing.json","w",encoding="utf8"), ensure_ascii=False, indent=1)
print("SC", [round(s,2) for s in SC])
for x in words: print(x["cut"], x["s"], x["e"], x["word"])
