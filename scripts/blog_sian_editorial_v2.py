"""3번 에디토리얼 크림 풀세트: 카드4(2x PNG)+GIF+모바일 index.html+contact_sheet. 게시 없음, blog_auto 미수정."""
import json, sys, uuid, re, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "Test/design_engines/html-ppt-skill/assets"
OUT = Path("D:/shorts_preview/blog_sian_20261227_editorial_v2"); OUT.mkdir(parents=True, exist_ok=True)
META = json.loads((ROOT / "docs/blog_drafts/20261227_naver_info_dec31_deadline.meta.json").read_text(encoding="utf-8"))
base = (A / "base.css").read_text(encoding="utf-8"); th = (A / "themes/editorial-serif.css").read_text(encoding="utf-8")
SERIF = "'Noto Serif KR','Malgun Gothic',serif"; SANS = "'Noto Sans KR','Malgun Gothic',sans-serif"
CSS = base + "\n" + th + f""":root{{--font-sans:{SERIF};--font-display:{SERIF};--font-serif:{SERIF};--ui:{SANS}}}
*{{box-sizing:border-box}}html,body{{margin:0}}body{{width:1080px;height:1080px;overflow:hidden;background:var(--bg);font-family:{SERIF};color:var(--text-1)}}
.slide{{position:relative!important;opacity:1!important;transform:none!important;width:1080px!important;height:1080px!important;padding:72px 80px 64px;display:flex;flex-direction:column;gap:30px}}
.top{{display:flex;justify-content:space-between;align-items:center;border-bottom:5px solid var(--accent-3);padding-bottom:18px}}
.kicker{{font-size:30px;font-weight:800;color:var(--accent);letter-spacing:0;text-transform:none}}.tag{{font-family:{SANS};font-size:24px;font-weight:700;color:var(--text-2)}}
h1{{font-size:68px;line-height:1.22;font-weight:800;letter-spacing:-.03em;margin:0;font-style:normal}}
.sub{{font-family:{SANS};font-size:28px;color:var(--text-2);margin:0}}
.note{{font-family:{SANS};font-size:25px;color:var(--text-3);margin-top:auto;border-top:1.5px solid var(--border-strong);padding-top:16px;line-height:1.5}}
.box{{background:var(--surface);border:1.5px solid var(--border-strong);border-top:8px solid var(--accent);padding:26px 30px}}
.acc{{color:var(--accent)}}.b{{font-weight:800}}
"""
def page(body, extra=""): return f"<!doctype html><meta charset=utf-8><body class=single><style>{CSS}{extra}</style>{body}"

def card1(p=1.0, glow=0.0):
    days = ["12/27","12/28","12/29","12/30","12/31"]
    pos = p * 4; cur = days[min(4, int(round(pos)))]
    return page(f"""<div class="slide"><div class="top"><span class="kicker">연말정산 체크</span><span class="tag">2026.12.27 기준</span></div>
<div style="display:flex;align-items:baseline;gap:22px"><span class="hero acc">D-4</span><span class="hz">· 12/31 마감</span></div>
<div class="gauge"><div class="gd"><span class="curchip" style="left:{pos/4*100:.1f}%;transform:translateX(-{pos/4*100:.1f}%)">{cur}</span></div>
<div class="track"><div class="fill" style="width:{pos/4*100:.1f}%"></div>{''.join(f'<i style="left:{k*25}%"></i>' for k in range(5))}</div>
<div class="gl">{''.join(f'<span>{d[3:]}일</span>' for d in days)}</div>
<div class="left" style="transform:scale({1+glow*0.06});transform-origin:left center;{'color:var(--accent)' if glow else ''}">4일 남음</div></div>
<div class="box"><ol>{''.join(f'<li><b>{n}</b><span>{t}</span></li>' for n,t in enumerate(["국가건강검진 · 짝수년생, 이월 불가","스케일링 · 연 1회, 내년으로 안 넘어가요","고향사랑기부 · 20만원이면 14.4만원 공제","연금저축·IRP · 합산 900만원 한도"],1))}</ol></div>
<div class="note">※ 고향사랑기부 공제액은 결정세액이 충분하다고 가정한 금액이에요</div></div>""",
""".hero{font-size:230px;font-weight:900;line-height:1;letter-spacing:-.05em}.hz{font-size:54px;font-weight:800}
.gauge{margin-top:-4px}.gd{display:flex;justify-content:space-between;font-family:var(--ui);font-weight:800;font-size:28px;position:relative;height:40px}
.curchip{position:absolute;top:-6px;background:var(--accent);color:#fff;padding:2px 16px;font-size:26px}
.track{position:relative;height:30px;background:var(--bg-soft);border:1.5px solid var(--border-strong);margin-top:8px}.fill{height:100%;background:var(--grad)}
.track i{position:absolute;top:-8px;width:3px;height:44px;background:var(--accent-3);transform:translateX(-1px)}.track i:last-child{transform:translateX(-2px)}
.gl{display:flex;justify-content:space-between;font-family:var(--ui);font-size:23px;color:var(--text-3);margin-top:10px}
.left{font-size:40px;font-weight:800;margin-top:6px}
ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:12px}li{display:flex;gap:20px;align-items:center;font-size:33px;font-weight:700}
li b{flex:none;width:46px;height:46px;border-radius:50%;background:var(--accent-3);color:#fff;text-align:center;line-height:46px;font-size:26px;font-family:var(--ui)}""")

def node(t, s="", cls=""): return f'<div class="n {cls}"><b>{t}</b><small>{s}</small></div>'
ARW = '<div class="ar"><svg width="44" height="24" viewBox="0 0 44 24"><path d="M2 12H36M28 4l9 8-9 8" fill="none" stroke="#1b1410" stroke-width="3"/></svg></div>'
def card2():
    return page(f"""<div class="slide"><div class="top"><span class="kicker">기관 · 절차 흐름</span><span class="tag">12/31 마감</span></div>
<h1>이월 안 되는 것은<br>올해 안에 끝내기</h1>
<div class="lane"><div class="lt"><span class="acc">①</span> 국가건강검진 <em>nhis.or.kr</em></div><div class="row">{node('짝수년생','2026년 대상')}{ARW}{node('12/31','신청 마감','hot')}{ARW}{node('이월 불가','놓치면')}{ARW}{node('2027','추가신청')}</div></div>
<div class="lane"><div class="lt"><span class="acc">②</span> 스케일링 <em>건강보험</em></div><div class="row">{node('만 19세+','대상')}{ARW}{node('연 1회','1/1~12/31')}{ARW}{node('12/31','기간 종료','hot')}{ARW}{node('소멸','내년 이월 X')}</div></div>
<div class="note">※ 스케일링 본인부담 약 30%는 2022년 공단 소식지 기준이에요</div></div>""",
""".lane{background:var(--surface);border:1.5px solid var(--border-strong);border-top:8px solid var(--accent);padding:22px 24px 26px}
.lt{font-size:36px;font-weight:800;margin-bottom:16px}.lt em{font-family:var(--ui);font-style:normal;font-size:24px;font-weight:600;color:var(--text-3);margin-left:10px}
.row{display:flex;align-items:center;justify-content:space-between}.ar{flex:none;width:44px}
.n{flex:1;min-width:0;background:var(--surface-2);border:1.5px solid var(--border-strong);padding:16px 6px;text-align:center}
.n b{display:block;font-size:30px;font-weight:800;line-height:1.25;white-space:nowrap}.n small{display:block;font-family:var(--ui);font-size:21px;color:var(--text-2);margin-top:6px;white-space:nowrap}
.n.hot{background:var(--accent);border-color:var(--accent)}.n.hot b,.n.hot small{color:#fff}h1{font-size:62px}""")

def card3():
    H = 480; sc = H / 20.4
    def col(x, ded, gift, lab, sub):
        hd, hg = ded * sc, gift * sc
        return f"""<rect x="{x}" y="{20+H-hd}" width="190" height="{hd}" fill="#8a2a1c"/><rect x="{x}" y="{20+H-hd-hg}" width="190" height="{hg}" fill="#c97a4a"/>
<text x="{x+95}" y="{20+H-hd/2+12}" text-anchor="middle" fill="#fff" font-size="34" font-weight="800">{ded}만 공제</text>
<text x="{x+95}" y="{20+H-hd-hg/2+11}" text-anchor="middle" fill="#fff" font-size="29" font-weight="700">{'최대 ' if gift>3 else ''}{gift}만 답례</text>
<text x="{x+95}" y="{20+H+50}" text-anchor="middle" fill="#1b1410" font-size="36" font-weight="800">{lab}</text><text x="{x+95}" y="{20+H+88}" text-anchor="middle" fill="#5c4a3e" font-size="26">{sub}</text>"""
    svg = f'<svg width="920" height="{H+120}" viewBox="0 0 920 {H+120}" font-family="Noto Serif KR,serif"><line x1="40" x2="880" y1="{20+H}" y2="{20+H}" stroke="#1b1410" stroke-width="3"/>{col(150,10,3,"10만원 기부","공제 10 + 답례 3")}{col(500,14.4,6,"20만원 기부","공제 14.4 + 답례 6")}</svg>'
    return page(f"""<div class="slide"><div class="top"><span class="kicker">고향사랑기부 · 20만원</span><span class="tag">출처 고향사랑e음</span></div>
<h1>20만원 기부하면<br><span class="acc">14.4만원</span> 공제</h1><div class="chart">{svg}</div>
<div class="note">※ 결정세액이 충분하다고 가정한 금액이에요. 답례품은 기부금의 30% 한도</div></div>""", ".chart{display:flex;justify-content:center;margin-top:-6px}h1{font-size:62px}.slide{gap:22px}")

def card4():
    def bar(w, lab, val, col): return f'<div class="br"><div class="bl">{lab}</div><div class="bt"><div class="bf" style="width:{w}%;background:{col}"></div><span style="right:calc({100-w:.1f}% + 16px)">{val}</span></div></div>'
    return page(f"""<div class="slide"><div class="top"><span class="kicker">연금저축 · IRP</span><span class="tag">합산 900만원 한도</span></div>
<h1>총급여 5,500만 이하면<br>최대 <span class="acc">148.5만원</span></h1>
<div class="box"><div class="bh">세액공제 최대 금액</div>{bar(100,'5,500만 이하 · 16.5%','148.5만','#8a2a1c')}{bar(118.8/148.5*100,'5,500만 초과 · 13.2%','118.8만','#c97a4a')}</div>
<div class="box"><div class="bh">납입 한도 게이지</div><div class="g"><div class="g1">연금저축 600만</div><div class="g2">IRP +300만</div></div><div class="gs"><span>0</span><span>600만</span><span>합산 900만</span></div></div>
<div class="note">※ 2차 자료 일치 · 국세청 원문 확인 전이에요</div></div>""",
""".box{padding:22px 30px}.bh{font-family:var(--ui);font-size:25px;font-weight:700;color:var(--text-2);margin-bottom:12px}
.br{margin-bottom:12px}.bl{font-size:30px;font-weight:800;margin-bottom:6px}.bt{position:relative;height:56px;background:var(--bg-soft)}.bf{height:100%}.bt span{position:absolute;right:16px;top:0;line-height:56px;font-size:32px;font-weight:800;color:#fff}
.g{display:flex;height:64px}.g1{width:66.7%;background:#8a2a1c;color:#fff;font-size:30px;font-weight:800;line-height:64px;text-align:center}.g2{width:33.3%;background:#c97a4a;color:#fff;font-size:28px;font-weight:800;line-height:64px;text-align:center}
.gs{display:flex;justify-content:space-between;font-family:var(--ui);font-size:23px;color:var(--text-3);margin-top:8px}h1{font-size:60px}.slide{gap:24px}""")

CHECK = "(()=>{const s=document.querySelector('.slide').getBoundingClientRect();return [...document.querySelectorAll('.slide *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(e.scrollWidth>e.clientWidth+1&&e.tagName!='svg'&&!e.closest('svg')||r.right>s.right-60||r.left<s.left+60||r.bottom>s.bottom-40)}).map(e=>e.tagName+'.'+e.className)})()"
cards = [("card1_dday", card1()), ("card2_agencies", card2()), ("card3_hometown", card3()), ("card4_pension", card4())]
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=2); pg = ctx.new_page()
    for n, h in cards:
        (OUT / f"{n}.html").write_text(h, encoding="utf-8"); pg.set_content(h); pg.wait_for_timeout(300)
        print(n, "overflow:", pg.evaluate(CHECK), "serif:", pg.evaluate("document.fonts.check(\"16px 'Noto Serif KR'\")"))
        pg.screenshot(path=str(OUT / f"{n}.png"))
    ctx.close()
    # GIF: 1x, 540px
    ctx = b.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=1); pg = ctx.new_page()
    ps = [0]*3 + [i/16 for i in range(17)] + [1]*4
    frames = []
    for i, pr in enumerate(ps):
        g = 0 if pr < 1 else (0 if (i - 20) % 2 == 0 else 1)
        pg.set_content(card1(pr, g)); pg.wait_for_timeout(30); pg.screenshot(path=str(OUT / "_f.png"))
        frames.append(Image.open(OUT / "_f.png").convert("RGB").resize((600, 600), Image.LANCZOS))
    # 정지 구간 포함 4프레임 hold(글로우 깜빡임)
    durs = [120]*3 + [90]*17 + [350, 350, 350, 350]
    q = [f.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
    q[0].save(OUT / "card1_dday_motion.gif", save_all=True, append_images=q[1:], duration=durs[:len(q)], loop=0, optimize=True)
    (OUT / "_f.png").unlink(); ctx.close(); b.close()

# ---- index.html ----
src = (ROOT / "docs/scripts/muse_naver_dec31_deadline_20261227.md").read_text(encoding="utf-8").splitlines()
def para(*s): return "<p>" + "<br>".join(s) + "</p>"
def img(n): return f'<p class="im"><img src="{n}.png"></p>'
HR = '<hr class="dv">'
def q(t): return f'<blockquote><span>“</span>{t}</blockquote>'
html = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=400"><title>{META['title']}</title><style>
body{{width:400px;margin:0 auto;background:#fff;font-family:{SANS};color:#222;font-size:15px;line-height:1.85;padding:20px 18px 40px;box-sizing:border-box}}
h1{{font-family:{SERIF};font-size:23px;line-height:1.4;margin:6px 0 18px;color:#1b1410}}p{{margin:0 0 14px;word-break:keep-all}}
.im{{margin:18px -18px}}.im img{{width:100%;display:block}}
blockquote{{margin:34px 0 14px;padding:14px 4px 14px 16px;border-left:4px solid #8a2a1c;font-family:{SERIF};font-size:18px;font-weight:800;line-height:1.5;color:#1b1410;background:#faf7f2}}blockquote span{{color:#8a2a1c;font-size:26px;margin-right:4px;line-height:0}}
.dv{{border:0;border-top:1px solid #d9d2c7;margin:28px 40px}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin:10px 0 18px;border:1px solid #ddd}}th{{background:#f4f4f4;font-weight:700}}th,td{{border:1px solid #ddd;padding:8px 6px;text-align:center;word-break:keep-all}}
.key{{font-weight:800;font-size:16px;background:#faf7f2;padding:12px 14px;border-radius:2px}}.fn{{font-size:12.5px;color:#888}}
.end{{font-family:{SERIF};font-weight:800;font-size:17px;text-align:center;margin:30px 0 22px;color:#8a2a1c}}.tags{{font-size:13px;color:#2a6fb0;line-height:1.9;word-break:keep-all}}
</style><h1>{META['title']}</h1>
{para('냉장고에 넣어둔 우유도 유통기한이 지나면 버려야 하는데요.','올해 안에만 쓸 수 있는 혜택도 마찬가지입니다.')}
{para('12월 31일이 지나면 그냥 사라지는 것들이 있어요.','오늘 네 가지만 챙겨보시면 됩니다.')}
{img('card1_dday')}
{q('올해 검진 대상이면 12월 31일까지입니다')}
{para('국가건강검진은 2026년 짝수년생이 대상인데요.','마감은 12월 31일입니다.')}{para('놓치면 2027년에 추가신청을 해야 해요.','예약이 몰릴 수 있으니 먼저 확인하세요.')}
{HR}{q('스케일링은 이월이 안 됩니다')}
{para('만 19세 이상이면 연 1회 스케일링을 받을 수 있는데요.','기간은 1월 1일부터 12월 31일까지입니다.')}{para('올해 못 받으면 내년으로 넘어가지 않아요.','동네 치과의원 기준 본인부담은 약 30%입니다.')}
<p class="fn">※ 약 30%는 2022년 공단 소식지 기준이라 현재 비율은 확인이 필요해요.</p>{img('card2_agencies')}
{HR}{q('고향사랑기부는 20만원까지 계산이 달라집니다')}
{para('10만원 이하는 100% 세액공제인데요.','10만원 초과 20만원 구간은 44%입니다.')}{para('20만원 초과는 16.5%, 특별재난지역은 33%예요.','답례품은 기부금의 30% 한도입니다.')}{img('card3_hometown')}
{HR}{q('연금저축과 IRP는 합산 900만원이 한도입니다')}
{para('연금저축은 600만원까지인데요.','IRP와 합치면 900만원 한도입니다.')}{para('총급여 5,500만원 이하는 16.5%, 최대 148.5만원이에요.','초과하면 13.2%, 최대 118.8만원입니다.')}{img('card4_pension')}
<p class="fn">※ 연금 한도·공제율은 2차 자료 기준이며 국세청 원문 확인 전입니다.</p>
{HR}<table><tr><th>항목</th><th>마감</th><th>핵심</th></tr><tr><td>국가건강검진</td><td>12/31</td><td>짝수년생</td></tr><tr><td>스케일링</td><td>12/31</td><td>연 1회, 이월 불가</td></tr><tr><td>고향사랑기부</td><td>12/31</td><td>20만원 구간 44%</td></tr><tr><td>연금저축/IRP</td><td>12/31</td><td>합산 900만원</td></tr></table>
{q('내 지갑 체감 계산')}
<p class="key">고향사랑기부 20만원이면 14.4만원 공제, 연금저축·IRP 900만원이면 최대 148.5만원입니다.</p>
{para('10만원 전액과 다음 10만원의 44%를 합친 금액인데요.','답례품까지 받으면 체감은 더 커집니다.')}
<p class="fn">※ 가정: 결정세액이 충분하고, 공제 한도와 소득 조건을 충족한 경우입니다.</p>
{HR}{para('반대 입장도 있습니다.','기부나 연금은 당장 현금이 묶이는데요.')}{para('결정세액이 부족하면 공제를 다 못 받을 수 있어요.','생활비가 빠듯하면 무리해서 넣지 않는 게 맞습니다.')}
<p class="end">올해 혜택은 올해 안에 챙기는 게 제일 싸게 먹힙니다.</p><p class="tags">{' '.join(META['tags'])}</p>"""
(OUT / "index.html").write_text(html, encoding="utf-8")
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":400,"height":800}); pg.goto((OUT / "index.html").as_uri()); pg.wait_for_timeout(500)
    print("index overflowX:", pg.evaluate("document.documentElement.scrollWidth>400"), "links:", pg.evaluate("document.querySelectorAll('a').length"))
    pg.screenshot(path=str(OUT / "_full.png"), full_page=True); b.close()
full = Image.open(OUT / "_full.png"); full.load(); full.close() if False else None; W, Ht = full.size; n = 4; seg = -(-Ht // n)
sheet = Image.new("RGB", (n * (W + 12) + 12, seg + 24), "#999")
for i in range(n): sheet.paste(full.crop((0, i*seg, W, min(Ht, (i+1)*seg))), (12 + i*(W+12), 12))
sheet.save(OUT / "contact_sheet.jpg", quality=85); full.close(); (OUT / "_full.png").unlink()
for f in sorted(OUT.glob("*.png")) + [OUT/"card1_dday_motion.gif", OUT/"contact_sheet.jpg", OUT/"index.html"]: print(f.name, f.stat().st_size//1024, "KB")
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    def send(method, field, path, cap, mime):
        bd = uuid.uuid4().hex; fields = {"chat_id": chat, "caption": cap}
        if thread.isdigit(): fields["message_thread_id"] = thread
        body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        body += (f'--{bd}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{bd}--\r\n".encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
        return json.load(urllib.request.urlopen(req, timeout=90)).get("ok")
    print("sent sheet", send("sendPhoto", "photo", OUT/"contact_sheet.jpg", "🎬 검수 미리보기 · 에디토리얼 크림 통째 시안(모바일 400px)", "image/jpeg"))
    print("sent gif", send("sendAnimation", "animation", OUT/"card1_dday_motion.gif", "🎬 검수 미리보기 · D-4 강조 GIF", "image/gif"))
