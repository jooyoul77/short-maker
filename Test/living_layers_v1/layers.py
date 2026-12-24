import cv2, numpy as np, sys
from PIL import Image
OUT="D:/shorts_preview/living_layers_v1/"; WK="D:/shorts-maker/Test/living_layers_v1/"
img=cv2.imread("D:/shorts_preview/living_depth_v2/ref_kr_kitchen_foreon.jpg")
H,W=img.shape[:2]
dep=cv2.imread("D:/shorts-maker/Test/depth_pilot/kitchen/out/depth8.png",0).astype(np.float32)/255
# 워터마크(STUDIO EDWIN) 지우기: 내부 테스트용이지만 인페인트 입력에서 제외
S=2.0  # depth-map(1024) 좌표 -> 원본
def poly(pts): 
    m=np.zeros((H,W),np.uint8); cv2.fillPoly(m,[(np.array(pts)*S).astype(np.int32)],255); return m
sofa_poly=poly([(40,510),(45,388),(70,376),(195,374),(218,425),(248,420),(248,398),(345,390),(352,430),(410,432),(414,370),(500,364),(590,364),(598,426),(640,428),(668,458),(672,498),(632,502),(630,520),(500,522),(420,505),(360,500),(330,575),(290,595),(250,628),(0,625),(0,512)])
island_poly=poly([(703,376),(1024,398),(1024,545),(885,572),(870,545),(703,470)])
def gc(poly_m, ero=14, dil=14):
    k=lambda n:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(n,n))
    m=np.full((H,W),cv2.GC_BGD,np.uint8)
    m[cv2.dilate(poly_m,k(dil))>0]=cv2.GC_PR_BGD
    m[poly_m>0]=cv2.GC_PR_FGD
    m[cv2.erode(poly_m,k(ero))>0]=cv2.GC_FGD
    b=np.zeros((1,65),np.float64); f=np.zeros((1,65),np.float64)
    cv2.grabCut(img,m,None,b,f,6,cv2.GC_INIT_WITH_MASK)
    return ((m==cv2.GC_FGD)|(m==cv2.GC_PR_FGD)).astype(np.uint8)*255
sofa=gc(sofa_poly,ero=30,dil=30)
# 의자·아일랜드: 아일랜드는 폴리곤, 의자는 깊이 밝은 부분
isl=gc(island_poly,ero=40,dil=26)
chair_zone=np.zeros((H,W),np.uint8); chair_zone[int(420*S/1):,int(860*S/1):]=255 if False else 0
dd=cv2.resize(dep,(W,H))
def dpoly(pts):
    m=np.zeros((H,W),np.uint8); cv2.fillPoly(m,[(np.array(pts)*(2048/1400)).astype(np.int32)],255); return m
chair_poly=dpoly([(1190,588),(1215,580),(1375,560),(1400,558),(1400,800),(1385,800),(1350,935),(1335,935),(1330,800),(1235,780),(1222,830),(1208,830),(1200,740)])
chair=gc(chair_poly,ero=6,dil=40)
chair=cv2.bitwise_and(chair,cv2.dilate(chair_poly,np.ones((25,25),np.uint8)))
mid=cv2.bitwise_or(isl,chair)
mid=cv2.bitwise_and(mid,cv2.bitwise_not(sofa))
def clean(m,o=3):
    m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((o,o),np.uint8)); m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8)); return m
sofa=clean(sofa); mid=clean(mid,2)
cv2.imwrite(WK+"m_front.png",sofa); cv2.imwrite(WK+"m_mid.png",mid)
ov=img.copy(); ov[sofa>0]=(0.5*ov[sofa>0]+0.5*np.array([0,0,255])).astype(np.uint8); ov[mid>0]=(0.5*ov[mid>0]+0.5*np.array([0,200,0])).astype(np.uint8)
cv2.imwrite(WK+"overlay.jpg",cv2.resize(ov,(1400,935)))
