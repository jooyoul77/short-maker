import cv2, numpy as np, shutil
OUT="D:/shorts_preview/living_layers_v1/"; WK="D:/shorts-maker/Test/living_layers_v1/"
o=cv2.imread("D:/shorts_preview/living_depth_v2/ref_kr_kitchen_foreon.jpg")
v2=cv2.imread("D:/shorts_preview/living_depth_v2/foreon_depth_v2_hero.png")
v1=cv2.imread(WK+"hero_dn.png")
cv2.imwrite(OUT+"living_layers_v1_hero.png",v1)
v2=cv2.resize(v2,(v1.shape[1],v1.shape[0]),interpolation=cv2.INTER_AREA)
def lab(im,t):
    im=im.copy(); cv2.rectangle(im,(0,0),(im.shape[1],34),(30,30,30),-1)
    cv2.putText(im,t,(10,25),cv2.FONT_HERSHEY_SIMPLEX,0.8,(255,255,255),2,cv2.LINE_AA); return im
tw=700
top=[cv2.resize(x,(tw,int(tw*x.shape[0]/x.shape[1])),interpolation=cv2.INTER_AREA) for x in (o,v2,v1)]
top=np.hstack([lab(top[0],"original"),lab(top[1],"v2 (depth mesh)"),lab(top[2],"layers_v1 (3-layer)")])
def crop(im,x0,y0,x1,y1): 
    c=im[y0:y1,x0:x1]; return cv2.resize(c,(tw,int(tw*(y1-y0)/(x1-x0))),interpolation=cv2.INTER_CUBIC)
H,W=v1.shape[:2]
boxes=[("chair slats",1500,720,2048,1250),("sofa edge",650,700,1200,1050)]
rows=[]
for t,x0,y0,x1,y1 in boxes:
    rows.append(np.hstack([lab(crop(o,x0,y0,x1,y1),t+" | original"),lab(crop(v2,x0,y0,x1,y1),t+" | v2"),lab(crop(v1,x0,y0,x1,y1),t+" | layers_v1")]))
sheet=np.vstack([top]+rows)
cv2.imwrite(OUT+"compare_v2_vs_layers_v1.jpg",sheet,[cv2.IMWRITE_JPEG_QUALITY,90])
print(sheet.shape)
