import sys
from PIL import Image
d=sys.argv[1]; names=[f"c{i}_{k}" for i in range(1,7) for k in "ab"]
w,h=360,640; sh=Image.new("RGB",(w*6,h*2),(0,0,0))
for n,nm in enumerate(names):
    im=Image.open(f"{d}/frames/{nm}.png").convert("RGB").resize((w,h))
    sh.paste(im,((n//2)*w,(n%2)*h))
sh.save(f"{d}/contact_sheet.jpg",quality=88)
