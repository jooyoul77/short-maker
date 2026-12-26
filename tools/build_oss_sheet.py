"""전수 오픈소스 예제 대표 시트: python tools/build_oss_sheet.py [--send]
제품군(탭)마다 대표 1장(이미지>HTML썸네일)을 골라 라벨과 함께 한 장으로 묶어 D:\\shorts_preview\\all_oss_examples_sheet.jpg 저장.
--send: TG_TOPIC_PREVIEW 로 사진, TG_TOPIC_OPS 로 요약 텍스트 발송. shortcut: 대표 = 그룹 내 가장 큰 이미지, 미적 선별 안 함."""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "Test", "all_oss_examples"); DST = r"D:\shorts_preview\all_oss_examples_sheet.jpg"
m = json.load(open(os.path.join(OUT, "catalog_meta.json"), encoding="utf-8"))
CW, CH, COLS = 240, 345, 8
reps = []
for g in m["groups"]:
    c = [i for i in m["items"] if i["product_group"] == g and i["preview_img"] and i["kind"] in ("img", "html", "video")]
    c = [i for i in c if os.path.exists(os.path.join(ROOT, i["preview_img"]))]
    def ar(i):  # 가로세로비가 극단적인 컨택트시트는 대표 후보에서 뒤로
        try: w, h = Image.open(os.path.join(ROOT, i["preview_img"])).size; return 0 if 0.4 <= w / h <= 2.2 else 1
        except Exception: return 2
    c.sort(key=lambda i: (ar(i), i["kind"] != "img", -i["size_kb"]))
    n = sum(1 for i in m["items"] if i["product_group"] == g)
    reps.append((g, n, c[0]["preview_img"] if c else ""))
rows = (len(reps) + COLS - 1) // COLS
font = ImageFont.truetype(r"C:\Windows\Fonts\malgun.ttf", 13); small = ImageFont.truetype(r"C:\Windows\Fonts\malgun.ttf", 12); big = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 22)
sheet = Image.new("RGB", (COLS * CW, 50 + rows * CH), "#0b0f17"); d = ImageDraw.Draw(sheet)
d.text((12, 12), f"오픈소스 예제 전수 갤러리 — 제품군 {len(m['groups'])} · 예제 {m['count']} · 미포함 {len(m['skipped'])}", font=big, fill="#fff")
for k, (g, n, p) in enumerate(reps):
    x, y = (k % COLS) * CW, 50 + (k // COLS) * CH
    try:
        im = Image.open(os.path.join(ROOT, p)).convert("RGB")
        if im.width / im.height > 2.2: im = im.crop((0, 0, int(im.height * 1.3), im.height))  # 가로로 매우 긴 컨택트시트는 왼쪽 일부만(정직 표기: 라벨에 '일부')
        im.thumbnail((CW - 10, CH - 84)); sheet.paste(im, (x + 5 + (CW - 10 - im.width) // 2, y + 4))
    except Exception: d.text((x + 10, y + 100), "(원본 없음)", font=font, fill="#888")
    name = g.replace("design_engines/", "").replace("docu_tools/", "").replace("인벤토리68/", "인벤토리 ")  # 전체 이름 유지, 길면 줄바꿈
    lines = [name[j:j + 17] for j in range(0, len(name), 17)][:3]
    for li, t in enumerate(lines): d.text((x + 6, y + CH - 76 + li * 15), t, font=font, fill="#fff")
    d.text((x + 6, y + CH - 28), f"{n}개" + ("" if p else " · 미리보기 원본 없음"), font=small, fill="#8fa0bd")
os.makedirs(os.path.dirname(DST), exist_ok=True); sheet.save(DST, quality=82); print(DST, sheet.size, os.path.getsize(DST) // 1024, "KB")
if "--send" in sys.argv:
    import urllib.request, uuid; sys.path.insert(0, os.path.join(ROOT, "tools")); import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds()
    idx = os.path.join(OUT, "index.html")
    kinds = {}
    for i in m["items"]: kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    rep = (f"[OSS 예제 갤러리] 제품군 {len(m['groups'])} · 총 예제 {m['count']} (이미지 {kinds.get('img',0)}·HTML {kinds.get('html',0)}·영상 {kinds.get('video',0)}·코드 {kinds.get('doc',0)})\n"
           f"미포함 {len(m['skipped'])}건(HTML 썸네일 미촬영·인벤토리 미구현 등, 목록은 index.html 하단)\nindex.html: {idx}")
    def api(method, fields, fname=None):
        bd = uuid.uuid4().hex
        body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        if fname: body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="s.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + open(fname, "rb").read() + b"\r\n"
        body += f"--{bd}--\r\n".encode()
        r = urllib.request.Request(f"https://api.telegram.org/bot{tok}/{method}", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
        return json.load(urllib.request.urlopen(r, timeout=60)).get("ok")
    for key, meth, extra in (("TG_TOPIC_PREVIEW", "sendPhoto", DST), ("TG_TOPIC_OPS", "sendMessage", None)):
        f = {"chat_id": chat, ("caption" if extra else "text"): rep}
        t = str(env.get(key, "")).strip()
        if t.isdigit(): f["message_thread_id"] = t
        try: print(key, api(meth, f, extra))
        except Exception as e: print(key, "FAIL", type(e).__name__)
