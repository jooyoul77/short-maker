from PIL import Image, ImageDraw, ImageFont
import numpy as np
W,H=1920,1280
d=Image.open("../out/depth16.png"); w,h=d.size
cw,ch=w*2.85/3.0,h*1.9/2.0
box=(int((w-cw)/2),int((h-ch)/2),int((w+cw)/2),int((h+ch)/2))
a=np.array(d.crop(box)).astype(float); a=(a-a.min())/(a.max()-a.min())
dep=Image.fromarray((a*255).astype(np.uint8)).resize((W,H),Image.LANCZOS).convert("RGB")
imgs=[Image.open("wire.png").convert("RGB"),Image.open("clay.png").convert("RGB"),dep,Image.open("../out/hero.png").convert("RGB")]
labels=["01  Wireframe (뼈대)","02  Clay / Solid (입체 깊이)","03  Depth Map (16bit 깊이 지도)","04  Final Render (최종 AgX)"]
subs=["Displace 적용 메쉬 · 파랑=먼 곳 / 노랑=앞","회색 매트 + 측광 · 그림자로 튀어나옴 확인","가까움=밝게 / 멈=어둡게","사진 텍스처 + 노멀맵 + 조명"]
tw,th=1200,800; gap=24; top=90
sheet=Image.new("RGB",(tw*2+gap*3,(th+84)*2+gap*2+top),(18,18,22))
f=ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf",34); fs=ImageFont.truetype("C:/Windows/Fonts/malgun.ttf",24)
dr=ImageDraw.Draw(sheet)
dr.text((gap,22),"living_depth_v2 · 사진 → 입체 4단 과정  |  INTERNAL TEST ONLY · STUDIO EDWIN",font=f,fill=(235,235,235))
for k,im in enumerate(imgs):
    x=gap+(k%2)*(tw+gap); y=top+(k//2)*(th+84+gap)
    sheet.paste(im.resize((tw,th),Image.LANCZOS),(x,y+84))
    dr.text((x,y+6),labels[k],font=f,fill=(255,214,102)); dr.text((x,y+42),subs[k],font=fs,fill=(190,190,190))
sheet.save("foreon_4step_breakdown.jpg",quality=92); print(sheet.size)
