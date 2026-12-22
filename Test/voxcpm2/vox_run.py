import json,sys,time,subprocess,numpy as np,soundfile as sf,torch
lines=json.load(open("lines.json",encoding="utf-8"))
desc="30대 후반 남성, 차분하고 신뢰감 있는 경제 라디오 진행자, 또렷한 발음, 낮은 톤, 자연스러운 호흡"
t0=time.time()
from voxcpm import VoxCPM
m=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False)
load=time.time()-t0
torch.cuda.reset_peak_memory_stats()
parts=[];sr=m.tts_model.sample_rate;res=[]
for i,l in enumerate(lines):
    t=time.time();w=m.generate(text=f"({desc}){l}",cfg_value=2.0,inference_timesteps=10)
    d=time.time()-t;w=np.asarray(w).squeeze();parts.append(w);parts.append(np.zeros(int(sr*0.35)))
    res.append({"i":i,"sec":round(len(w)/sr,2),"gen":round(d,2)});print(res[-1],flush=True)
sf.write("vox_raw.wav",np.concatenate(parts),sr)
print("RESULT",json.dumps({"sr":sr,"load":round(load,1),"peak_alloc_mb":torch.cuda.max_memory_allocated()>>20,"peak_reserved_mb":torch.cuda.max_memory_reserved()>>20,"lines":res}))
