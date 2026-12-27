import sys, json, zlib, struct
sys.path.insert(0, ".")
from pathlib import Path
def png(p):
    w=h=64; raw=b"".join(b"\x00"+bytes([200,220,255])*w for _ in range(h))
    ch=lambda t,d: struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    p.write_bytes(b"\x89PNG\r\n\x1a\n"+ch(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+ch(b"IDAT",zlib.compress(raw))+ch(b"IEND",b""))
img=Path("tmp_nb_test/t.png").resolve(); png(img)
title="[TEST] 20261227 통합엔진 임시테스트"
spec={"title":title,"category":"","category_no":"14","mode":"safe","tags":["테스트","임시저장","통합엔진"],
 "body":"통합 엔진 임시저장 테스트 글입니다.\n공개하지 않고 임시저장만 합니다.","images":[str(img)],"base_dir":"."}
from tools.channel_ops import dispatch
r=dispatch('naver_blog','create',{"spec":spec},dry_run=False,mode='draft'); print("CREATE",json.dumps(r,ensure_ascii=False,default=str)[:800])
