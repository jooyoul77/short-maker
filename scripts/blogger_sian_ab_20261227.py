"""구글 블로거 A/B 시안(시안 전용, 블로거 변경 없음). A=Vercel/Mintlify 라이트+Bento, B=Linear 다크."""
import json, sys, uuid, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
OUT = Path("D:/shorts_preview/blogger_sian_20261227_ab"); OUT.mkdir(parents=True, exist_ok=True)
CODE = "pip install reverse-api-engineer\nreverse-api-engineer record --url https://example.com\nreverse-api-engineer codegen --out collect.py\npython collect.py"
TITLE = "브라우저 작업, 한 번 녹화하면 파이썬 코드가 됩니다"
SUB = "kalil0321/reverse-api-engineer — 같은 수집 작업을 반복할 때 LLM 토큰을 아끼는 법"
WARN = "이용약관이 자동 수집을 막는 사이트에는 쓰지 마세요. 생성된 코드는 실행 전에 한 번 확인하세요."
FONT = "<link href='https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&family=JetBrains+Mono:wght@400;600&display=swap' rel=stylesheet>"
A = f"""<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">{FONT}<style>
*{{box-sizing:border-box}}body{{margin:0;background:#FAFAFA;color:#111;font-family:'Noto Sans KR',sans-serif;
background-image:linear-gradient(#E5E5E5 1px,transparent 1px),linear-gradient(90deg,#E5E5E5 1px,transparent 1px);background-size:48px 48px}}
.wrap{{max-width:880px;margin:0 auto;padding:56px 24px 64px;background:#FAFAFA;border-left:1px solid #E5E5E5;border-right:1px solid #E5E5E5}}
.pill{{display:inline-block;border:1px solid #E5E5E5;background:#fff;border-radius:99px;padding:4px 14px;font-size:13px;color:#0C8C5E;font-weight:700}}
header{{text-align:center}}h1{{font-size:44px;line-height:1.25;letter-spacing:-.04em;margin:18px 0 12px;font-weight:900;word-break:keep-all}}h1 em{{font-style:normal;color:#0C8C5E}}
.sub{{color:#666;font-size:17px;margin:0 auto 32px;max-width:560px;word-break:keep-all}}
pre{{margin:0 0 20px;background:#fff;border:1px solid #E5E5E5;border-radius:12px;padding:20px 22px;font:500 15px/1.8 'JetBrains Mono',monospace;color:#111;position:relative;overflow:auto}}
pre:before{{content:'COPY';position:absolute;right:14px;top:12px;font-size:11px;border:1px solid #E5E5E5;border-radius:6px;padding:2px 8px;color:#666;background:#FAFAFA}}
pre b{{color:#0C8C5E;font-weight:600}}
.bento{{display:grid;grid-template-columns:repeat(6,1fr);gap:16px}}.c{{background:#fff;border:1px solid #E5E5E5;border-radius:14px;padding:22px}}
.c h3{{margin:0 0 8px;font-size:13px;color:#0C8C5E;letter-spacing:.04em}}.c p{{margin:0;font-size:15px;color:#333;line-height:1.6;word-break:keep-all}}
.f{{grid-column:span 4}}.l{{grid-column:span 2}}.y{{grid-column:span 6;display:flex;gap:20px;align-items:center}}
.big{{font-size:40px;font-weight:900;letter-spacing:-.03em;color:#111}}
.yt{{flex:0 0 220px;aspect-ratio:9/16;max-height:200px;border:1px dashed #BDBDBD;border-radius:10px;display:grid;place-items:center;color:#888;font-size:13px;background:#F3F3F3;text-align:center}}
.yt i{{display:block;font-size:30px;color:#0C8C5E;font-style:normal}}
.warn{{margin-top:20px;font-size:14px;color:#8a5a00;background:#FFF8E6;border:1px solid #F0DDAA;border-radius:10px;padding:12px 16px}}
ul{{margin:0;padding-left:18px;font-size:15px;line-height:1.8;color:#333}}
</style><div class=wrap><header><span class=pill>● 1일 1툴 · 오픈소스</span><h1>브라우저 작업, 한 번 녹화하면<br><em>파이썬 코드</em>가 됩니다</h1><p class=sub>{SUB}</p></header>
<pre><b>$</b> pip install reverse-api-engineer
<b>$</b> reverse-api-engineer record --url https://example.com
<b>$</b> reverse-api-engineer codegen --out collect.py
<b>$</b> python collect.py</pre>
<div class=bento>
<div class="c f"><h3>FEATURES</h3><ul><li>브라우저 작업을 녹화해 재사용 코드로 변환</li><li>같은 일을 반복해도 LLM 호출 없이 실행</li><li>반복 수집의 토큰 비용 절약</li></ul></div>
<div class="c l"><h3>LICENSE</h3><div class=big>MIT</div><p>사용 범위가 넓은 편</p></div>
<div class="c y"><div class=yt><div><i>▶</i>유튜브 쇼츠 썸네일<br>infra-tech-kr</div></div><div><h3>SHORTS · 60초</h3><p>실행 장면은 infra-tech-kr 기술노트 유튜브에서 확인하세요.</p></div></div></div>
<div class=warn>⚠ {WARN}</div></div></html>"""
B = f"""<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">{FONT}<style>
*{{box-sizing:border-box}}body{{margin:0;background:#08090A;color:#EDEDF0;font-family:'Noto Sans KR',sans-serif;
background-image:radial-gradient(600px 300px at 20% -5%,rgba(139,92,246,.22),transparent),radial-gradient(500px 260px at 95% 8%,rgba(34,211,238,.12),transparent)}}
.wrap{{max-width:880px;margin:0 auto;padding:56px 24px 64px}}
.pill{{display:inline-block;border:1px solid rgba(255,255,255,.1);background:rgba(255,255,255,.03);border-radius:99px;padding:4px 14px;font-size:13px;color:#A78BFA;font-weight:700}}
h1{{font-size:42px;line-height:1.25;letter-spacing:-.04em;margin:18px 0 12px;font-weight:900;word-break:keep-all}}h1 em{{font-style:normal;background:linear-gradient(90deg,#A78BFA,#22D3EE);-webkit-background-clip:text;color:transparent}}
.sub{{color:#8A8F98;font-size:17px;margin:0 0 30px;max-width:600px;word-break:keep-all}}
pre{{margin:0 0 20px;background:#0F1011;border:1px solid rgba(255,255,255,.08);border-radius:12px;padding:20px 22px;font:500 15px/1.8 'JetBrains Mono',monospace;color:#D0D6E0;overflow:auto}}
pre b{{color:#22D3EE;font-weight:600}}
.card{{background:#0F1011;border:1px solid rgba(255,255,255,.08);border-radius:14px;padding:22px}}.card h3{{margin:0 0 10px;font-size:13px;color:#A78BFA;letter-spacing:.06em}}
.grid{{display:grid;grid-template-columns:2fr 1fr;gap:16px;margin-bottom:16px}}ul{{margin:0;padding-left:18px;font-size:15px;line-height:1.8;color:#B4BAC4}}
.big{{font-size:38px;font-weight:900;color:#EDEDF0}}.card p{{margin:6px 0 0;color:#8A8F98;font-size:14px}}
.tl{{position:relative;margin:0;padding:0 0 0 26px;list-style:none}}.tl:before{{content:'';position:absolute;left:7px;top:6px;bottom:6px;width:1px;background:linear-gradient(#A78BFA,#22D3EE)}}
.tl li{{position:relative;padding:0 0 14px;font-size:15px;color:#B4BAC4}}.tl li:before{{content:'';position:absolute;left:-23px;top:6px;width:9px;height:9px;border-radius:50%;background:#08090A;border:2px solid #A78BFA}}
.tl li:last-child{{padding-bottom:0}}.tl li:last-child:before{{border-color:#22D3EE}}.tl b{{color:#EDEDF0}}
.yt{{display:flex;gap:18px;align-items:center}}.th{{flex:0 0 112px;aspect-ratio:9/16;border:1px dashed rgba(255,255,255,.2);border-radius:10px;display:grid;place-items:center;text-align:center;color:#6B7079;font-size:12px;background:rgba(255,255,255,.02)}}
.th i{{display:block;font-size:26px;color:#22D3EE;font-style:normal}}
.warn{{margin-top:16px;font-size:14px;color:#FBBF77;border:1px solid rgba(251,191,119,.25);background:rgba(251,191,119,.06);border-radius:10px;padding:12px 16px}}
</style><div class=wrap><span class=pill>● 1일 1툴 · 오픈소스</span><h1>브라우저 작업, 한 번 녹화하면<br><em>파이썬 코드</em>가 됩니다</h1><p class=sub>{SUB}</p>
<pre><b>$</b> pip install reverse-api-engineer
<b>$</b> reverse-api-engineer record --url https://example.com
<b>$</b> reverse-api-engineer codegen --out collect.py
<b>$</b> python collect.py</pre>
<div class=grid><div class=card><h3>INSTALL → RUN</h3><ul class=tl><li><b>01 설치</b> pip 한 줄</li><li><b>02 녹화</b> 브라우저 작업을 한 번 수행</li><li><b>03 변환</b> 재사용 파이썬 수집 코드 생성</li><li><b>04 반복</b> LLM 없이 실행 → 토큰 절약</li></ul></div>
<div class=card><h3>LICENSE</h3><div class=big>MIT</div><p>사용 범위가 넓은 편</p></div></div>
<div class="card yt"><div class=th><div><i>▶</i>쇼츠<br>썸네일</div></div><div><h3>SHORTS · 60초</h3><ul style="padding:0;list-style:none"><li>실행 장면은 infra-tech-kr 기술노트 유튜브에서 확인하세요.</li></ul></div></div>
<div class=warn>⚠ {WARN}</div></div></html>"""
(OUT/"a_vercel_mintlify.html").write_text(A, encoding="utf-8"); (OUT/"b_linear_dark.html").write_text(B, encoding="utf-8")
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={"width":960,"height":900})
    for h, png in [("a_vercel_mintlify.html","a_preview.png"),("b_linear_dark.html","b_preview.png")]:
        pg.goto((OUT/h).as_uri()); pg.wait_for_timeout(1500); pg.screenshot(path=str(OUT/png), full_page=True)
    br.close()
a, b = Image.open(OUT/"a_preview.png").convert("RGB"), Image.open(OUT/"b_preview.png").convert("RGB")
H = max(a.height, b.height); W = a.width + b.width + 30
im = Image.new("RGB", (W, H), "#888"); im.paste(a, (0, 0)); im.paste(b, (a.width+30, 0))
im.thumbnail((2000, 2000)); im.save(OUT/"compare_ab.jpg", quality=88)
print("built", OUT, im.size)
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT/"tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW","")).strip()
    bd = uuid.uuid4().hex; f = {"chat_id": chat, "caption": "🎬 검수 미리보기 · 블로거 A/B 시안 (왼쪽 A 라이트 Vercel/Mintlify · 오른쪽 B 다크 Linear) — 실제 블로거 미변경"}
    if thread.isdigit(): f["message_thread_id"] = thread
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k,v in f.items())
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="compare_ab.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode()+(OUT/"compare_ab.jpg").read_bytes()+f"\r\n--{bd}--\r\n".encode()
    r = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
    print("sent", json.load(urllib.request.urlopen(r, timeout=120)).get("ok"), "thread", thread or "-")
