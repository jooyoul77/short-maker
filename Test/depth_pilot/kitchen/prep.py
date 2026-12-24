import os, time, json
os.environ["HF_HOME"] = r"D:\shorts-maker\Test\depth_pilot\models"
import numpy as np, torch
from PIL import Image
from scipy.ndimage import gaussian_filter
from transformers import pipeline
t0=time.time()
img = Image.open("in_kitchen.jpg").convert("RGB")
pipe = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf", device=0)
p = pipe(img)["predicted_depth"]
d = torch.nn.functional.interpolate(p.reshape(1,1,*p.shape[-2:]).float(), size=img.size[::-1], mode="bicubic")[0,0].cpu().numpy()
d = (d-d.min())/(d.max()-d.min())
db = gaussian_filter(d, 2.0)
dy,dx = np.gradient(db)
g = np.sqrt(dx**2+dy**2); g = np.clip(g/np.percentile(g,99),0,1)
em = gaussian_filter(1-np.clip((g-0.15)/0.35,0,1),3)
dh = gaussian_filter(d,12)
dm = em*db+(1-em)*dh
H,W=dm.shape
yy,xx=np.mgrid[0:H,0:W]
bd=np.minimum(np.minimum(xx,W-1-xx)/ (0.07*W), np.minimum(yy,H-1-yy)/(0.07*H)); bd=np.clip(bd,0,1); bd=bd*bd*(3-2*bd)
dm=dm*bd+gaussian_filter(dm,60)*(1-bd)
import cv2
g8=np.array(img.convert('L'))
ed=cv2.Canny(g8,60,150)
ln=cv2.HoughLinesP(ed,1,np.pi/180,threshold=80,minLineLength=int(0.08*W),maxLineGap=6)
lm=np.zeros((H,W),np.uint8)
if ln is not None:
    for x1,y1,x2,y2 in ln[:,0]:
        a=abs(np.degrees(np.arctan2(y2-y1,x2-x1)))%180
        if min(a,abs(a-90),abs(a-180))<4: cv2.line(lm,(x1,y1),(x2,y2),255,3)
lm=gaussian_filter(cv2.dilate(lm,np.ones((9,9),np.uint8)).astype(float)/255,3)
dm=dm*(1-lm)+gaussian_filter(dm,8)*lm
print('straight lines',0 if ln is None else len(ln))
Image.fromarray((dm*65535).astype(np.uint16)).save("out/depth16.png")
k=6.0
dmy,dmx=np.gradient(gaussian_filter(dm,2))
n=np.dstack([-dmx*k*50,dmy*k*50,np.ones_like(dm)]); n/=np.linalg.norm(n,axis=2,keepdims=True)
Image.fromarray(((n*.5+.5)*255).astype(np.uint8)).save("out/normal.png")
Image.fromarray((d*255).astype(np.uint8)).save("out/depth8.png")
json.dump({"total_s":time.time()-t0,"size":img.size},open("out/timing.json","w"))
print(time.time()-t0, torch.cuda.max_memory_allocated()/1e6)
