"""S.6088 롱폼 v2 시안 시트(렌더 아님). PD/CC 실사 + 컬러 스포트라이트 → sheet_v2.jpg"""
import io, base64
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from playwright.sync_api import sync_playwright

R = Path(__file__).resolve().parents[1]
SRC = R / "tmp/s6088v2"
OUT = R / "docs/reports/longform_s6088_20261223"
PREV = Path("D:/shorts_preview/longform_s6088")
W, H = 960, 540

def load(name): return Image.open(SRC / f"{name}.jpg").convert("RGB")
def crop169(im, cx, cy, wfrac=1.0):
    w = int(im.width * wfrac); h = int(w * 9 / 16)
    if h > im.height: h = im.height; w = int(h * 16 / 9)
    x = min(max(cx - w // 2, 0), im.width - w); y = min(max(cy - h // 2, 0), im.height - h)
    return im.crop((x, y, x + w, y + h)).resize((W, H), Image.LANCZOS)
def spot(im, ell, dark=0.42, feather=40):
    """ell=(x0,y0,x1,y1) 컬러 유지 타원(960x540 좌표들). 밖은 흑백+어둡게."""
    gray = ImageEnhance.Brightness(im.convert("L").convert("RGB")).enhance(dark)
    m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).ellipse(ell, fill=255)
    return Image.composite(im, gray, m.filter(ImageFilter.GaussianBlur(feather)))
def uri(im):
    b = io.BytesIO(); im.save(b, "JPEG", quality=88); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

def trbg():
    c = Image.new("RGB", (W, H), (11, 23, 48)); pt = tr.resize((int(tr.width * H / tr.height * 1.15), int(H * 1.15)), Image.LANCZOS)
    c.paste(pt.crop((0, 0, pt.width, H)), (30, 0)); pt_w = pt.width
    return spot(c, (20, -60, 30 + pt_w, 330), dark=0.4, feather=50)
tr, tl, g20 = load("trump"), load("trump_lee"), load("g20")
BG = {
 "tr": trbg(),
 "tl": spot(crop169(tl, 960, 640), (230, 60, 760, 560), feather=45),
 "g20": spot(crop169(g20, 960, 560, 0.62), (160, 40, 800, 330), dark=0.38, feather=50),
}
SH = lambda im, dx=0: im  # placeholder

CSS = """*{margin:0;box-sizing:border-box}body{width:960px;height:540px;position:relative;overflow:hidden;color:#fff;font-family:'Malgun Gothic',sans-serif;background:#0b1730}
.bg{position:absolute;inset:0;width:960px;height:540px}.sh{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.55),rgba(0,0,0,0) 35%,rgba(0,0,0,0) 55%,rgba(0,0,0,.8))}
.b{position:absolute}.g{color:#f6cf55}.r{color:#ff5c5c}.m{color:#aab6cf}
.ch{position:absolute;left:30px;top:18px;font-size:22px;font-weight:800;background:#f6cf55;color:#111;padding:2px 12px;border-radius:6px}
.g,.r,.big{white-space:nowrap}.big{font-weight:900;text-shadow:0 4px 18px #000}
.baton{position:absolute;right:26px;bottom:34px;font-size:19px;font-weight:700;background:rgba(246,207,85,.92);color:#111;padding:5px 14px;border-radius:6px}
.src{position:absolute;left:24px;bottom:10px;font-size:11px;color:#c3cbdc;text-shadow:0 1px 3px #000}"""
SRC_TR = "사진: Daniel Torok / 백악관 공식 초상 (2025.1, 퍼블릭도메인)"
SRC_TL = "사진: The White House (2025.8.25, 퍼블릭도메인)"
SRC_G20 = "사진: 内閣広報室 / Wikimedia Commons CC BY 4.0 (2025.11.22 G20 요하네스버그)"
def pg(bg, body, src, ch, baton=""):
    return (f"<style>{CSS}</style><body>" + (f'<img class="bg" src="{uri(BG[bg])}"><div class="sh"></div>' if bg else "")
            + f'<div class="ch">{ch}</div>{body}'
            + (f'<div class="baton">{baton} ▶</div>' if baton else "") + f'<div class="src">{src}</div></body>')

P = {}
P["① 훅"] = pg("tr",
 '<div class="b big g" style="right:30px;top:90px;font-size:170px;line-height:1">331<span style="color:#fff">:</span>0</div>'
 '<div class="b big" style="right:36px;top:285px;font-size:30px;text-align:right">美 하원 · 칩 수출통제법 S.6088</div>'
 '<div class="b big r" style="right:36px;top:335px;font-size:36px">서명은 아직 없다</div>',
 SRC_TR, "① 훅", "그런데 반대표 0장이 전부가 아니다")
P["① 역설"] = pg("tr",
 '<div class="b big" style="right:30px;top:95px;font-size:48px;text-align:right;line-height:1.25">美 의회 <span class="g">331 : 0</span><br>백악관 서명 <span class="r">?</span></div>'
 '<div class="b" style="right:210px;top:300px;font-size:60px" >↕</div>'
 '<div class="b big m" style="right:36px;top:380px;font-size:26px;text-align:right">법이 되느냐는 한 사람 손에</div>',
 SRC_TR, "① 훅 · 역설", "서명이 없으면 어떻게 될까")
P["② 3법"] = pg("g20",
 '<div class="b big" style="left:60px;top:300px;width:840px;display:flex;justify-content:space-between;text-align:center">'
 '<div><div class="g" style="font-size:96px;line-height:1">15일</div><div style="font-size:22px">승인 前 의회 통지</div></div>'
 '<div><div class="g" style="font-size:96px;line-height:1">50%</div><div style="font-size:22px">중국 물량 상한</div></div>'
 '<div><div class="g" style="font-size:96px;line-height:1">×4</div><div style="font-size:22px">벌금 (거래액 2배→4배)</div></div></div>'
 '<div class="b big" style="right:30px;top:20px;font-size:26px">칩 · 장비 · 보안, 3법 묶음</div>',
 SRC_G20 + " · 수치: vlsi.kr 해설", "② 3법 해부", "숫자는 시행일부터 달린다")
P["③ 타임라인"] = pg("tl",
 '<div class="b" style="left:40px;top:410px;width:880px;height:5px;background:#f6cf55"></div>'
 + "".join(f'<div class="b big g" style="left:{x-70}px;top:340px;width:140px;text-align:center;font-size:54px;line-height:1">{d}</div><div class="b" style="left:{x-8}px;top:406px;width:14px;height:14px;border-radius:7px;background:#fff"></div><div class="b" style="left:{x-85}px;top:430px;width:170px;text-align:center;font-size:17px;font-weight:700;text-shadow:0 2px 8px #000">{t}</div>'
    for x, d, t in [(120, "60일", "원격접근 규정"), (360, "90일", "MATCH 목록"), (600, "150일", "동맹 인증 · 국가통제"), (840, "180일", "AI 전략 보고서")])
 + '<div class="b big r" style="right:30px;top:20px;font-size:26px">시작점 = 서명일 (미확정)</div>',
 SRC_TL + " · 일정: vlsi.kr 해설", "③ 시행 후 타임라인", "그 시계가 멈추는 곳은 중국 공장")
P["④ 삼성·SK"] = pg("tl",
 '<div class="b big r" style="right:30px;top:80px;font-size:120px;line-height:1">12/31</div>'
 '<div class="b big" style="right:34px;top:210px;font-size:34px;text-align:right">연간 승인 만료<br><span class="m" style="font-size:24px">삼성 시안 · SK 우시·다롄</span></div>'
 '<div class="b big g" style="right:34px;top:330px;font-size:26px">갱신 결과 ▸ 미확인</div>',
 SRC_TL + " · 출처: 헤럴드경제 12/15", "④ 삼성·SK 중국 공장", "그럼 장비를 파는 쪽은?")
P["⑤ 소부장"] = pg("g20",
 '<div class="b big r" style="left:60px;top:290px;font-size:100px;line-height:1">▼ 4.87%</div><div class="b" style="left:64px;top:405px;font-size:22px;font-weight:700;text-shadow:0 2px 8px #000">필라델피아 반도체지수 (12/22)</div>'
 '<div class="b big" style="right:50px;top:300px;text-align:right;font-size:36px;line-height:1.3"><span class="g">득</span> 동맹 장비 질서<br><span class="r">실</span> 중국 보복 · 매출 타격</div>'
 '<div class="b big" style="right:30px;top:20px;font-size:26px">양날의 검 (득실은 가설)</div>',
 SRC_G20 + " · 수치: vlsi.kr 12/22", "⑤ 소부장 양날의 검", "그래서 뭐가 확정이고 뭐가 아직인가")
P["⑥ 확정 vs 미확인"] = pg("tr",
 '<div class="b" style="left:480px;top:70px;width:450px;height:400px;background:rgba(5,10,20,.78);border-radius:12px;padding:20px 26px;font-size:25px;line-height:1.5">'
 '<b class="g">✔ 확정</b>　331:0 · 상원 만장일치<br><span class="m">　　수정 없이 송부 · 중국 반발</span><br><br>'
 '<b class="r">? 미확인</b>　서명 / 거부권<br><span class="m">　　시행일 · 12/31 이후 허가</span></div>',
 SRC_TR + " · 2026-12-23 기준", "⑥ 확정 vs 미확인", "서명 결과 나오면 바로 이어 갑니다")
P["썸네일A"] = pg("tr",
 '<div class="b big g" style="right:20px;top:60px;font-size:190px;line-height:1">331:0</div>'
 '<div class="b big" style="right:30px;top:290px;font-size:56px;text-align:right">칩통제 3법<br>시한 <span class="r">150일</span></div>',
 SRC_TR, "THUMB A")
P["썸네일B"] = pg("tl",
 '<div class="b big" style="right:30px;top:60px;font-size:60px;text-align:right">삼전·하닉 중국 공장</div>'
 '<div class="b big r" style="right:30px;top:140px;font-size:130px;line-height:1.05;text-align:right">12/31<br><span style="font-size:80px">허가 만료 ⚠</span></div>'
 '<div class="b big g" style="right:34px;top:420px;font-size:40px">경고등 켜졌다</div>',
 SRC_TL, "THUMB B")

imgs = []
with sync_playwright() as p:
    b = p.chromium.launch(); pgx = b.new_page(viewport={"width": W, "height": H})
    for k, h in P.items():
        pgx.set_content(h); pgx.wait_for_timeout(200)
        im = Image.open(io.BytesIO(pgx.screenshot())).convert("RGB"); imgs.append(im)
        im.save(OUT / f"v2_{k.split()[0]}.png")
    b.close()
rows = (len(imgs) + 1) // 2
sh = Image.new("RGB", (W * 2 + 30, (H + 10) * rows + 10), "#05080f")
for i, im in enumerate(imgs):
    sh.paste(im, (10 + (i % 2) * (W + 10), 10 + (i // 2) * (H + 10)))
sh.save(OUT / "sheet_v2.jpg", quality=90); PREV.mkdir(parents=True, exist_ok=True); sh.save(PREV / "sheet_v2.jpg", quality=90)
print(sh.size)
