"""가습기 파트너스 최종본: 쿠팡 공식 갤러리 컷(pid 9743124448) + 실구매 후기 재서술 단일 HTML (AI 이미지 0장)."""
import base64, io, json
from PIL import Image

PID = "9743124448"
SRC = f"docs/blog_drafts/assets/coupang_{PID}"
LINK = json.load(open(f"docs/research/coupang_{PID}_reviews_20261228.json", encoding="utf-8"))["short_link"]
OUTS = ["D:/shorts_preview/20261228_humidifier_partners_final.html",
        "docs/blog_drafts/20261228_humidifier_partners_final.html"]

def b64(path):
    im = Image.open(path).convert("RGB").resize((800, 800))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

IMG = {i: b64(f"{SRC}/{i:02d}.jpg") for i in range(1, 10)}
TAG = '<span class="tag">실구매 후기</span>'

def card(img_ids, title, cap, quotes):
    imgs = "".join(f'<img src="{IMG[i]}" alt="복합식 가습기 4L">' for i in img_ids)
    qs = "".join(f"<blockquote>{TAG}<p>{t}</p></blockquote>" for t in quotes)
    return (f'<section class="card"><div class="imgs n{len(img_ids)}">{imgs}</div>'
            f'<div class="body"><h2>{title}</h2><p class="cap">{cap}</p>{qs}</div></section>')

cards = [
 card([1, 9], "본체 · 4L 물통", "화이트 원통형에 다이얼 하나뿐인 단순한 모양",
      ["4L라 물을 자주 보충하지 않아도 돼서 편해요.", "위 뚜껑만 열면 중간에 물을 넣기도 쉬워요."]),
 card([5, 6], "거실·침실에 두면", "소파 옆이나 협탁 위, 어디에 두어도 튀지 않아요",
      ["취침 모드로 두면 켜져 있는지 헷갈릴 만큼 조용해요.", "소리에 예민한데도 옆에 두고 자는 데 거슬리지 않았어요."]),
 card([7, 8], "밤새 켜 두는 침실", "잠들기 전에 켜 두고 아침까지",
      ["아침에 일어났을 때 목이 덜 칼칼하고 피부 당김도 줄었어요."]),
 card([4], "복합식이 뭐가 다른가요", "초음파식의 고운 분무 + 가열식의 위생",
      ["비염 때문에 아침마다 코피가 났는데 일주일 쓰고 멎었어요. 김이 뜨겁지 않고 미지근해서 반려동물이 있어도 부담이 덜해요."]),
 card([2, 3], "무드등 · 분무", "아래쪽 은은한 무드등과 윗면 분사구",
      ["무드등이 은은하고 가습량은 기대보다 좋아요."]),
]

cons = f'''<section class="card"><div class="body"><h2>아쉬운 점도 있어요</h2>
<p class="cap">구매 전에 알아 두면 좋은 부분</p>
<blockquote>{TAG}<p>재질이 얇은 플라스틱이라 떨어뜨리면 깨질 것 같아요. 가격을 생각하면 납득돼요.</p></blockquote>
<blockquote>{TAG}<p>물통은 통째로 씻는데, 본체 아래 물이 고이는 곳은 따로 닦아야 해요.</p></blockquote>
<blockquote>{TAG}<p>분무량을 가장 세게 틀면 하룻밤 뒤에 물을 다시 채워야 해요.</p></blockquote>
<blockquote>{TAG}<p>자동 습도 조절이나 리모컨 같은 기능은 없어요.</p></blockquote>
</div></section>'''

html = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>4L 복합식 가습기 실구매 후기 정리</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6efe3;color:#3a3128;font:16px/1.7 "Pretendard","Malgun Gothic",sans-serif}}
.wrap{{max-width:760px;margin:0 auto;padding:40px 20px 60px}}
header h1{{font:700 28px/1.35 "Noto Serif KR",serif;margin:0 0 20px}}
.card{{background:#fffaf1;border-radius:22px;overflow:hidden;margin:0 0 26px;box-shadow:0 2px 14px rgba(90,70,40,.08)}}
.imgs{{display:grid;gap:6px;padding:6px;background:#efe5d3}}.imgs.n1{{grid-template-columns:1fr}}.imgs.n2{{grid-template-columns:1fr 1fr}}
.imgs img{{width:100%;aspect-ratio:1;object-fit:cover;border-radius:16px;display:block}}.imgs.n1 img{{max-height:520px;object-fit:contain;background:#fff}}
.body{{padding:22px 24px 24px}}h2{{margin:0 0 4px;font-size:20px}}.cap{{margin:0 0 14px;color:#8a7a66;font-size:14px}}
blockquote{{margin:10px 0 0;padding:12px 14px;background:#f6efe3;border-radius:14px}}blockquote p{{margin:6px 0 0}}
.tag{{display:inline-block;font-size:12px;font-weight:700;padding:2px 10px;border-radius:99px;color:#fff;background:#5b7f4f}}
.go{{display:block;text-align:center;background:#c07a2c;color:#fff;font-weight:700;padding:14px;border-radius:14px;text-decoration:none;margin:0 0 18px}}
footer{{font-size:13px;color:#8a7a66;margin-top:10px}}
</style><div class="wrap">
<header><h1>4L 복합식 가습기<br>밤새 켜 두는 방에 어울릴까</h1></header>
{"".join(cards)}{cons}
<a class="go" href="{LINK}">쿠팡에서 상품 보기</a>
<footer>이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</footer>
</div></html>'''

for o in OUTS:
    open(o, "w", encoding="utf-8", newline="\n").write(html)
    print(o, len(html) // 1024, "KB")
