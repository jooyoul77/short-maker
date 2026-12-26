"""style_atlas_50 캡처(전체 + 상·하 2장) 후 TG_TOPIC_PREVIEW 로 전송."""
import json, sys, urllib.request, uuid
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Test" / "style_atlas_50"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1760, "height": 1000})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto((OUT / "index.html").as_uri())
    pg.wait_for_timeout(4500)
    print("cards", pg.locator(".card").count(), "errs", errs)
    pg.screenshot(path=str(OUT / "style_atlas_50.jpg"), full_page=True, type="jpeg", quality=82)
    h = pg.evaluate("document.body.scrollHeight")
    for n, y in (("top", 0), ("bottom", h // 2)):
        pg.screenshot(path=str(OUT / f"style_atlas_50_{n}.jpg"), full_page=True, type="jpeg", quality=82,
                      clip={"x": 0, "y": y, "width": 1760, "height": h // 2})
    print("height", h)
    b.close()

if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools"))
    import telegram_notify as tn
    env = tn._read_env()
    tok, chat = tn._creds()
    thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    for n in ("top", "bottom"):
        path = OUT / f"style_atlas_50_{n}.jpg"
        bd = uuid.uuid4().hex
        fields = {"chat_id": chat, "caption": f"Style Atlas 50 ({n}) — {OUT / 'index.html'}"}
        if thread.isdigit():
            fields["message_thread_id"] = thread
        body = b""
        for k, v in fields.items():
            body += f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="{path.name}"\r\n'
                 f'Content-Type: image/jpeg\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{bd}--\r\n".encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
        print(n, json.load(urllib.request.urlopen(req, timeout=60)).get("ok"))
