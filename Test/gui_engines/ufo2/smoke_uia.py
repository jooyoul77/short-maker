import time, subprocess, json, sys
t0=time.time()
import uiautomation as auto
t_imp=time.time()-t0
p=subprocess.Popen(["notepad.exe"]); time.sleep(3)
res={}
w=auto.WindowControl(searchDepth=1, SubName="메모장") if auto.WindowControl(searchDepth=1,SubName="메모장").Exists(2) else auto.WindowControl(searchDepth=1,SubName="Notepad")
res["found"]=w.Exists(3)
t=time.time()
n=0; named=0; rect=0
def walk(c,d=0):
    global n,named,rect
    for ch in c.GetChildren():
        n+=1
        if ch.Name: named+=1
        r=ch.BoundingRectangle
        if r.width()>0: rect+=1
        walk(ch,d+1)
walk(w)
res.update(import_s=round(t_imp,2), walk_s=round(time.time()-t,3), elements=n, named=named, with_rect=rect, title=w.Name)
print(json.dumps(res,ensure_ascii=False))
p.terminate()
subprocess.run(["taskkill","/f","/im","notepad.exe"],capture_output=True)
