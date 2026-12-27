"""v4 고딕 통일 시안: Noto Sans KR 100%, 클릭 목차(#sec-N), 번호배지·콜아웃·형광펜. 게시 없음(시안 전용)."""
import json, sys, uuid, re, shutil, zipfile, html as H, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
V2 = Path("D:/shorts_preview/blog_sian_20261227_editorial_v2")
OUT = Path("D:/shorts_preview/blog_sian_20261227_gothic_v4"); OUT.mkdir(parents=True, exist_ok=True)
MD = (ROOT / "docs/blog_drafts/20261227_naver_info_dec31_final.md").read_text(encoding="utf-8")
for n in ["card1_dday_motion.gif", "card2_agencies.png", "card3_hometown_motion.gif", "card4_pension_motion.gif"]: shutil.copy(V2 / n, OUT / n)
SANS = "'Noto Sans KR','Malgun Gothic',sans-serif"
BG, ACC, INK = "#F7F3EA", "#8a2a1c", "#1b1410"
rows = [("국가건강검진","12/31","내년 추가신청","<b>검진비 무료</b>","일반검진 대상자"),
        ("스케일링","12/31","이월 불가","<b>약 30%</b>","본인부담"),
        ("고향사랑기부","12/31 결제","올해 공제 불가","<b>14.4만원</b>","20만원 기부 시 공제 ※1"),
        ("연금저축·IRP","12/31 입금","올해 공제 불가","<b>148.5만원</b>","900만원 입금 시 최대 ※2")]
tb = "".join(f'<tr><td class="n">{a}</td><td class="d">{b}</td><td>{c}</td><td class="k">{d}<small>{e}</small></td></tr>' for a,b,c,d,e in rows)
card = f"""<!doctype html><meta charset=utf-8><style>
*{{box-sizing:border-box}}html,body{{margin:0}}body{{width:1080px;height:1080px;overflow:hidden;background:{BG};font-family:{SANS};color:{INK}}}
.slide{{width:1080px;height:1080px;padding:64px 80px 72px;display:flex;flex-direction:column;gap:26px}}
.top{{display:flex;justify-content:space-between;align-items:center;border-bottom:5px solid {ACC};padding-bottom:18px}}
.kicker{{font-size:30px;font-weight:900;color:{ACC}}}.tag{{font-size:24px;font-weight:700;color:#6b5f55}}
h1{{font-size:62px;line-height:1.25;font-weight:900;letter-spacing:-.04em;margin:0;word-break:keep-all}}.acc{{color:{ACC}}}
table{{width:100%;border-collapse:collapse;background:#fffdf8;border:1.5px solid #d9cfbf;border-top:8px solid {ACC}}}
th{{font-size:24px;font-weight:700;color:#6b5f55;background:#efe8da;padding:16px 12px;text-align:left;white-space:nowrap}}
td{{padding:20px 12px;border-top:1.5px solid #d9cfbf;font-size:28px;font-weight:700;line-height:1.35;vertical-align:middle;word-break:keep-all}}
td.n{{font-weight:900;font-size:30px;white-space:nowrap}}td.d{{font-weight:900;color:{ACC};white-space:nowrap}}
td.k b{{display:block;font-size:40px;color:{ACC};font-weight:900;letter-spacing:-.03em;line-height:1.15}}td.k small{{font-size:22px;font-weight:500;color:#8a8178}}
th:nth-child(1){{width:23%}}th:nth-child(2){{width:15%}}th:nth-child(3){{width:22%}}
.note{{font-size:22px;color:#8a8178;margin-top:auto;border-top:1.5px solid #d9cfbf;padding-top:14px;line-height:1.6}}
</style><div class="slide"><div class="top"><span class="kicker">한눈에 비교</span><span class="tag">12/31 마감 · 4가지</span></div>
<h1>놓치면 사라지는<br><span class="acc">4가지</span> 한눈에</h1>
<table><tr><th>항목</th><th>마감</th><th>놓치면</th><th>내 지갑 체감</th></tr>{tb}</table>
<div class="note">※1 결정세액이 공제액보다 충분히 많다고 본 계산이에요. 세금이 적으면 환급도 줄어요.<br>※2 지방소득세 포함 기준이고, 소득·세금 상황에 따라 달라져요.</div></div>"""
(OUT / "table_compare_gothic.html").write_text(card, encoding="utf-8")

KEY = re.compile(r"(12/31|12월 31일|D-4|14\.4만원|148\.5만원|118\.8만원|600만원|900만원)")
def inline(s):
    s = H.escape(s); s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return KEY.sub(r"<mark>\1</mark>", s)
lines = [l.rstrip() for l in MD.split("---", 2)[2].splitlines()]
title = next(l[2:] for l in lines if l.startswith("# "))
out = []; para = []; related = []; skip_table = False; sec = 0
LINKS = {1: ("국민건강보험공단 일반건강검진 안내", "https://www.nhis.or.kr/nhis/healthin/wbhaca04500m01.do"),
         2: ("국민건강보험공단", "https://www.nhis.or.kr"),
         3: ("고향사랑e음 공식 포털", "https://ilovegohyang.go.kr"),
         4: ("국세청 연말정산 안내", "https://www.nts.go.kr/nts/cm/cntnts/cntntsView.do?mi=2304&cntntsId=238938")}
YT = "https://www.youtube.com/embed/3Udx97uIKB0"
CH = "https://www.youtube.com/channel/UCcOqtzY0wzztS-EkhWFoeUw"
def agency(n):
    if n not in LINKS: return
    t, u = LINKS[n]
    if n == 4:
        out.append(f'<div class="yt"><iframe src="{YT}" title="숫자로 읽는 세상 연말정산" loading="lazy" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe></div>')
        out.append(f'<a class="ag yc" href="{CH}" target="_blank" rel="noopener"><span>유튜브 채널 바로가기</span><b>숫자로 읽는 세상 유튜브 채널</b><u>{CH}</u><i>→</i></a>')
    out.append(f'<a class="ag" href="{H.escape(u)}" target="_blank" rel="noopener"><span>공식 기관 바로가기</span><b>{H.escape(t)}</b><u>{H.escape(u)}</u><i>→</i></a>')
def flush():
    global para
    if para: out.append("<p>" + "<br>".join(inline(x) for x in para) + "</p>"); para = []
for l in lines:
    if l.startswith("# "): continue
    if l.startswith("#") and not l.startswith("##"): continue
    if l.startswith("|"):
        if not skip_table: flush(); out.append('<p class="im"><img src="table_compare_gothic.png" alt="한눈에 비교표"></p>'); skip_table = True
        continue
    skip_table = False
    m = re.match(r"!\[(.*?)\]\((.*?)\)", l)
    if m: flush(); out.append(f'<p class="im"><img alt="{H.escape(m[1])}" src="{Path(m[2]).name}"></p>'); continue
    ms = re.findall(r"\[(.+?)\]\((https?://[^)\s]+)\)", l)
    if ms: related.extend(ms); continue
    if l.startswith("## "):
        flush(); agency(sec); sec += 1; t = l[3:]; t = re.sub(r"^\d+\.\s*", "", t)
        badge = str(sec) if sec <= 5 else ("!" if sec == 6 else "✓")
        if out: out.append('<hr class="dv">')
        out.append(f'<h2 id="sec-{sec}"><span class="bd">{badge}</span><span class="tt">{H.escape(t)}</span></h2>'); continue
    if l.startswith("> "): flush(); out.append(f'<div class="call"><i>POINT</i>{inline(l[2:])}</div>'); continue
    if l.startswith("※"): flush(); out.append(f'<p class="fn">{H.escape(l)}</p>'); continue
    if not l.strip(): flush(); continue
    if l.startswith("연말정산이 궁금하면"): continue
    if l.startswith("**딱 4일"): flush(); para.append(l); flush(); out[-1] = out[-1].replace("<p>", '<p class="lead">', 1); continue
    para.append(l)
flush()
flush(); agency(sec) if sec == 4 else None
cards = "".join(f'<a class="rel" href="{u}" target="_blank" rel="noopener"><span>관련 글</span><b>{H.escape(t)}</b><i>→</i></a>' for t, u in related)
out.append(f'<div class="relbox"><div class="rh">함께 보면 좋은 글</div>{cards}</div>')
toc = "".join(f'<a href="#sec-{i}">{t}</a>' for i, t in [(1,"1. 건강검진"),(2,"2. 스케일링"),(3,"3. 고향사랑"),(4,"4. 연금·IRP"),(5,"비교표")])
hero = '<div class="hero"><div class="hd"><b>D-4</b><span>12/31 전에 꼭 챙길 4가지 · 눌러서 바로 이동</span></div>' + "".join(
    f'<a href="#sec-{i}"><em>{i}</em><span><b>{H.escape(a)}</b><small>{H.escape(c)} · {re.sub("<.*?>","",d)}</small></span><i>›</i></a>' for i, (a, b, c, d, e) in enumerate(rows, 1)) + '</div>'
html = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=400"><title>{H.escape(title)}</title><style>
html{{scroll-behavior:smooth}}*{{font-family:{SANS}}}
body{{width:400px;margin:0 auto;background:#fff;color:#2a2420;font-size:15.5px;line-height:1.9;padding:0 20px 56px;box-sizing:border-box}}
.toc{{position:sticky;top:0;z-index:9;display:flex;gap:6px;overflow-x:auto;margin:0 -20px;padding:10px 20px;background:rgba(255,255,255,.96);border-bottom:1px solid #e6dccb;scrollbar-width:none}}
.toc a{{flex:none;font-size:13px;font-weight:700;line-height:1;padding:9px 12px;border-radius:99px;background:{BG};color:{ACC};text-decoration:none;border:1px solid #e6dccb}}
.toc a:active{{background:{ACC};color:#fff}}
h1{{font-size:24px;font-weight:900;line-height:1.42;margin:22px 0 22px;color:{INK};letter-spacing:-.03em;word-break:keep-all}}
h2{{display:flex;align-items:center;gap:10px;font-size:19px;font-weight:900;line-height:1.4;margin:0 0 16px;padding-bottom:12px;border-bottom:1.5px solid #e2d8c8;color:{INK};word-break:keep-all;scroll-margin-top:60px;letter-spacing:-.02em}}
.bd{{flex:none;width:30px;height:30px;border-radius:50%;background:{ACC};color:#fff;font-size:15px;font-weight:900;display:flex;align-items:center;justify-content:center;line-height:1}}
p{{margin:0 0 18px;word-break:keep-all}}strong{{font-weight:900;color:{INK}}}.lead{{font-size:17px}}
mark{{background:linear-gradient(transparent 52%,#f3e3b3 52%);color:#7a2418;font-weight:900;padding:0 1px}}
.im{{margin:22px -20px}}.im img{{width:100%;display:block}}
.call{{margin:0 0 20px;padding:14px 16px;background:{BG};border-left:4px solid {ACC};border-radius:2px;font-size:16px;font-weight:800;line-height:1.6;color:{INK};word-break:keep-all}}
.call i{{display:block;font-style:normal;font-size:11px;font-weight:900;letter-spacing:.12em;color:{ACC};margin-bottom:2px}}
.dv{{border:0;border-top:1px solid #d9d2c7;margin:44px 30px 40px}}
.fn{{font-size:12.5px;color:#8a8178;line-height:1.7;margin:-4px 0 20px}}
.ag{{display:block;position:relative;margin:6px 0 4px;padding:12px 38px 12px 14px;border:1.5px solid {ACC};border-radius:6px;background:#fff;text-decoration:none;color:{INK}}}
.ag span{{display:block;font-size:11.5px;font-weight:900;color:{ACC};letter-spacing:.04em}}.ag b{{display:block;font-size:14.5px;font-weight:700;line-height:1.5;word-break:keep-all}}.ag u{{display:block;font-size:11.5px;color:{ACC};text-decoration:none;word-break:break-all;line-height:1.4;margin-top:2px}}.ag i{{position:absolute;right:14px;top:50%;transform:translateY(-50%);font-style:normal;color:{ACC};font-size:18px}}
.relbox{{margin-top:48px;border-top:2px solid {ACC};padding-top:14px}}.rh{{font-weight:900;font-size:15px;color:{ACC};margin-bottom:10px}}
.rel{{display:block;position:relative;background:{BG};border:1px solid #e6dccb;padding:12px 38px 12px 14px;margin-bottom:10px;text-decoration:none;color:{INK}}}
.rel span{{display:block;font-size:11.5px;color:{ACC};font-weight:700}}.rel b{{display:block;font-size:14.5px;line-height:1.5;font-weight:700;word-break:keep-all}}.rel i{{position:absolute;right:14px;top:50%;transform:translateY(-50%);font-style:normal;color:{ACC};font-size:18px}}
.hero{{margin:0 0 26px;border:1.5px solid {ACC};border-radius:8px;overflow:hidden;background:#fff}}
.hero .hd{{display:flex;align-items:center;gap:10px;padding:12px 14px;background:{ACC};color:#fff;line-height:1.3}}.hero .hd b{{font-size:22px;font-weight:900}}.hero .hd span{{font-size:12.5px;font-weight:700}}
.hero a{{display:flex;align-items:center;gap:12px;padding:12px 14px;border-top:1px solid #e6dccb;text-decoration:none;color:{INK};transition:background .15s}}
.hero a:hover,.hero a:active{{background:{BG}}}.hero em{{flex:none;width:28px;height:28px;border-radius:50%;background:{ACC};color:#fff;font-style:normal;font-weight:900;font-size:14px;display:flex;align-items:center;justify-content:center}}
.hero a span{{flex:1;line-height:1.4}}.hero a b{{display:block;font-size:15px;font-weight:900}}.hero a small{{display:block;font-size:12px;color:#8a8178;font-weight:500}}.hero a i{{font-style:normal;color:{ACC};font-size:22px}}
.yt{{position:relative;aspect-ratio:16/9;margin:8px 0 10px;background:#111;border-radius:6px;overflow:hidden}}.yt iframe{{position:absolute;inset:0;width:100%;height:100%;border:0}}
</style><nav class="toc">{toc}</nav><h1>{H.escape(title)}</h1>{hero}
{chr(10).join(out)}"""
(OUT / "index.html").write_text(html, encoding="utf-8")
assert "](" not in html and "**" not in html and not re.search(r"#\S+ #\S+", html), "markdown/hashtag residue"

with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=2); pg = ctx.new_page()
    pg.set_content(card); pg.wait_for_timeout(500)
    print("sans:", pg.evaluate("document.fonts.check(\"16px 'Noto Sans KR'\")"),
          "vertical-break:", pg.evaluate("[...document.querySelectorAll('td,th')].filter(e=>e.getBoundingClientRect().height>150).length"),
          "overflow:", pg.evaluate("(()=>{const s=document.querySelector('.slide').getBoundingClientRect();return [...document.querySelectorAll('.slide *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.right>s.right-60||r.bottom>s.bottom-30)}).length})()"))
    pg.screenshot(path=str(OUT / "table_compare_gothic.png")); ctx.close()
    shot = html
    for g in OUT.glob("*_motion.gif"):
        im = Image.open(g); im.seek(im.n_frames - 1); im.convert("RGB").save(OUT / f"_last_{g.stem}.png"); shot = shot.replace(g.name, f"_last_{g.stem}.png")
    (OUT / "_shot.html").write_text(shot, encoding="utf-8")
    pg = b.new_page(viewport={"width":400,"height":800}); pg.goto((OUT / "_shot.html").as_uri()); pg.wait_for_timeout(600)
    print("overflowX:", pg.evaluate("document.documentElement.scrollWidth>400"),
          "anchors:", pg.evaluate("[1,2,3,4,5].map(i=>!!document.getElementById('sec-'+i))"),
          "nonSansFonts:", pg.evaluate("[...new Set([...document.querySelectorAll('body *')].map(e=>getComputedStyle(e).fontFamily))]"))
    pg.evaluate("document.querySelector('.toc').style.position='static'")
    pg.screenshot(path=str(OUT / "_full.png"), full_page=True); b.close()
full = Image.open(OUT / "_full.png"); full.load(); W, Ht = full.size; n = 3; seg = -(-Ht // n)
sheet = Image.new("RGB", (n * (W + 12) + 12, seg + 24), "#999")
for i in range(n): sheet.paste(full.crop((0, i*seg, W, min(Ht, (i+1)*seg))), (12 + i*(W+12), 12))
sheet.save(OUT / "mobile_full_sheet_gothic_v4c.jpg", quality=85); full.close()
for f in [OUT/"_full.png", OUT/"_shot.html", *OUT.glob("_last_*.png")]: f.unlink()
zp = OUT / "blog_sian_gothic_v4c.zip"
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
    for f in OUT.iterdir():
        if f != zp and f.suffix != ".html" or f.name == "index.html": z.write(f, f.name)
for f in [OUT/"table_compare_gothic.png", OUT/"mobile_full_sheet_gothic_v4c.jpg", OUT/"index.html", zp]: print(f, f.stat().st_size//1024, "KB")
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    def send(path, cap, method="sendPhoto", field="photo", ctype=None):
        bd = uuid.uuid4().hex; fields = {"chat_id": chat, "caption": cap}
        if thread.isdigit(): fields["message_thread_id"] = thread
        body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        ct = ctype or ("image/png" if path.suffix == ".png" else "image/jpeg")
        body += (f'--{bd}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\nContent-Type: {ct}\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{bd}--\r\n".encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
        return json.load(urllib.request.urlopen(req, timeout=120)).get("ok")
    print("sent sheet", send(OUT/"mobile_full_sheet_gothic_v4c.jpg", "🎬 검수 미리보기 · v4c 고딕 모바일 상·중·하 (첫장 클릭 이동 + 유튜브 재생창)"))
    print("sent html", send(OUT/"index.html", f"🎬 v4c index.html (클릭 이동 목차) · 경로 {OUT}\n이미지 포함 전체는 zip 참고", "sendDocument", "document", "text/html"))
    print("sent zip", send(zp, "🎬 v4c zip (이미지 포함 전체)", "sendDocument", "document", "application/zip"))
