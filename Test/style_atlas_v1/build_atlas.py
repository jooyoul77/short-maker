"""Style Atlas v1 — 5x2 시안. 정지컷만, 업로드 없음. 실제 컴포넌트 렌더(REAL) vs HTML 재현(MOCK)은 각 컷 하단 배지에 표기."""
import base64, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
R = Path(__file__).resolve().parents[2]; O = Path(__file__).resolve().parent; RAW = O / "raw"
PUB = R / "studio/fusion/remotion/public"
u = lambda p: Path(p).as_uri()
NY = u(PUB / "news_sian_20261226_us10y5/nyse_a.jpg"); CAP = u(PUB / "news_sian_20261226_us10y5/capitol.jpg")
AN = lambda n: u(PUB / f"anchor/{n}.png")
V3 = lambda n: u(R / f"Test/sian_20261226_us10y8cut_v3/cut{n:02d}.png")
OSM = u(R / "docs/reports/434_osm_city_block_stills/yeouido_real_100_v1_f0120.png")
E3 = u(RAW / "a4_econ3d.png")
CSS = """*{margin:0;box-sizing:border-box}body{width:1080px;height:1920px;position:relative;overflow:hidden;font-family:'Malgun Gothic',sans-serif;color:#fff;background:#0a0f1c}
.abs{position:absolute}.tag{position:absolute;left:0;top:0;background:#ffd400;color:#000;font:900 54px 'Malgun Gothic';padding:10px 26px;z-index:9}
.tech{position:absolute;right:0;top:0;background:#000c;color:#ffd400;font:800 34px 'Malgun Gothic';padding:12px 20px;z-index:9;text-align:right;line-height:1.3}
.st{position:absolute;left:0;bottom:0;width:100%;background:#000d;font:700 32px 'Malgun Gothic';padding:10px 20px;z-index:9}
.big{font-weight:900}.up{color:#10b981}.dn{color:#ef4444}"""
def page(code, tech, status, body, extra_css=""):
    return f"<html><meta charset=utf8><style>{CSS}{extra_css}</style><body>{body}<div class=tag>{code}</div><div class=tech>{tech}</div><div class=st>{status}</div></body></html>"
def sub(t, hi=""): return f"<div class=abs style='left:40px;right:40px;bottom:150px;text-align:center;font:900 74px Malgun Gothic;-webkit-text-stroke:3px #000;paint-order:stroke;z-index:5'>{t.replace(hi,f'<span style=color:#ffd400>{hi}</span>') if hi else t}</div>"
C = {}
C["A1"] = page("A1","NewsDataViz gauge<br>kinetic_subs","REAL: v3 컷2(Remotion CNN) + 자막은 HTML 재현",
  f"<img src='{V3(2)}' style='width:1080px'>"+sub("10년물 5.03% 올랐는데 PCE는 3.8%","5.03%"))
C["A2"] = page("A2","ArticleHighlight<br>MarkerSwipe","MOCK: 다큐 에디토리얼 HTML 재현(컴포넌트 미연동)",
  """<div class=abs style='inset:0;background:#f4f1ea;color:#111'></div>
  <div class=abs style='left:70px;top:200px;right:70px;color:#111;font-family:Batang,serif'>
  <div style='font:700 36px Malgun Gothic;letter-spacing:6px;border-bottom:4px solid #111;padding-bottom:14px'>숫자로 읽는 세상 · 2026.12.26</div>
  <div style='font:900 112px/1.15 Batang,serif;margin-top:50px'>물가는 <span style='background:linear-gradient(transparent 45%,#ffe14d 45%)'>3.8%</span>,<br>금리는 <span style='background:linear-gradient(transparent 45%,#ffe14d 45%)'>5.03%</span></div>
  <div style='font:500 48px/1.7 Batang,serif;margin-top:70px'>11월 PCE 물가는 전년 대비 <b style='background:#ffe14d'>3.8%</b>. 미국 10년물 금리는 4.98%에서 5.03%로 올랐다. 삼성전자는 <b style='background:#ffe14d'>+3.1%</b>, SK하이닉스는 <b style='background:#ffe14d'>-3.8%</b>로 갈렸다.</div></div>""")
C["A3"] = page("A3","OSM 3D 시티블록<br>빅넘버 HUD","REAL: 434 여의도 OSM 스틸 재사용 + HUD는 HTML",
  f"<img src='{OSM}' style='width:1080px;height:1920px;object-fit:cover'><div class=abs style='left:0;right:0;top:130px;background:linear-gradient(#000e,#0000);padding:60px 50px 150px'><div style='font:800 44px Malgun Gothic;color:#ffd400'>여의도 · 월요일 개장 전</div><div class=big style='font-size:230px;line-height:1.05'>5.03%</div><div style='font:700 52px Malgun Gothic'>美 10년물 · PCE 3.8%</div></div>")
C["A4"] = page("A4","Three.js EconStage3D<br>16:9 전체 레터박스","REAL: Econ3D 렌더 · 데이터는 원/달러 샘플(10년물 미연동)",
  f"<div class=abs style='inset:0;background:#0B1220'></div><img src='{E3}' style='position:absolute;left:0;top:560px;width:1080px'>"
  "<div class=abs style='left:50px;top:200px;font:900 90px Malgun Gothic'>3D 막대 디오라마</div>")
C["A5"] = page("A5","echarts_v2 정적차트<br>출처 배지","MOCK: ECharts 대신 SVG로 Bloomberg 톤 재현",
  """<div class=abs style='inset:0;background:#0B0F14'></div><div class=abs style='left:70px;top:190px;right:70px'><div style='font:600 40px Malgun Gothic;color:#8B949E'>12/18→12/24 종가 등락률</div><div style='font:800 96px Malgun Gothic;margin-top:20px'>삼성전자 <span style='color:#E6EDF3'>+3.1%</span><br>SK하이닉스 <span style='color:#E5484D'>-3.8%</span></div></div>
  <svg class=abs style='left:70px;top:700px' width=940 height=800><line x1=0 x2=940 y1=400 y2=400 stroke=#8B949E55 stroke-width=3 />
  <rect x=180 y=400 width=220 height=250 fill=#8B949E /><rect x=540 y=400 width=220 height=320 fill=#E5484D transform='translate(0,0)'/>
  <rect x=180 y=150 width=220 height=250 fill=#8B949E /><text x=290 y=125 fill=#E6EDF3 font-size=44 text-anchor=middle font-weight=700>+3.1%</text><text x=650 y=775 fill=#E5484D font-size=44 text-anchor=middle font-weight=700>-3.8%</text></svg>
  <div class=abs style='left:70px;top:1560px;font:600 32px Malgun Gothic;color:#8B949E;border:2px solid #8B949E66;padding:8px 18px;border-radius:8px'>출처 · Yahoo Finance 종가</div>""")
C["A6"] = page("A6","SplitCompare<br>NewsStatRow 카운트업","MOCK: HTML 재현(카운트업 최종 프레임)",
  """<div class=abs style='left:0;top:0;width:100%;height:50%;background:linear-gradient(#064e3b,#10b981)'></div><div class=abs style='left:0;top:50%;width:100%;height:50%;background:linear-gradient(#ef4444,#450a0a)'></div>
  <div class=abs style='left:0;right:0;top:240px;text-align:center'><div style='font:800 70px Malgun Gothic'>삼성전자 ▲</div><div class=big style='font-size:260px'>+3.1%</div></div>
  <div class=abs style='left:0;right:0;top:1000px;text-align:center'><div class=big style='font-size:260px'>-3.8%</div><div style='font:800 70px Malgun Gothic'>SK하이닉스 ▼</div></div>
  <div class=abs style='left:0;right:0;top:920px;text-align:center'><span style='background:#000;font:900 56px Malgun Gothic;padding:10px 40px;border:4px solid #fff'>VS</span></div>
  <div class=abs style='left:60px;right:60px;top:1560px;display:flex;gap:20px;font:800 44px Malgun Gothic;text-align:center'><div style='flex:1;background:#000a;padding:20px'>PCE<br>3.8%</div><div style='flex:1;background:#000a;padding:20px'>10년물<br>5.03%</div></div>""")
C["A7"] = page("A7","before_after PIP<br>real_photo + ASS 숫자","MOCK: 실사(NYSE·국회) 실제 파일 + PIP/자막 HTML 재현",
  f"<img src='{NY}' style='width:1080px;height:1920px;object-fit:cover'><div class=abs style='left:0;top:0;width:100%;height:100%;background:linear-gradient(#0008,#0000 40%,#000b)'></div><div class=abs style='right:40px;top:200px;width:440px;height:620px;border:6px solid #ffd400;background:url({CAP}) center/cover'><div class=abs style='left:0;bottom:0;background:#ffd400;color:#000;font:900 38px Malgun Gothic;padding:6px 14px'>BEFORE 4.98%</div></div><div class=abs style='left:40px;top:200px;background:#ef4444;font:900 38px Malgun Gothic;padding:6px 14px'>AFTER</div>"
  +sub("금리 5.03%, PCE 3.8%","5.03%").replace("bottom:150px","bottom:400px"))
C["A8"] = page("A8","TimelinePanel<br>GraphLine 드로잉","MOCK: HTML/SVG 재현",
  """<div class=abs style='left:60px;top:190px;font:900 100px/1.15 Malgun Gothic'>12/18 → 12/26<br><span style='color:#ffd400'>변곡점 3개</span></div>
  <svg class=abs style='left:40px;top:640px' width=1000 height=900><polyline points='40,640 250,520 420,600 650,330 960,160' fill=none stroke=#ffd400 stroke-width=12 stroke-linecap=round /><g fill=#fff><circle cx=250 cy=520 r=20 /><circle cx=650 cy=330 r=20 /><circle cx=960 cy=160 r=24 fill=#ef4444 /></g>
  <g font-size=40 font-weight=800 fill=#fff font-family='Malgun Gothic'><text x=40 y=700>12/18 4.98%</text><text x=230 y=480>12/22 눌림</text><text x=560 y=290>12/23 PCE 3.8%</text><text x=700 y=120 fill=#ef4444>5.03%</text></g></svg>
  <div class=abs style='left:60px;right:60px;top:1620px;height:6px;background:#fff4'></div><div class=abs style='left:60px;top:1640px;font:700 38px Malgun Gothic;display:flex;gap:150px'><span>12/18</span><span>12/22</span><span>12/23</span><span>12/26</span></div>""")
C["A9"] = page("A9","Anchor 4포즈 + Rail<br>Diagram 밸류체인","MOCK: 앵커 PNG 실제 에셋 + 다이어그램 HTML 재현",
  f"<div class=abs style='inset:0;background:linear-gradient(#10224a,#070b14)'></div><img src='{AN('warn')}' class=abs style='left:-60px;top:140px;height:900px'><div class=abs style='right:50px;top:230px;width:520px;font:900 66px/1.25 Malgun Gothic;background:#fff;color:#111;padding:30px;border-radius:24px'>금리 5%대,<br>반도체는<br>갈렸습니다</div>"
  "<div class=abs style='left:50px;right:50px;top:1120px;display:flex;flex-direction:column;gap:30px;font:800 52px Malgun Gothic;text-align:center'><div style='background:#e50914;padding:24px'>PCE 3.8% · 10년물 5.03%</div><div>▼</div><div style='background:#fff;color:#111;padding:24px'>외국인 수급 · 환율</div><div>▼</div><div style='background:#10b981;padding:24px'>삼전 +3.1% | 하이닉스 -3.8%</div></div>"
  "<div class=abs style='left:0;right:0;top:1740px;display:flex;justify-content:center;gap:16px;font:700 34px Malgun Gothic'><span style='background:#e50914;padding:6px 18px'>① 물가</span><span style='background:#fff3;padding:6px 18px'>② 금리</span><span style='background:#fff3;padding:6px 18px'>③ 반도체</span></div>")
C["A10"] = page("A10","CompareTable<br>변형 SVG + 면책 배지","MOCK: 표·차트 HTML 재현(variant_charts 미연동)",
  """<div class=abs style='inset:0;background:#0d1424'></div><div class=abs style='left:60px;right:60px;top:200px'><div style='font:900 80px Malgun Gothic'>삼전 vs 하이닉스</div>
  <table style='width:100%;margin-top:50px;border-collapse:collapse;font:800 52px Malgun Gothic;text-align:center'><tr style='background:#e50914'><th style='padding:22px'>항목</th><th>삼성전자</th><th>SK하이닉스</th></tr>
  <tr style='background:#fff1'><td style='padding:26px'>종가</td><td>183,700원</td><td>1,178,000원</td></tr><tr><td style='padding:26px'>등락</td><td class=up>+3.1%</td><td class=dn>-3.8%</td></tr><tr style='background:#fff1'><td style='padding:26px'>10년물</td><td colspan=2>5.03%</td></tr><tr><td style='padding:26px'>PCE</td><td colspan=2>3.8%</td></tr></table></div>
  <svg class=abs style='left:60px;top:1200px' width=960 height=300><polyline points='0,60 200,80 400,70 600,120 800,200 950,260' fill=none stroke=#ef4444 stroke-width=10 /><text x=0 y=30 fill=#8B949E font-size=34 font-family='Malgun Gothic'>변형 차트 ① cliff_line (하이닉스 흐름 예시, 모양만)</text></svg>
  <div class=abs style='left:60px;right:60px;bottom:140px;background:#fff;color:#111;font:800 36px Malgun Gothic;padding:14px 20px;border-left:14px solid #e50914'>⚠ 투자 권유 아님 · 고정댓글 면책 참조</div>""")
def main():
    ims = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width":1080,"height":1920})
        for k, h in C.items():
            f = O / f"{k}.html"; f.write_text(h, encoding="utf8"); pg.goto(f.as_uri()); pg.wait_for_timeout(400)
            png = O / f"{k}.png"; pg.screenshot(path=str(png)); ims.append(Image.open(png).convert("RGB").resize((540, 960), Image.LANCZOS))
        b.close()
    sh = Image.new("RGB", (540 * 5 + 60, 960 * 2 + 30), "#000")
    for i, im in enumerate(ims): sh.paste(im, (10 + i % 5 * 550, 10 + i // 5 * 970))
    sh.save(O / "style_atlas_5x2.jpg", quality=90); print("ok", sh.size)
main()
