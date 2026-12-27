import json, sys, uuid, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
OUT = Path(r"D:\shorts_preview\blogger_meta_3tokens_20261227")

# 측정값(tokens.json) 기반. accent 는 CSS 토큰이 아니라 로고·버튼색이라 공개 알려진 값을 보강(Mintlify #18E299, Raycast #FF6363, Vercel 실측 링크색)
T = {
 "t1_mintlify": dict(bg="#ffffff", fg="#05070d", sub="rgba(5,7,13,.6)", line="rgba(5,7,13,.07)", card="#ffffff", accent="#18e299", btn_bg="#05070d", btn_fg="#fff",
                     radius="4px", h1="50px", h1w=400, h1ls="-2px", h1lh="52px", ff="'Georgia','Noto Serif KR',serif", bf="Inter,'Noto Sans KR',sans-serif", pad="14px", p="18px"),
 "t2_vercel": dict(bg="#fafafa", fg="#171717", sub="#666", line="#ebebeb", card="#ffffff", accent="#0072f5", btn_bg="#171717", btn_fg="#fff",
                   radius="6px", h1="64px", h1w=400, h1ls="-3.84px", h1lh="64px", ff="Inter,'Noto Sans KR',sans-serif", bf="Inter,'Noto Sans KR',sans-serif", pad="12px", p="16px"),
 "t3_raycast": dict(bg="#07080a", fg="#ffffff", sub="rgba(255,255,255,.62)", line="rgba(255,255,255,.06)", card="rgba(255,255,255,.03)", accent="#ff6363", btn_bg="#e6e6e6", btn_fg="#2f3031",
                    radius="20px", h1="64px", h1w=600, h1ls="-1.28px", h1lh="64px", ff="Inter,'Noto Sans KR',sans-serif", bf="Inter,'Noto Sans KR',sans-serif", pad="8px 12px", p="18px"),
}
LABEL = {"t1_mintlify": "Mintlify 토큰 · 흰 배경+세리프 헤드라인, radius 4, 헤어라인 7%", "t2_vercel": "Vercel 토큰 · #fafafa+Geist계, radius 6, #ebebeb 선, 64px 타이트",
         "t3_raycast": "Raycast 토큰 · #07080a 다크, radius 20 카드, 6% 흰 테두리, 600 웨이트"}
TPL = """<!doctype html><html lang=ko><meta charset=utf-8><style>
*{box-sizing:border-box;margin:0}body{width:1100px;background:%(bg)s;color:%(fg)s;font-family:%(bf)s;padding:56px 64px;min-height:1200px}
.nav{display:flex;justify-content:space-between;font-size:14px;color:%(sub)s;padding-bottom:20px;border-bottom:1px solid %(line)s}
.nav b{color:%(fg)s}.tag{margin-top:56px;display:inline-block;font-size:13px;color:%(accent)s;border:1px solid %(line)s;border-radius:%(radius)s;padding:4px 10px}
h1{font-family:%(ff)s;font-size:%(h1)s;font-weight:%(h1w)s;letter-spacing:%(h1ls)s;line-height:%(h1lh)s;margin:22px 0 20px;word-break:keep-all}
.lead{font-size:%(p)s;line-height:1.6;color:%(sub)s;max-width:760px;word-break:keep-all}
.row{display:flex;gap:12px;margin-top:28px}.btn{background:%(btn_bg)s;color:%(btn_fg)s;font-size:14px;font-weight:500;padding:%(pad)s 18px;border-radius:%(radius)s}
.btn.o{background:transparent;color:%(fg)s;border:1px solid %(line)s}
.code{margin-top:40px;background:%(card)s;border:1px solid %(line)s;border-radius:%(radius)s;padding:22px 24px;font:15px/1.7 Consolas,monospace}
.code i{color:%(accent)s;font-style:normal}.code span{color:%(sub)s}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
.card{background:%(card)s;border:1px solid %(line)s;border-radius:%(radius)s;padding:22px}
.card small{color:%(sub)s;font-size:13px}.card h3{font-size:20px;font-weight:600;margin-top:8px;letter-spacing:-.3px}
.thumb{aspect-ratio:9/16;height:300px;border:1px dashed %(line)s;border-radius:%(radius)s;display:flex;align-items:center;justify-content:center;color:%(sub)s;font-size:13px;text-align:center;margin-top:12px}
.foot{margin-top:28px;font-size:13px;color:%(sub)s;display:flex;gap:16px}
</style><body>
<div class=nav><b>reverse-api-engineer 노트</b><span>소개 · 사용법 · 라이선스</span></div>
<span class=tag>오픈소스 · MIT</span>
<h1>브라우저 요청을 API 코드로 바꿔주는 도구</h1>
<p class=lead>kalil0321/reverse-api-engineer 는 사이트에서 오가는 네트워크 요청을 캡처해 재사용 가능한 API 클라이언트로 정리해 줍니다. 직접 써 보고 느낀 점을 짧게 적었습니다.</p>
<div class=row><span class=btn>GitHub 에서 보기</span><span class=btn class=o style="background:transparent;color:%(fg)s;border:1px solid %(line)s">영상으로 보기</span></div>
<div class=code><span># 명령어 자리 (실제 명령은 확인 후 기입)</span><br><i>$</i> reverse-api-engineer <span>&lt;명령어&gt;</span> <span>&lt;옵션&gt;</span></div>
<div class=grid>
<div class=card><small>라이선스</small><h3>MIT</h3><small>상업적 사용 가능 · 고지만 유지</small></div>
<div class=card><small>유튜브 쇼츠</small><div class=thumb>쇼츠 썸네일 자리<br>9:16</div></div></div>
<div class=foot><span>설명란·고정댓글에 주소</span><span>%(label)s</span></div>
</body></html>"""
for k, v in T.items():
    (OUT / f"{k}.html").write_text(TPL % {**v, "label": LABEL[k]}, encoding="utf-8")
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for k in T:
        pg = b.new_page(viewport={"width": 1100, "height": 1000})
        pg.goto((OUT / f"{k}.html").as_uri()); pg.wait_for_timeout(400)
        pg.screenshot(path=str(OUT / f"{k}.png"), full_page=True)
    b.close()
ims = [Image.open(OUT / f"{k}.png").convert("RGB") for k in T]
H = max(i.height for i in ims); W = sum(i.width for i in ims) + 30 * 2
im = Image.new("RGB", (W, H), "#888"); x = 0
for i in ims: im.paste(i, (x, 0)); x += i.width + 30
im.thumbnail((2400, 2400)); im.save(OUT / "compare_3real_tokens.jpg", quality=88)
print("built", im.size)
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds(); thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    bd = uuid.uuid4().hex; f = {"chat_id": chat, "caption": "🎬 검수 미리보기 · 실측 CSS 토큰 3종 (왼쪽 Mintlify · 가운데 Vercel · 오른쪽 Raycast) — 로고·문구 복제 없음, 실제 블로거 미변경"}
    if thread.isdigit(): f["message_thread_id"] = thread
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{a}"\r\n\r\n{c}\r\n'.encode() for a, c in f.items())
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="compare_3real_tokens.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + (OUT / "compare_3real_tokens.jpg").read_bytes() + f"\r\n--{bd}--\r\n".encode()
    r = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
    print("sent", json.load(urllib.request.urlopen(r, timeout=120)).get("ok"), "thread", thread or "-")
