import cv2, numpy as np
OUT="D:/shorts_preview/living_layers_v1/"; WK="D:/shorts-maker/Test/living_layers_v1/"
img=cv2.imread("D:/shorts_preview/living_depth_v2/ref_kr_kitchen_foreon.jpg"); H,W=img.shape[:2]
mf=cv2.imread(WK+"m_front.png",0); mm=cv2.imread(WK+"m_mid.png",0)
# 워터마크 영역 인페인트 (내부 테스트 전용이라 제거해 합성 품질 확인)
wm=np.zeros((H,W),np.uint8); wm[1255:1330,660:1400]=255
# 워터마크: 글자 획만 마스크 (밝은 획)
g=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY); blur=cv2.GaussianBlur(g,(0,0),9)
txt=((g.astype(int)-blur.astype(int))>14).astype(np.uint8)*255; txt=cv2.bitwise_and(txt,wm); txt=cv2.dilate(txt,np.ones((5,5),np.uint8))
base=cv2.inpaint(img,txt,5,cv2.INPAINT_TELEA)
def soft(m,er=1,fe=1.2):
    m=cv2.erode(m,np.ones((2*er+1,2*er+1),np.uint8)) if er else m
    return cv2.GaussianBlur(m,(0,0),fe).astype(np.float32)/255
af,am=soft(mf),soft(mm)
# 뒤 레이어: 앞/중이 가린 곳을 인페인트해 시차 이동 때 구멍·늘어남 방지
occ=cv2.dilate(cv2.bitwise_or(mf,mm),np.ones((15,15),np.uint8))
small=lambda a,s:cv2.resize(a,None,fx=s,fy=s,interpolation=cv2.INTER_AREA)
bs=cv2.inpaint(small(base,0.5),small(occ,0.5),7,cv2.INPAINT_TELEA)
back=cv2.resize(bs,(W,H),interpolation=cv2.INTER_CUBIC)
back=np.where(occ[...,None]>0,back,base)
# 앞·중 선명도 보강 (살대·소파 경계) + 명암 정돈
def usm(im,a,r): 
    b=cv2.GaussianBlur(im,(0,0),r); return cv2.addWeighted(im,1+a,b,-a,0)
front=usm(base,0.55,1.1); mid=usm(base,0.8,0.9)
def tone(im):
    lab=cv2.cvtColor(im,cv2.COLOR_BGR2LAB); l=lab[...,0]
    c=cv2.createCLAHE(clipLimit=1.4,tileGridSize=(8,8)).apply(l)
    lab[...,0]=cv2.addWeighted(l,0.6,c,0.4,0); return cv2.cvtColor(lab,cv2.COLOR_LAB2BGR)
front,mid,back=tone(front),tone(mid),tone(back)
for n,im,a in (("front",front,af),("mid",mid,am)):
    rgba=np.dstack([im,(a*255).astype(np.uint8)]); cv2.imwrite(OUT+f"layer_{n}.png",rgba)
cv2.imwrite(OUT+"layer_back.png",back)
def shift(im,dx,dy,sc=1.0,border=cv2.BORDER_REPLICATE):
    M=np.float32([[sc,0,dx-(sc-1)*W/2],[0,sc,dy-(sc-1)*H/2]])
    return cv2.warpAffine(im,M,(W,H),flags=cv2.INTER_LANCZOS4,borderMode=border)
def comp(dx,dy):
    b=shift(back,dx*0.15,dy*0.15,1.02).astype(np.float32)
    # 중간 레이어
    m=shift(mid,dx*0.55,dy*0.55,1.02,cv2.BORDER_CONSTANT).astype(np.float32); a=shift(am,dx*0.55,dy*0.55,1.02,cv2.BORDER_CONSTANT)
    o=b*(1-a[...,None])+m*a[...,None]
    f=shift(front,dx,dy,1.02,cv2.BORDER_CONSTANT).astype(np.float32); a=shift(af,dx,dy,1.02,cv2.BORDER_CONSTANT)
    o=o*(1-a[...,None])+f*a[...,None]
    return np.clip(o,0,255).astype(np.uint8)
hero=comp(-28,-4)
cv2.imwrite(WK+"hero_raw.png",hero)
cv2.imwrite(WK+"still0_raw.png",comp(0,0))
