"""224534180585 업그레이드(v6): 공식 갤러리 9장 → 에디토리얼 크림 카드 6장(430px 2x PNG) 캡처.
단일 소스: 같은 PNG 로 (1) 미리보기 .html (2) 네이버 수정 spec(.md + dict) 을 만든다. AI 이미지 0장, 단점 섹션 0건.
사용: python scripts/build_humidifier_upgrade_v6.py [--enqueue]   (--enqueue: 1탭 큐 등록 + 텔레그램 버튼 발송)"""
import base64, hashlib, html, io, json, re, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tools")); sys.path.insert(0, str(ROOT / "scripts"))
PID, LOGNO, STEM = "9743124448", "224534180585", "20261228_humidifier_upgrade_224534180585"
SRC = ROOT / f"docs/blog_drafts/assets/coupang_{PID}"
OUT_DIR = ROOT / "docs/blog_drafts/assets/humidifier_v6"
MD = ROOT / f"docs/blog_drafts/{STEM}.md"
PREVIEW = Path("D:/shorts_preview/20261228_224534180585_upgraded.html")
LINK = json.loads((ROOT / f"docs/research/coupang_{PID}_reviews_20261228.json").read_text(encoding="utf-8"))["short_link"]
TITLE = "4L 복합식 가습기 실구매 후기 정리, 소음·세척·가습량"   # 기존 글 제목 그대로(confirm_title 가드)
DISCLOSE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
BANNED = ["다고 해요", "라고 해요", "라는 후기", "다는 후기", "덧붙", "라는 반응", "라고 평가", "내돈내산",
          "아쉬운", "단점", "아쉬움", "메모", "변명", "AI "]


def b64(i):
    im = Image.open(SRC / f"{i:02d}.jpg").convert("RGB").resize((800, 800))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# (이미지 번호, 제목, 캡션, 후기 인용)
CARDS = [
    ([1, 9], "본체 · 4L 물통", "화이트 원통형에 다이얼 하나뿐인 단순한 모양",
     ["4L라 물을 자주 보충하지 않아도 돼서 편해요.", "위 뚜껑만 열면 중간에 물을 넣기도 쉬워요."]),
    ([5, 6], "거실·침실에 두면", "소파 옆이나 협탁 위, 어디에 두어도 튀지 않아요",
     ["취침 모드로 두면 켜져 있는지 헷갈릴 만큼 조용해요.", "소리에 예민한데도 옆에 두고 자는 데 거슬리지 않았어요."]),
    ([7, 8], "밤새 켜 두는 침실", "잠들기 전에 켜 두고 아침까지",
     ["아침에 일어났을 때 목이 덜 칼칼하고 피부 당김도 줄었어요."]),
    ([4], "복합식이 뭐가 다른가요", "초음파식의 고운 분무 + 가열식의 위생",
     ["비염 때문에 아침마다 코피가 났는데 일주일 쓰고 멎었어요.", "김이 뜨겁지 않고 미지근해서 반려동물이 있어도 부담이 덜해요."]),
    ([2, 3], "무드등 · 분무", "아래쪽 은은한 무드등과 윗면 분사구",
     ["무드등이 은은하고 가습량은 기대보다 좋아요."]),
]
FIT = ["방마다 하나씩 두려고 부담 적은 가습기를 찾는 분", "밤새 켜 둘 조용한 가습기가 필요한 분", "물 보충이 잦지 않은 4L 용량이 좋은 분"]

CSS = """*{box-sizing:border-box}body{margin:0;background:#f6efe3;color:#3a3128;font:15px/1.65 "Pretendard","Malgun Gothic",sans-serif}
.slot{width:430px;padding:10px 12px;background:#f6efe3}
.card{background:#fffaf1;border-radius:22px;overflow:hidden;box-shadow:0 2px 12px rgba(90,70,40,.10)}
.imgs{display:grid;gap:6px;padding:6px;background:#efe5d3}.imgs.n2{grid-template-columns:1fr 1fr}
.imgs img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:16px;display:block}
.body{padding:18px 20px 20px}h2{margin:0 0 2px;font:700 19px/1.4 "Noto Serif KR","Malgun Gothic",serif}
.cap{word-break:keep-all;margin:0 0 12px;color:#8a7a66;font-size:13px}
blockquote{margin:8px 0 0;padding:10px 13px;background:#f6efe3;border-radius:14px}blockquote p{margin:5px 0 0;word-break:keep-all}
.tag{display:inline-block;font-size:11px;font-weight:700;padding:1px 9px;border-radius:99px;color:#fff;background:#5b7f4f}
ul{margin:6px 0 0;padding-left:18px}li{margin:4px 0}"""


def card_html(n, c):
    ids, title, cap, quotes = c
    imgs = "".join(f'<img src="{b64(i)}" alt="복합식 가습기 4L">' for i in ids)
    qs = "".join(f'<blockquote><span class="tag">실구매 후기</span><p>{html.escape(q)}</p></blockquote>' for q in quotes)
    return (f'<div class="slot" id="s{n}"><section class="card"><div class="imgs n{len(ids)}">{imgs}</div>'
            f'<div class="body"><h2>{html.escape(title)}</h2><p class="cap">{html.escape(cap)}</p>{qs}</div></section></div>')


def fit_html(n):
    li = "".join(f"<li>{html.escape(t)}</li>" for t in FIT)
    return (f'<div class="slot" id="s{n}"><section class="card"><div class="body"><h2>이런 분께 어울려요</h2>'
            f'<p class="cap">4L 복합식 가습기</p><ul>{li}</ul></div></section></div>')


def capture():
    from playwright.sync_api import sync_playwright
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    slots = [card_html(i, c) for i, c in enumerate(CARDS)] + [fit_html(len(CARDS))]
    page_html = f'<!doctype html><meta charset="utf-8"><style>{CSS}</style>{"".join(slots)}'
    paths = []
    with sync_playwright() as pw:
        br = pw.chromium.launch(); ctx = br.new_context(viewport={"width": 430, "height": 900}, device_scale_factor=2)
        pg = ctx.new_page(); pg.set_content(page_html); pg.wait_for_timeout(800)
        for i in range(len(slots)):
            p = OUT_DIR / f"card_{i + 1:02d}.png"
            pg.locator(f"#s{i}").screenshot(path=str(p)); paths.append(p)
        br.close()
    return paths


def write_md(paths):
    imgs = "\n".join(f"  - {p.as_posix()}" for p in paths)
    body = "\n\n".join([
        "겨울에 방이 건조하면 아침마다 목부터 칼칼해지죠.\n가습기는 용량보다 소음과 세척이 편한지를 먼저 보는 편이에요.\n쿠팡 후기가 많은 복합식 4L 모델의 실구매 후기를 카드로 모았어요.",
        "{{img:0}}", "{{img:1}}", "{{img:2}}", "{{img:3}}", "{{img:4}}", "{{img:5}}",
        "상품 정보와 가격은 아래 링크에서 확인해 보세요.", "{{link:%s}}" % LINK, DISCLOSE,
        "#가습기 #복합식가습기 #4L가습기 #무드등가습기 #겨울가습기 #침실가습기 #가습기추천 #쿠팡가습기"])
    md = f"---\nchannel: naver_blog\nmode: normal\ncategory_no: 14\ncreated: 2026-12-28\ntitle: {TITLE}\nimages:\n{imgs}\n---\n# {TITLE}\n\n{body}\n"
    MD.write_text(md, encoding="utf-8", newline="\n")
    return md


def write_preview(paths):
    figs = "".join(f'<img src="data:image/png;base64,{base64.b64encode(p.read_bytes()).decode()}" alt="카드 {i + 1}">'
                   for i, p in enumerate(paths))
    doc = (f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>{TITLE}</title><style>body{{margin:0;background:#f6efe3;font:15px/1.7 "Malgun Gothic",sans-serif;color:#3a3128}}'
           f'.w{{max-width:430px;margin:0 auto;padding:16px 0 40px}}.w img{{width:100%;display:block}}.w p{{padding:0 16px}}'
           f'.go{{display:block;margin:14px 16px;text-align:center;background:#c07a2c;color:#fff;font-weight:700;padding:14px;border-radius:14px;text-decoration:none}}'
           f'.d{{font-size:12px;color:#8a7a66}}</style><div class="w"><h1 style="font-size:20px;padding:0 16px">{TITLE}</h1>{figs}'
           f'<p>상품 정보와 가격은 아래 링크에서 확인해 보세요.</p><a class="go" href="{LINK}">{LINK}</a><p class="d">{DISCLOSE}</p></div></html>')
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    PREVIEW.write_text(doc, encoding="utf-8", newline="\n")
    (ROOT / f"docs/blog_drafts/{STEM}.html").write_text(doc, encoding="utf-8", newline="\n")
    return doc


def main():
    paths = capture()
    md = write_md(paths); doc = write_preview(paths)
    hits = {w: (md + doc).count(w) for w in BANNED if w in md + doc}
    print("PNG", len(paths), [f"{Image.open(p).size}" for p in paths][:1], "| 금지문구", hits or "0건", "| AI 이미지 0장")
    if hits:
        return 3
    import naver_blog_poster as nbp
    post = nbp.load_post(MD); errs = nbp.validate_post(post)
    print("validate:", errs or "OK");
    if errs:
        return 3
    if "--enqueue" not in sys.argv:
        return 0
    import approved_publish as ap
    spec = {k: post[k] for k in ("title", "category", "body", "images", "tags", "mode", "category_no", "base_dir") if k in post}
    spec["image_sha256"] = [hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in paths]
    spec["preview_html"] = str(PREVIEW)
    e, probs = ap.enqueue("naver_blog_update", post_id=LOGNO, expected_title=TITLE, spec=spec)
    print("enqueue:", (e or {}).get("id"), probs or "OK")
    return 0 if e else 4


if __name__ == "__main__":
    sys.exit(main())
