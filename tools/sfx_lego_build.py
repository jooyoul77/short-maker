"""SFX 레고 20종 자체 합성(numpy, CC0 상당·외부 음원 0) + catalog.json 생성.
사용: python tools/sfx_lego_build.py   -> assets/sfx_lego/*.wav, catalog.json, ducking.json"""
from __future__ import annotations
import json, wave
from pathlib import Path
import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "assets" / "sfx_lego"
rng = np.random.default_rng(7)

def t(d): return np.arange(int(round(SR * d))) / SR
def env(x, a=0.003, r=None):
    d = len(x) / SR; r = r or d * 0.6
    tt = np.arange(len(x)) / SR
    e = np.minimum(1, tt / a) * np.exp(-tt / max(r, 1e-3) * 3)
    return x * e
def noise(d): return rng.standard_normal(int(round(SR * d)))
def lp(x, fc):
    a = np.exp(-2 * np.pi * fc / SR); y = np.zeros_like(x); s = 0.0
    for i, v in enumerate(x): s = (1 - a) * v + a * s; y[i] = s
    return y
def hp(x, fc): return x - lp(x, fc)
def sine(f, d): 
    f = np.broadcast_to(f, (int(round(SR*d)),)) if np.isscalar(f) else f
    return np.sin(2 * np.pi * np.cumsum(f) / SR)
def sweep(f0, f1, d, exp=True):
    n = int(round(SR * d)); k = np.linspace(0, 1, n)
    return f0 * (f1 / f0) ** k if exp else f0 + (f1 - f0) * k
def place(parts, total):
    y = np.zeros(int(SR * total))
    for off, s in parts:
        i = int(SR * off); y[i:i + len(s)] += s[: len(y) - i]
    return y

def boom(): d=1.2; return env(sine(sweep(90,35,d),d)+0.3*lp(noise(d),200),0.002,0.35)
def thud(): d=0.25; return env(sine(sweep(160,60,d),d)+0.2*lp(noise(d),600),0.001,0.07)
def deep_bass(): d=1.6; return env(sine(48,d)+0.4*sine(96,d),0.02,0.9)
def slam(): d=0.7; return env(0.7*sine(sweep(120,40,d),d)+0.8*hp(noise(d),1500)*np.exp(-t(d)*30),0.001,0.25)
def sub_drop(): d=1.4; return env(sine(sweep(140,28,d,True),d),0.005,0.7)
def count_tick(): d=0.08; return env(sine(2400,d)*np.sign(sine(300,d)+1.5),0.0005,0.02)
def ding(): d=1.0; return env(sine(1568,d)+0.5*sine(2352,d)+0.25*sine(3136,d),0.002,0.35)
def pop(): d=0.15; return env(sine(sweep(900,250,d),d),0.001,0.04)
def typing():
    parts=[(i*0.09+rng.uniform(0,0.02), env(hp(noise(0.03),2500),0.0005,0.008)) for i in range(6)]
    return place(parts,0.62)
def warn_beep():
    b=env(np.sign(sine(1000,0.15))*0.5+0.5*sine(1000,0.15),0.002,0.5)*0.6
    return place([(0,b),(0.22,b),(0.44,b)],0.65)
def whoosh(): d=0.8; n=noise(d); k=np.sin(np.pi*np.linspace(0,1,len(n)))**2; return hp(lp(n,6000),400)*k
def glitch():
    d=0.45; y=np.zeros(int(round(SR*d)))
    for i in range(7):
        o=rng.uniform(0,d-0.07); s=env(np.sign(sine(rng.uniform(200,3000),0.06))*0.5+hp(noise(0.06),3000)*0.5,0.0005,0.03)
        j=int(o*SR); y[j:j+len(s)]+=s
    return y
def slide(): d=0.5; n=lp(noise(d),3000); return hp(n,800)*np.hanning(len(n))*1.5
def shutter():
    c=lambda: env(hp(noise(0.05),1800)+0.6*sine(sweep(900,300,0.05),0.05),0.0005,0.012)
    return place([(0,c()),(0.07,c()*0.8)],0.2)
def swoosh_up(): d=0.7; n=hp(noise(d),500)*np.linspace(0,1,int(round(SR*d)))**2; return lp(n,9000)*np.hanning(2*len(n))[:len(n)]*1.5
def clock_tick():
    k=lambda a: env(hp(noise(0.03),1500)+0.7*sine(1800,0.03),0.0003,0.008)*a
    return place([(0,k(1)),(0.5,k(0.7)),(1.0,k(1)),(1.5,k(0.7))],1.6)
def low_drone(): d=3.0; return (sine(55,d)+0.5*sine(55.5,d)+0.3*sine(110.7,d))*np.hanning(int(round(SR*d)))*0.5
def riser(): d=3.0; f=sweep(120,1800,d); return (0.6*sine(f,d)+0.4*hp(noise(d),600))*np.linspace(0,1,int(round(SR*d)))**1.5
def heartbeat():
    b=lambda: env(sine(sweep(80,45,0.14),0.14),0.003,0.05)
    return place([(0,b()),(0.18,b()*0.7),(0.9,b()),(1.08,b()*0.7)],1.4)
def stinger(): d=1.2; return env(sum(sine(f,d) for f in (233,247,370))*0.4+0.3*hp(noise(d),2000)*np.exp(-t(d)*8),0.002,0.5)

# (id, 카테고리, 한글명, 함수, 정규화dBFS(피크), 용도)
CAT = {"impact":"충격/임팩트","data":"데이터/차트","transition":"전환/움직임","suspense":"긴장/서스펜스"}
SPEC = [
 ("impact_boom","impact","둥",boom,"훅·제목 등장"),("impact_thud","impact","탁",thud,"숫자 착지"),
 ("impact_deep_bass","impact","딥베이스",deep_bass,"무게감 강조"),("impact_slam","impact","쾅",slam,"반전·결론 타격"),
 ("impact_sub_drop","impact","서브 드롭",sub_drop,"급락·충격 수치"),
 ("data_count_tick","data","카운트 틱",count_tick,"숫자 카운트업(반복)"),("data_ding","data","띠링",ding,"정답·핵심 수치"),
 ("data_pop","data","팝",pop,"막대·라벨 등장"),("data_typing","data","타자",typing,"자막·문장 타이핑"),
 ("data_warn_beep","data","경고 비프",warn_beep,"위험·속보 경고"),
 ("trans_whoosh","transition","우쉬",whoosh,"컷 전환 기본"),("trans_glitch","transition","글리치",glitch,"속보·충격 전환"),
 ("trans_slide","transition","슬라이드",slide,"와이프·패널 이동"),("trans_shutter","transition","셔터",shutter,"스포트라이트·캡처"),
 ("trans_swoosh_up","transition","상승 스우시",swoosh_up,"줌인·페이드 쓰루"),
 ("susp_clock_tick","suspense","시계 째깍",clock_tick,"카운트다운·대기"),("susp_low_drone","suspense","저음 드론",low_drone,"배경 긴장 깔기"),
 ("susp_riser","suspense","라이저",riser,"클라이맥스 직전"),("susp_heartbeat","suspense","심장박동",heartbeat,"위기 강조"),
 ("susp_stinger","suspense","스팅어",stinger,"불길한 반전"),
]

def main():
    OUT.mkdir(parents=True, exist_ok=True); items=[]
    for sid,cat,ko,fn,use in SPEC:
        y=fn().astype(float); y=np.nan_to_num(y)
        y=y-np.mean(y); y*=10**(-3/20)/max(np.max(np.abs(y)),1e-9)   # 피크 -3 dBFS
        n=int(0.005*SR); y[:n]*=np.linspace(0,1,n); y[-n:]*=np.linspace(1,0,n)
        pcm=(y*32767).astype("<i2")
        with wave.open(str(OUT/f"{sid}.wav"),"wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
        items.append({"id":sid,"file":f"{sid}.wav","category":cat,"category_ko":CAT[cat],"name_ko":ko,
          "duration_s":round(len(y)/SR,3),"peak_dbfs":-3.0,"use":use,
          "license":"CC0 (자체 합성, 외부 음원 없음)","source":"tools/sfx_lego_build.py (numpy 합성)","how":fn.__name__})
    (OUT/"catalog.json").write_text(json.dumps({"version":1,"sample_rate":SR,"count":len(items),"license":"CC0-equivalent / self-synthesized",
        "items":items},ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"ducking.json").write_text(json.dumps({"name":"lego_duck_v1","bgm_base_db":-18,"bgm_duck_to_db":-24,
        "sfx_peak_limit_db":-1.5,"sidechain":{"threshold":0.03,"ratio":6,"attack_ms":5,"release_ms":250},
        "ffmpeg_filter":"[bgm]volume=-18dB[b];[sfx]asplit[sc][sx];[b][sc]sidechaincompress=threshold=0.03:ratio=6:attack=5:release=250[bd];[bd][sx]amix=inputs=2:normalize=0,alimiter=limit=0.84"},
        ensure_ascii=False,indent=2),encoding="utf-8")
    print(len(items),"sfx ->",OUT)
if __name__=="__main__": main()
