"""10초 SFX+전환 데모 mp4 -> D:\\shorts_preview\\sfx_lego_demo.mp4 (ducking.json 프리셋 적용)"""
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; A = ROOT / "assets" / "sfx_lego"
OUT = Path(r"D:\shorts_preview\sfx_lego_demo.mp4"); D, T = 2.4, 0.5   # 5*2.4-4*0.5 = 10s
FONT = "C\\:/Windows/Fonts/malgun.ttf"
clips = [("0f1b3d","속보 · 하드 컷"),("5a1030","좌우 와이프"),("0b4a3a","스포트라이트 줌"),("3a2a6a","페이드 쓰루"),("6a3a0a","스플릿 대결")]
trans = ["wipeleft", "circleopen", "fade", "vertopen"]
# (sfx, 시작초)  전환 시작 = 1.9,3.8,5.7,7.6 / SFX 는 전환 -0.1초 선행
sfx = [("impact_boom",0.0),("trans_whoosh",1.8),("trans_shutter",3.7),("data_ding",5.9),("trans_glitch",7.5)]
bgm_expr = "sine=f=110:d=10,volume=0.5[b1];sine=f=165:d=10,volume=0.3[b2];[b1][b2]amix=inputs=2:normalize=0"
cmd = ["ffmpeg","-y","-loglevel","error"]
for c,_ in clips: cmd += ["-f","lavfi","-i",f"color=c=0x{c}:s=540x960:r=30:d={D}"]
for s,_ in sfx: cmd += ["-i",str(A/f"{s}.wav")]
v = []
for i,(c,txt) in enumerate(clips):
    v.append(f"[{i}:v]drawtext=fontfile='{FONT}':text='{txt}':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=(h-text_h)/2[v{i}]")
prev="v0"
for i,tr in enumerate(trans):
    v.append(f"[{prev}][v{i+1}]xfade=transition={tr}:duration={T}:offset={(i+1)*(D-T)}[x{i}]"); prev=f"x{i}"
a=[]
for i,(s,st) in enumerate(sfx): a.append(f"[{5+i}:a]adelay={int(st*1000)}|{int(st*1000)}[s{i}]")
a.append("".join(f"[s{i}]" for i in range(5))+"amix=inputs=5:normalize=0[sfxm]")
a.append(f"{bgm_expr},volume=-18dB[bgm]")
a.append("[sfxm]asplit[sc][sx];[bgm][sc]sidechaincompress=threshold=0.03:ratio=6:attack=5:release=250[bd];[bd][sx]amix=inputs=2:normalize=0,alimiter=limit=0.84,aresample=44100[aout]")
cmd += ["-filter_complex",";".join(v+a),"-map",f"[{prev}]","-map","[aout]","-t","10","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k",str(OUT)]
OUT.parent.mkdir(parents=True,exist_ok=True)
r = subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8")
print(r.stderr[-1500:] or "ok", OUT); sys.exit(r.returncode)
