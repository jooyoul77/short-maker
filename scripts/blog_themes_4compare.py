"""블로그 카드 인기 테마 4종 비교 — html-ppt-skill 엔진(base.css + themes/*.css) 토큰 재사용. blog_auto 미수정, 게시 없음."""
import json, sys, uuid, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "Test/design_engines/html-ppt-skill/assets"
OUT = Path("D:/shorts_preview/blog_themes_4compare_20261227"); OUT.mkdir(parents=True, exist_ok=True)
base = (A / "base.css").read_text(encoding="utf-8")
th = lambda n: (A / "themes" / f"{n}.css").read_text(encoding="utf-8")
SANS = "'Noto Sans KR','Malgun Gothic',sans-serif"; SERIF = "'Noto Serif KR','Malgun Gothic',serif"
# (파일, 엔진 테마, 폰트, 덮어쓰기 CSS, 레이아웃 클래스)
THEMES = [
 ("t1_meta_minimal", "minimal-white", SANS, ":root{--accent:#0866ff}", "t1"),
 ("t2_toss_round", "pitch-deck-vc", SANS, ":root{--bg:#f2f4f6;--accent:#3182f6;--text-1:#191f28;--text-2:#4e5968;--text-3:#8b95a1;--radius-lg:36px}", "t2"),
 ("t3_editorial_cream", "editorial-serif", SERIF, "", "t3"),
 ("t4_dark_bold", "tokyo-night", SANS, ":root{--bg:#0b0c10;--surface:#15171d;--surface-2:#1d2028;--text-1:#ffffff;--text-2:#b9bdc9;--text-3:#7d8392;--accent:#ffb020;--accent-ink:#0b0c10;--border:rgba(255,255,255,.12)}", "t4"),
]
BODY = """<div class="slide is-active {k}"><div class="top"><span class="kicker">D-4 · 12/31 마감</span><span class="pill pill-accent">연말정산</span></div>
<h1 class="h1">12/31 지나면<br>사라지는 4가지</h1>
<div class="card hero"><div class="lab">고향사랑기부 20만 원 기부하면</div><div class="num">14.4만원<span class="u"> 공제</span></div>
<div class="plus"><span class="dot"></span>최대 6만 원 답례품 별도</div></div>
<div class="note">※ 결정세액이 충분하다고 가정한 금액이에요</div></div>"""
LAY = """*{box-sizing:border-box}html,body{margin:0}body{width:1080px;height:1080px;overflow:hidden;background:var(--bg);font-family:var(--font-sans)}
.slide{position:relative!important;width:1080px!important;height:1080px!important;padding:96px 90px;display:flex;flex-direction:column;justify-content:space-between;color:var(--text-1)}
.top{display:flex;justify-content:space-between;align-items:center}.kicker{font-size:34px;letter-spacing:0;text-transform:none;font-weight:800}
.pill{font-size:26px;padding:8px 24px}.h1{font-size:104px;line-height:1.2;font-weight:800;letter-spacing:-.04em;margin:0;color:var(--text-1)}
.hero{padding:56px 60px;border-radius:var(--radius-lg)}.lab{font-size:36px;color:var(--text-2);font-weight:500}
.num{font-size:170px;font-weight:900;line-height:1.15;letter-spacing:-.04em;color:var(--accent);margin:8px 0 14px;white-space:nowrap}.u{font-size:64px;color:var(--text-1);letter-spacing:-.02em}
.plus{font-size:38px;font-weight:700;display:flex;align-items:center;gap:16px}.dot{width:16px;height:16px;border-radius:50%;background:var(--accent)}
.note{font-size:28px;color:var(--text-3)}
.t1 .hero{box-shadow:none;border:1.5px solid var(--border-strong)}.t1 .num{color:var(--text-1)}
.t2 .hero{border:0;box-shadow:var(--shadow)}.t2 .kicker{color:var(--accent)}.t2 .plus{background:var(--bg);padding:20px 28px;border-radius:24px}
.t3 .top{border-bottom:5px solid var(--accent-3);padding-bottom:22px;margin:-40px 0 0}.t3 .h1{font-style:normal;font-weight:700;letter-spacing:-.03em}.t3 .hero{background:var(--surface);border:1.5px solid var(--border-strong);border-top:10px solid var(--accent);box-shadow:none}.t3 .kicker{color:var(--accent)}.t3 .num{font-weight:800}
.t4 .h1{font-size:112px;font-weight:900}.t4 .hero{border:1.5px solid var(--accent);box-shadow:0 0 0 8px rgba(255,176,32,.08)}.t4 .num{font-size:164px;color:var(--accent)}.t4 .kicker{color:var(--accent)}
"""
shots = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1080})
    for name, eng, font, ov, k in THEMES:
        html = f"<!doctype html><meta charset=utf-8><body class=single><style>{base}\n{th(eng)}\n{ov}\n:root{{--font-sans:{font};--font-display:{font}}}\n{LAY}</style>{BODY.format(k=k)}"
        (OUT / f"{name}.html").write_text(html, encoding="utf-8")
        pg.set_content(html); pg.wait_for_timeout(300)
        ov_chk = pg.evaluate("[...document.querySelectorAll('.slide *')].filter(e=>e.scrollWidth>e.clientWidth+1||e.getBoundingClientRect().right>1080-60||e.getBoundingClientRect().bottom>1080-40).map(e=>e.className)")
        print(name, "overflow:", ov_chk)
        f = OUT / f"{name}.png"; pg.screenshot(path=str(f)); shots.append(f)
    b.close()
S = 1080; sheet = Image.new("RGB", (S*2+30, S*2+30), "#888")
for i, f in enumerate(shots): sheet.paste(Image.open(f).convert("RGB"), (10+(i%2)*(S+10), 10+(i//2)*(S+10)))
sheet = sheet.resize((1600, 1600)); sheet.save(OUT / "compare_4themes.jpg", quality=85)
for f in shots + [OUT / "compare_4themes.jpg"]: print(f.name, f.stat().st_size)
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    path = OUT / "compare_4themes.jpg"; bd = uuid.uuid4().hex
    fields = {"chat_id": chat, "caption": "블로그 카드 인기 테마 4종 비교 (html-ppt-skill 엔진 토큰)"}
    if thread.isdigit(): fields["message_thread_id"] = thread
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="{path.name}"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{bd}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
    print("sent", json.load(urllib.request.urlopen(req, timeout=60)).get("ok"))
