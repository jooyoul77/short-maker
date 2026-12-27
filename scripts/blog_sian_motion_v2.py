"""12/31 마감 움직이는 GIF 2종(card3 고향사랑, card4 연금). 에디토리얼 v2 CSS 재사용. 게시 없음."""
import sys, json, uuid, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "scripts/blog_sian_editorial_v2.py").read_text(encoding="utf-8")
exec(compile(src.split("CHECK = ")[0].split("def card1")[0], "ev2_head", "exec"))  # CSS/page 정의(렌더 없음)
from playwright.sync_api import sync_playwright
from PIL import Image

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3
def seg(t, a, b): return ease((t - a) / (b - a))

def m3(t, glow=0):
    H = 440; sc = H / 20.4; p1 = seg(t, .05, .38); p2 = seg(t, .42, .85)
    def col(x, ded, gift, lab, sub, p, hi):
        d, g = ded * p, gift * p; hd, hg = d * sc, g * sc; y0 = 20 + H
        s = f'<rect x="{x}" y="{y0-hd}" width="190" height="{hd}" fill="#8a2a1c"/><rect x="{x}" y="{y0-hd-hg}" width="190" height="{hg}" fill="#c97a4a"/>'
        if hd > 40: s += f'<text x="{x+95}" y="{y0-hd/2+12}" text-anchor="middle" fill="#fff" font-size="34" font-weight="800">{d:.1f}만 공제</text>'.replace(".0만", "만")
        if hg > 34: s += f'<text x="{x+95}" y="{y0-hd-hg/2+11}" text-anchor="middle" fill="#fff" font-size="29" font-weight="700">{"최대 " if gift>3 else ""}{g:.0f}만 답례</text>'
        s += f'<text x="{x+95}" y="{y0+50}" text-anchor="middle" fill="{"#8a2a1c" if hi else "#1b1410"}" font-size="{40 if hi else 36}" font-weight="800">{lab}</text><text x="{x+95}" y="{y0+88}" text-anchor="middle" fill="#5c4a3e" font-size="26">{sub}</text>'
        return s
    svg = f'<svg width="920" height="{H+110}" viewBox="0 0 920 {H+110}" font-family="Noto Serif KR,serif"><line x1="40" x2="880" y1="{20+H}" y2="{20+H}" stroke="#1b1410" stroke-width="3"/>{col(150,10,3,"10만원 기부","공제 10 + 답례 3",p1,0)}{col(500,14.4,6,"20만원 기부","공제 14.4 + 답례 6",p2,glow)}</svg>'
    tot = 14.4 * p2 if p2 > 0 else 10 * p1
    return page(f"""<div class="slide"><div class="top"><span class="kicker">고향사랑기부</span><span class="tag">출처 고향사랑e음</span></div>
<h1>20만원 기부하면<br><span class="acc">{tot:.1f}만원</span> 공제</h1><div class="chart">{svg}</div>
<div class="note">※ 결정세액이 충분하다고 가정한 금액이에요. 답례품은 기부금의 30% 한도</div></div>""", ".chart{display:flex;justify-content:center;margin-top:-6px}h1{font-size:62px}.slide{gap:22px}")

def m4(t, glow=0):
    a = seg(t, .05, .6); g = seg(t, .55, .9)
    def bar(w, lab, v, col): return f'<div class="br"><div class="bl">{lab}</div><div class="bt"><div class="bf" style="width:{w:.1f}%;background:{col}"></div><span style="right:calc({100-w:.1f}% + 16px)">{v}</span></div></div>'
    v1, v2 = 148.5 * a, 118.8 * a
    return page(f"""<div class="slide"><div class="top"><span class="kicker">연금저축 · IRP</span><span class="tag">합산 900만원 한도</span></div>
<h1>총급여 5,500만 이하면<br>최대 <span class="acc">{v1:.1f}만원</span></h1>
<div class="box"><div class="bh">세액공제 최대 금액</div>{bar(100*a,'5,500만 이하 · 16.5%',f'{v1:.1f}만','#8a2a1c')}{bar(118.8/148.5*100*a,'5,500만 초과 · 13.2%',f'{v2:.1f}만','#c97a4a')}</div>
<div class="box" style="{'border-top-color:#1b1410' if glow else ''}"><div class="bh">납입 한도 게이지 · {int(900*g)}만</div><div class="g"><div class="g1" style="width:{66.7*g:.1f}%;overflow:hidden;white-space:nowrap">{'연금저축 600만' if g>.6 else ''}</div><div class="g2" style="width:{33.3*g:.1f}%;overflow:hidden;white-space:nowrap">{'IRP +300만' if g>.9 else ''}</div></div><div class="gs"><span>0</span><span>600만</span><span>합산 900만</span></div></div>
<div class="note">※ 2차 자료 일치 · 국세청 원문 확인 전이에요</div></div>""",
""".box{padding:22px 30px}.bh{font-family:var(--ui);font-size:25px;font-weight:700;color:var(--text-2);margin-bottom:12px}
.br{margin-bottom:12px}.bl{font-size:30px;font-weight:800;margin-bottom:6px}.bt{position:relative;height:56px;background:var(--bg-soft)}.bf{height:100%}.bt span{position:absolute;top:0;line-height:56px;font-size:32px;font-weight:800;color:#fff}
.g{display:flex;height:64px;background:var(--bg-soft)}.g1{background:#8a2a1c;color:#fff;font-size:30px;font-weight:800;line-height:64px;text-align:center}.g2{background:#c97a4a;color:#fff;font-size:28px;font-weight:800;line-height:64px;text-align:center}
.gs{display:flex;justify-content:space-between;font-family:var(--ui);font-size:23px;color:var(--text-3);margin-top:8px}h1{font-size:60px}.slide{gap:24px}""")

def build(name, fn, n=22, hold=5):
    ts = [0] * 2 + [i / (n - 1) for i in range(n)]
    fr, durs = [], []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_context(viewport={"width":1080,"height":1080}).new_page()
        for t in ts:
            pg.set_content(fn(t)); pg.wait_for_timeout(25); pg.screenshot(path=str(OUT / "_f.png"))
            fr.append(Image.open(OUT / "_f.png").convert("RGB").resize((600, 600), Image.LANCZOS)); durs.append(110)
        durs[0] = 300; durs[-1] = 400
        for k in range(hold):  # 마지막 1초 강조 깜빡임
            pg.set_content(fn(1.0, k % 2)); pg.wait_for_timeout(25); pg.screenshot(path=str(OUT / "_f.png"))
            fr.append(Image.open(OUT / "_f.png").convert("RGB").resize((600, 600), Image.LANCZOS)); durs.append(200)
        b.close()
    q = [f.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in fr]
    q[0].save(OUT / name, save_all=True, append_images=q[1:], duration=durs, loop=0, optimize=True)
    (OUT / "_f.png").unlink(); print(name, (OUT / name).stat().st_size // 1024, "KB", len(fr), "frames")

build("card3_hometown_motion.gif", m3); build("card4_pension_motion.gif", m4)
# 정지 확인용 마지막 프레임
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":1080,"height":1080})
    for n, f in (("_chk3", m3), ("_chk4", m4)): pg.set_content(f(1.0)); pg.screenshot(path=str(OUT / f"{n}.png"))
    b.close()
