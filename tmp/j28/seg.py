import sys,subprocess,json
sys.path.insert(0,'.')
from studio.pipeline import ffmpeg as F
clip={"kind":"still","id":"c1","src":"kits/short_28_photos/c9.jpg","kb":{"move":"pan_left","z0":1.12,"z1":1.14,"pan":0.05}}
class T: pass
clip.update({"in":0,"out":1.4,"speed":1.0})
a,w=F.segment_args(clip,"tmp/j28/seg.mp4",1080,1920,30)
print(subprocess.run(["ffmpeg","-y","-v","error",*a],capture_output=True,text=True).stderr[-500:])
