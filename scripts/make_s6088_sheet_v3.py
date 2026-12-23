"""S.6088 롱폼 v3 시안 시트(렌더 아님) — 트럼프 얼굴 3컷 이하, 지도2·차트4·실사4. → sheet_v3.jpg"""
import io, base64
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from playwright.sync_api import sync_playwright

R = Path(__file__).resolve().parents[1]
SRC = R / "tmp/s6088v2"
OUT = R / "docs/reports/longform_s6088_20261223"
PREV = Path("D:/shorts_preview/longform_s6088")
W, H = 960, 540

def load(n): return Image.open(SRC / f"{n}.jpg").convert("RGB")
def crop169(im, cx, cy, wfrac=1.0):
    w = int(im.width * wfrac); h = int(w * 9 / 16)
    if h > im.height: h = im.height; w = int(h * 16 / 9)
    x = min(max(cx - w // 2, 0), im.width - w); y = min(max(cy - h // 2, 0), im.height - h)
    return im.crop((x, y, x + w, y + h)).resize((W, H), Image.LANCZOS)
def spot(im, ell, dark=0.42, feather=40):
    gray = ImageEnhance.Brightness(im.convert("L").convert("RGB")).enhance(dark)
    m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).ellipse(ell, fill=255)
    return Image.composite(im, gray, m.filter(ImageFilter.GaussianBlur(feather)))
def tint(im, dark=0.55):  # 실사 전체를 네이비 톤으로 어둡게
    g = ImageEnhance.Brightness(im).enhance(dark)
    return Image.blend(g, Image.new("RGB", (W, H), (11, 23, 48)), 0.25)
def uri(im):
    b = io.BytesIO(); im.save(b, "JPEG", quality=88); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

tr, tl = load("trump"), load("trump_lee")
def trbg():
    c = Image.new("RGB", (W, H), (11, 23, 48)); pt = tr.resize((int(tr.width * H / tr.height * 1.15), int(H * 1.15)), Image.LANCZOS)
    c.paste(pt.crop((0, 0, pt.width, H)), (30, 0))
    return spot(c, (20, -60, 30 + pt.width, 330), dark=0.4, feather=50)
BG = {
 "tr": trbg(),
 "tl": spot(crop169(tl, 960, 640), (230, 60, 760, 560), feather=45),
 "house": tint(crop169(load("house"), 960, 800, 0.9)),
 "wafer": spot(crop169(load("wafer"), 960, 640, 0.9), (180, 30, 780, 360), dark=0.35, feather=55),
 "cont": spot(crop169(load("cont"), 960, 640, 0.9), (150, 40, 800, 380), dark=0.38, feather=55),
 "navy": spot(crop169(load("navy"), 960, 620, 0.95), (120, 60, 840, 400), dark=0.38, feather=55),
}
WORLD = (SRC / "world.svg").read_text(encoding="utf8")
WORLD = WORLD[WORLD.index("<svg"):]

CSS = """*{margin:0;box-sizing:border-box}body{width:960px;height:540px;position:relative;overflow:hidden;color:#fff;font-family:'Malgun Gothic',sans-serif;background:#0b1730}
.bg{position:absolute;inset:0;width:960px;height:540px}.sh{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.55),rgba(0,0,0,0) 35%,rgba(0,0,0,0) 55%,rgba(0,0,0,.8))}
.b{position:absolute}.g{color:#f6cf55}.r{color:#ff5c5c}.m{color:#aab6cf}
.ch{position:absolute;left:30px;top:18px;font-size:22px;font-weight:800;background:#f6cf55;color:#111;padding:2px 12px;border-radius:6px;z-index:9}
.g,.r,.big{white-space:nowrap}.big{font-weight:900;text-shadow:0 4px 18px #000}
.baton{position:absolute;right:26px;bottom:34px;font-size:19px;font-weight:700;background:rgba(246,207,85,.92);color:#111;padding:5px 14px;border-radius:6px;z-index:9}
.src{position:absolute;left:24px;bottom:10px;font-size:11px;color:#c3cbdc;text-shadow:0 1px 3px #000;z-index:9}
.tag{position:absolute;right:20px;top:20px;font-size:14px;font-weight:800;color:#0b1730;background:#9fd3ff;padding:2px 10px;border-radius:5px;z-index:9}
svg.map{position:absolute;left:0;top:0;width:960px;height:540px}
svg.map path{fill:#1d2f55;stroke:#0b1730;stroke-width:.6}"""
SRC_TR = "사진: Daniel Torok / 백악관 공식 초상 (2025.1, 퍼블릭도메인)"
SRC_TL = "사진: The White House (2025.8.25, 퍼블릭도메인)"
SRC_MAP = "지도: BlankMap-World (Wikimedia Commons, 퍼블릭도메인)"
def pg(bg, body, src, ch, baton="", tag=""):
    return (f"<style>{CSS}</style><body>" + (f'<img class="bg" src="{uri(BG[bg])}"><div class="sh"></div>' if bg else "")
            + f'<div class="ch">{ch}</div>' + (f'<div class="tag">{tag}</div>' if tag else "") + body
            + (f'<div class="baton">{baton} ▶</div>' if baton else "") + f'<div class="src">{src}</div></body>')

def mapsvg(vb, hl, extra):
    css = "<style>" + "".join(f"#{c},#{c} *{{fill:{col}!important}}" for c, col in hl.items()) + "</style>"
    s = WORLD.replace("<svg", f'<svg class="map" viewBox="{vb}" preserveAspectRatio="xMidYMid slice"', 1)
    s = s.replace("width=\"2754\" height=\"1398\"", "", 1)
    return css + s.replace("</svg>", extra + "</svg>")
GL = 'filter="url(#gl)"'
DEFS = '<defs><filter id="gl"><feGaussianBlur stdDeviation="4"/></filter><marker id="ar" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0L8,4L0,8z" fill="#ff5c5c" style="fill:#ff5c5c!important;stroke:none"/></marker></defs>'
def arrow(x1, y1, x2, y2, cx, cy):
    d = f"M{x1},{y1} Q{cx},{cy} {x2},{y2}"
    return (f'<path d="{d}" style="fill:none!important;stroke:#ff5c5c;stroke-width:14;opacity:.5" {GL}/>'
            f'<path d="{d}" style="fill:none!important;stroke:#ff5c5c;stroke-width:6;stroke-dasharray:22 12" marker-end="url(#ar)"/>')
def pin(x, y, label, col="#f6cf55", dx=0, dy=-50, fs=40):
    return (f'<circle cx="{x}" cy="{y}" r="16" style="fill:{col}!important;stroke:#fff;stroke-width:4"/>'
            f'<text x="{x+dx}" y="{y+dy}" text-anchor="middle" font-size="{fs}" font-weight="900" style="fill:#fff!important;stroke:#000;stroke-width:6;paint-order:stroke">{label}</text>')
US, NL, KR, JP, CN = (520, 340), (1330, 255), (2221, 389), (2272, 400), (2020, 395)

P = {}
P["S01 콜드오픈"] = pg("tr",
 '<div class="b big g" style="right:30px;top:90px;font-size:170px;line-height:1">331<span style="color:#fff">:</span>0</div>'
 '<div class="b big" style="right:36px;top:285px;font-size:30px;text-align:right">美 하원 · 칩 수출통제법 S.6088</div>'
 '<div class="b big r" style="right:36px;top:335px;font-size:36px">서명은 아직 없다</div>',
 SRC_TR, "S01 콜드오픈 · 트럼프①", "반대표 0장이 전부가 아니다")
P["S02 지도 압박선"] = pg(None,
 mapsvg("120 60 2400 1350", {"us": "#f6cf55", "kr": "#ff5c5c", "jp": "#ff5c5c", "nl": "#ff5c5c"},
        DEFS + arrow(*US, *NL, 930, 40) + arrow(*US, *JP, 1400, 80) + pin(*US, "미국", dy=-55, fs=60)
        + pin(*NL, "네덜란드", "#ff5c5c", dx=0, dy=-45, fs=46) + pin(*KR, "한국", "#ff5c5c", dx=-70, dy=70, fs=56) + pin(*JP, "일본", "#ff5c5c", dx=75, dy=-40, fs=56))
 + '<div class="b big" style="left:40px;bottom:80px;font-size:34px;text-shadow:0 3px 12px #000">미국 → <span class="r">한국·일본·네덜란드</span><br><span class="m" style="font-size:24px">장비 규제, 동맹도 같이 조인다</span></div>',
 SRC_MAP, "S02 지도 · 압박선", "그 숫자가 왜 무거운가", "mapcast 스타일")
P["S03 압박 링"] = pg(None,
 '<svg class="b" style="left:70px;top:90px" width="400" height="400" viewBox="0 0 400 400"><circle cx="200" cy="200" r="150" fill="none" stroke="#f6cf55" stroke-width="40"/><circle cx="200" cy="200" r="100" fill="none" stroke="#ff5c5c" stroke-width="40" stroke-dasharray="6 10" opacity=".7"/><text x="200" y="222" text-anchor="middle" font-size="64" font-weight="900" fill="#fff">331</text></svg>'
 '<div class="b big" style="left:500px;top:110px;font-size:30px;line-height:1.5"><span class="g">● 찬성 331</span><br>　<span class="m" style="font-size:22px">바깥 링 꽉 참</span><br><span class="r">○ 반대 0</span><br>　<span class="m" style="font-size:22px">안쪽 링 텅 빔</span><br><span class="m" style="font-size:24px">백악관 서명 = 아직 ?</span></div>',
 "수치: 美 하원 표결 2026.12 · 해설 vlsi.kr", "S03 변형차트 · 압박 링", "숫자는 시행일부터 달린다", "차트①")
P["S04 3법 숫자"] = pg("house",
 '<div class="b big" style="left:60px;top:290px;width:840px;display:flex;justify-content:space-between;text-align:center">'
 '<div><div class="g" style="font-size:96px;line-height:1">15일</div><div style="font-size:22px">승인 前 의회 통지</div></div>'
 '<div><div class="g" style="font-size:96px;line-height:1">50%</div><div style="font-size:22px">중국 물량 상한</div></div>'
 '<div><div class="g" style="font-size:96px;line-height:1">×4</div><div style="font-size:22px">벌금 (거래액 2배→4배)</div></div></div>',
 "사진: National Photo Company, 美 하원 본회의장(1920년대, 퍼블릭도메인) · 수치: vlsi.kr 해설", "S04 3법 해부 · 의회 본회의장", "장비는 어디까지 막히나", "실사①")
P["S05 반도체 팹"] = pg("wafer",
 '<div class="b big" style="right:40px;top:90px;font-size:44px;text-align:right;line-height:1.3"><span class="g">90일</span> MATCH 목록<br><span style="font-size:28px" class="m">DUV 침지 장비까지 포함</span></div>'
 '<div class="b big r" style="left:50px;top:400px;font-size:30px">핵심 장비, 중국 가는 길 좁아진다</div>',
 "사진: U.S. Department of Energy (2013, 퍼블릭도메인) · 목록 범위는 원문 대조 필요", "S05 반도체 웨이퍼", "그 시계는 서명일부터 돈다", "실사②")
P["S06 한미 회담"] = pg("tl",
 '<div class="b big" style="left:30px;top:70px;font-size:44px;text-align:left;line-height:1.3;text-shadow:0 0 14px #000,0 4px 18px #000">시행일 = <span class="g">서명일</span><br><span class="r" style="font-size:28px">서명 없이 1/3 의회 종료 → 소멸</span></div>'
 '<div class="b big m" style="left:30px;top:250px;font-size:20px;text-align:left">소멸 조건은 해설 기준 · 원문 확인 전</div>',
 SRC_TL, "S06 한미 정상회담 · 트럼프②", "시계에는 핀이 꽂힌다")
P["S07 150일 타임라인"] = pg(None,
 '<div class="b" style="left:60px;top:300px;width:840px;height:6px;background:linear-gradient(90deg,#f6cf55,#ff5c5c)"></div>'
 + "".join(f'<div class="b big g" style="left:{x-70}px;top:150px;width:140px;text-align:center;font-size:60px;line-height:1">{d}</div><div class="b" style="left:{x-3}px;top:228px;width:6px;height:{lh}px;background:#fff"></div><div class="b" style="left:{x-17}px;top:{228+lh-14}px;width:34px;height:34px;border-radius:17px 17px 17px 0;transform:rotate(-45deg);background:#f6cf55;border:3px solid #fff"></div><div class="b" style="left:{x-90}px;top:{330 if i%2==0 else 360}px;width:180px;text-align:center;font-size:19px;font-weight:700">{t}</div>'
    for i, (x, d, t, lh) in enumerate([(150, "60일", "원격접근 규정", 70), (400, "90일", "MATCH 목록", 70), (650, "150일", "동맹 인증 · 국가통제", 70), (860, "180일", "AI 전략 보고서", 70)])),
 "일정: vlsi.kr 해설 · 시작점 = 서명일(미확정)", "S07 변형차트 · 150일 핀", "그 시계가 먼저 닿는 곳은", "차트②")
P["S08 지도 동아시아"] = pg(None,
 mapsvg("1850 230 700 394", {"kr": "#ff5c5c", "cn": "#2d4a85", "jp": "#46608f"},
        DEFS.replace('stdDeviation="4"', 'stdDeviation="2"') + pin(2205, 385, "삼성 시안", "#ff5c5c", dx=-70, dy=-26, fs=24).replace("r=\"16\"", "r=\"6\"")
        + pin(2150, 372, "SK 우시·다롄", "#ff5c5c", dx=-75, dy=-26, fs=24).replace("r=\"16\"", "r=\"6\"").replace('y="346"', 'y="330"'))
 + '<div class="b big r" style="right:30px;top:80px;font-size:120px;line-height:1">12/31</div><div class="b big" style="right:34px;top:210px;font-size:32px;text-align:right">연간 승인 만료<br><span class="g" style="font-size:26px">갱신 결과 ▸ 미확인</span></div>',
 SRC_MAP + " · 출처: 헤럴드경제 12/15 · 핀 위치는 개략", "S08 지도 · 삼성·SK 중국 공장", "그럼 장비를 파는 쪽은?", "mapcast 스타일")
P["S09 조선·물류"] = pg("cont",
 '<div class="b big" style="right:40px;top:90px;font-size:46px;text-align:right;line-height:1.3">반도체만이 아니다<br><span class="g">조선·물류</span>도 줄줄이<br><span class="m" style="font-size:24px">동맹 공급망 재편 시나리오 (가설)</span></div>',
 "사진: U.S. Army / Sgt. Deziree Keay (퍼블릭도메인)", "S09 조선소·컨테이너", "누가 득이고 누가 실인가", "실사③")
P["S10 트리맵"] = pg(None,
 '<div class="b" style="left:50px;top:90px;width:860px;height:350px;display:grid;grid-template-columns:5fr 3fr;grid-template-rows:1fr 1fr;gap:6px;font-weight:900">'
 '<div style="grid-row:1/3;background:#f6cf55;color:#111;padding:20px;font-size:54px">반도체<br><span style="font-size:24px">장비·소재 · 1순위 타깃</span></div>'
 '<div style="background:#2d4a85;padding:16px;font-size:38px">조선<br><span style="font-size:20px" class="m">공급망 간접</span></div>'
 '<div style="background:#8a2f3a;padding:16px;font-size:38px">방산<br><span style="font-size:20px">레이더·부품 간접</span></div></div>'
 '<div class="b m" style="left:50px;top:455px;font-size:20px">※ 면적 = 영향 범위 개념도, 시장 비중 수치 아님</div>',
 "분류: 대본 가설 · 수치 없음", "S10 변형차트 · 트리맵", "그래서 시장은 이미 움직였다", "차트③")
P["S11 낙폭 절벽"] = pg(None,
 '<svg class="b" style="left:40px;top:80px" width="880" height="380" viewBox="0 0 880 380"><defs><linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff5c5c" stop-opacity=".55"/><stop offset="1" stop-color="#ff5c5c" stop-opacity="0"/></linearGradient></defs>'
 '<path d="M0,70 L120,64 L260,76 L400,60 L540,70 L600,66 L640,70 L700,300 L880,310 L880,380 L0,380 Z" fill="url(#f)"/>'
 '<path d="M0,70 L120,64 L260,76 L400,60 L540,70 L600,66 L640,70 L700,300 L880,310" fill="none" stroke="#ff5c5c" stroke-width="7"/><circle cx="700" cy="300" r="12" fill="#fff"/></svg>'
 '<div class="b big r" style="left:120px;top:300px;font-size:110px;line-height:1">▼ 4.87%</div><div class="b" style="left:124px;top:420px;font-size:22px;font-weight:700">필라델피아 반도체지수 (12/22)</div>'
 '<div class="b m" style="right:40px;top:92px;font-size:18px">선 모양은 개념도 · 실수치는 -4.87% 하나</div>',
 "수치: vlsi.kr 12/22", "S11 변형차트 · 낙폭 절벽선", "그래서 뭐가 확정이고 뭐가 아직일까", "차트④")
P["S12 확정 vs 미확인"] = pg("navy",
 '<div class="b" style="left:430px;top:70px;width:500px;height:400px;background:rgba(5,10,20,.8);border-radius:12px;padding:20px 26px;font-size:25px;line-height:1.5">'
 '<b class="g">✔ 확정</b>　331:0 · 상원 만장일치<br><span class="m">　　수정 없이 송부 · 중국 반발</span><br><br>'
 '<b class="r">? 미확인</b>　서명 / 거부권<br><span class="m">　　시행일 · 12/31 이후 허가</span></div>',
 "사진: U.S. Navy (2008, 퍼블릭도메인) · 2026-12-23 기준", "S12 확정 vs 미확인 · 방산 실사", "서명 결과 나오면 바로 이어 갑니다", "실사④")
P["썸네일A"] = pg("tr",
 '<div class="b big g" style="right:20px;top:60px;font-size:190px;line-height:1">331:0</div>'
 '<div class="b big" style="right:30px;top:290px;font-size:56px;text-align:right">칩통제 3법<br>시한 <span class="r">150일</span></div>',
 SRC_TR, "THUMB A · 트럼프③")
P["썸네일B"] = pg(None,
 mapsvg("1850 230 700 394", {"kr": "#ff5c5c", "cn": "#2d4a85", "jp": "#46608f"}, "")
 + '<div class="b big" style="left:30px;top:40px;font-size:60px;line-height:1.1;margin-top:50px">삼전·하닉 중국 공장</div>'
 '<div class="b big r" style="left:30px;top:200px;font-size:120px;line-height:1.05">12/31<br><span style="font-size:70px">허가 만료 ⚠</span></div>'
 '<div class="b big g" style="left:34px;top:440px;font-size:40px">경고등 켜졌다</div>',
 SRC_MAP, "THUMB B · 얼굴 없음")

imgs = []
with sync_playwright() as p:
    b = p.chromium.launch(); pgx = b.new_page(viewport={"width": W, "height": H})
    for k, h in P.items():
        pgx.set_content(h); pgx.wait_for_timeout(300)
        im = Image.open(io.BytesIO(pgx.screenshot())).convert("RGB"); imgs.append(im)
        im.save(OUT / f"v3_{k.split()[0]}.png")
    b.close()
rows = (len(imgs) + 1) // 2
sh = Image.new("RGB", (W * 2 + 30, (H + 10) * rows + 10), "#05080f")
for i, im in enumerate(imgs):
    sh.paste(im, (10 + (i % 2) * (W + 10), 10 + (i // 2) * (H + 10)))
sh.save(OUT / "sheet_v3.jpg", quality=88); PREV.mkdir(parents=True, exist_ok=True); sh.save(PREV / "sheet_v3.jpg", quality=88)
print(sh.size)
