import sys,json,numpy as np,cv2
sys.path.insert(0,'.')
from ai_gateway import jitter_check as J
v=sys.argv[1]
vw,vh,fps=J._probe(v); w,h=J.W,J.H
y0,y1=int(h*J.BAND[0]),int(h*J.BAND[1])
hw=np.hanning(w//2).astype(np.float32); win=np.outer(np.hanning(y1-y0).astype(np.float32),hw)
ser=[];prev=None;diffs=[]
for fr in J._frames(v,w,h,fps):
    cur=fr[y0:y1]
    if prev is not None:
        d=float(np.abs(cur-prev).mean()); diffs.append(d)
        if d>J.CUT_DIFF: ser.append(None)
        else:
            (lx,ly),rl=cv2.phaseCorrelate(prev[:,:w//2],cur[:,:w//2],win);(rx,ry),rr=cv2.phaseCorrelate(prev[:,w//2:],cur[:,w//2:],win)
            ser.append(((lx+rx)/2,rx-lx) if min(rl,rr)>.05 else None)
    else: ser.append(None); diffs.append(0)
    prev=cur
bad=[]
for i in range(1,len(ser)-1):
    a,b,c=ser[i-1],ser[i],ser[i+1]
    if None in (a,b,c): continue
    acc=max(abs(c[0]-2*b[0]+a[0]),abs(c[1]-2*b[1]+a[1]))
    if acc>.3: bad.append((round(i/fps,2),round(acc,2),round(diffs[i],1)))
print(len(bad)); print(bad)
