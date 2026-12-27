"""12-27 경제쇼츠 CNN 9:16 HTML 시안(렌더·Remotion 없음). python build_html.py"""
import json, subprocess, shutil
from pathlib import Path
O = Path(__file__).parent; S = json.load(open(O/"scenes.json", encoding="utf8")); V = json.load(open(O/"voice_report.json", encoding="utf8"))
S[2][1]; sub = [x[1] for x in S]
# 컷별 연출(헤드라인, 큰 숫자, 칩, 출처)
C = [
 dict(h="성장률 ↓ 금리 ↑", big="3.1% → 0.8%", sub2="1월 인상 확률 85%", kind="vs", src="Atlanta Fed GDPNow(12/1·12/23) · CME FedWatch(12/23)"),
 dict(h="GDPNow 4분기 전망", big="0.8%", sub2="12/1 3.1% → 12/17 1.5% → 12/23 0.8%", kind="line", pts=[3.1,1.6,1.5,0.8], lab=["12/1","12/8","12/17","12/23"], src="Atlanta Fed GDPNow · 공식 통계 아닌 추정치"),
 dict(h="물가가 발목", big="3.8%", sub2="11월 PCE · 근원 3.4%", kind="bars", bars=[("PCE",3.8),("근원",3.4)], src="BEA 발표 보도(Virginia Business 12/23) · 원문 확인 필요"),
 dict(h="10년물 5.03%", big="5.03%", sub2="12/18 4.98% → 12/23 5.03% · 오라클 CDS 역대 최고권", kind="bars", bars=[("12/18",4.98),("12/23",5.03)], src="미 재무부 일드커브 · Oracle CDS 보도(12/4 기준 384.87bp)"),
 dict(h="1월 인상 확률 85%", big="85%", sub2="정책금리 4.00~4.25% (12/9 인상)", kind="gauge", v=85, src="CME FedWatch(Kitco 12/23) · 시점값"),
 dict(h="내 지갑 영향", big="3.25%", sub2="한국 기준금리 · 환율·대출금리 부담↑", kind="flow", steps=["美 금리 ↑","환율 부담","대출 금리"], src="한국은행 기준금리(보도 3곳) · 투자 권유 아님"),
]
t=0; scenes=[]
for i,(c,(cid,sb,_)) in enumerate(zip(C,S)):
    d=round(V[i]["sec"],2); scenes.append(dict(id=cid,start=round(t,2),end=round(t+d,2),duration=d,subtitle=sb,**c)); t+=d
spec=dict(schema="shorts_html_sian_v1",slug="sian_20261227_econ_gdp_rate",brand="숫자로 읽는 세상",format=dict(w=1080,h=1920,fps=30,duration_s=round(t,2),transition_frames=10),audio="voice_sian.mp3",scenes=scenes)
json.dump(spec,open(O/"scene_spec.json","w",encoding="utf8"),ensure_ascii=False,indent=1)
html='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>sian econ gdp rate</title><style>
*{box-sizing:border-box;margin:0}body{background:#000;font-family:'Malgun Gothic','Noto Sans KR',sans-serif}
#st{width:1080px;height:1920px;position:relative;overflow:hidden;background:#0A1A2F;color:#fff;transform-origin:0 0}
.sc{position:absolute;inset:0;opacity:0;transition:opacity .33s}.sc.on{opacity:1}
.bar{position:absolute;left:0;top:0;width:100%;height:130px;background:#CC0000;display:flex;align-items:center;padding:0 56px;font-size:44px;font-weight:900;letter-spacing:2px}
.bar i{font-style:normal;background:#fff;color:#CC0000;padding:4px 16px;margin-right:22px;font-size:36px}
.h{position:absolute;left:64px;top:210px;width:952px;font-size:92px;font-weight:900;line-height:1.1}
.big{position:absolute;left:64px;top:520px;width:952px;font-size:190px;font-weight:900;color:#ffd84a;line-height:1;animation:pop .6s both}
.s2{position:absolute;left:64px;top:760px;width:952px;font-size:44px;color:#9fb0c3;font-weight:700}
.viz{position:absolute;left:64px;top:900px;width:952px;height:470px}
.sub{position:absolute;left:40px;right:40px;top:1400px;text-align:center;font-size:48px;font-weight:800;line-height:1.3;background:rgba(0,0,0,.55);padding:22px 26px;border-radius:12px;word-break:keep-all}
.src{position:absolute;left:64px;bottom:100px;width:952px;font-size:26px;color:#9fb0c3}
.tick{position:absolute;left:0;bottom:0;width:100%;height:90px;background:#0f1723;border-top:4px solid #CC0000;display:flex;align-items:center;padding:0 56px;font-size:32px;color:#9fb0c3}
@keyframes pop{from{transform:scale(.8);opacity:0}to{transform:none;opacity:1}}
.b{position:absolute;bottom:0;width:300px;background:#CC0000;text-align:center;font-size:44px;font-weight:900;padding-top:12px;transition:height 1s}
.v{position:absolute;bottom:-60px;width:300px;text-align:center;font-size:36px;color:#9fb0c3}
.vs{display:flex;gap:40px;align-items:center;justify-content:center;height:100%;font-size:70px;font-weight:900}.vs div{flex:1;text-align:center;padding:40px 10px;border:6px solid;border-radius:20px}
.fl{display:flex;align-items:center;justify-content:space-between;height:100%}.fl div{width:270px;padding:50px 10px;background:#CC0000;border-radius:20px;text-align:center;font-size:46px;font-weight:900}.fl span{font-size:70px}
</style><div id="st"></div><script>
const SPEC=__SPEC__;const st=document.getElementById('st');
function viz(c){
 if(c.kind=='vs')return `<div class=vs><div style="border-color:#22c55e;color:#22c55e">성장률<br>3.1→0.8%<br><small>▼ 급락</small></div><div style="border-color:#ff5a5a;color:#ff5a5a">1월 인상<br>85%<br><small>▲ 높음</small></div></div>`;
 if(c.kind=='line'){const m=3.4,P=c.pts.map((v,i)=>[60+i*280,400-v/m*360]);return `<svg width=952 height=470><polyline fill=none stroke="#ffd84a" stroke-width=10 points="${P.map(p=>p.join(',')).join(' ')}"/>${P.map((p,i)=>`<circle cx=${p[0]} cy=${p[1]} r=14 fill="#CC0000"/><text x=${p[0]} y=${p[1]-26} fill=#fff font-size=40 font-weight=900 text-anchor=middle>${c.pts[i]}%</text><text x=${p[0]} y=450 fill=#9fb0c3 font-size=32 text-anchor=middle>${c.lab[i]}</text>`).join('')}</svg>`}
 if(c.kind=='bars'){const mx=Math.max(...c.bars.map(b=>b[1]))*1.15;return c.bars.map((b,i)=>`<div class=b style="left:${90+i*400}px;height:${b[1]/mx*400}px">${b[1]}%</div><div class=v style="left:${90+i*400}px">${b[0]}</div>`).join('')}
 if(c.kind=='gauge')return `<div style="margin-top:120px;height:80px;background:#1b2a42;border-radius:40px;overflow:hidden"><div style="width:${c.v}%;height:100%;background:linear-gradient(90deg,#CC0000,#ffd84a)"></div></div><div style="display:flex;justify-content:space-between;font-size:34px;color:#9fb0c3;margin-top:14px"><span>0%</span><span>100%</span></div>`;
 if(c.kind=='flow')return `<div class=fl>${c.steps.map((s,i)=>(i?'<span>›</span>':'')+`<div>${s}</div>`).join('')}</div>`}
SPEC.scenes.forEach(c=>{const d=document.createElement('div');d.className='sc';d.id=c.id;d.innerHTML=`<div class=bar><i>속보</i>숫자로 읽는 세상 · 경제</div><div class=h>${c.h}</div><div class=big style="font-size:${c.big.length>6?135:190}px">${c.big}</div><div class=s2>${c.sub2}</div><div class=viz>${viz(c)}</div><div class=sub>${c.subtitle}</div><div class=src>출처 ${c.src}</div><div class=tick>美 10년물 5.03% · GDPNow 0.8% · 1월 인상 85% · 12/27</div>`;st.appendChild(d)});
function seek(t){let cur=SPEC.scenes.find(c=>t>=c.start&&t<c.end)||SPEC.scenes.at(-1);document.querySelectorAll('.sc').forEach(e=>e.classList.toggle('on',e.id==cur.id))}
function fit(){st.style.transform=`scale(${Math.min(innerWidth/1080,innerHeight/1920)})`}fit();onresize=fit;
const q=new URLSearchParams(location.search);if(q.has('t'))seek(+q.get('t'));else{const a=new Audio(SPEC.audio);let t0=null;document.onclick=()=>{a.play();t0=performance.now()};(function f(){if(t0)seek((performance.now()-t0)/1000);requestAnimationFrame(f)})();seek(0)}
</script></html>'''.replace("__SPEC__",json.dumps(spec,ensure_ascii=False))
(O/"index.html").write_text(html,encoding="utf8")
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1080,"height":1920}); pngs=[]
    for i,s in enumerate(scenes):
        pg.goto((O/"index.html").as_uri()+f"?t={s['start']+1}"); pg.wait_for_timeout(900); f=O/f"cut{i+1:02d}.png"; pg.screenshot(path=str(f)); pngs.append(f)
    b.close()
from PIL import Image
sh=Image.new("RGB",(1620,1920),"#070b14")
for k,f in enumerate(pngs): sh.paste(Image.open(f).convert("RGB").resize((540,960)),(k%3*540,k//3*960))
sh.save(O/"contact_sheet.jpg",quality=90); print(round(t,1))
