"""gh_hot5 음성 샘플: VoxCPM2+clean_ref, 줄별 합성→숨소리 무음 게이트→0.3s 간격 결합. cwd=D:/tools/tts_compare"""
import sys, torch, numpy as np, soundfile as sf
sys.path.insert(0, r"D:/shorts-maker/Test/sian_20261227_econ_gdp_rate")
from voxcpm import VoxCPM
OUT = r"D:/shorts_preview/gh_hot5_voice_sample_20261227"
REF = r"D:\tools\tts_compare\out\clean_ref.wav"
RT = "한국은행은 기준금리를 영쩜이오퍼센트포인트 올리면, 가계와 기업의 이자 부담이 합쳐서 약 칠조 원 늘어난다고 봅니다."
lines = [l.replace(",", "").strip() for l in open(OUT + "/script_tts.txt", encoding="utf-8").read().split("\n") if l.strip()]
def db(x): return 20*np.log10(x+1e-9)
def gate(x, sr, prot_ms=30, fade_ms=15, target=-45.0):
    h=int(sr*.01); n=len(x); nf=n//h
    rms=np.array([np.sqrt(np.mean(x[i*h:(i+1)*h]**2)+1e-12) for i in range(nf)])
    d=db(rms); sp=d>np.percentile(d,95)-30; k=round(prot_ms/10); prot=sp.copy()
    for s in range(1,k+1):
        prot[:-s]|=sp[s:]; prot[s:]|=sp[:-s]
    tgt=10**(target/20)*0.7; g=np.where(prot,1.0,np.minimum(1.0,tgt/rms))
    gs=np.pad(np.repeat(g,h),(0,n-nf*h),constant_values=1.0)
    f=int(sr*fade_ms/1000); gs=np.convolve(np.pad(gs,(f//2,f//2),mode="edge"),np.ones(f)/f,mode="valid")[:n]
    return x*gs
m = VoxCPM.from_pretrained("models/VoxCPM2", load_denoiser=False, optimize=False)
sr = m.tts_model.sample_rate; parts=[]
for i,t in enumerate(lines):
    torch.manual_seed(1000+i)
    w=np.asarray(m.generate(text=t,reference_wav_path=REF,prompt_wav_path=REF,prompt_text=RT,cfg_value=2.0,inference_timesteps=10),dtype="float32")
    parts += [gate(w,sr), np.zeros(int(sr*0.3),dtype="float32")]; print(i,len(w)/sr,flush=True)
sf.write(OUT+"/voice_gh_hot5_sample.wav", np.concatenate(parts[:-1]), sr)
