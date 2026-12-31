# 재제작(v5b): 엔진 실제 실행 결과만 조립. 시안 전용(음성·본 렌더·업로드 없음).
import base64, io, json, re, subprocess, sys, time, shutil
from pathlib import Path
from PIL import Image, ImageFilter
from playwright.sync_api import sync_playwright
ENG = Path("D:/shorts-maker/Test/design_engines"); OUT = Path("D:/shorts_preview/econ_sian_20261231_cuba_chip_v5")
HERE = Path(__file__).parent; CACHE = HERE / "cache" / "map"; W_, H_ = 1080, 1920
sys.path.insert(0, str(ENG / "sphyrex-vox-skill")); sys.path.insert(0, "D:/shorts-maker/Test/gh_top18_custom/demolab_lint")
import demolab_lint as DL
from vox_kit.map_engine import MapProjection
for f in OUT.glob("cut*.png"): f.unlink()
def b64(img):
    b = io.BytesIO(); img.convert("RGB").save(b, "JPEG", quality=90); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
FONT = '"Malgun Gothic","Noto Sans KR",sans-serif'
# 글자 크기 3단계(숫자 150 / 제목 64 / 본문 36)
BASE = "*{box-sizing:border-box;margin:0}body{width:1080px;height:1920px;overflow:hidden;font-family:%s;color:#fff;background:#0A1A2F;position:relative}.N{font-size:150px;font-weight:900;line-height:1}.T{font-size:64px;font-weight:900;line-height:1.2}.B{font-size:36px;font-weight:700;line-height:1.35}" % FONT
pages = {}  # name -> html (직접 만든 HTML 컷)

# ---- 컷1: 트럼프+CVN-78 합성(퍼블릭 도메인 실사진 2장, v4 합성본) 풀블리드 + 하단 스크림
v4 = Path("D:/shorts_preview/econ_sian_20261229_cuba_chip_v4_muse_visual.html").read_text(encoding="utf-8")
m = re.search(r'alt="opening"', v4); st = v4.rfind('src="', 0, m.start()) + 5; u = v4[st:v4.find('"', st)]
op = Image.open(io.BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGB")       # 810x1440
top = op.crop((0, 0, 810, 960)).resize((1080, 1280), Image.LANCZOS)                      # 옛 배너('코스피 5,139')가 있는 하단 제거
bot = top.crop((0, 1230, 1080, 1280)).resize((1080, 640), Image.BILINEAR).filter(ImageFilter.GaussianBlur(30))
full = Image.new("RGB", (1080, 1920)); full.paste(top, (0, 0)); full.paste(bot, (0, 1280))
pages["cut01"] = ("<html><meta charset=utf-8><style>" + BASE + ".bg{position:absolute;inset:0;background:url(%s) center/cover}.sc{position:absolute;left:0;right:0;bottom:0;height:900px;background:linear-gradient(180deg,rgba(5,7,12,0) 0%%,rgba(5,7,12,.92) 55%%,#05070c 100%%)}.h{position:absolute;left:64px;right:64px;bottom:250px}.tag{display:inline-block;background:#CC0000;padding:6px 20px;margin-bottom:24px}.note{position:absolute;left:64px;right:64px;bottom:70px;color:#9fb0c3}</style><body><div class=bg></div><div class=sc></div><div class=h><span class='tag B'>속보</span><div class=T style='font-size:64px'>미국, 쿠바 공습</div><div class=N style='font-size:150px;color:#ffd84a;margin-top:10px'>증시는?</div></div><div class='note B' style='font-size:36px'>합성 연출용 · 사건 현장 사진 아님 | Wikimedia Commons(공식 초상 2025)·U.S. Navy 221009-N-TL968-1248, 퍼블릭 도메인</div></body></html>") % b64(full)

# ---- 컷2: sphyrex-vox-skill 지도(map-prep 결과 mip0 + MapProjection 좌표) + 타격점 오버레이
meta = json.loads((CACHE / "meta.json").read_text(encoding="utf-8"))["projection"]
P = MapProjection(lon_min=meta["lon_min"], lon_max=meta["lon_max"], lat_min=meta["lat_min"], lat_max=meta["lat_max"], map_w=meta["map_w"])
mp = Image.open(CACHE / "mip0.png").convert("RGB"); sx = mp.width / P.map_w
hx, hy = P.ll_to_map(-82.38, 23.13); fx, fy = P.ll_to_map(-82.38, 25.2)           # 아바나 / 영공 밖 F-35 위치(약식 표시)
cw, ch = 810, 1440; x0 = int(hx * sx - cw * 0.5); y0 = int(hy * sx - ch * 0.42)
crop = mp.crop((x0, y0, x0 + cw, y0 + ch)).resize((1080, 1920), Image.LANCZOS)
k = 1080 / cw; HX, HY = (hx * sx - x0) * k, (hy * sx - y0) * k; FX, FY = (fx * sx - x0) * k, (fy * sx - y0) * k
fl = P.ll_to_map(-81.0, 27.5); LX, LY = (fl[0] * sx - x0) * k, (fl[1] * sx - y0) * k
pages["cut02"] = ("<html><meta charset=utf-8><style>" + BASE + ".bg{position:absolute;inset:0;background:url(%s) center/cover;filter:contrast(1.05)}.sv{position:absolute;inset:0}.card{position:absolute;left:64px;top:96px;background:#F4EFE5;color:#1A191D;padding:30px 40px;transform:rotate(-1.5deg);box-shadow:0 18px 40px rgba(0,0,0,.45)}.stamp{display:inline-block;border:6px solid #D02E2A;color:#D02E2A;padding:2px 18px;transform:rotate(-4deg)}.bar{position:absolute;left:40px;right:40px;bottom:200px;background:#1A191D;border:4px solid #EBBA2C;padding:22px;text-align:center}.src{position:absolute;left:64px;bottom:40px;color:#1A191D}</style><body><div class=bg></div><svg class=sv viewBox='0 0 1080 1920'><defs><radialGradient id=g><stop offset=0 stop-color='#D02E2A' stop-opacity=.55 /><stop offset=1 stop-color='#D02E2A' stop-opacity=0 /></radialGradient></defs><circle cx=%d cy=%d r=150 fill=url(#g) /><circle cx=%d cy=%d r=60 fill=none stroke='#D02E2A' stroke-width=6 /><circle cx=%d cy=%d r=105 fill=none stroke='#D02E2A' stroke-width=4 stroke-dasharray='12 10' /><line x1=%d y1=%d x2=%d y2=%d stroke='#1A191D' stroke-width=5 stroke-dasharray='18 12' /><g fill='#1A191D'>%s</g><circle cx=%d cy=%d r=15 fill='#D02E2A' stroke='#fff' stroke-width=4 /><text x=%d y=%d font-size=36 font-weight=900 fill='#1A191D' stroke='#F4EFE5' stroke-width=9 paint-order=stroke font-family='Malgun Gothic'>아바나 일대(약식 표시)</text><text x=%d y=%d font-size=36 font-weight=900 fill='#1A191D' stroke='#F4EFE5' stroke-width=9 paint-order=stroke font-family='Malgun Gothic'>F-35A 4대 · 쿠바 영공 밖</text></svg><div class=card><span class='stamp T'>속보</span><div class=N style='margin-top:14px'>32발</div><div class=B>12/28 새벽 · 정밀유도폭탄 투하</div></div><div class='bar T' style='font-size:64px'>대응 사격 아직 없다고 알려져</div><div class='src B' style='font-size:36px'>지도: Natural Earth 1:50m(sphyrex vox_kit map-prep) · 출처 YTN 12/28(CNN 인용)</div></body></html>") % (
    b64(crop), HX, HY, HX, HY, HX, HY, FX, FY, HX, HY - 62,
    "".join('<polygon points="%d,%d %d,%d %d,%d"/>' % (FX + dx, FY - 22, FX + dx - 15, FY + 12, FX + dx + 15, FY + 12) for dx in (-90, -30, 30, 90)),
    HX, HY, HX + 30, HY + 100, FX - 150, FY - 60)

# ---- ECharts (tools/vendor/echarts.min.js) 컷3·5
EC = Path("D:/shorts-maker/tools/vendor/echarts.min.js").read_text(encoding="utf-8")
def echart_page(title, big, badge, opt_js, cards, src, accent="#CC0000"):
    cards_html = "".join("<div class=cd><div class=B style='color:#9fb0c3'>%s</div><div class=T>%s</div></div>" % c for c in cards)
    return (("<html><meta charset=utf-8><script>@@EC@@</script><style>" + BASE + ".hd{position:absolute;left:64px;right:64px;top:90px}.big{position:absolute;left:64px;top:230px;color:#ffd84a}.bd{position:absolute;right:64px;top:260px;background:%s;padding:14px 30px;border-radius:50px}#ch{position:absolute;left:30px;top:470px;width:1020px;height:900px}.cds{position:absolute;left:64px;right:64px;top:1440px;display:flex;gap:24px}.cd{flex:1;background:linear-gradient(135deg,#142a47,#0c1c32);border:1px solid #2b4465;border-radius:20px;padding:26px}.src{position:absolute;left:64px;right:64px;bottom:60px;color:#9fb0c3}</style><body><div class='hd T'>%s</div><div class='big N'>%s</div><div class='bd T' style='font-size:64px'>%s</div><div id=ch></div><div class=cds>%s</div><div class='src B'>%s</div><script>const c=echarts.init(document.getElementById('ch'),null,{renderer:'svg'});c.setOption(%s);</script></body></html>") % (accent, title, big, badge, cards_html, src, opt_js)).replace("@@EC@@", EC)
kopt = json.dumps({"animation": False, "grid": {"left": 110, "right": 60, "top": 60, "bottom": 80},
    "xAxis": {"type": "category", "data": ["12/26", "12/28", "12/29", "12/30"], "axisLabel": {"color": "#cbd5e1", "fontSize": 36}, "axisLine": {"lineStyle": {"color": "#475569"}}},
    "yAxis": {"type": "value", "min": 5100, "max": 5280, "splitNumber": 3, "axisLabel": {"color": "#9fb0c3", "fontSize": 36}, "splitLine": {"lineStyle": {"color": "#1f3350"}}},
    "series": [{"type": "line", "data": [{"value": 5246.43, "label": {"formatter": "5,246.43"}}, {"value": 5139.09, "label": {"formatter": "5,139.09", "position": "bottom"}}, {"value": 5238.44, "label": {"formatter": "5,238.44"}}, {"value": 5177.80, "label": {"formatter": "5,177.80", "position": "bottom"}}], "symbolSize": 22, "lineStyle": {"width": 10, "color": "#ffd84a"}, "itemStyle": {"color": "#ffd84a"},
                "areaStyle": {"color": {"type": "linear", "x": 0, "y": 0, "x2": 0, "y2": 1, "colorStops": [{"offset": 0, "color": "rgba(255,216,74,.35)"}, {"offset": 1, "color": "rgba(255,216,74,0)"}]}},
                "label": {"show": True, "color": "#fff", "fontSize": 36, "fontWeight": 700, "position": "top"}}]})
pages["cut03"] = echart_page("12/30 폐장일 코스피", "5,177.80", "-1.16%", kopt,
    [("연간 상승률", "+22.9%"), ("코스닥 779.11", "+2.27%")], "출처: 뉴시스·파이낸셜뉴스·포인트데일리 12/30 · 12/26은 12/28 종가+하락폭(107.34p)으로 산출")
ropt = json.dumps({"animation": False, "grid": {"left": 70, "right": 70, "top": 110, "bottom": 90},
    "xAxis": {"type": "category", "data": ["2024년", "2026년 1~8월"], "axisLabel": {"color": "#cbd5e1", "fontSize": 36}, "axisLine": {"lineStyle": {"color": "#475569"}}},
    "yAxis": {"type": "value", "min": 0, "max": 100, "show": False},
    "series": [{"type": "bar", "barWidth": 260, "data": [{"value": 87.4, "itemStyle": {"color": "#5b6b82"}}, {"value": 92.8, "itemStyle": {"color": "#CC0000"}}],
                "label": {"show": True, "position": "insideTop", "color": "#fff", "fontSize": 36, "fontWeight": 900, "formatter": "{c}%"},}]})
pages["cut05"] = echart_page("한국 영구자석 중국산 비중", "92.8%", "+5.4%p", ropt,
    [("규제 유예 종료", "1/10"), ("중국 측 검토", "전면 금지")], "출처: 국회예산정책처 보고서 인용 이투데이 12/28 · 금속 영구자석 수입 기준(올해 1~8월)")

# ---- html-ppt-skill 컷4 (base.css + theme 카드 레이아웃)
HP = ENG / "html-ppt-skill" / "assets"
css = (HP / "base.css").read_text(encoding="utf-8") + "\n" + (HP / "themes" / "aurora.css").read_text(encoding="utf-8")
pages["cut04"] = ("<html><meta charset=utf-8><style>" + css + BASE + ":root{--accent:#ff4d4f;--bad:#ff4d4f}body{background:radial-gradient(1200px 900px at 20% 0%,#16294a,#0A1A2F 60%)}.hd{position:absolute;left:64px;right:64px;top:90px}.g{position:absolute;left:64px;right:64px;top:240px;display:grid;grid-template-columns:1fr 1fr;gap:28px}.card{padding:34px 28px;border-radius:24px;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.18);}.bdg{display:inline-block;background:#ff4d4f;color:#fff;padding:8px 26px;border-radius:40px;margin:14px 0}.cmp{position:absolute;left:64px;right:64px;top:700px}.cmp .r{display:flex;align-items:center;margin-bottom:22px}.cmp em{width:230px;font-style:normal}.cmp u{display:block;height:64px;background:#ff4d4f;border-radius:6px}.cmp span{margin-left:18px}.w{position:absolute;left:64px;right:64px;top:1180px}.chip{display:flex;align-items:center;gap:22px;padding:26px 30px;margin-bottom:22px;border-radius:20px;background:rgba(255,255,255,.06);border-left:10px solid #ff4d4f}.chip b{min-width:200px}.src{position:absolute;left:64px;right:64px;bottom:60px;color:#9fb0c3}</style><body>"
  "<div class='hd T'>반도체 두 종목, 같이 빠졌다</div><div class=g><div class=card><div class=B style='color:#9fb0c3'>삼성전자</div><div class=T>176,100원</div><div class='bdg T' style='font-size:64px'>-2.76%</div></div><div class=card><div class=B style='color:#9fb0c3'>SK하이닉스</div><div class=T>1,124,000원</div><div class='bdg T' style='font-size:64px'>-2.85%</div></div></div>"
  "<div class=cmp><div class='B' style='color:#9fb0c3;margin-bottom:18px'>12/30 낙폭 비교 — 두 종목이 코스피보다 컸다</div><div class='r B'><em>코스피</em><u style='width:@@A@@px;background:#8a94a6'></u><span>-1.16%</span></div><div class='r B'><em>삼성전자</em><u style='width:@@B@@px'></u><span>-2.76%</span></div><div class='r B'><em>SK하이닉스</em><u style='width:@@C@@px'></u><span>-2.85%</span></div></div><div class=w><div class='B' style='color:#9fb0c3;margin-bottom:18px'>미국 반도체 수출통제법</div><div class='chip'><b class=T style='font-size:64px;color:#ffd84a'>1/1</b><span class=B>서명 없이 자동 발효 예정</span></div><div class='chip'><b class=T style='font-size:64px;color:#ffd84a'>18개월</b><span class=B>블랙웰급 AI칩 중국 도입 차단(최소)</span></div><div class='chip'><b class=T style='font-size:64px;color:#ffd84a'>5년</b><span class=B>삼성·SK 중국 공장 예외 · 장비 반입은 매년 허가</span></div></div>"
  "<div class='src B'>출처: 파이낸셜뉴스 12/30 · 헤럴드경제 12/31 · 아주경제 12/28</div></body></html>").replace("@@A@@", "151").replace("@@B@@", "359").replace("@@C@@", "371")

# ---- 엔진 CNN 템플릿(explainer-video/cnn-news-econ) 컷6·7: 복사본에서 장면만 교체해 실제 실행
demo = (ENG / "explainer-video/styles/cnn-news-econ/demo/index.html").read_text(encoding="utf-8")
head_part = demo[: demo.index("// ---- scenes (main graphic area")]
head_part = re.sub(r"const CUTS=\[[^\]]*\];", "const CUTS=[0,7,14];", head_part)
head_part = re.sub(r"const SUBS=\[.*?\]\];", 'const SUBS=[["원·달러 환율은","1,333원으로 마감"],["반도체 비중 큰 계좌일수록","새해 첫 장 변동이 클 수 있어요","자세한 수치는 설명란·고정댓글"]];', head_part, flags=re.S)
head_part = re.sub(r"const HEAD=\[.*?\]\];", 'const HEAD=[["마감","12/30 장마감 보드"],["내 지갑","새해 첫 장 체크 3가지"]];', head_part, flags=re.S)
head_part = re.sub(r"const SRC=\[.*?\];", 'const SRC=["포인트데일리·파이낸셜뉴스 12/30 · 투자 권유 아님","헤럴드경제 12/31 · 이투데이 12/28 · 투자 권유 아님"];', head_part, flags=re.S)
head_part = re.sub(r"const msg='[^']*'", "const msg='숫자로 읽는 세상   ●   코스피 5,177.80 -1.16%   ●   코스닥 779.11 +2.27%   ●   삼성전자 -2.76%   ●   SK하이닉스 -2.85%   ●   원/달러 1,333.0   ●   투자 권유 아님   '", head_part)
head_part = re.sub(r"duration:57\.92", "duration:14", head_part); head_part = re.sub(r"CUTS\.slice\(0,6\)", "CUTS.slice(0,2)", head_part)
scenes = r"""// ---- v5b scenes
const ROWS=[['코스피','5,177.80','-1.16%',0],['코스닥','779.11','+2.27%',1],['삼성전자','176,100원','-2.76%',0],['SK하이닉스','1,124,000원','-2.85%',0],['원/달러','1,333.0원','15:30',2]];
function s1(st,t){ const {ctx:c,W}=st;
  tx(st,'휴장 전 마지막 거래일',72,418,34,GREY,700,{align:'left',weight:700});
  const fg=out(t,2.2,3); c.save(); c.globalAlpha=fg; round(c,72,1610,936,150,10,PANEL); rect(c,72,1610,12,150,RED); tx(st,'연간 등락(2025말 대비)',110,1655,34,GREY,600,{align:'left',weight:700}); tx(st,'코스피 +22.9%  ·  코스닥 -15.8%',W/2+20,1720,52,WHITE,860); c.restore();
  ROWS.forEach(([n,v,d,k],i)=>{ const y=450+i*152, e=out(t,.15+i*.2,.75+i*.2);
    c.save(); c.globalAlpha=e; c.translate((1-e)*130,0);
    round(c,72,y,936,130,10,PANEL); rect(c,72,y,12,130,k==1?'#22c55e':k==0?RED:GREY);
    tx(st,n,112,y+66,42,WHITE,250,{align:'left'}); num(st,v,650,y+66,48,WHITE,300,{align:'right'});
    round(c,676,y+34,296,62,31,k==1?'#14532d':k==0?'#7f1d1d':'#2a2b30'); tx(st,d,824,y+66,38,WHITE,250); c.restore(); });
}
function s2(st,t){ const {ctx:c,W}=st;
  const items=[['반도체 비중','삼성전자 -2.76% · SK하이닉스 -2.85%'],['환율 1,333원','12/30 15:30 기준 · 전 거래일 +2.7원'],['1월 1일 자동 발효','반도체 수출통제법 · 1/10 희토류 규제 유예 종료']];
  items.forEach(([a,b],i)=>{ const y=400+i*232, e=out(t,.3+i*.5,1.1+i*.5);
    c.save(); c.globalAlpha=e; c.translate((1-e)*140,0); round(c,72,y,936,206,10,PANEL); rect(c,72,y,12,206,RED);
    disk(c,160,y+103,44,RED); tx(st,'✓',160,y+106,54,WHITE,60);
    tx(st,a,232,y+76,52,WHITE,740,{align:'left'}); tx(st,b,232,y+148,32,GREY,740,{align:'left',weight:700}); c.restore(); });
  const f2=out(t,3.2,4); c.save(); c.globalAlpha=f2; round(c,72,1610,936,150,10,PANEL); rect(c,72,1610,12,150,RED); tx(st,'함께 볼 것',110,1655,34,GREY,600,{align:'left',weight:700}); tx(st,'영구자석 중국산 92.8% · 1/10 유예 종료',W/2+20,1720,46,WHITE,860); c.restore();
  const g=out(t,2.4,3.2); c.save(); c.globalAlpha=g; round(c,72,1112,936,138,10,RED);
  tx(st,'구독하고 다음 신호 받기',W/2,1160,56,WHITE,860); tx(st,'출처는 설명란·고정댓글',W/2,1218,34,'#ffd5d5',860,{weight:700}); c.restore();
}
const SCENES=[s1,s2];
film.start((t,st)=>{
  let i=0; while(i<1 && t>=CUTS[i+1]) i++;
  const lt=t-CUTS[i], {ctx:c,W,H}=st;
  bgFrame(st,lt); SCENES[i](st,lt); header(st,lt,i); ticker(st,t); subtitle(st,t,i);
});
</script></body></html>"""
eng_dir = ENG / "explainer-video/styles/cnn-news-econ/demo_v5_tmp"; eng_dir.mkdir(exist_ok=True)
(eng_dir / "index.html").write_text(head_part + scenes, encoding="utf-8")

# ---- 실행: 엔진 서버 + playwright 캡처
srv = subprocess.Popen([sys.executable, "-m", "http.server", "8791", "--directory", str(ENG / "explainer-video")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(2); shots = {}; lint = {}
try:
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": W_, "height": H_})
        for n, h in pages.items():
            (HERE / (n + ".html")).write_text(h, encoding="utf-8"); pg.goto((HERE / (n + ".html")).as_uri()); pg.wait_for_timeout(900)
            f = OUT / (n + ".png"); pg.screenshot(path=str(f)); shots[n] = f
            lint[n] = DL.lint_html(re.sub(r"(data:image/[^\"')]+)|(<script>.*?</script>)", "", h, flags=re.S))
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto("http://localhost:8791/styles/cnn-news-econ/demo_v5_tmp/index.html?aspect=9:16&hud=0&capture=1"); pg.wait_for_timeout(2500)
        for n, t in (("cut06", 6.0), ("cut07", 13.0)):
            pg.evaluate("t=>window.seekTo(t)", t); pg.wait_for_timeout(300); f = OUT / (n + ".png"); pg.screenshot(path=str(f)); shots[n] = f
        print("engine page errors:", errs[:2]); b.close()
finally:
    srv.terminate(); shutil.rmtree(eng_dir, ignore_errors=True)
order = ["cut01", "cut02", "cut03", "cut04", "cut05", "cut06", "cut07"]
sh = Image.new("RGB", (2160, 1920), "#070b14")
for k, n in enumerate(order): sh.paste(Image.open(shots[n]).convert("RGB").resize((540, 960)), (k % 4 * 540, k // 4 * 960))
sh.save(OUT / "contact_sheet.jpg", quality=88)
claims = [dict(id="F1", value=5177.80, unit="pt", source_id="a"), dict(id="F4", value=-2.76, unit="%", source_id="b"), dict(id="F5", value=-2.85, unit="%", source_id="c"), dict(id="F14", value=92.8, unit="%", source_id="d")]
srcs = {"a": dict(value=5177.80, unit="pt", url="https://www.fnnews.com/news/202612301815459274", date="2026-12-30"), "b": dict(value=-2.76, unit="%", url="https://www.fnnews.com/news/202612301815459274", date="2026-12-30"),
        "c": dict(value=-2.85, unit="%", url="https://www.fnnews.com/news/202612301815459274", date="2026-12-30"), "d": dict(value=92.8, unit="%", url="https://www.etoday.co.kr/news/view/2665977", date="2026-12-28")}
vc = DL.verify_claims(claims, srcs)
ENGN = {"cut01": "Pillow 합성(퍼블릭 도메인 사진, 엔진 아님) + HTML 스크림", "cut02": "sphyrex-vox-skill: python -m vox_kit map-prep --countries CUB,USA + vox_kit.map_engine.MapProjection 좌표", "cut03": "ECharts(tools/vendor/echarts.min.js) 실제 렌더",
        "cut04": "html-ppt-skill: assets/base.css + themes/aurora.css 카드 레이아웃", "cut05": "ECharts(tools/vendor/echarts.min.js) 실제 렌더", "cut06": "explainer-video: styles/cnn-news-econ 데모 코드 복사·장면 교체 후 playwright 캡처", "cut07": "explainer-video: styles/cnn-news-econ 동일"}
rep = "<h2>컷별 사용 엔진</h2><ul>" + "".join("<li>%s — %s</li>" % (n, ENGN[n]) for n in order) + "</ul><p>미사용: motionforge(전환 리듬은 이번에 실행하지 않음)</p><h2>검증</h2><p>verify_claims: %s · 직접 만든 HTML 컷 lint_html: %s</p><p>시안 전용 — 음성·본 렌더·업로드 없음</p>" % ("PASS" if not vc else "FAIL " + str(vc), "; ".join("%s=%s" % (n, "PASS" if not v else "FAIL " + str(v)[:80]) for n, v in lint.items()))
cuts_html = "".join("<figure><img src='%s'><figcaption>%s · %s</figcaption></figure>" % (b64(Image.open(shots[n])), n, ENGN[n].split(':')[0]) for n in order)
(OUT / "index.html").write_text("<!-- template: econ_cnn_v5 --><html lang=ko><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>경제쇼츠 v5b 시안</title><style>body{background:#05070c;color:#e5e7eb;font-family:%s;max-width:560px;margin:0 auto;padding:12px}figure{margin:0 0 18px}img{width:100%%;border-radius:8px}figcaption{color:#9fb0c3;font-size:13px;margin-top:4px}h2{font-size:16px;border-left:5px solid #CC0000;padding-left:8px}li,p{font-size:13px;line-height:1.5}</style><body>%s%s</body></html>" % (FONT, cuts_html, rep), encoding="utf-8")
print("lint:", {n: v for n, v in lint.items() if v}, "verify:", vc); print("ok", [f.name for f in OUT.glob("*")])
