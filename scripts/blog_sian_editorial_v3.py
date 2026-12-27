"""v3 통일 시안: 에디토리얼 크림 비교표(2x) + 모바일 통본문 index.html + mobile_full_sheet.jpg. 게시 없음."""
import json, sys, uuid, re, shutil, html as H, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "Test/design_engines/html-ppt-skill/assets"
V2 = Path("D:/shorts_preview/blog_sian_20261227_editorial_v2")
OUT = Path("D:/shorts_preview/blog_sian_20261227_editorial_v3_unified"); OUT.mkdir(parents=True, exist_ok=True)
MD = (ROOT / "docs/blog_drafts/20261227_naver_info_dec31_final.md").read_text(encoding="utf-8")
for n in ["card1_dday_motion.gif", "card2_agencies.png", "card3_hometown_motion.gif", "card4_pension_motion.gif"]: shutil.copy(V2 / n, OUT / n)
base = (A / "base.css").read_text(encoding="utf-8"); th = (A / "themes/editorial-serif.css").read_text(encoding="utf-8")
SERIF = "'Noto Serif KR','Malgun Gothic',serif"; SANS = "'Noto Sans KR','Malgun Gothic',sans-serif"
CSS = base + "\n" + th + f""":root{{--font-sans:{SERIF};--font-display:{SERIF};--font-serif:{SERIF};--ui:{SANS}}}
*{{box-sizing:border-box}}html,body{{margin:0}}body{{width:1080px;height:1080px;overflow:hidden;background:var(--bg);font-family:{SERIF};color:var(--text-1)}}
.slide{{position:relative!important;opacity:1!important;transform:none!important;width:1080px!important;height:1080px!important;padding:72px 80px 64px;display:flex;flex-direction:column;gap:28px}}
.top{{display:flex;justify-content:space-between;align-items:center;border-bottom:5px solid var(--accent-3);padding-bottom:18px}}
.kicker{{font-size:30px;font-weight:800;color:var(--accent)}}.tag{{font-family:{SANS};font-size:24px;font-weight:700;color:var(--text-2)}}
h1{{font-size:60px;line-height:1.22;font-weight:800;letter-spacing:-.03em;margin:0}}.acc{{color:var(--accent)}}
.note{{font-family:{SANS};font-size:23px;color:var(--text-3);margin-top:auto;border-top:1.5px solid var(--border-strong);padding-top:14px;line-height:1.55}}
table{{width:100%;border-collapse:collapse;background:var(--surface);border:1.5px solid var(--border-strong);border-top:8px solid var(--accent)}}
th{{font-family:{SANS};font-size:24px;font-weight:700;color:var(--text-2);background:var(--surface-2);padding:16px 12px;text-align:left;white-space:nowrap}}
td{{padding:24px 12px;border-top:1.5px solid var(--border-strong);font-size:29px;font-weight:700;line-height:1.35;vertical-align:middle;word-break:keep-all}}
td:first-child{{font-weight:800;font-size:31px;white-space:nowrap}}td.d{{font-family:{SANS};font-weight:800;color:var(--accent);white-space:nowrap}}
td.k{{font-size:28px}}td.k b{{display:block;font-size:40px;color:var(--accent);font-weight:900;letter-spacing:-.02em;line-height:1.15}}td.k small{{font-family:{SANS};font-size:22px;font-weight:600;color:var(--text-3)}}
th:nth-child(1){{width:23%}}th:nth-child(2){{width:15%}}th:nth-child(3){{width:22%}}
"""
rows = [("국가건강검진","12/31","내년 추가신청","<b>검진비 무료</b>","일반검진 대상자"),
        ("스케일링","12/31","이월 불가","<b>약 30%</b>","본인부담"),
        ("고향사랑기부","12/31 결제","올해 공제 불가","<b>14.4만원</b>","20만원 기부 시 공제 ※1"),
        ("연금저축·IRP","12/31 입금","올해 공제 불가","<b>148.5만원</b>","900만원 입금 시 최대 ※2")]
tb = "".join(f'<tr><td>{a}</td><td class="d">{b}</td><td>{c}</td><td class="k">{d}<small>{e}</small></td></tr>' for a,b,c,d,e in rows)
card = f"""<!doctype html><meta charset=utf-8><body class=single><style>{CSS}</style><div class="slide"><div class="top"><span class="kicker">한눈에 비교</span><span class="tag">12/31 마감 · 4가지</span></div>
<h1>놓치면 사라지는<br><span class="acc">4가지</span> 한눈에</h1>
<table><tr><th>항목</th><th>마감</th><th>놓치면</th><th>내 지갑 체감</th></tr>{tb}</table>
<div class="note">※1 결정세액이 공제액보다 충분히 많다고 본 계산이에요. 세금이 적으면 환급도 줄어요.<br>※2 지방소득세 포함 기준이고, 소득·세금 상황에 따라 달라져요.</div></div>"""
(OUT / "table_compare_editorial.html").write_text(card, encoding="utf-8")

# ---- 본문 HTML (md → 모바일) ----
KEY = re.compile(r"(12/31|12월 31일|1월 1일|D-4|14\.4만원|148\.5만원|118\.8만원|600만원|900만원|10만원|20만원|5,500만원|16\.5%|13\.2%|44%|100%|33%|30%)")
def inline(s):
    s = H.escape(s); s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return KEY.sub(r"<mark>\1</mark>", s)
body = MD.split("---", 2)[2]
lines = [l.rstrip() for l in body.splitlines()]
title = next(l[2:] for l in lines if l.startswith("# "))
out = []; para = []; related = []
def flush():
    global para
    if para:
        out.append("<p>" + "<br>".join(inline(x) for x in para) + "</p>"); para = []
skip_table = False
for l in lines:
    if l.startswith("# "): continue
    if l.startswith("#") and not l.startswith("##"): continue  # 해시태그 줄 제거
    if l.startswith("|"):
        if not skip_table: flush(); out.append('<p class="im"><img src="table_compare_editorial.png"></p>'); skip_table = True
        continue
    skip_table = False
    m = re.match(r"!\[(.*?)\]\((.*?)\)", l)
    if m: flush(); out.append(f'<p class="im"><img alt="{H.escape(m[1])}" src="{Path(m[2]).name.replace(".png",".png")}"></p>'); continue
    ms = re.findall(r"\[(.+?)\]\((https?://[^)\s]+)\)", l)
    if ms: related.extend(ms); continue
    if l.startswith("## "):
        flush(); 
        if out: out.append('<hr class="dv">')
        out.append(f"<h2>{H.escape(l[3:])}</h2>"); continue
    if l.startswith("> "): flush(); out.append(f'<blockquote>{inline(l[2:])}</blockquote>'); continue
    if l.startswith("※"): flush(); out.append(f'<p class="fn">{H.escape(l)}</p>'); continue
    if not l.strip(): flush(); continue
    if l.startswith("연말정산이 궁금하면"): continue  # 링크 안내 문장은 카드로 대체
    para.append(l)
flush()
cards = "".join(f'<a class="rel" href="{u}"><span>관련 글</span><b>{H.escape(t)}</b><i>→</i></a>' for t, u in related)
out.append(f'<div class="relbox"><div class="rh">함께 보면 좋은 글</div>{cards}</div>')
# 큰 소제목 번호 유지, 이미지 src 보정
content = "\n".join(out)
html = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=400"><title>{H.escape(title)}</title><style>
body{{width:400px;margin:0 auto;background:#fff;font-family:{SANS};color:#2a2420;font-size:15.5px;line-height:1.9;padding:22px 20px 48px;box-sizing:border-box}}
h1{{font-family:{SERIF};font-size:24px;line-height:1.42;margin:6px 0 22px;color:#1b1410;letter-spacing:-.02em;word-break:keep-all}}
h2{{font-family:{SERIF};font-size:20px;font-weight:800;line-height:1.4;margin:34px 0 16px;padding:2px 0 2px 12px;border-left:5px solid #8a2a1c;color:#1b1410;word-break:keep-all}}
p{{margin:0 0 18px;word-break:keep-all}}strong{{font-weight:800;color:#1b1410}}
mark{{background:linear-gradient(transparent 55%,#f1dccb 55%);color:#7a2418;font-weight:800;padding:0 1px}}
.im{{margin:22px -20px}}.im img{{width:100%;display:block}}
blockquote{{margin:6px 0 18px;padding:14px 14px 14px 16px;background:#faf6ee;border-radius:2px;font-family:{SERIF};font-size:16.5px;font-weight:700;line-height:1.6;color:#1b1410;word-break:keep-all}}
.dv{{border:0;border-top:1px solid #d9d2c7;margin:34px 30px 0}}
.fn{{font-size:12.5px;color:#8a8178;line-height:1.7;margin:-4px 0 20px}}
.relbox{{margin-top:34px;border-top:2px solid #8a2a1c;padding-top:14px}}.rh{{font-family:{SERIF};font-weight:800;font-size:15px;color:#8a2a1c;margin-bottom:10px}}
.rel{{display:block;position:relative;background:#faf6ee;border:1px solid #e6dccb;padding:12px 38px 12px 14px;margin-bottom:10px;text-decoration:none;color:#1b1410}}
.rel span{{display:block;font-size:11.5px;color:#8a2a1c;font-weight:700}}.rel b{{display:block;font-size:14.5px;line-height:1.5;font-weight:700;word-break:keep-all}}.rel i{{position:absolute;right:14px;top:50%;transform:translateY(-50%);font-style:normal;color:#8a2a1c;font-size:18px}}
</style><h1>{H.escape(title)}</h1>
{content}"""
(OUT / "index.html").write_text(html, encoding="utf-8")

with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=2); pg = ctx.new_page()
    pg.set_content(card); pg.wait_for_timeout(400)
    print("serif:", pg.evaluate("document.fonts.check(\"16px 'Noto Serif KR'\")"),
          "overflow:", pg.evaluate("(()=>{const s=document.querySelector('.slide').getBoundingClientRect();return [...document.querySelectorAll('.slide *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.right>s.right-60||r.bottom>s.bottom-30||(e.scrollWidth>e.clientWidth+1&&e.tagName!='TABLE'))}).map(e=>e.tagName+'.'+e.className)})()"),
          "vertical-break:", pg.evaluate("[...document.querySelectorAll('td,th')].filter(e=>e.getBoundingClientRect().height>150).length"))
    pg.screenshot(path=str(OUT / "table_compare_editorial.png")); ctx.close()
    shot = html
    for g in OUT.glob("*_motion.gif"):  # 시트에는 애니메이션 최종 프레임 사용
        im = Image.open(g); im.seek(im.n_frames - 1); im.convert("RGB").save(OUT / f"_last_{g.stem}.png"); shot = shot.replace(g.name, f"_last_{g.stem}.png")
    (OUT / "_shot.html").write_text(shot, encoding="utf-8")
    pg = b.new_page(viewport={"width":400,"height":800}); pg.goto((OUT / "_shot.html").as_uri()); pg.wait_for_timeout(600)
    print("overflowX:", pg.evaluate("document.documentElement.scrollWidth>400"))
    pg.screenshot(path=str(OUT / "_full.png"), full_page=True); b.close()
full = Image.open(OUT / "_full.png"); full.load(); W, Ht = full.size; n = 4; seg = -(-Ht // n)
sheet = Image.new("RGB", (n * (W + 12) + 12, seg + 24), "#999")
for i in range(n): sheet.paste(full.crop((0, i*seg, W, min(Ht, (i+1)*seg))), (12 + i*(W+12), 12))
sheet.save(OUT / "mobile_full_sheet.jpg", quality=85); full.close(); (OUT / "_full.png").unlink(); (OUT / "_shot.html").unlink(); [f.unlink() for f in OUT.glob("_last_*.png")]
for f in [OUT/"table_compare_editorial.png", OUT/"mobile_full_sheet.jpg", OUT/"index.html"]: print(f, f.stat().st_size//1024, "KB")
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    def send(path, cap):
        bd = uuid.uuid4().hex; fields = {"chat_id": chat, "caption": cap}
        if thread.isdigit(): fields["message_thread_id"] = thread
        body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="{path.name}"\r\nContent-Type: image/{"png" if path.suffix==".png" else "jpeg"}\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{bd}--\r\n".encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
        return json.load(urllib.request.urlopen(req, timeout=90)).get("ok")
    print("sent table", send(OUT/"table_compare_editorial.png", "🎬 검수 미리보기 · 에디토리얼 크림 비교표(통일)"))
    print("sent sheet", send(OUT/"mobile_full_sheet.jpg", "🎬 검수 미리보기 · v3 모바일 통본문 시안(390~430px)"))
