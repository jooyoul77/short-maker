from PIL import Image, ImageDraw, ImageFont
items=[("① explainer-video\n(polymatter 데모·영문,\n우리 데이터 미적용)","ev_polymatter-vector-econ.png"),
("① explainer-video\n(vox-halftone 데모)","ev_vox-halftone.png"),
("② sphyrex vox_kit\n(한글 폰트 패치 후·실데이터)","vox_kr.jpg"),
("② vox_kit 기본폰트\n(한글 깨짐 확인)","vox_def.jpg"),
("③ motionforge\n(stat-counter·실데이터)","mf_stat.png"),
("④ html-ppt\nnews-broadcast","ppt_news.png"),
("④ html-ppt\nneo-brutalism","ppt_neo.png")]
W,H=360,640; pad=10; top=70; cols=4; rows=2
f=ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf",18)
sh=Image.new("RGB",(cols*(W+pad)+pad,rows*(H+top+pad)+pad),"#111")
d=ImageDraw.Draw(sh)
for i,(t,p) in enumerate(items):
    x=pad+(i%cols)*(W+pad); y=pad+(i//cols)*(H+top+pad)
    d.multiline_text((x,y),t,font=f,fill="white")
    im=Image.open(p).convert("RGB").resize((W,H)); sh.paste(im,(x,y+top))
sh.save("design_engines_compare.jpg",quality=88)
