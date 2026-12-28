"""가습기 v6: 쿠팡 공식 갤러리 컷 + 후기 1:1 매칭 단일 HTML (AI 이미지 0장)."""
import base64, io, glob, sys
from PIL import Image

SRC = "docs/blog_drafts/assets/coupang_9738488080"
OUTS = ["D:/shorts_preview/20261228_humidifier_v6_official.html",
        "docs/blog_drafts/20261228_humidifier_v6_official.html"]

def b64(path):
    im = Image.open(path).convert("RGB")
    if im.width > 800:
        im = im.resize((800, 800))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

IMG = {i: b64(f"{SRC}/{i:02d}.jpg") for i in range(1, 11)}
OWN, TRIAL = "내돈내산", "체험단"

def tag(kind, n):
    return f'<span class="tag {"own" if kind==OWN else "trial"}">{kind} · 후기 #{n}</span>'

def card(img_ids, title, cap, quotes):
    imgs = "".join(f'<img src="{IMG[i]}" alt="쿠팡 공식 컷 {i:02d}">' for i in img_ids)
    qs = "".join(f'<blockquote>{tag(k,n)}<p>{t}</p></blockquote>' for k, n, t in quotes)
    return f'''<section class="card"><div class="imgs n{len(img_ids)}">{imgs}</div>
<div class="body"><h2>{title}</h2><p class="cap">{cap}</p>{qs}</div></section>'''

cards = [
 card([1, 10], "본체 · 4L 물통",
      "공식 컷 01·10 — 화이트 단색, 앞면 다이얼 하나.",
      [(OWN, 1, "4L라 물을 자주 보충하지 않아도 되는 점이 편했다고 적었어요."),
       (OWN, 2, "한 번 가득 채우면 밤새 물을 더 넣을 일이 없었다고 해요."),
       (TRIAL, 4, "4L 용량이 침실·원룸에 넉넉해 보인다고 했어요.")]),
 card([2, 8], "침실·거실에 두면",
      "공식 컷 02·08 — 바닥·테이블 위 연출 컷.",
      [(OWN, 1, "소리가 거슬리지 않아 밤에도 부담이 적었다고 해요. 완전 무음은 아니라고 덧붙였어요."),
       (OWN, 2, "예민한 편인데도 안방에서 모터 소리가 거의 안 느껴졌다고 적었어요.")]),
 card([4, 5, 7], "거실·라이프스타일 컷",
      "공식 컷 04·05·07 — 소파·테이블 옆 연출. 사진 속 인물은 상품 연출 이미지예요.",
      [(OWN, 1, "물통이 커서 거실처럼 여럿이 쓰는 공간에서 몇 시간 켜 두기 좋다고 했어요.")]),
 card([6], "아이 방 · 복합식",
      "공식 컷 06. 후기 내용은 사진 속 장면이 아니라 후기 작성자의 사용 경험이에요.",
      [(OWN, 3, "코가 건조해 코피가 잦은 아이 때문에 초음파식·가열식을 써 본 뒤 복합식으로 정착했다고 해요. 습기가 뜨겁지 않아 화상 걱정이 덜했다고 적었어요.")]),
 card([3, 9], "윗면 급수 · 통세척 · 미니 세척솔",
      "공식 컷 03(윗면)·09(분리한 모습).",
      [(OWN, 1, "물통 안쪽을 직접 닦을 수 있어 매일 쓰기 부담이 적고, 작은 솔로 틈을 닦는다고 했어요."),
       (OWN, 2, "통세척이 되고 미니 세척솔이 세트로 들어 있어 좁은 틈 관리가 쉽다고 했어요."),
       (TRIAL, 5, "뚜껑을 열지 않고 컵으로 바로 물을 보충하거나, 물통째 들고 가 비우고 채울 수 있다고 적었어요.")]),
]

lamp = f'''<section class="card lamp"><div class="body"><h2>표시등 · 무드등 읽는 법</h2>
<p class="cap">공식 컷 10의 다이얼 아래 표시등 기준. 아래 내용은 체험단 후기 #5 한 건의 설명이에요.</p>
<div class="grid">
<div class="chip"><i style="background:#3b82f6"></i><b>파랑</b><span>초음파 기능</span></div>
<div class="chip"><i style="background:#ef4444"></i><b>빨강</b><span>복합식 기능</span></div>
<div class="chip"><i style="background:#ef4444;animation:bl 1s infinite"></i><b>빨강 깜빡임</b><span>물 부족</span></div></div>
<div class="steps"><div><em>1번 누르면</em>색이 자동으로 변해요</div><div><em>2번 누르면</em>원하는 색에서 멈춰요</div><div><em>3번 누르면</em>무드등이 꺼져요</div></div>
<blockquote>{tag(TRIAL,5)}<p>조명을 좋아해서 날마다 다른 색으로 켜 두고, 불편하면 꺼 두면 된다고 적었어요.</p></blockquote>
</div></section>'''

html = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>한경희 복합식 가습기 4L — 공식 컷 + 후기 v6</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6efe3;color:#3a3128;font:16px/1.7 "Pretendard","Malgun Gothic",sans-serif}}
.wrap{{max-width:760px;margin:0 auto;padding:40px 20px 60px}}
header h1{{font:700 28px/1.35 "Noto Serif KR",serif;margin:0 0 8px}}header p{{margin:0;color:#7a6c5a}}
.legend{{display:flex;gap:10px;margin:18px 0 28px;flex-wrap:wrap;font-size:14px}}
.card{{background:#fffaf1;border-radius:22px;overflow:hidden;margin:0 0 26px;box-shadow:0 2px 14px rgba(90,70,40,.08)}}
.imgs{{display:grid;gap:6px;padding:6px;background:#efe5d3}}.imgs.n1{{grid-template-columns:1fr}}.imgs.n2{{grid-template-columns:1fr 1fr}}.imgs.n3{{grid-template-columns:repeat(3,1fr)}}
.imgs img{{width:100%;aspect-ratio:1;object-fit:cover;border-radius:16px;display:block}}.imgs.n1 img{{max-height:520px;object-fit:contain;background:#fff}}
.body{{padding:22px 24px 24px}}h2{{margin:0 0 4px;font-size:20px}}.cap{{margin:0 0 14px;color:#8a7a66;font-size:14px}}
blockquote{{margin:10px 0 0;padding:12px 14px;background:#f6efe3;border-radius:14px}}blockquote p{{margin:6px 0 0}}
.tag{{display:inline-block;font-size:12px;font-weight:700;padding:2px 10px;border-radius:99px;color:#fff}}.own{{background:#5b7f4f}}.trial{{background:#c07a2c}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:8px 0 14px}}.chip{{background:#f6efe3;border-radius:14px;padding:14px;text-align:center;display:flex;flex-direction:column;gap:4px;align-items:center}}
.chip i{{width:18px;height:18px;border-radius:50%;display:block}}.chip span{{font-size:13px;color:#7a6c5a}}
.steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;font-size:14px}}.steps div{{background:#f6efe3;border-radius:14px;padding:12px}}.steps em{{display:block;font-style:normal;font-weight:700;color:#c07a2c}}
@keyframes bl{{50%{{opacity:.15}}}}
footer{{font-size:13px;color:#8a7a66;margin-top:10px}}
</style><div class="wrap">
<header><h1>한경희 복합식 가습기 4L<br>공식 컷과 실제 후기를 나란히</h1><p>쿠팡 상품 9738488080 공식 갤러리 10컷 · 후기 5건 재서술 · AI 생성 이미지 0장</p></header>
<div class="legend">{tag(OWN,"1·2·3")} 체험단 표기 없는 후기 3건 &nbsp; {tag(TRIAL,"4·5")} 쿠팡체험단(무료 제공) 후기 2건</div>
{"".join(cards)}{lamp}
<footer>후기는 원문 복사 없이 요약·재서술했고, 수치·순위·최상급 표현은 쓰지 않았어요. 이미지는 쿠팡 상품 페이지의 공식 갤러리 컷입니다.</footer>
</div></html>'''

for o in OUTS:
    open(o, "w", encoding="utf-8", newline="\n").write(html)
    print(o, len(html)//1024, "KB")
