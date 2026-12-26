"""전수 오픈소스 예제 대표 시트: python tools/build_oss_sheet.py [--send]
제품군(탭)마다 대표 1장(이미지>HTML썸네일)을 골라 라벨과 함께 한 장으로 묶어 D:\\shorts_preview\\all_oss_examples_sheet.jpg 저장.
--send: TG_TOPIC_PREVIEW 로 사진, TG_TOPIC_OPS 로 요약 텍스트 발송. shortcut: 대표 = 그룹 내 가장 큰 이미지, 미적 선별 안 함."""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "Test", "all_oss_examples"); DST = r"D:\shorts_preview\all_oss_examples_sheet.jpg"
m = json.load(open(os.path.join(OUT, "catalog_meta.json"), encoding="utf-8"))
CW, CH, COLS = 240, 300, 8
reps = []
for g in m["groups"]:
    c = [i for i in m["items"] if i["product_group"] == g and i["preview_img"] and i["kind"] in ("img", "html")]
    c.sort(key=lambda i: (i["kind"] != "img", -i["size_kb"]))
    n = sum(1 for i in m["items"] if i["product_group"] == g)
    reps.append((g, n, c[0]["preview_img"] if c else ""))
rows = (len(reps) + COLS - 1) // COLS
font = ImageFont.truetype(r"C:\Windows\Fonts\malgun.ttf", 14); big = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 22)
sheet = Image.new("RGB", (COLS * CW, 50 + rows * CH), "#0b0f17"); d = ImageDraw.Draw(sheet)
d.text((12, 12), f"오픈소스 예제 전수 갤러리 — 제품군 {len(m['groups'])} · 예제 {m['count']} · 미포함 {len(m['skipped'])}", font=big, fill="#fff")
for k, (g, n, p) in enumerate(reps):
    x, y = (k % COLS) * CW, 50 + (k // COLS) * CH
    try:
        im = Image.open(os.path.join(ROOT, p)).convert("RGB"); im.thumbnail((CW - 10, CH - 44)); sheet.paste(im, (x + 5 + (CW - 10 - im.width) // 2, y + 4))
    except Exception: d.text((x + 10, y + 100), "(이미지 없음)", font=font, fill="#888")
    d.text((x + 6, y + CH - 38), g.split("/")[-1][:22], font=font, fill="#fff"); d.text((x + 6, y + CH - 20), f"{n}개", font=font, fill="#8fa0bd")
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
