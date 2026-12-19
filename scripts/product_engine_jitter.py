import subprocess, numpy as np, sys
ff=r"C:\Users\ohjoo\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.EXE"
def frames(path, a, b):
    raw = subprocess.run([ff,"-v","error","-i",path,"-vf",f"select='between(n,{a},{b-1})',format=gray","-fps_mode","passthrough","-f","rawvideo","-"],capture_output=True); raw=raw.stdout if not raw.stdout==b"" or print(raw.stderr[-300:]) else raw.stdout
    return np.frombuffer(raw,np.uint8).reshape(-1,1920,1080).astype(float)
def track(fr, x0):
    # 초기 위치 x0 근처 밝은 수직선의 서브픽셀 중심(가중 평균), 직전 프레임 위치를 따라간다
    xs=[]; x=x0
    for f in fr:
        row = f[900:1020].mean(0)
        lo,hi=int(max(0,x-25)),int(min(1080,x+25)); seg=row[lo:hi]-row[lo:hi].min()
        seg=np.where(seg>seg.max()*0.3,seg,0); x=lo+(seg*np.arange(hi-lo)).sum()/seg.sum(); xs.append(x)
    return np.array(xs)
for eng in ("remotion","ffmpeg"):
    fr = frames(f"{sys.argv[1]}/{eng}/video_noaudio.mp4", 0, 60)
    # 선택: 첫 프레임에서 좌측 영역 가장 밝은 선
    row=fr[0][900:1020].mean(0); x0=int(np.argmax(row[200:400]))+200
    xs=track(fr,x0); t=np.arange(len(xs)); c=np.polyfit(t,xs,5); res=xs-np.polyval(c,t)
    d2=np.diff(xs,2)
    print(eng, "rms잔차(px)=%.4f"%res.std(), "가속도 std(px/f²)=%.4f"%d2.std(), "max|잔차|=%.3f"%abs(res).max())
