import sys,json,time,subprocess
sys.path.insert(0,'repo');sys.path.insert(0,'repo/third_party/Matcha-TTS')
import numpy as np,soundfile as sf,torch
lines=json.load(open("../voxcpm2/lines.json",encoding="utf-8"))
# 프롬프트 음원: VoxCPM2가 설명문으로 합성한 가상 화자(실존 인물 아님) 첫 줄 3.36초
w,sr0=sf.read("../voxcpm2/vox_raw.wav");sf.write("prompt.wav",w[:int(sr0*3.36)],sr0)
import torchaudio
from cosyvoice.cli.cosyvoice import CosyVoice2
from cosyvoice.utils.file_utils import load_wav
t0=time.time()
m=CosyVoice2("../../models_audio/FunAudioLLM__CosyVoice2-0.5B",load_jit=False,load_trt=False,fp16=True)
load=time.time()-t0;torch.cuda.reset_peak_memory_stats()
inst="请用自然、沉稳的新闻播报语气,语速适中,句子中间自然换气。<|endofprompt|>"
sr=m.sample_rate;parts=[];res=[]
for i,l in enumerate(lines):
    t=time.time();o=[x['tts_speech'].squeeze().numpy() for x in m.inference_instruct2(l,inst,"prompt.wav",stream=False)]
    d=time.time()-t;a=np.concatenate(o);parts+= [a,np.zeros(int(sr*0.35))]
    res.append({"i":i,"sec":round(len(a)/sr,2),"gen":round(d,2)});print(res[-1],flush=True)
sf.write("cosy_raw.wav",np.concatenate(parts),sr)
subprocess.run(["ffmpeg","-y","-loglevel","error","-i","cosy_raw.wav","-ar","48000","-ac","1","-af","loudnorm=I=-16:TP=-1.5:LRA=11","cosy_n.wav"],check=True)
subprocess.run(["ffmpeg","-y","-loglevel","error","-i","cosy_n.wav","-c:a","libmp3lame","-b:a","192k","cosyvoice2_sample.mp3"],check=True)
print("RESULT",json.dumps({"sr":sr,"load":round(load,1),"peak_alloc_mb":torch.cuda.max_memory_allocated()>>20,"peak_reserved_mb":torch.cuda.max_memory_reserved()>>20,"lines":res}))
