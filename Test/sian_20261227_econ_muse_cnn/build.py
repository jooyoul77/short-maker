import json, shutil
from pathlib import Path
O=Path(__file__).parent; P=Path("D:/shorts_preview/sian_20261227_econ_muse_cnn")
C=[
 dict(id="C1",sec=8,mod="I01+M01",tag="속보",h="美 성장률 추정치 급락",big="3.1→0.8%",chip="GDPNow 4분기 · 12/1→12/23",kind="vs",sub="성장률 추정치가\n3.1%에서 0.8%로 꺾였는데요",src="Atlanta Fed GDPNow · 공식 통계 아닌 모델 추정치 · 12/23"),
 dict(id="C2",sec=8,mod="M04",tag="속보",h="그래도 1월엔 인상?",big="85%",chip="1월 금리 인상 확률",kind="gauge",v=85,sub="그런데 1월 금리 인상 확률은 85%입니다",src="CME FedWatch · 12/23 시점값"),
 dict(id="C3",sec=8,mod="M03",tag="분석",h="시장의 시선은 물가·국채금리",big="물가↑ 금리↑",chip="경기 둔화보다 먼저 본다",kind="line",pts=[4.88,4.98,5.02,5.03],lab=["12/11","12/18","12/22","12/23"],sub="경기가 식어도 시장은 물가와 국채금리를 먼저 봅니다",src="미 재무부 · 12/11 4.88%·12/18 4.98%·12/22 5.02%·12/23 5.03% (기준일 표기)"),
 dict(id="C4",sec=8,mod="I01+M01",tag="속보",h="美 10년물",big="5.03%",chip="12/23 기준 · 5%대 진입",kind="ring",sub="미국 10년물이 5.03%까지 올라 돈값이 비싸졌습니다",src="미 재무부 일드커브 · 12/22 종가 5.02% 보도와 근접"),
 dict(id="C5",sec=9,mod="M02",tag="분석",h="한미 금리차(상단 기준)",big="1.00%p",chip="미 4.25% − 한 3.25%",kind="bars",bars=[("미국 상단",4.25),("한국",3.25)],sub="한미 금리차는\n상단 기준 1.00%포인트입니다",src="FOMC 12/9(4.00~4.25%) · 한은 기준금리 3.25% · 1.25%p 아님"),
 dict(id="C6",sec=8,mod="O-flow",tag="내 지갑",h="환율·대출금리까지?",big="영향 가능",chip="추정 · 확정 아님",kind="flow",steps=["금리차","환율","대출금리"],sub="환율 압력이 커지면 대출금리도 영향받을 수 있습니다",src="해석 · 투자 권유 아님 · 출처는 설명란"),
 dict(id="C7",sec=7,mod="I02",tag="질문",h="여러분의 선택은?",big="어느 쪽?",chip="경기 둔화 vs 금리 인상",kind="q",sub="경기 둔화와 금리 인상, 어느 쪽이 더 무섭나요?",src="출처 설명란 고정댓글"),
]
t=0
for c in C: c["start"]=t; t+=c["sec"]; c["end"]=t
spec=dict(schema="shorts_html_sian_v1",slug="sian_20261227_econ_muse_cnn",brand="숫자로 읽는 세상",format=dict(w=1080,h=1920,fps=30,duration_s=t),audio=None,note="음성 미생성(시안, 길이는 글자수 추정)",scenes=C)
json.dump(spec,open(O/"scene_spec.json","w",encoding="utf8"),ensure_ascii=False,indent=1)
html='''<!doctype html><html lang="ko"><meta charset="utf-8"><title>muse econ cnn sian</title><style>
*{box-sizing:border-box;margin:0}body{background:#000;font-family:'Malgun Gothic','Noto Sans KR',sans-serif}
#st{width:1080px;height:1920px;position:relative;overflow:hidden;background:#0A1A2F;color:#fff;transform-origin:0 0}
.sc{position:absolute;inset:0;opacity:0;transition:opacity .33s}.sc.on{opacity:1}
.L{font-size:150px;font-weight:900;line-height:1}.M{font-size:64px;font-weight:800;line-height:1.25}.S{font-size:36px;font-weight:700;color:#9fb0c3}
.bar{position:absolute;left:0;top:0;width:100%;height:130px;background:#CC0000;display:flex;align-items:center;padding:0 56px;font-weight:900}
.bar i{font-style:normal;background:#fff;color:#CC0000;padding:4px 16px;margin-right:22px}
.h{position:absolute;left:64px;top:200px;width:952px}
.big{position:absolute;left:64px;top:430px;width:952px;color:#ffd84a;animation:pop .6s both;white-space:nowrap}
.chip{position:absolute;left:64px;top:620px;width:952px}
.viz{position:absolute;left:64px;top:760px;width:952px;height:520px}
svg .S{fill:#9fb0c3;font-weight:700}.sub{white-space:pre-line;position:absolute;left:40px;right:40px;top:1360px;text-align:center;background:#000a;padding:22px 26px;word-break:keep-all}
.src{position:absolute;left:64px;bottom:120px;width:952px}
.tick{position:absolute;left:0;bottom:0;width:100%;height:90px;background:#0f1723;border-top:4px solid #CC0000;display:flex;align-items:center;padding:0 56px}
@keyframes pop{from{transform:scale(.85);opacity:0}to{transform:none;opacity:1}}
.col{display:flex;gap:40px;height:100%;align-items:flex-end}.col div{flex:1;background:#CC0000;text-align:center;padding-top:12px}
.vs{display:flex;gap:40px;height:100%;align-items:center}.vs div{flex:1;text-align:center;padding:50px 10px;border:6px solid}
.fl{display:flex;align-items:center;justify-content:space-between;height:100%}.fl div{width:290px;white-space:nowrap;padding:50px 10px;background:#CC0000;text-align:center}
</style><div id="st"></div><script>
const SPEC=__SPEC__;const st=document.getElementById('st');
function viz(c){
 if(c.kind=='vs')return `<div class="vs M"><div style="border-color:#22c55e;color:#22c55e">12/1<br>3.1%</div><div style="border-color:#ff5a5a;color:#ff5a5a">12/23<br>0.8%</div></div>`;
 if(c.kind=='gauge')return `<div style="margin-top:200px;height:90px;background:#1b2a42"><div style="width:${c.v}%;height:100%;background:#CC0000"></div></div><div class=S style="display:flex;justify-content:space-between;margin-top:14px"><span>0%</span><span>100%</span></div>`;
 if(c.kind=='line'){const mn=4.8,mx=5.1,P=c.pts.map((v,i)=>[80+i*264,420-(v-mn)/(mx-mn)*340]);return `<svg width=952 height=520><polyline fill=none stroke="#ffd84a" stroke-width=10 points="${P.map(p=>p.join(',')).join(' ')}"/>${P.map((p,i)=>`<circle cx=${p[0]} cy=${p[1]} r=14 fill="#CC0000"/><text class=S x=${p[0]} y=${p[1]-28} fill=#fff text-anchor=middle>${c.pts[i]}%</text><text class=S x=${p[0]} y=495 text-anchor=middle>${c.lab[i]}</text>`).join('')}</svg>`}
 if(c.kind=='ring')return `<svg width=952 height=520><circle cx=476 cy=260 r=200 fill=none stroke="#1b2a42" stroke-width=36 /><circle cx=476 cy=260 r=200 fill=none stroke="#CC0000" stroke-width=36 stroke-dasharray="${1257*0.92} 1257" transform="rotate(-90 476 260)"/><text class=M x=476 y=250 fill=#fff text-anchor=middle>5%대</text><text class=S x=476 y=310 text-anchor=middle>10년물</text></svg>`;
 if(c.kind=='bars'){const mx=5;return `<div class=col>${c.bars.map(b=>`<div class=M style="height:${b[1]/mx*440}px">${b[0]}<br>${b[1]}%</div>`).join('')}</div>`}
 if(c.kind=='flow')return `<div class="fl M">${c.steps.map((s,i)=>(i?'<span>›</span>':'')+`<div>${s}</div>`).join('')}</div>`;
 return `<div class=M style="text-align:center;margin-top:120px">경기 둔화<br>vs<br>금리 인상</div>`}
SPEC.scenes.forEach(c=>{const d=document.createElement('div');d.className='sc';d.id=c.id;d.innerHTML=`<div class="bar M"><i class=S>${c.tag}</i>숫자로 읽는 세상 · 경제</div><div class="h M">${c.h}</div><div class="big L">${c.big}</div><div class="chip S">${c.chip}</div><div class=viz>${viz(c)}</div><div class="sub M">${c.sub}</div><div class="src S">출처 ${c.src}</div><div class="tick S">美 10년물 5.03% · GDPNow 0.8% · 1월 인상 85% · 12/27</div>`;st.appendChild(d)});
function seek(t){let cur=SPEC.scenes.find(c=>t>=c.start&&t<c.end)||SPEC.scenes.at(-1);document.querySelectorAll('.sc').forEach(e=>e.classList.toggle('on',e.id==cur.id))}
function fit(){st.style.transform=`scale(${Math.min(innerWidth/1080,innerHeight/1920)})`}fit();onresize=fit;
const q=new URLSearchParams(location.search);if(q.has('t'))seek(+q.get('t'));else{let t0=performance.now();(function f(){seek(((performance.now()-t0)/1000)%SPEC.format.duration_s);requestAnimationFrame(f)})()}
</script></html>'''.replace("__SPEC__",json.dumps(spec,ensure_ascii=False))
(O/"index.html").write_text(html,encoding="utf8")
from playwright.sync_api import sync_playwright
from PIL import Image
pngs=[]
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1080,"height":1920})
    for i,c in enumerate(C):
        pg.goto((O/"index.html").as_uri()+f"?t={c['start']+1}"); pg.wait_for_timeout(900); f=O/f"cut{i+1:02d}.png"; pg.screenshot(path=str(f)); pngs.append(f)
    b.close()
sh=Image.new("RGB",(2160,1920),"#070b14")
for k,f in enumerate(pngs): sh.paste(Image.open(f).convert("RGB").resize((540,960)),(k%4*540,k//4*960))
sh.save(O/"contact_sheet.jpg",quality=90)
import sys; sys.path.insert(0,"../gh_top18_custom/demolab_lint")
from demolab_lint import lint_html
print("lint",lint_html(html) or "PASS")
