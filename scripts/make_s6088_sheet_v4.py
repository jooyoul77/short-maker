"""S.6088 롱폼 v4 최종 마스터 시안(렌더·업로드 아님) — 반쪽 얼굴 대결 THUMB A·태그·ECharts v2·5박자 아크. → sheet_v4.jpg"""
import io, base64, json, sys
from pathlib import Path
from PIL import Image, ImageEnhance, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_ant_ndx_sheet as p1

SRC = R / "tmp/s6088v2"
CHIP = R / "studio/fusion/remotion/public/news_us3shock_20261223/chip.jpg"
OUT = R / "docs/reports/longform_s6088_20261223"
PREV = Path("D:/shorts_preview/longform_s6088")
W, H = 960, 540
ECH = p1._load_echarts()
WORLD = (SRC / "world.svg").read_text(encoding="utf8"); WORLD = WORLD[WORLD.index("<svg"):]
GOLD, RED, GRAY = "#f6cf55", "#ff5c5c", "#9fb0c3"
TAGS = {"위기": ("#ff5c5c", "[위기]"), "노림수": ("#f6cf55", "[노림수]"), "변수": ("#e8edf5", "[변수·미확인]")}
BEAT = {"궁금증": "#7fc4ff", "갈등": "#f6cf55", "확산": "#ff9f1a", "내 지갑": "#ff5c5c", "시한폭탄": "#b3122b"}

def uri_file(p):
    mime = "png" if str(p).endswith("png") else "jpeg"
    return f"data:image/{mime};base64," + base64.b64encode(Path(p).read_bytes()).decode()
def uri_im(im, q=88):
    b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=q); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
def cover(im, w, h, cx=0.5, cy=0.5):
    s = max(w / im.width, h / im.height); im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = min(max(int(im.width * cx - w / 2), 0), im.width - w); y = min(max(int(im.height * cy - h / 2), 0), im.height - h)
    return im.crop((x, y, x + w, y + h))
def dim(im, d=.5):
    return Image.blend(ImageEnhance.Brightness(im).enhance(d), Image.new("RGB", im.size, (11, 23, 48)), .25)

# ---- 사진
trump = Image.open(SRC / "trump.jpg").convert("RGB"); lee = Image.open(SRC / "lee.jpg").convert("RGB")
T_HALF = trump.crop((0, 300, 960, 1380)).resize((480, 540), Image.LANCZOS)         # 얼굴 중심선이 우측 끝(중앙선)
L_HALF = cover(lee, 480, 540, .5, .42)
house = dim(cover(Image.open(SRC / "house.jpg").convert("RGB"), W, H, .5, .55), .55)
wafer = dim(cover(Image.open(SRC / "wafer.jpg").convert("RGB"), W, H, .5, .5), .4)
navy = dim(cover(Image.open(SRC / "navy.jpg").convert("RGB"), W, H, .5, .5), .38)
chip = Image.open(CHIP).convert("RGB"); cont = Image.open(SRC / "cont.jpg").convert("RGB"); navy_raw = Image.open(SRC / "navy.jpg").convert("RGB")
STRIP = Image.new("RGB", (300, 540))
for i, im in enumerate((chip, cont, navy_raw)):
    STRIP.paste(cover(im, 300, 180), (0, i * 180))
FLAG = {k: uri_file(SRC / f"flag_{k}.png") for k in ("us", "kr", "jp", "nl")}

CSS = """*{margin:0;box-sizing:border-box}body{width:960px;height:540px;position:relative;overflow:hidden;color:#fff;font-family:'Malgun Gothic','Segoe UI Emoji',sans-serif;background:#0b1730;word-break:keep-all}
.bg{position:absolute;inset:0;width:960px;height:540px}.b{position:absolute}.g{color:#f6cf55}.r{color:#ff5c5c}.m{color:#aab6cf}.big{font-weight:900;text-shadow:0 4px 18px #000;white-space:nowrap}
.tag{position:absolute;left:22px;top:16px;font-size:24px;font-weight:900;padding:2px 14px;border-radius:7px;z-index:9;color:#111}
.cid{position:absolute;right:20px;top:20px;font-size:14px;font-weight:800;color:#0b1730;background:#9fd3ff;padding:2px 10px;border-radius:5px;z-index:9}
.sub{position:absolute;left:0;right:0;bottom:30px;text-align:center;z-index:9;font-size:26px;font-weight:800;text-shadow:0 2px 10px #000,0 0 4px #000}
.src{position:absolute;left:20px;bottom:8px;font-size:11px;color:#c3cbdc;text-shadow:0 1px 3px #000;z-index:9}
.beat{position:absolute;left:0;bottom:0;height:6px;width:100%;z-index:10}
svg.map{position:absolute;left:0;top:0;width:960px;height:540px}svg.map path{fill:#1d2f55;stroke:#0b1730;stroke-width:.6}"""

def page(body, tag, cid, beat, sub="", src="", bg=None, sc="", extra_css=""):
    col, txt = TAGS[tag]
    return (f"<style>{CSS}{extra_css}</style><body>" + (f'<img class="bg" src="{uri_im(bg)}">' if bg else "")
            + f'<div class="tag" style="background:{col}">{txt}</div><div class="cid">{cid}</div>' + body
            + (f'<div class="sub">{sub}</div>' if sub else "") + f'<div class="src">{src}</div>'
            + f'<div class="beat" style="background:{BEAT[beat]}"></div>' + sc + "</body>")

# ---- 반쪽 얼굴 대결 (오프닝 = THUMB A)
def split(big, line1, line2, sub, cid, beat):
    body = (f'<img class="b" src="{uri_im(T_HALF)}" style="left:0;top:0;width:480px;height:540px">'
            f'<img class="b" src="{uri_im(L_HALF)}" style="left:480px;top:0;width:480px;height:540px">'
            f'<img class="b" src="{FLAG["us"]}" style="left:24px;top:470px;width:96px;border:2px solid #fff;box-shadow:0 2px 10px #000">'
            f'<img class="b" src="{FLAG["kr"]}" style="right:24px;top:470px;width:96px;border:2px solid #fff;box-shadow:0 2px 10px #000">'
            # 중앙 페이드: 칩·조선소·방산 실사 (불투명 22%)
            f'<img class="b" src="{uri_im(STRIP)}" style="left:330px;top:0;width:300px;height:540px;opacity:.24;'
            f'-webkit-mask-image:linear-gradient(90deg,transparent,#000 35%,#000 65%,transparent);mix-blend-mode:screen">'
            '<div class="b" style="left:0;right:0;top:0;height:200px;background:linear-gradient(180deg,rgba(0,0,0,.7),transparent)"></div>'
            '<div class="b" style="left:0;right:0;bottom:0;height:260px;background:linear-gradient(0deg,rgba(0,0,0,.85),transparent)"></div>'
            '<div class="b" style="left:479px;top:0;width:2px;height:540px;background:rgba(255,255,255,.55)"></div>'
            f'<div class="b big g" style="left:0;right:0;top:80px;text-align:center;font-size:{big}px;line-height:1">{line1}</div>'
            f'<div class="b big" style="left:0;right:0;top:{80+int(big*1.05)}px;text-align:center;font-size:44px">{line2}</div>'
            '<div class="b big" style="left:30px;top:70px;font-size:20px;color:#ffe8a0">미국 · 트럼프 대통령</div>'
            '<div class="b big" style="right:30px;top:70px;font-size:20px;color:#a9d6ff">한국 · 이재명 대통령</div>')
    return page(body, "위기", cid, beat, sub,
                "사진: Trump 공식초상(Daniel Torok, PD) · 이재명 Wikimedia PD · 중앙 페이드: 칩 CC0·컨테이너 PD·美 해군 PD(실사 레이어, AI 합성 없음) · 국기 PD")

def echart(opt, left, top, w, h, cid="c"):
    return (f'<div id="{cid}" class="b" style="left:{left}px;top:{top}px;width:{w}px;height:{h}px;background:rgba(7,11,20,.78);border-radius:12px"></div>', 
            f"<script>{ECH}</script><script>echarts.init(document.getElementById('{cid}')).setOption({json.dumps(opt, ensure_ascii=False)});</script>")
AXT = {"color": "#f2f6fb", "fontSize": 16}

def mapsvg(vb, hl, extra):
    css = "<style>" + "".join(f"#{c},#{c} *{{fill:{col}!important}}" for c, col in hl.items()) + "</style>"
    s = WORLD.replace("<svg", f'<svg class="map" viewBox="{vb}" preserveAspectRatio="xMidYMid slice"', 1).replace('width="2754" height="1398"', "", 1)
    return css + s.replace("</svg>", extra + "</svg>")
def pin(x, y, label, dx, dy, fs):
    return (f'<circle cx="{x}" cy="{y}" r="6" style="fill:#ff5c5c!important;stroke:#fff;stroke-width:2"/>'
            f'<text x="{x+dx}" y="{y+dy}" text-anchor="middle" font-size="{fs}" font-weight="900" style="fill:#fff!important;stroke:#000;stroke-width:4;paint-order:stroke">{label}</text>')

P = {}
P["THUMB A"] = split(190, "331:0", "칩통제 3법 · 시한 <span class='r'>150일</span>", "", "THUMB A", "갈등")
P["S01 오프닝"] = split(150, "331 : 0", "반대표 <span class='r'>0장</span> — 서명은 아직", "美 의회는 한목소리, 결정은 한 사람 손에", "S01 오프닝 · 반쪽 얼굴 대결", "궁금증")

# S02 왜 한·일·네덜?
cards = [("nl", "네덜란드", "EUV", "노광 장비", "#ff9f1a"), ("jp", "일본", "소재 / 장비", "포토레지스트·세정", "#ff5c5c"), ("kr", "한국", "메모리 / HBM", "삼성·SK 중국 팹", "#f6cf55")]
body = '<div class="b big" style="left:0;right:0;top:78px;text-align:center;font-size:42px">왜 <span class="g">한·일·네덜란드</span>인가?</div>'
for i, (f, n, t1, t2, c) in enumerate(cards):
    x = 50 + i * 290
    body += (f'<div class="b" style="left:{x}px;top:160px;width:260px;height:250px;background:rgba(7,11,20,.8);border:3px solid {c};border-radius:14px;text-align:center;padding-top:20px">'
             f'<img src="{FLAG[f]}" style="width:150px;height:100px;object-fit:cover;border:2px solid #fff"><div style="font-size:30px;font-weight:900;margin-top:10px">{n}</div>'
             f'<div style="font-size:30px;font-weight:900;color:{c};margin-top:6px">{t1}</div><div class="m" style="font-size:17px;margin-top:4px">{t2}</div></div>')
P["S02 왜 한·일·네덜"] = page(body, "노림수", "S02 3국 병목", "궁금증", "칩 장비·소재·메모리, 3국이 쥔 병목 — 美의 노림수(분석)",
                              "국기: Wikimedia PD · 핵심기술 1줄은 대본 해설 기준(원문 대조 전)", bg=wafer)

# S03 디지털 의회 개표 전광판
body = ('<div class="b" style="left:70px;top:80px;width:820px;height:300px;background:#05080f;border:6px solid #3a4a6a;border-radius:16px;box-shadow:0 0 40px #000"></div>'
        '<div class="b big m" style="left:70px;width:820px;top:90px;text-align:center;font-size:20px;letter-spacing:4px">U.S. HOUSE · S.6088 FINAL VOTE</div>'
        '<div class="b big" style="left:100px;top:135px;font-size:30px;color:#7dffb0">찬성 (YEA)</div><div class="b big" style="left:100px;top:170px;font-size:130px;line-height:1;color:#7dffb0;text-shadow:0 0 24px #1aff7a">331</div>'
        '<div class="b big" style="right:100px;top:135px;font-size:30px;color:#ff7b7b;text-align:right">반대 (NAY)</div><div class="b big" style="right:100px;top:170px;font-size:130px;line-height:1;color:#ff5c5c;text-shadow:0 0 24px #ff2a2a">0</div>'
        '<div class="b" style="left:100px;top:330px;width:760px;height:14px;border-radius:7px;background:#7dffb0"></div>'
        '<div class="b big m" style="left:100px;top:350px;font-size:16px;width:760px;text-align:center">● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ● ●</div>')
P["S03 개표 전광판"] = page(body, "변수", "S03 디지털 개표 전광판", "갈등",
                            "“거부권 쓰면 초당적 재의결·레임덕 리스크?” <span class='m' style='font-size:16px'>※ 분석·가능성</span>",
                            "수치: 美 하원 표결 2026.12 · 해설 vlsi.kr · 거부권 시나리오는 가설", bg=navy)

# S04 3법 숫자
body = ('<div class="b big" style="left:60px;top:150px;width:840px;display:flex;justify-content:space-between;text-align:center">'
        + "".join(f'<div><div class="g" style="font-size:100px;line-height:1">{a}</div><div style="font-size:22px;margin-top:6px">{b}</div></div>'
                  for a, b in (("15일", "승인 前 의회 통지"), ("50%", "중국 물량 상한"), ("×4", "벌금(거래액 2→4배)"))) + "</div>")
P["S04 3법 숫자"] = page(body, "위기", "S04 3법 해부", "갈등", "장비는 어디까지 막히나", "사진: 美 하원 본회의장 1920s(PD) · 수치: vlsi.kr 해설, 원문 대조 전", bg=house)

# S05 지도 삼성·SK 12/31
US_ = ""
m = mapsvg("1850 230 700 394", {"kr": "#ff5c5c", "cn": "#2d4a85", "jp": "#46608f"},
           pin(2205, 385, "삼성 시안", 5, 38, 22) + pin(2150, 372, "SK 우시·다롄", -85, -20, 22))
body = m + '<div class="b big r" style="right:30px;top:80px;font-size:120px;line-height:1">12/31</div><div class="b big" style="right:34px;top:210px;font-size:30px;text-align:right">연간 승인 만료<br><span class="g" style="font-size:24px">갱신 결과 ▸ 미확인</span></div>'
P["S05 삼성·SK 12/31"] = page(body, "위기", "S05 지도 · 중국 공장", "확산", "동맹까지 번지는 시한 — 삼성·SK 중국 공장",
                              "지도: BlankMap-World(PD) · 헤럴드경제 12/15 · 핀 위치 개략")

# S06 ECharts 반도체지수 -4.57%
o = {"animation": False, "title": {"text": "12/22 美 증시 · 필라델피아 반도체지수", "left": 20, "top": 8, "textStyle": {"color": GOLD, "fontSize": 20}},
     "grid": {"left": 80, "right": 40, "top": 70, "bottom": 60},
     "xAxis": {"type": "category", "data": ["전일 종가 대비"], "axisLabel": AXT, "axisLine": {"lineStyle": {"color": "#8aa"}}},
     "yAxis": {"type": "value", "min": -6, "max": 0, "axisLabel": AXT, "splitLine": {"lineStyle": {"color": "#ffffff28"}}},
     "series": [{"type": "bar", "barWidth": 140, "data": [{"value": -4.57, "itemStyle": {"color": "#ff4d4d"}}],
                 "label": {"show": True, "fontSize": 30, "fontWeight": "bold", "color": "#fff", "position": "bottom", "formatter": "{c}%"}}]}
d, s = echart(o, 40, 100, 520, 360, "c1")
body = d + ('<div class="b big r" style="left:590px;top:130px;font-size:96px;line-height:1">-4.57%</div>'
            '<div class="b big" style="left:590px;top:250px;font-size:28px;line-height:1.35">내 지갑 직격<br><span class="m" style="font-size:20px">삼성전자·SK하이닉스<br>주가에도 번질까</span></div>') + s
P["S06 반도체지수 -4.57%"] = page(body, "위기", "S06 ECharts v2 · 1포인트", "내 지갑", "반도체지수가 먼저 반응했다", "차트: ECharts(자체 제작) · 수치: 1차 원문 확인 -4.57% (12/22)", bg=dim(Image.open(CHIP).convert("RGB").resize((W, H)), .35))

# S07 ECharts 타임라인: 12/31에서 끊고 D+150 별도 구간
lo = {"animation": False, "title": {"text": "일정 타임라인 (두 구간)", "left": 20, "top": 6, "textStyle": {"color": GOLD, "fontSize": 19}},
      "grid": [{"left": 50, "width": 300, "top": 90, "bottom": 80}, {"left": 440, "width": 470, "top": 90, "bottom": 80}],
      "xAxis": [{"type": "category", "gridIndex": 0, "data": ["12/22", "12/26", "12/29", "12/31"], "axisLabel": AXT, "axisLine": {"lineStyle": {"color": "#8aa"}}},
                {"type": "category", "gridIndex": 1, "data": ["D+0 서명", "D+60", "D+90", "D+150", "D+180"], "axisLabel": {**AXT, "fontSize": 15}, "axisLine": {"lineStyle": {"color": "#8aa"}}}],
      "yAxis": [{"type": "value", "gridIndex": 0, "show": False, "min": 0, "max": 3}, {"type": "value", "gridIndex": 1, "show": False, "min": 0, "max": 3}],
      "series": [{"type": "line", "xAxisIndex": 0, "yAxisIndex": 0, "data": [1.5, 1.5, 1.5, 1.5], "lineStyle": {"color": RED, "width": 5}, "symbolSize": 16, "itemStyle": {"color": RED},
                  "label": {"show": True, "position": "top", "color": "#fff", "fontSize": 15, "formatter": lambda_ if (lambda_ := None) else None}},
                 {"type": "line", "xAxisIndex": 1, "yAxisIndex": 1, "data": [1.5] * 5, "lineStyle": {"color": GOLD, "width": 5}, "symbolSize": 16, "itemStyle": {"color": GOLD}}],
      "graphic": [{"type": "text", "left": 366, "top": 170, "style": {"text": "//", "fill": "#fff", "font": "bold 40px sans-serif"}}]}
for sdef in lo["series"]: sdef["label"] = {"show": False}
lo["series"][0]["markPoint"] = {"symbol": "pin", "symbolSize": 56, "itemStyle": {"color": RED}, "label": {"color": "#fff", "fontSize": 13, "formatter": "허가\n만료"}, "data": [{"coord": ["12/31", 1.5]}]}
lo["series"][1]["markPoint"] = {"symbol": "pin", "symbolSize": 60, "itemStyle": {"color": GOLD}, "label": {"color": "#111", "fontSize": 14, "fontWeight": "bold", "formatter": "동맹\n인증"}, "data": [{"coord": ["D+150", 1.5]}]}
d, s = echart(lo, 30, 90, 900, 300, "c2")
body = d + s + ('<div class="b m" style="left:60px;top:400px;font-size:16px;width:840px">왼쪽: 달력 날짜 (12/31에서 끊음) · 오른쪽: 서명일 기준 D+n (서명 前엔 시작 안 함)</div>')
P["S07 타임라인 D+150"] = page(body, "위기", "S07 ECharts v2 · 타임라인", "시한폭탄", "12/31 허가 만료, 서명하면 D+150 시계가 돈다", "차트: ECharts(자체 제작) · 일정: vlsi.kr 해설 · 시작점=서명일(미확정)", bg=dim(Image.new("RGB", (W, H), (11, 23, 48)), 1))

# S08 확정 vs 미확인
body = ('<div class="b" style="left:150px;top:90px;width:660px;height:230px;background:rgba(5,10,20,.82);border-radius:12px;padding:26px 34px;font-size:30px;line-height:1.55">'
        '<b class="g">✔ 확정</b>　331:0 · 상원 만장일치<br><span class="m" style="font-size:22px">　　수정 없이 송부 · 중국 반발</span><br>'
        '<b style="color:#e8edf5">? 미확인</b>　서명 / 거부권<br><span class="m" style="font-size:22px">　　시행일 · 12/31 이후 허가</span></div>')
P["S08 확정 vs 미확인"] = page(body, "변수", "S08 확정 vs 미확인", "시한폭탄", "서명 결과 나오면 바로 이어 갑니다", "사진: U.S. Navy 2008(PD) 방산 대체컷 · 2026-12-23 기준", bg=navy)

# ---- 렌더
imgs = {}
with sync_playwright() as p:
    b = p.chromium.launch(); pgx = b.new_page(viewport={"width": W, "height": H})
    for k, h in P.items():
        pgx.set_content(h); pgx.wait_for_timeout(500)
        im = Image.open(io.BytesIO(pgx.screenshot())).convert("RGB"); imgs[k] = im
        im.save(OUT / f"v4_{k.split()[0] + (k.split()[1] if k.startswith('THUMB') else '')}.png")
    b.close()

# ---- 시트: 2열 + 5박자 색감 아크 바
try: F = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 26); F2 = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 20)
except Exception: F = F2 = ImageFont.load_default()
HEAD = 96; keys = list(P)
rows = (len(keys) + 1) // 2
sh = Image.new("RGB", (W * 2 + 30, HEAD + (H + 10) * rows + 10 + 0), "#05080f"); dr = ImageDraw.Draw(sh)
dr.text((14, 8), "S.6088 v4 최종 마스터 시안 — 5박자 드라마 · 색감 아크 (렌더·업로드 금지)", font=F, fill="#fff")
arc = [("궁금증", "THUMB A·S01·S02"), ("갈등", "S03·S04"), ("확산", "S05"), ("내 지갑", "S06"), ("시한폭탄", "S07·S08")]
wx = [3, 2, 1.3, 1.3, 2]; tot = sum(wx); x = 14; full = W * 2 + 2
for (n, cuts), wv in zip(arc, wx):
    w_ = int(full * wv / tot); dr.rectangle((x, 52, x + w_ - 4, 88), fill=BEAT[n]); dr.text((x + 8, 56), f"{n} · {cuts}", font=F2, fill="#111" if n != "시한폭탄" else "#fff"); x += w_
for i, k in enumerate(keys):
    sh.paste(imgs[k], (10 + (i % 2) * (W + 10), HEAD + (i // 2) * (H + 10)))
sh.save(OUT / "sheet_v4.jpg", quality=88); PREV.mkdir(parents=True, exist_ok=True); sh.save(PREV / "sheet_v4.jpg", quality=88)
print(sh.size)
