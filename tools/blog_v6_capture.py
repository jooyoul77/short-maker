"""v4 index.html 을 섹션별 2x PNG 로 캡처(네이버용). iframe 은 유튜브 썸네일+재생버튼으로 대체."""
import sys, re
from pathlib import Path
from playwright.sync_api import sync_playwright

SRC = Path(r"D:\shorts_preview\blog_sian_20261227_gothic_v6")  # v4 index.html 사본(+GIF 마지막 프레임 PNG)
OUT = Path(r"D:\shorts_preview\blog_sian_20261227_gothic_v6")
YT = "3Udx97uIKB0"
PREP = """(yt)=>{
 document.querySelectorAll('img[src$=".gif"]').forEach(i=>{i.src=i.getAttribute('src').replace('.gif','_last.png')});
 document.querySelector('.toc')&&(document.querySelector('.toc').style.position='static');
 const f=document.querySelector('.yt iframe');
 if(f){const d=document.createElement('div');
  d.style.cssText='position:relative;width:100%;aspect-ratio:16/9;background:#111 url(https://i.ytimg.com/vi/'+yt+'/hqdefault.jpg) center/cover;border-radius:6px;overflow:hidden';
  d.innerHTML='<div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:68px;height:48px;background:#e62117;border-radius:12px"></div><div style="position:absolute;left:50%;top:50%;transform:translate(-30%,-50%);border-left:20px solid #fff;border-top:12px solid transparent;border-bottom:12px solid transparent"></div>';
  f.replaceWith(d);}
 const r=document.querySelector('.relbox'); if(r) r.style.display='none';
}"""
# 구간 경계: hr.dv 기준. 0=첫장, 1..4=sec-1~4, 5=표+주의+마무리
NAMES = ["sec0_hero", "sec1_checkup", "sec2_scaling", "sec3_hometown", "sec4_pension", "sec5_table"]

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 430, "height": 900}, device_scale_factor=2)
    pg.goto((SRC / "index.html").as_uri(), wait_until="networkidle")
    pg.evaluate(PREP, YT)
    pg.wait_for_timeout(1500)
    info = pg.evaluate("""()=>{const hs=[...document.querySelectorAll('hr.dv')].map(h=>{const r=h.getBoundingClientRect();return [r.top+scrollY,r.bottom+scrollY]});
      const bd=document.body.getBoundingClientRect();return {hs,x:bd.left,w:bd.width,h:document.documentElement.scrollHeight}}""")
    hs = info["hs"]
    # hr 가 6개(0~5)면 구간은 7개 → 마지막 두(표, 주의+마무리)·(sec-6,7)을 합친다
    cuts = [0] + [(a + c) / 2 for a, c in hs] + [info["h"]]
    segs = [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
    print("segments", len(segs), file=sys.stderr)
    while len(segs) > 6:
        segs[-2] = (segs[-2][0], segs[-1][1]); segs.pop()
    for n, (a, c) in zip(NAMES, segs):
        pg.screenshot(path=str(OUT / f"{n}.png"), full_page=True,
                      clip={"x": info["x"], "y": a, "width": info["w"], "height": c - a})
    b.close()
print([n for n in NAMES])
