import json,subprocess,numpy as np,os,re,shutil
from PIL import Image,ImageDraw,ImageFont
N="issue_20261212_shutdown_senate_"
D="G:/내 드라이브/shorts-queue/rendered/"
W="work/issue_issue_20261212_shutdown_senate_v5/shorts/"
v4=D+N+"v4_final.mp4"; v5=W+N+"v5_final.mp4"
v4j=json.load(open(D+N+"v4_verify.json",encoding="utf-8"))
def pcm(p):
    r=subprocess.run(["ffmpeg","-v","error","-i",p,"-vn","-ac","1","-ar","48000","-f","s16le","-"],capture_output=True,check=True)
    return np.frombuffer(r.stdout,dtype=np.int16).astype(float)
a,b=pcm(v4),pcm(v5); n=min(len(a),len(b))
corr=float(np.corrcoef(a[:n],b[:n])[0,1])
def probe(p):
    r=subprocess.run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_read_frames","-show_entries","format=duration","-of","json",p],capture_output=True,text=True).stdout
    j=json.loads(r);s=j["streams"][0];return dict(duration=round(float(j["format"]["duration"]),2),frames=int(s["nb_read_frames"]),size=f"{s['width']}x{s['height']}",fps=s["r_frame_rate"])
pr=probe(v5)
def frame(p,t,out):
    subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",p,"-frames:v","1",out],check=True)
    return Image.open(out).convert("RGB")
os.makedirs(W+"frames",exist_ok=True);os.makedirs("check",exist_ok=True)
ft=v4j["frame_times"]
# pip diff
pd=[];crops=[]
for t in (10.0,20.0,30.0):
    f4=np.asarray(frame(v4,t,"check/_a.png"),float);f5=np.asarray(frame(v5,t,"check/_b.png"),float)
    d=abs(f4-f5).mean(2)
    pip=d[1060:1400,680:1020]; m=np.ones(d.shape,bool);m[1060:1400,680:1020]=False
    c=pip[100:240,100:240].mean()  # face center
    pd.append(dict(t=t,pip_mad=round(float(pip.mean()),3),face_center_mad=round(float(c),3),outside_mad=round(float(d[m].mean()),4)))
    if t==20.0: crops=[Image.fromarray(f4[1060:1400,680:1020].astype('uint8')),Image.fromarray(f5[1060:1400,680:1020].astype('uint8'))]
# compare image
cv=Image.new("RGB",(700,380),"white");cv.paste(crops[0],(10,30));cv.paste(crops[1],(350,30))
dr=ImageDraw.Draw(cv)
try: fnt=ImageFont.truetype("C:/Windows/Fonts/malgun.ttf",20)
except: fnt=None
dr.text((10,5),"v4 (default)",fill="black",font=fnt);dr.text((350,5),"v5 (serious)",fill="black",font=fnt)
cv.save("check/anchor_v4_vs_v5.png")
# frames
tot=pr["duration"]
names={"hook":0.5,"num_cut":ft["num_cut"],"close":ft["close"],"last":round(tot-0.1,2),"anchor":ft["anchor"]}
for k,t in names.items():
    im=frame(v5,t,"check/_c.png")
    if k=="last": last=im
    if k=="anchor": im=im.crop((580,960,1080,1460)).resize((680,680))
    else: im=im.resize((540,960))
    im.save(f"{W}frames/{N}v5_{k}.png")
# last frame bbox
arr=np.asarray(last);band=arr[1440:1700]
mask=(band>235).all(2);ys,xs=np.where(mask)
bbox=[int(xs.min()),int(ys.min())+1440,int(xs.max()),int(ys.max())+1440]
clipped=not(bbox[0]>=40 and bbox[2]<=1040 and bbox[1]>=1430 and bbox[3]<=1700)
srt4=open(D+N+"v4.srt",encoding="utf-8").read();srt5=open(W+N+"v5.srt",encoding="utf-8").read()
out=run=json.load(open("check/_out.json",encoding="utf-8")) if os.path.exists("check/_out.json") else {}
ver=dict(name=N+"v5",**pr,duration_diff_vs_v4=round(abs(pr["duration"]-v4j["duration"]),2),
 audio_same_as_v4=dict(samples_v4=len(a),samples_v5=len(b),sample_diff=len(a)-len(b),pearson=round(corr,6)),
 anchor=dict(mode="pip",mood="serious",loop="rendered/anchor_real_desk_serious_loop_5s.mp4",src="assets/anchor/anchor_real_desk_serious_9x16.png"),
 anchor_pip_diff=pd,srt_identical_to_v4=srt4==srt5,
 last_frame=dict(bbox=bbox,clipped=clipped,v4_bbox=v4j["last_frame"]["bbox"]),
 anchor_l1=json.load(open("check/anchor_l1.json")),frame_times=names)
json.dump(ver,open(W+N+"v5_verify.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
print(json.dumps(ver,ensure_ascii=False,indent=1))
