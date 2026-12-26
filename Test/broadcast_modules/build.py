# -*- coding: utf-8 -*-
"""세계 방송사 I/M/O 모듈 22종 HTML 라이브러리 빌더 (Remotion 0회, Prod 무수정).
산출: index.html(조합기+카드), m/<ID>.html(1080x1920 단독), contact sheet jpg(별도 sheet.py)."""
import json, pathlib, math

OUT = pathlib.Path(__file__).parent
SAFE = 1500  # safeBottom: 자막 안전영역 시작 y

SS, SK, US10, PCE = "183,700원", "1,178,000원", "5.03%", "3.8%"

def line_pts(vals, x0, x1, y0, y1, lo, hi):
    n = len(vals)
    return [(x0 + (x1 - x0) * i / (n - 1), y1 - (y1 - y0) * (v - lo) / (hi - lo)) for i, v in enumerate(vals)]

def poly(pts): return " ".join(f"{x:.0f},{y:.0f}" for x, y in pts)

Y10 = [4.38, 4.46, 4.55, 4.62, 4.70, 4.78, 4.85, 4.93, 5.03]
HYN = [100, 104, 103, 109, 115, 112, 121, 118, 114]

M = []  # modules
def mod(id, slot, name, bc, engine, sample, css, html):
    M.append(dict(id=id, slot=slot, name=name, bc=bc, engine=engine, sample=sample,
                  css=css.replace("§", f".m-{id}"), html=html))

SANS = "'Malgun Gothic','Noto Sans KR',sans-serif"
SERIF = "'Batang','Noto Serif KR',serif"
MONO = "'Consolas','D2Coding',monospace"

# ============ I: 인트로 7종 ============
mod("I01", "I", "속보 레드 로어써드", "CNN", "motionforge (kinetic-title 계열)", "SK하이닉스 −3.8% · 삼성전자 183,700원 +3.1%",
"""§{background:radial-gradient(circle at 50%% 30%%,#2a0a0a,#080808 70%%)}
§ .tag{position:absolute;left:70px;top:230px;background:#cc0000;color:#fff;font:900 64px %s;padding:14px 38px;letter-spacing:4px}
§ .live{position:absolute;right:70px;top:250px;color:#fff;font:800 40px %s;display:flex;gap:14px;align-items:center}
§ .live i{width:26px;height:26px;border-radius:50%%;background:#f33;animation:blink 1s infinite}
§ h1{position:absolute;left:70px;right:70px;top:420px;margin:0;color:#fff;font:900 150px/1.08 %s;letter-spacing:-4px}
§ h1 em{color:#ff3b3b;font-style:normal}
§ .bar{position:absolute;left:0;top:1170px;width:1080px;height:150px;background:#cc0000;color:#fff;font:800 56px/150px %s;padding-left:70px;box-sizing:border-box}
§ .bar2{position:absolute;left:0;top:1320px;width:1080px;height:96px;background:#fff;color:#111;font:700 40px/96px %s;overflow:hidden;white-space:nowrap}
§ .bar2 span{display:inline-block;padding-left:1080px;animation:tick 9s linear infinite}""" % (SANS,SANS,SANS,SANS,SANS),
"""<div class="tag a" style="--an:wipe">속보</div><div class="live a" style="--d:.3s"><i></i>LIVE</div>
<h1 class="a" style="--d:.2s">SK하이닉스<br><em>−3.8%</em><br>급락</h1>
<div class="bar a" style="--an:wipe;--d:.7s">삼성전자 183,700원 ▲3.1%</div>
<div class="bar2 a" style="--d:1s"><span>미 10년물 5.03% · PCE 3.8% · 외국인 순매도 이어져 · 반도체 변동성 확대 ·</span></div>""")

mod("I02", "I", "월드뉴스 화이트 블록", "BBC", "html-ppt (news-broadcast 테마)", "美 10년물 5.03% — 2007년 이후 최고",
"""§{background:linear-gradient(160deg,#1c1c1c,#2e2e2e)}
§ .box{position:absolute;left:70px;top:200px;display:flex;gap:12px}
§ .box b{width:96px;height:96px;background:#fff;color:#111;font:900 66px/96px %s;text-align:center}
§ .world{position:absolute;left:70px;top:330px;color:#bbb;font:700 40px %s;letter-spacing:10px}
§ .hl{position:absolute;left:70px;right:70px;top:520px;background:#bb1919;color:#fff;font:900 128px/1.12 %s;padding:44px 50px;letter-spacing:-3px}
§ .sub{position:absolute;left:70px;right:70px;top:1010px;background:#fff;color:#111;font:700 54px/1.3 %s;padding:34px 50px}
§ .rule{position:absolute;left:70px;top:1220px;height:8px;width:940px;background:#bb1919;transform-origin:left}""" % (SANS,SANS,SANS,SANS),
"""<div class="box"><b class="a" style="--an:pop">N</b><b class="a" style="--an:pop;--d:.1s">E</b><b class="a" style="--an:pop;--d:.2s">W</b><b class="a" style="--an:pop;--d:.3s">S</b></div>
<div class="world a" style="--d:.4s">WORLD · 글로벌 채권시장</div>
<div class="hl a" style="--an:wipe;--d:.5s">美 10년물<br>5.03%</div>
<div class="sub a" style="--an:wipe;--d:1s">2007년 이후 최고…<br>PCE 3.8%가 불을 붙였다</div>
<div class="rule a" style="--an:grow;--d:1.4s"></div>""")

mod("I03", "I", "터미널 앰버 티커", "Bloomberg", "html-ppt (terminal 테마 계열)", "005930 183,700 ▲3.1 / 000660 1,178,000 ▼3.8",
"""§{background:#000;font-family:%s}
§ .hd{position:absolute;left:0;top:170px;width:1080px;height:84px;background:#ff9f1a;color:#000;font:900 46px/84px %s;padding-left:50px;box-sizing:border-box}
§ .row{position:absolute;left:50px;right:50px;display:flex;justify-content:space-between;font:700 52px %s;color:#ff9f1a;border-bottom:2px solid #442;padding-bottom:18px}
§ .up{color:#2ee66b}§ .dn{color:#ff4d4d}
§ .big{position:absolute;left:50px;top:820px;color:#ff9f1a;font:900 330px/1 %s;letter-spacing:-12px}
§ .lab{position:absolute;left:56px;top:1170px;color:#ffd9a0;font:700 56px %s}
§ .cur{display:inline-block;width:36px;height:66px;background:#ff9f1a;vertical-align:-8px;animation:blink .8s infinite}""" % (MONO,MONO,MONO,MONO,SANS),
"""<div class="hd a" style="--an:wipe">MARKETS ▸ KR  |  09:00 KST  |  LIVE</div>
<div class="row a" style="top:330px;--d:.3s"><span>005930 KS</span><span>183,700</span><span class="up">▲3.1%</span></div>
<div class="row a" style="top:470px;--d:.5s"><span>000660 KS</span><span>1,178,000</span><span class="dn">▼3.8%</span></div>
<div class="row a" style="top:610px;--d:.7s"><span>US10Y</span><span>5.03</span><span class="up">▲0.10</span></div>
<div class="big a" style="--d:1s">5.03<span style="font-size:.5em">%</span></div>
<div class="lab a" style="--d:1.3s">美 10년물 수익률<span class="cur"></span></div>""")

mod("I04", "I", "살몬 페이퍼 세리프", "Financial Times", "html-ppt (editorial-serif 테마)", "하이닉스 120만 원 문턱서 −3.8%",
"""§{background:#fff1e5;color:#33302e}
§ .k{position:absolute;left:80px;top:220px;color:#990f3d;font:800 44px %s;letter-spacing:6px}
§ .ln{position:absolute;left:80px;top:300px;width:920px;height:6px;background:#33302e;transform-origin:left}
§ h1{position:absolute;left:80px;right:80px;top:380px;margin:0;font:900 142px/1.15 %s;letter-spacing:-3px}
§ .dek{position:absolute;left:80px;right:100px;top:1080px;font:500 58px/1.5 %s;color:#4d4845}
§ .by{position:absolute;left:80px;top:1330px;font:700 36px %s;color:#807973}""" % (SANS,SERIF,SERIF,SANS),
"""<div class="k a">MARKETS · 반도체</div><div class="ln a" style="--an:grow;--d:.2s"></div>
<h1 class="a" style="--d:.4s">하이닉스,<br>120만 원<br>문턱에서<br>꺾였다</h1>
<div class="dek a" style="--d:1s">종가 1,178,000원. 하루 −3.8%, 외국인이 먼저 팔았다.</div>
<div class="by a" style="--d:1.3s">자료: 한국거래소 · 샘플 수치</div>""")

mod("I05", "I", "단독 오렌지 닷", "Reuters", "motionforge (kinetic-title 계열)", "[단독] 외국인 반도체 순매도 3일째",
"""§{background:#141414;background-image:radial-gradient(#ff8000 2px,transparent 2.5px);background-size:48px 48px;background-position:0 0}
§ .veil{position:absolute;inset:0;background:linear-gradient(180deg,#141414f0 15%%,#141414cc 60%%,#14141400)}
§ .ex{position:absolute;left:80px;top:260px;background:#ff8000;color:#111;font:900 56px %s;padding:10px 30px}
§ h1{position:absolute;left:80px;right:80px;top:420px;margin:0;color:#fff;font:900 128px/1.18 %s;letter-spacing:-3px}
§ .ol{position:absolute;left:80px;top:1060px;height:10px;width:620px;background:#ff8000;transform-origin:left}
§ .s{position:absolute;left:80px;top:1120px;color:#cfcfcf;font:600 48px/1.45 %s}""" % (SANS,SANS,SANS),
"""<div class="veil"></div><div class="ex a" style="--an:wipe">단독</div>
<h1 class="a" style="--d:.3s">외국인,<br>반도체<br>3일째<br>순매도</h1>
<div class="ol a" style="--an:grow;--d:1s"></div>
<div class="s a" style="--d:1.2s">삼성전자는 사고, 하이닉스는 팔았다<br>삼성 +3.1% / 하이닉스 −3.8%</div>""")

mod("I06", "I", "뉴스 속보 블루 패널", "NHK", "html-ppt (japanese-minimal 테마)", "뉴스 속보 · 美 10년물 5.03%",
"""§{background:#eef3f9;color:#0b2a52}
§ .top{position:absolute;left:0;top:0;width:1080px;height:300px;background:#0a5db0}
§ .al{position:absolute;left:70px;top:170px;background:#fff;color:#c2001b;font:900 76px %s;padding:6px 30px;border-radius:8px}
§ .tm{position:absolute;right:70px;top:200px;color:#fff;font:700 50px %s}
§ h1{position:absolute;left:70px;right:70px;top:420px;margin:0;font:900 156px/1.14 %s;letter-spacing:-4px}
§ .pan{position:absolute;left:70px;right:70px;top:1050px;background:#0a5db0;color:#fff;font:700 56px/1.4 %s;padding:36px 44px;border-radius:12px}
§ .pan b{color:#ffe14d}""" % (SANS,SANS,SANS,SANS),
"""<div class="top"></div><div class="al a" style="--an:pop">뉴스 속보</div><div class="tm a" style="--d:.3s">09:00</div>
<h1 class="a" style="--d:.3s">美 10년물<br>5.03%<br>돌파</h1>
<div class="pan a" style="--an:wipe;--d:1s">2007년 이후 <b>최고치</b><br>PCE 물가 <b>3.8%</b> 발표 직후</div>""")

mod("I07", "I", "찢어진 종이 + 빨간 도장", "Vox", "sphyrex vox_kit (paper·stamp·한글 malgun)", "왜 하이닉스만 −3.8%?",
"""§{background:#d9c49a;background-image:repeating-linear-gradient(90deg,#0000 0 38px,#0001 38px 40px)}
§ .card{position:absolute;left:70px;top:260px;width:940px;height:1000px;background:#fffdf6;box-shadow:12px 18px 0 #0003;clip-path:polygon(0 3%%,6%% 0,14%% 2%%,26%% 0,40%% 2%%,55%% 0,70%% 2%%,86%% 0,100%% 2%%,100%% 97%%,92%% 100%%,78%% 98%%,60%% 100%%,44%% 98%%,28%% 100%%,12%% 98%%,0 100%%);background-image:radial-gradient(#0002 2px,transparent 2.5px);background-size:22px 22px}
§ h1{position:absolute;left:130px;right:130px;top:420px;margin:0;font:900 150px/1.2 %s;color:#111}
§ h1 mark{background:linear-gradient(transparent 55%%,#ffd400 55%%);color:#111}
§ .st{position:absolute;right:110px;top:150px;border:12px solid #d00;color:#d00;font:900 120px %s;padding:6px 36px;transform:rotate(-10deg);background:#fffdf6cc}
§ .tg{position:absolute;left:130px;top:1060px;background:#111;color:#fff;font:800 46px %s;padding:12px 26px}""" % (SERIF,SANS,SANS),
"""<div class="card a" style="--an:pop"></div>
<h1 class="a" style="--d:.4s">왜 <mark>하이닉스만</mark><br>−3.8%?</h1>
<div class="st a" style="--an:stamp;--d:1s">왜?</div>
<div class="tg a" style="--d:1.3s">삼성전자는 ▲3.1%인데</div>""")

# ============ M: 중간 데이터·전개 10종 ============
mod("M01", "M", "빅넘버 카운트업 + 링", "CNBC", "motionforge (stat-counter)", "삼성전자 183,700원 ▲3.1%",
"""§{background:linear-gradient(180deg,#003a5c,#001c30)}
§ .ey{position:absolute;left:0;right:0;top:230px;text-align:center;color:#6fd3ff;font:800 50px %s;letter-spacing:6px}
§ svg{position:absolute;left:220px;top:330px}
§ .num{position:absolute;left:0;right:0;top:610px;text-align:center;color:#fff;font:900 170px/1 %s;letter-spacing:-5px}
§ .num small{font-size:70px;color:#6fd3ff;margin-left:8px}
§ .lb{position:absolute;left:0;right:0;top:1000px;text-align:center;color:#fff;font:800 68px %s}
§ .chg{position:absolute;left:0;right:0;top:1120px;text-align:center;color:#2ee66b;font:900 96px %s}
§ .src{position:absolute;left:0;right:0;top:1330px;text-align:center;color:#9bb9cc;font:500 34px %s}""" % (SANS,SANS,SANS,SANS,SANS),
"""<div class="ey a">삼성전자 · 종가</div>
<svg width="640" height="640" viewBox="0 0 640 640"><circle cx="320" cy="320" r="290" fill="none" stroke="#ffffff22" stroke-width="26"/>
<circle class="a" style="--an:ring;--d:.2s" cx="320" cy="320" r="290" fill="none" stroke="#2ee66b" stroke-width="26" stroke-linecap="round" stroke-dasharray="1822" stroke-dashoffset="1700" transform="rotate(-90 320 320)"/></svg>
<div class="num a" style="--d:.2s"><span class="cnt" data-to="183700">183,700</span><small>원</small></div>
<div class="lb a" style="--d:.8s">전일 대비</div><div class="chg a" style="--an:pop;--d:1.1s">▲ 3.1%</div>
<div class="src a" style="--d:1.4s">출처: 한국거래소 · 샘플 수치</div>""")

mod("M02", "M", "1:1 대결 비교 카드", "Bloomberg", "ECharts bar 계열 + html-ppt", "삼성 +3.1% vs 하이닉스 −3.8%",
"""§{background:#05080f;color:#fff}
§ .t{position:absolute;left:0;right:0;top:200px;text-align:center;font:900 76px %s;color:#ff9f1a}
§ .c{position:absolute;top:340px;width:440px;height:700px;border-radius:18px;text-align:center;padding-top:60px;box-sizing:border-box}
§ .c h2{margin:0;font:800 56px %s}§ .c p{margin:26px 0;font:900 56px %s;white-space:nowrap}§ .c b{font:900 110px %s}
§ .l{left:60px;background:#0e2a1c;border:4px solid #2ee66b}§ .r{right:60px;background:#2a0e12;border:4px solid #ff4d4d}
§ .vs{position:absolute;left:0;right:0;top:600px;text-align:center;font:900 90px %s;color:#fff}
§ .bar{position:absolute;left:60px;top:1150px;width:960px;height:90px;display:flex;border-radius:12px;overflow:hidden}
§ .bar i{display:block;height:100%%;transform-origin:left}
§ .bl{position:absolute;left:60px;right:60px;top:1260px;display:flex;justify-content:space-between;color:#aab;font:700 40px %s}""" % (SANS,SANS,MONO,SANS,SANS,SANS),
"""<div class="t a">삼성 vs 하이닉스</div>
<div class="c l a" style="--an:slideL;--d:.2s"><h2>삼성전자</h2><p>183,700원</p><b style="color:#2ee66b">▲3.1%</b></div>
<div class="vs a" style="--an:pop;--d:.9s">VS</div>
<div class="c r a" style="--an:slideR;--d:.2s"><h2>SK하이닉스</h2><p>1,178,000원</p><b style="color:#ff4d4d">▼3.8%</b></div>
<div class="bar"><i class="a" style="--an:grow;--d:1.1s;width:45%;background:#2ee66b"></i><i class="a" style="--an:grow;--d:1.3s;width:55%;background:#ff4d4d"></i></div>
<div class="bl a" style="--d:1.5s"><span>삼성 45</span><span>시총 비중(예시)</span><span>하이닉스 55</span></div>""")

y10 = line_pts(Y10, 90, 990, 520, 1230, 4.3, 5.1)
Y5 = 520 + (5.1 - 5.0) / 0.8 * 710
area10 = poly(y10) + f" 990,1230 90,1230"
mod("M03", "M", "에어리어 라인 차트", "Financial Times", "ECharts area 계열 (SVG 재현)", "美 10년물 4.38% → 5.03%",
"""§{background:#fff1e5;color:#33302e}
§ .t{position:absolute;left:80px;top:200px;font:900 80px %s}§ .s{position:absolute;left:80px;top:310px;font:500 42px %s;color:#807973}
§ .end{position:absolute;left:%dpx;top:%dpx;color:#990f3d;font:900 110px %s}
§ .src{position:absolute;left:80px;top:1330px;font:500 34px %s;color:#807973}""" % (SERIF,SANS,y10[-1][0]-380,y10[-1][1]-190,SERIF,SANS),
f"""<div class="t a">美 10년물 수익률</div><div class="s a" style="--d:.2s">최근 9주 · %</div>
<svg class="a" style="--an:fade;position:absolute;left:0;top:0" width="1080" height="1500">
{''.join(f'<line x1="90" x2="990" y1="{520+i*142}" y2="{520+i*142}" stroke="#33302e22"/><text x="90" y="{510+i*142}" font-size="30" fill="#807973" font-family="Malgun Gothic">{5.1-i*0.16:.2f}</text>' for i in range(6))}
<defs><linearGradient id="g3" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#990f3d" stop-opacity=".45"/><stop offset="1" stop-color="#990f3d" stop-opacity="0"/></linearGradient></defs>
<polygon class="reveal" points="{area10}" fill="url(#g3)"/>
<polyline class="draw" points="{poly(y10)}" fill="none" stroke="#990f3d" stroke-width="10" stroke-linejoin="round" pathLength="1"/>
<circle class="a" style="--an:pop;--d:1.8s" cx="{y10[-1][0]:.0f}" cy="{y10[-1][1]:.0f}" r="20" fill="#990f3d"/></svg>
<div class="end a" style="--an:pop;--d:1.8s">5.03%</div>
<div class="src a" style="--d:2s">출처: 美 재무부 · 샘플 수치</div>""")

mod("M04", "M", "게이지 (목표 대비)", "Reuters", "gauge 계열 (SVG 재현)", "PCE 물가 3.8% (목표 2%)",
"""§{background:#141414;color:#fff}
§ .t{position:absolute;left:0;right:0;top:220px;text-align:center;font:900 78px %s}
§ .v{position:absolute;left:0;right:0;top:880px;text-align:center;font:900 230px %s;color:#ff8000}
§ .lb{position:absolute;left:0;right:0;top:1170px;text-align:center;font:700 56px %s;color:#cfcfcf}
§ .nd{transform-origin:540px 860px;animation:none}
.play §  .nd{animation:needle 1.4s cubic-bezier(.3,1.4,.4,1) .6s both}""" % (SANS,SANS,SANS),
"""<div class="t a">PCE 물가 상승률</div>
<svg style="position:absolute;left:0;top:0" width="1080" height="1500">
<path d="M140 860 A400 400 0 0 1 940 860" fill="none" stroke="#2ee66b" stroke-width="64" stroke-dasharray="270 2000" />
<path d="M140 860 A400 400 0 0 1 940 860" fill="none" stroke="#ffd400" stroke-width="64" stroke-dasharray="0 270 270 2000" />
<path d="M140 860 A400 400 0 0 1 940 860" fill="none" stroke="#ff4d4d" stroke-width="64" stroke-dasharray="0 540 720 2000" />
<g class="nd"><polygon points="530,870 550,870 540,490" fill="#fff"/><circle cx="540" cy="860" r="30" fill="#fff"/></g>
<text x="120" y="920" font-size="40" fill="#aaa" font-family="Malgun Gothic">0%</text><text x="900" y="920" font-size="40" fill="#aaa" font-family="Malgun Gothic">6%</text>
<text x="120" y="1000" font-size="40" fill="#2ee66b" font-family="Malgun Gothic">목표 2%</text></svg>
<div class="v a" style="--an:pop;--d:1.2s">3.8%</div><div class="lb a" style="--d:1.5s">목표(2%)의 거의 두 배</div>""")

wk = [("월", 1.8), ("화", -0.9), ("수", 2.6), ("목", -1.4), ("금", -3.8)]
bars5 = ""
for i, (d, v) in enumerate(wk):
    h = abs(v) * 85; x = 120 + i * 180; base = 900
    col = "#bb1919" if v < 0 else "#1a7f4b"; y = base - h if v > 0 else base
    bars5 += (f'<rect class="a" style="--an:grow;--d:{.2+i*.25}s;transform-origin:{x+55}px {base}px;--ax:y" x="{x}" y="{y}" width="110" height="{h}" fill="{col}"/>'
              f'<text x="{x+55}" y="{(y-18) if v>0 else (y+h+52)}" text-anchor="middle" font-size="44" font-weight="900" fill="{col}" font-family="Malgun Gothic">{v:+.1f}</text>'
              f'<text x="{x+55}" y="1350" text-anchor="middle" font-size="46" fill="#333" font-family="Malgun Gothic">{d}</text>')
mod("M05", "M", "주간 일별 막대", "BBC", "weekly 계열 (SVG 재현)", "SK하이닉스 월~금 +1.8/−0.9/+2.6/−1.4/−3.8%",
"""§{background:#f4f4f4;color:#111}
§ .t{position:absolute;left:70px;top:200px;font:900 80px %s}§ .s{position:absolute;left:70px;top:310px;font:600 44px %s;color:#666}
§ .hl{position:absolute;left:70px;right:70px;top:1400px;background:#bb1919;color:#fff;font:800 48px/1.3 %s;padding:16px 30px}""" % (SANS,SANS,SANS),
f"""<div class="t a">이번 주 하이닉스</div><div class="s a" style="--d:.2s">일별 등락률 (%) · 샘플 수치</div>
<svg style="position:absolute;left:0;top:0" width="1080" height="1500"><line x1="90" x2="1000" y1="900" y2="900" stroke="#111" stroke-width="4"/>{bars5}</svg>
<div class="hl a" style="--d:1.6s">금요일 −3.8% — 한 주 상승분 반납</div>""")

sec = [("삼성전자", 3.1), ("은행", 1.2), ("방산", 0.6), ("바이오", -1.1), ("2차전지", -2.2), ("SK하이닉스", -3.8)]
dv = ""
for i, (n, v) in enumerate(sec):
    y = 430 + i * 150; w = abs(v) * 105; x = 560 if v > 0 else 560 - w
    col = "#0a5db0" if v > 0 else "#c2001b"
    dv += (f'<rect class="a" style="--an:growX;--d:{.2+i*.2}s;transform-origin:{560}px {y}px" x="{x:.0f}" y="{y}" width="{w:.0f}" height="90" rx="6" fill="{col}"/>'
           f'<text x="{(x+w+16) if v>0 else (x-16):.0f}" y="{y+64}" text-anchor="{"start" if v>0 else "end"}" font-size="48" font-weight="900" fill="{col}" font-family="Malgun Gothic">{v:+.1f}%</text>'
           f'<text x="{(70) if v>0 else 1010}" y="{y+64}" text-anchor="{"start" if v>0 else "end"}" font-size="44" fill="#0b2a52" font-family="Malgun Gothic">{n}</text>')
mod("M06", "M", "좌우 갈림 막대", "NHK", "diverge 계열 (SVG 재현)", "삼성 +3.1% ↔ 하이닉스 −3.8% 등 6종목",
"""§{background:#eef3f9;color:#0b2a52}
§ .t{position:absolute;left:70px;top:200px;font:900 78px %s}§ .s{position:absolute;left:70px;top:310px;font:600 42px %s;color:#5a6f8c}""" % (SANS,SANS),
f"""<div class="t a">오늘 갈린 업종</div><div class="s a" style="--d:.2s">등락률 · 샘플 수치(일부 예시)</div>
<svg style="position:absolute;left:0;top:0" width="1080" height="1500"><line x1="560" x2="560" y1="400" y2="1340" stroke="#0b2a52" stroke-width="4"/>{dv}</svg>""")

mod("M07", "M", "레이어 리빌 차트", "Bloomberg", "LayerRevealChart (층층 공개)", "美 10년물이 5% 선을 넘는 순간",
"""§{background:#05080f;color:#fff}
§ .t{position:absolute;left:60px;top:200px;font:900 76px %s;color:#ff9f1a}
§ .co{position:absolute;left:470px;top:760px;width:530px;white-space:nowrap;background:#ff9f1a;color:#000;font:900 50px/1.3 %s;padding:20px 26px}
§ .src{position:absolute;left:60px;top:1330px;font:500 34px %s;color:#889}""" % (SANS,SANS,SANS),
f"""<div class="t a">5% 선, 뚫렸다</div>
<svg style="position:absolute;left:0;top:0" width="1080" height="1500">
<g class="a" style="--an:fade;--d:.2s">{''.join(f'<line x1="90" x2="990" y1="{520+i*142}" y2="{520+i*142}" stroke="#ffffff1c"/>' for i in range(6))}
<polyline points="{poly(y10)}" fill="none" stroke="#ffffff66" stroke-width="8" stroke-linejoin="round"/></g>
<rect class="a" style="--an:fade;--d:1.0s" x="90" y="520" width="900" height="{Y5-520:.0f}" fill="#ff4d4d33"/>
<line class="a" style="--an:wipe;--d:1s" x1="90" x2="990" y1="{Y5:.0f}" y2="{Y5:.0f}" stroke="#ff4d4d" stroke-width="6" stroke-dasharray="20 14"/>
<polyline class="draw" style="animation-delay:1.5s" points="{poly(y10)}" fill="none" stroke="#ff9f1a" stroke-width="12" stroke-linejoin="round" pathLength="1"/>
<circle class="a" style="--an:pop;--d:2.6s" cx="{y10[-1][0]:.0f}" cy="{y10[-1][1]:.0f}" r="22" fill="#ff9f1a"/></svg>
<div class="co a" style="--an:pop;--d:2.8s">5.03%<br>2007년 이후 최고</div>
<div class="src a" style="--d:3s">① 격자 ② 위험구간 ③ 라인 ④ 콜아웃 순서로 공개 · 샘플 수치</div>""")

hy = line_pts(HYN, 80, 900, 560, 1180, 96, 124)
mod("M08", "M", "레드 태그 단일 포인트 차트", "The Economist", "explainer-video (polymatter-vector-econ 발췌)", "하이닉스 지수화 주가 (예시)",
"""§{background:#d9e6ec;color:#121212}
§ .tag{position:absolute;left:0;top:150px;width:150px;height:36px;background:#e3120b}
§ .t{position:absolute;left:70px;top:230px;font:900 74px %s}§ .s{position:absolute;left:70px;top:330px;font:500 44px %s;color:#444}
§ .lab{position:absolute;left:%dpx;top:%dpx;color:#e3120b;font:900 64px %s}
§ .src{position:absolute;left:70px;top:1330px;font:500 34px %s;color:#555}""" % (SANS,SANS,hy[-1][0]-210,hy[-1][1]+40,SANS,SANS),
f"""<div class="tag a" style="--an:wipe"></div><div class="t a" style="--d:.2s">고점 뒤의 −3.8%</div><div class="s a" style="--d:.4s">SK하이닉스, 지수화(첫날=100)</div>
<svg style="position:absolute;left:0;top:0" width="1080" height="1500">
{''.join(f'<line x1="70" x2="1010" y1="{560+i*155}" y2="{560+i*155}" stroke="#ffffffaa" stroke-width="2"/><text x="1010" y="{550+i*155}" text-anchor="end" font-size="32" fill="#555" font-family="Malgun Gothic">{124-i*9:.0f}</text>' for i in range(5))}
<polyline class="draw" style="animation-delay:.6s" points="{poly(hy)}" fill="none" stroke="#0b6a8e" stroke-width="12" stroke-linejoin="round" pathLength="1"/>
<circle class="a" style="--an:pop;--d:2s" cx="{hy[-1][0]:.0f}" cy="{hy[-1][1]:.0f}" r="18" fill="#e3120b"/></svg>
<div class="lab a" style="--an:pop;--d:2s">114</div>
<div class="src a" style="--d:2.2s">출처: 한국거래소 · 샘플 수치(지수화 예시)</div>""")

mod("M09", "M", "종이 카드 3줄 팩트", "Vox", "sphyrex vox_kit (paper·highlight·stamp)", "하이닉스 −3.8% 이유 3가지",
"""§{background:#d9c49a;background-image:repeating-linear-gradient(90deg,#0000 0 38px,#0001 38px 40px)}
§ .card{position:absolute;left:70px;top:230px;width:940px;height:1130px;background:#fffdf6;box-shadow:12px 18px 0 #0003;transform:rotate(-1.2deg);clip-path:polygon(0 2%%,10%% 0,30%% 2%%,55%% 0,80%% 2%%,100%% 0,100%% 98%%,85%% 100%%,60%% 98%%,35%% 100%%,12%% 98%%,0 100%%)}
§ .it{position:absolute;left:130px;right:130px;font:900 64px/1.3 %s;color:#111}
§ .it b{display:inline-block;background:#d00;color:#fff;border-radius:50%%;width:88px;height:88px;text-align:center;line-height:88px;margin-right:22px;font-size:54px}
§ mark{background:linear-gradient(transparent 55%%,#ffd400 55%%)}
§ .st{position:absolute;right:100px;top:130px;border:10px solid #d00;color:#d00;font:900 80px %s;padding:6px 28px;transform:rotate(8deg);background:#fffdf6}""" % (SERIF,SANS),
"""<div class="card a" style="--an:pop"></div>
<div class="it a" style="top:400px;--d:.5s"><b>1</b><mark>美 10년물</mark> 5.03%</div>
<div class="it a" style="top:660px;--d:1s"><b>2</b>PCE <mark>3.8%</mark> 쇼크</div>
<div class="it a" style="top:920px;--d:1.5s"><b>3</b>외국인 <mark>순매도</mark> 3일</div>
<div class="st a" style="--an:stamp;--d:2s">이유</div>""")

mod("M10", "M", "스위스 키네틱 포스터", "Explainer / Swiss", "explainer-video (swiss-kinetic·kinetic-data-poster 발췌)", "−3.8% / 1,178,000",
"""§{background:#fff;color:#111}
§ .red{position:absolute;left:0;top:0;width:1080px;height:560px;background:#e30613;transform-origin:top}
§ .k{position:absolute;left:60px;top:150px;color:#fff;font:900 70px %s;letter-spacing:2px}
§ .big{position:absolute;left:30px;top:420px;font:900 420px/1 %s;letter-spacing:-20px}
§ .big2{position:absolute;left:60px;top:900px;font:900 140px/1 %s;color:#e30613;letter-spacing:-4px}
§ .ln{position:absolute;left:60px;top:1100px;height:14px;width:960px;background:#111;transform-origin:left}
§ .d{position:absolute;left:60px;top:1160px;font:700 56px/1.4 %s}""" % (SANS,SANS,SANS,SANS),
"""<div class="red a" style="--an:dropY"></div><div class="k a" style="--d:.4s">SK하이닉스 · 하루</div>
<div class="big a" style="--an:slam;--d:.5s">−3.8</div>
<div class="big2 a" style="--d:1s">1,178,000원</div><div class="ln a" style="--an:grow;--d:1.2s"></div>
<div class="d a" style="--d:1.4s">120만 원 문턱에서<br>외국인이 던졌다</div>""")

# ============ O: 클로징 5종 ============
mod("O01", "O", "행동 유도 레드 바", "CNN", "motionforge (kinetic-title 계열)", "더 보려면 설명란·고정댓글",
"""§{background:linear-gradient(180deg,#cc0000,#7a0000)}
§ .a1{position:absolute;left:0;right:0;top:300px;text-align:center;color:#fff;font:900 110px/1.2 %s}
§ .pill{position:absolute;left:140px;right:140px;top:760px;height:180px;background:#fff;color:#cc0000;border-radius:90px;text-align:center;font:900 80px/180px %s}
§ .a2{position:absolute;left:0;right:0;top:1060px;text-align:center;color:#ffd9d9;font:700 56px/1.5 %s}
§ .bar{position:absolute;left:0;top:1300px;width:1080px;height:96px;background:#111;color:#fff;font:700 40px/96px %s;text-align:center}""" % (SANS,SANS,SANS,SANS),
"""<div class="a1 a">이어지는 이야기는<br>여기서</div><div class="pill a" style="--an:pop;--d:.6s">설명란 · 고정댓글</div>
<div class="a2 a" style="--d:1s">구독하면 내일 아침<br>시장 3줄이 도착해요</div><div class="bar a" style="--an:wipe;--d:1.4s">투자 권유 아님 · 판단은 본인 몫</div>""")

mod("O02", "O", "3줄 요약 넘버 카드", "BBC", "html-ppt (news-broadcast 테마)", "① 5.03% ② 3.8% ③ −3.8%",
"""§{background:linear-gradient(160deg,#1c1c1c,#2e2e2e)}
§ .t{position:absolute;left:70px;top:210px;color:#fff;font:900 84px %s}
§ .r{position:absolute;left:70px;right:70px;height:210px;background:#fff;color:#111;display:flex;align-items:center;font:800 60px %s}
§ .r b{width:210px;height:210px;background:#bb1919;color:#fff;font:900 120px/210px %s;text-align:center;margin-right:40px}""" % (SANS,SANS,SANS),
"""<div class="t a">오늘 3줄 요약</div>
<div class="r a" style="top:380px;--an:slideL;--d:.3s"><b>1</b>美 10년물 5.03%</div>
<div class="r a" style="top:640px;--an:slideL;--d:.7s"><b>2</b>PCE 물가 3.8%</div>
<div class="r a" style="top:900px;--an:slideL;--d:1.1s"><b>3</b>하이닉스 −3.8%</div>
<div class="t a" style="top:1210px;font-size:54px;color:#ccc;--d:1.6s">자세한 건 설명란·고정댓글</div>""")

mod("O03", "O", "장마감 종가 보드", "Bloomberg", "html-ppt (terminal 테마 계열)", "삼성 183,700 / 하이닉스 1,178,000 / 10년물 5.03",
"""§{background:#000;font-family:%s}
§ .hd{position:absolute;left:0;top:200px;width:1080px;height:84px;background:#ff9f1a;color:#000;font:900 46px/84px %s;padding-left:50px;box-sizing:border-box}
§ .row{position:absolute;left:50px;right:50px;display:flex;justify-content:space-between;font:700 54px %s;color:#ff9f1a;border-bottom:2px solid #442;padding-bottom:20px}
§ .up{color:#2ee66b}§ .dn{color:#ff4d4d}
§ .dis{position:absolute;left:50px;right:50px;top:1010px;border:3px solid #ff9f1a;color:#ffd9a0;font:700 46px/1.5 %s;padding:26px 30px}""" % (MONO,MONO,MONO,SANS),
"""<div class="hd a" style="--an:wipe">CLOSE ▸ KR  |  15:30 KST</div>
<div class="row a" style="top:350px;--d:.3s"><span>삼성전자</span><span>183,700</span><span class="up">▲3.1%</span></div>
<div class="row a" style="top:500px;--d:.5s"><span>SK하이닉스</span><span>1,178,000</span><span class="dn">▼3.8%</span></div>
<div class="row a" style="top:650px;--d:.7s"><span>US10Y</span><span>5.03</span><span class="up">▲0.10</span></div>
<div class="row a" style="top:800px;--d:.9s"><span>PCE</span><span>3.8%</span><span class="dn">목표 2%</span></div>
<div class="dis a" style="--d:1.4s">⚠ 투자 권유 아님 · 면책은 고정댓글 참조</div>""")

mod("O04", "O", "다음 편 질문 티저", "FT / Economist", "html-ppt (editorial-serif 테마)", "다음 편: 10년물 5% 위, 어디까지?",
"""§{background:#fff1e5;color:#33302e}
§ .k{position:absolute;left:80px;top:240px;color:#990f3d;font:800 48px %s;letter-spacing:6px}
§ .ln{position:absolute;left:80px;top:320px;width:920px;height:6px;background:#33302e;transform-origin:left}
§ h1{position:absolute;left:80px;right:80px;top:420px;margin:0;font:900 130px/1.22 %s;letter-spacing:-2px}
§ h1 em{color:#990f3d;font-style:normal}
§ .n{position:absolute;left:80px;top:1130px;font:500 52px/1.5 %s;color:#4d4845}""" % (SANS,SERIF,SERIF),
"""<div class="k a">NEXT · 다음 편</div><div class="ln a" style="--an:grow;--d:.2s"></div>
<h1 class="a" style="--d:.4s">10년물이<br><em>5%</em> 위로<br>가면<br>어디까지?</h1>
<div class="n a" style="--d:1.2s">내일 아침, 같은 시간에<br>설명란·고정댓글에서 이어갑니다</div>""")

mod("O05", "O", "결론 빨간 도장", "Vox", "sphyrex vox_kit (stamp·paper)", "결론: 금리가 쥐고 있다",
"""§{background:#d9c49a;background-image:repeating-linear-gradient(90deg,#0000 0 38px,#0001 38px 40px)}
§ .card{position:absolute;left:70px;top:300px;width:940px;height:900px;background:#fffdf6;box-shadow:12px 18px 0 #0003;transform:rotate(1deg);background-image:radial-gradient(#0002 2px,transparent 2.5px);background-size:22px 22px}
§ .t{position:absolute;left:130px;right:130px;top:430px;font:900 112px/1.25 %s;color:#111}
§ .st{position:absolute;left:150px;top:880px;border:14px solid #d00;color:#d00;font:900 120px %s;padding:10px 40px;transform:rotate(-7deg);background:#fffdf6cc}
§ .cta{position:absolute;left:130px;top:1090px;background:#111;color:#fff;font:800 46px %s;padding:14px 28px}""" % (SERIF,SANS,SANS),
"""<div class="card a" style="--an:pop"></div>
<div class="t a" style="--d:.5s">오늘 시장은<br>금리 한 줄에<br>흔들렸다</div>
<div class="st a" style="--an:stamp;--d:1.3s">결론</div>
<div class="cta a" style="--d:1.8s">이어서는 설명란·고정댓글</div>""")

assert len(M) == 22 and [m["slot"] for m in M].count("I") == 7 and [m["slot"] for m in M].count("M") == 10 and [m["slot"] for m in M].count("O") == 5

BASE = """
*{box-sizing:border-box}
.stage{width:1080px;height:1920px;position:relative;overflow:hidden;font-family:%s}
.stage .a{opacity:0}
.play .a{animation:var(--an,up) .8s cubic-bezier(.2,.8,.2,1) var(--d,0s) both}
.guide{position:absolute;left:0;top:%dpx;width:1080px;height:420px;background:repeating-linear-gradient(135deg,#00e5ff18 0 14px,#0000 14px 28px);border-top:4px dashed #00e5ff;z-index:99;pointer-events:none;color:#00e5ff;font:700 28px Consolas,monospace;padding:8px 14px}
@keyframes up{from{opacity:0;transform:translateY(70px)}to{opacity:1;transform:none}}
@keyframes fade{from{opacity:0}to{opacity:1}}
@keyframes pop{0%%{opacity:0;transform:scale(.6)}70%%{transform:scale(1.08)}to{opacity:1;transform:none}}
@keyframes stamp{0%%{opacity:0;transform:scale(2.4) rotate(-20deg)}60%%{opacity:1;transform:scale(.94)}to{opacity:1}}
@keyframes wipe{from{opacity:1;clip-path:inset(0 100%% 0 0)}to{opacity:1;clip-path:inset(0 0 0 0)}}
@keyframes grow{from{opacity:1;transform:scaleX(0)}to{opacity:1;transform:none}}
@keyframes growX{from{opacity:1;transform:scaleX(0)}to{opacity:1;transform:none}}
@keyframes slideL{from{opacity:0;transform:translateX(-500px)}to{opacity:1;transform:none}}
@keyframes slideR{from{opacity:0;transform:translateX(500px)}to{opacity:1;transform:none}}
@keyframes dropY{from{opacity:1;transform:scaleY(0)}to{opacity:1;transform:none}}
@keyframes slam{0%%{opacity:0;transform:scale(2.2)}60%%{opacity:1;transform:scale(.96)}to{opacity:1;transform:none}}
@keyframes ring{from{opacity:1;stroke-dashoffset:1700}to{opacity:1;stroke-dashoffset:1480}}
@keyframes needle{from{transform:rotate(-90deg)}to{transform:rotate(%.1fdeg)}}
@keyframes blink{50%%{opacity:.2}}
@keyframes tick{to{transform:translateX(-100%%)}}
@keyframes drawl{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
.draw{stroke-dasharray:1;stroke-dashoffset:1;opacity:0}
.play .draw{opacity:1;animation:drawl 1.6s ease-out .4s both}
.reveal{opacity:0}.play .reveal{animation:fade 1.2s ease 1.2s both}
""" % (SANS, SAFE, -90 + 3.8 / 6 * 180)

def stage_html(m):
    return f'<div class="stage m-{m["id"]}">{m["html"]}<div class="guide">safeBottom {SAFE} — 자막 영역</div></div>'

ALLCSS = BASE + "\n".join(m["css"] for m in M)
JS_COUNT = """
function runCounters(root){root.querySelectorAll('.cnt').forEach(e=>{const to=+e.dataset.to,t0=performance.now();(function f(t){const p=Math.min(1,(t-t0-300)/1400);const v=p<=0?0:Math.round(to*(1-Math.pow(1-p,3)));e.textContent=v.toLocaleString('en-US');if(p<1)requestAnimationFrame(f)})(t0)})}
"""

# 단독 페이지
(OUT / "m").mkdir(exist_ok=True)
for m in M:
    (OUT / "m" / f"{m['id']}.html").write_text(
        f'<!doctype html><meta charset="utf-8"><title>{m["id"]}</title><style>html,body{{margin:0;background:#000}}{ALLCSS}</style>'
        f'<body>{stage_html(m)}<script>{JS_COUNT}document.querySelector(".stage").classList.add("play");runCounters(document);</script>', encoding="utf-8")

tpl = "\n".join(f'<template id="t-{m["id"]}">{stage_html(m)}</template>' for m in M)
cards = ""
for m in M:
    cards += f"""<div class="card" data-slot="{m['slot']}" data-id="{m['id']}">
<div class="thumb" onclick="pick('{m['id']}')"><div class="host" data-mount="{m['id']}"></div></div>
<div class="meta"><span class="id s{m['slot']}">{m['id']}</span> <b>{m['name']}</b>
<div class="r"><i>참고 방송사</i> {m['bc']}</div><div class="r"><i>출처 엔진</i> {m['engine']}</div><div class="r"><i>샘플 수치</i> {m['sample']}</div>
<div class="btns"><button onclick="pick('{m['id']}')">조합에 넣기</button><a href="m/{m['id']}.html" target="_blank">단독 1080×1920</a></div></div></div>"""

def chips(slot): return "".join(f'<button class="chip s{slot}" data-chip="{m["id"]}" onclick="pick(\'{m["id"]}\')">{m["id"]}</button>' for m in M if m["slot"] == slot)

INDEX = f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>방송사 I/M/O 모듈 22종</title>
<style>{ALLCSS}
body{{margin:0;background:#0b0e14;color:#e8ecf3;font-family:{SANS}}}
h1{{margin:0;padding:22px 28px 4px;font-size:28px}}.sub{{padding:0 28px 14px;color:#8a94a8;font-size:14px}}
.comb{{position:sticky;top:0;z-index:50;background:#10151f;border-bottom:2px solid #222b3d;padding:14px 28px;display:flex;gap:28px;align-items:flex-start;flex-wrap:wrap}}
.sel{{min-width:300px;max-width:520px}}.sel .row{{margin:6px 0;display:flex;gap:6px;flex-wrap:wrap;align-items:center}}.sel .row>span{{width:70px;color:#8a94a8;font-size:13px}}
.chip{{background:#1b2333;border:2px solid #2b3550;color:#cfd8ea;border-radius:6px;padding:5px 9px;cursor:pointer;font:700 13px Consolas}}
.chip.on{{color:#000}}.chip.on.sI{{background:#4da3ff}}.chip.on.sM{{background:#3ddc84}}.chip.on.sO{{background:#ffb454}}
.prev{{display:flex;gap:14px;align-items:center}}
.slot{{width:{int(1080*.26)}px;height:{int(1920*.26)}px;overflow:hidden;position:relative;background:#000;border:3px solid #2b3550;border-radius:6px}}
.slot.live{{border-color:#fff}}.slot .stage{{transform:scale(.26);transform-origin:0 0;position:absolute;left:0;top:0}}
.arrow{{font-size:26px;color:#667}}.flow{{font:700 20px Consolas;margin:10px 0}}
.play-btn{{background:#e50914;color:#fff;border:0;border-radius:8px;padding:10px 18px;font:800 16px {SANS};cursor:pointer}}
.opt{{font-size:13px;color:#8a94a8;margin-top:8px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px;padding:22px 28px}}
.card{{background:#141a26;border:1px solid #232d42;border-radius:10px;overflow:hidden}}
.thumb{{width:100%;aspect-ratio:9/16;max-height:540px;position:relative;overflow:hidden;cursor:pointer;background:#000}}
.host{{position:absolute;left:0;top:0;transform-origin:0 0}}
.meta{{padding:12px 14px 14px;font-size:14px}}.meta b{{font-size:16px}}
.id{{display:inline-block;color:#000;font:900 14px Consolas;padding:2px 8px;border-radius:4px}}.sI{{background:#4da3ff}}.sM{{background:#3ddc84}}.sO{{background:#ffb454}}
.r{{margin-top:5px;color:#c4cce0;font-size:13px}}.r i{{display:inline-block;width:76px;color:#7b86a0;font-style:normal}}
.btns{{margin-top:10px;display:flex;gap:10px;align-items:center}}.btns button{{background:#27324a;color:#fff;border:0;padding:6px 12px;border-radius:6px;cursor:pointer}}.btns a{{color:#8ab4ff;font-size:12px}}
body.noguide .guide{{display:none}}
</style>
<h1>세계 방송사 I/M/O 모듈형 뉴스 쇼츠 템플릿 22종</h1>
<div class="sub">I(인트로) 7 + M(중간 데이터) 10 + O(클로징) 5 · 9:16 · Remotion 0회 · 자막 safeBottom={SAFE} · 수치는 샘플(일부 예시) · 방송사명은 화면 문법 참고일 뿐 로고·워드마크 미사용</div>
<div class="comb">
 <div class="sel">
  <div class="row"><span>I 인트로</span>{chips("I")}</div>
  <div class="row"><span>M 중간</span>{chips("M")}</div>
  <div class="row"><span>O 클로징</span>{chips("O")}</div>
  <div class="flow" id="flow"></div>
  <button class="play-btn" onclick="playFlow()">▶ 3컷 흐름 재생</button>
  <div class="opt"><label><input type="checkbox" checked onchange="document.body.classList.toggle('noguide',!this.checked)"> 자막 안전영역 표시</label></div>
 </div>
 <div class="prev"><div class="slot" id="s0"></div><div class="arrow">▶</div><div class="slot" id="s1"></div><div class="arrow">▶</div><div class="slot" id="s2"></div></div>
</div>
<div class="grid">{cards}</div>
{tpl}
<script>{JS_COUNT}
const sel={{I:'I01',M:'M01',O:'O01'}};
function mount(host,id,play){{host.innerHTML='';const n=document.getElementById('t-'+id).content.firstElementChild.cloneNode(true);host.appendChild(n);if(play){{n.classList.add('play');runCounters(n)}}return n}}
function fit(){{document.querySelectorAll('.thumb').forEach(t=>{{const h=t.querySelector('.host');h.style.transform='scale('+(t.clientWidth/1080)+')';t.style.height=(t.clientWidth*16/9)+'px'}})}}
document.querySelectorAll('[data-mount]').forEach(h=>{{mount(h,h.dataset.mount,true)}});
function pick(id){{sel[id[0]]=id;refresh();playFlow()}}
function refresh(){{document.querySelectorAll('[data-chip]').forEach(c=>c.classList.toggle('on',sel[c.dataset.chip[0]]===c.dataset.chip));
 document.getElementById('flow').textContent=sel.I+' → '+sel.M+' → '+sel.O;}}
let timers=[];
function playFlow(){{timers.forEach(clearTimeout);timers=[];const ids=[sel.I,sel.M,sel.O];
 ids.forEach((id,i)=>{{const s=document.getElementById('s'+i);s.classList.remove('live');mount(s,id,false)}});
 ids.forEach((id,i)=>timers.push(setTimeout(()=>{{const s=document.getElementById('s'+i);s.classList.add('live');const st=s.firstElementChild;st.classList.add('play');runCounters(st);if(i>0)document.getElementById('s'+(i-1)).classList.remove('live')}},i*3500)));}}
window.addEventListener('resize',fit);fit();refresh();playFlow();
// 카드 썸네일 주기 재생
setInterval(()=>document.querySelectorAll('[data-mount]').forEach(h=>mount(h,h.dataset.mount,true)),14000);
</script></html>"""
(OUT / "index.html").write_text(INDEX, encoding="utf-8")
json.dump([{k: m[k] for k in ("id", "slot", "name", "bc", "engine", "sample")} for m in M],
          open(OUT / "modules.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", len(M))
