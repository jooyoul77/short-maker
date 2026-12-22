import json,random,time,subprocess,numpy as np,soundfile as sf,torch
lines=json.load(open("lines.json",encoding="utf-8"))
descs={
 "anchor_m":"40대 남성, 정통 저녁 뉴스 메인 앵커, 굵고 안정적인 중저음, 또렷한 한국어 발음, 절제된 억양과 명확한 문장 맺음, 신뢰감 있는 보도 톤",
 "anchor_f":"30대 중반 여성, 정통 경제 뉴스 아나운서, 맑고 단정한 중음, 또렷한 딕션, 차분하고 권위 있는 브리핑 리듬",
}
from voxcpm import VoxCPM
m=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False)
sr=m.tts_model.sample_rate
for k,d in descs.items():
    parts=[]
    for i,l in enumerate(lines):
        w=np.asarray(m.generate(text=f"({d}){l}",cfg_value=2.0,inference_timesteps=10)).squeeze()
        parts+=[w,np.zeros(int(sr*0.30))]
        print(k,i,round(len(w)/sr,2),flush=True)
    sf.write(f"{k}_raw.wav",np.concatenate(parts),sr)
def norm(i,o): subprocess.run(["ffmpeg","-y","-loglevel","error","-i",i,"-ar","48000","-ac","1","-af","loudnorm=I=-16:TP=-1.5:LRA=11",o],check=True)
order=list(descs);random.shuffle(order);key={}
for L,n in zip("AB",order):
    norm(f"{n}_raw.wav",f"{n}_n.wav")
    subprocess.run(["ffmpeg","-y","-loglevel","error","-i",f"{n}_n.wav","-c:a","libmp3lame","-b:a","192k",f"blind2_{L}.mp3"],check=True)
    key[L]=n
json.dump(key,open("answer_key_v2.json","w"));print("KEY",key)
