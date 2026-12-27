"""v5: card1~4 + 표 5장 전부 Noto Sans KR 고딕 통일 재생성(명조 0). 게시 없음. --send 시 TG_TOPIC_PREVIEW 에 합본 1회."""
import sys, json, uuid, re, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
OUT = Path("D:/shorts_preview/blog_sian_20261227_gothic_v5"); OUT.mkdir(parents=True, exist_ok=True)
SANS_NAME = "'Noto Sans KR','Malgun Gothic',sans-serif"

def gothic(s):  # 명조 → 고딕 치환
    s = s.replace("'Noto Serif KR','Malgun Gothic',serif", SANS_NAME).replace('font-family="Noto Serif KR,serif"', 'font-family="Noto Sans KR,sans-serif"')
    s = s.replace("'Playfair Display','Noto Serif SC',serif", SANS_NAME)
    return s

v2 = gothic((ROOT / "scripts/blog_sian_editorial_v2.py").read_text(encoding="utf-8"))
head = v2.split("CHECK = ")[0]
head = head.replace('OUT = Path("D:/shorts_preview/blog_sian_20261227_editorial_v2")', f'OUT = Path(r"{OUT}")')
ns = {"__file__": str(ROOT / "scripts/blog_sian_editorial_v2.py")}
exec(compile(head, "v2head", "exec"), ns)
# 테마 css 안의 세리프 변수도 고딕으로(:root 오버라이드 이후 다시 보강)
ns["CSS"] = gothic(ns["CSS"]) + "\n*{font-family:'Noto Sans KR','Malgun Gothic',sans-serif!important}"
mo = gothic((ROOT / "scripts/blog_sian_motion_v2.py").read_text(encoding="utf-8"))
mo = "def ease" + mo.split("def ease", 1)[1].split('build("card3')[0]
exec(compile(mo, "motion", "exec"), ns)
page = ns["page"]; card1, card2, card3, card4 = ns["card1"], ns["card2"], ns["card3"], ns["card4"]
# page() 가 모듈 전역 CSS 를 쓰므로 ns 갱신본 사용
CHECK = "(()=>{const s=document.querySelector('.slide').getBoundingClientRect();return [...document.querySelectorAll('.slide *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(e.scrollWidth>e.clientWidth+1&&e.tagName!='svg'&&!e.closest('svg')||r.right>s.right-60||r.left<s.left+60||r.bottom>s.bottom-40)}).map(e=>e.tagName+'.'+e.className)})()"
FONTS = "(()=>{const f=new Set();document.querySelectorAll('body *').forEach(e=>f.add(getComputedStyle(e).fontFamily.split(',')[0]));return [...f]})()"

def shoot_png():
    with sync_playwright() as p:
        b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=2); pg = ctx.new_page()
        for n, h in (("card2_agencies", card2()),):
            pg.set_content(h); pg.wait_for_timeout(300)
            print(n, "overflow:", pg.evaluate(CHECK), "fonts:", pg.evaluate(FONTS)); pg.screenshot(path=str(OUT / f"{n}.png"))
        # 표: v4 고딕 표 html 재사용
        t = (Path("D:/shorts_preview/blog_sian_20261227_gothic_v4/table_compare_gothic.html")).read_text(encoding="utf-8")
        (OUT / "table_compare_gothic.html").write_text(t, encoding="utf-8")
        pg.set_content(t); pg.wait_for_timeout(300)
        print("table fonts:", pg.evaluate(FONTS))
        # 세로 쪼개짐: th/td.n/td.d 줄 수(높이/line-height) 확인
        print("table wraps:", pg.evaluate("[...document.querySelectorAll('th,td.n,td.d')].filter(e=>e.getBoundingClientRect().height>parseFloat(getComputedStyle(e).fontSize)*2.3).map(e=>e.textContent)"))
        pg.screenshot(path=str(OUT / "table_compare_gothic.png"))
        ctx.close()
        ctx = b.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=1); pg = ctx.new_page()
        ps = [0]*3 + [i/16 for i in range(17)] + [1]*4; fr = []
        for i, pr in enumerate(ps):
            g = 0 if pr < 1 else (0 if (i - 20) % 2 == 0 else 1)
            pg.set_content(card1(pr, g)); pg.wait_for_timeout(30); pg.screenshot(path=str(OUT / "_f.png"))
            fr.append(Image.open(OUT / "_f.png").convert("RGB").resize((600, 600), Image.LANCZOS))
        print("card1 fonts:", pg.evaluate(FONTS))
        durs = [120]*3 + [90]*17 + [350]*4
        q = [f.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in fr]
        q[0].save(OUT / "card1_dday_motion.gif", save_all=True, append_images=q[1:], duration=durs[:len(q)], loop=0, optimize=True)
        ctx.close(); b.close()

OUT_ = OUT
shoot_png()
ns["OUT"] = OUT
exec(compile("build('card3_hometown_motion.gif', m3); build('card4_pension_motion.gif', m4)", "b", "exec"), ns)
(OUT / "_f.png").unlink(missing_ok=True)
# 마지막 프레임 폰트 확인(motion)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":1080,"height":1080})
    for n, f in (("m3", ns["m3"]), ("m4", ns["m4"])):
        pg.set_content(f(1.0)); pg.wait_for_timeout(200); print(n, "fonts:", pg.evaluate(FONTS), "svg:", pg.evaluate("[...document.querySelectorAll('svg')].map(s=>s.getAttribute('font-family'))"))
    b.close()
# 합본
names = ["card1_dday_motion.gif", "card2_agencies.png", "card3_hometown_motion.gif", "card4_pension_motion.gif", "table_compare_gothic.png"]
tiles = []
for n in names:
    im = Image.open(OUT / n)
    if n.endswith(".gif"): im.seek(im.n_frames - 1)
    tiles.append(im.convert("RGB").resize((560, 560), Image.LANCZOS))
sheet = Image.new("RGB", (560*3 + 16*4, 560*2 + 16*3), (220, 220, 220))
for i, t in enumerate(tiles): sheet.paste(t, (16 + (i % 3) * 576, 16 + (i // 3) * 576))
sheet.save(OUT / "contact_sheet_v5.jpg", quality=88)
for n in names + ["contact_sheet_v5.jpg"]: print(n, (OUT / n).stat().st_size // 1024, "KB")
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    bd = uuid.uuid4().hex; fields = {"chat_id": chat, "caption": "🎬 검수 미리보기 · v5 이미지 5장 Noto Sans KR 고딕 통일(card1~4+표)"}
    if thread.isdigit(): fields["message_thread_id"] = thread
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    pth = OUT / "contact_sheet_v5.jpg"
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="{pth.name}"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + pth.read_bytes() + f"\r\n--{bd}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
    print("sent PREVIEW ok=", json.load(urllib.request.urlopen(req, timeout=120)).get("ok"))
