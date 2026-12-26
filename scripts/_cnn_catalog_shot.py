"""CNN 9:16 카탈로그 캡처(style_atlas_cnn_grid.jpg) 후 --send 시 TG_TOPIC_PREVIEW 로 전송."""
import json, sys, urllib.request, uuid
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Test" / "style_atlas_50"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1600, "height": 1000})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto((OUT / "index.html").as_uri())
    pg.wait_for_timeout(3800)
    print("cards", pg.locator(".card").count(), "errs", errs)
    pg.screenshot(path=str(OUT / "style_atlas_cnn_grid.jpg"), full_page=True, type="jpeg", quality=80)
    pg.click(".host >> nth=0"); pg.wait_for_timeout(1500)
    pg.screenshot(path=str(OUT / "style_atlas_cnn_modal.jpg"), type="jpeg", quality=80)
    b.close()
if "--send" in sys.argv:
    sys.path.insert(0, str(ROOT / "tools"))
    import telegram_notify as tn
    env = tn._read_env(); tok, chat = tn._creds()
    thread = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    path = OUT / "style_atlas_cnn_grid.jpg"
    bd = uuid.uuid4().hex
    fields = {"chat_id": chat, "caption": f"CNN 9:16 풀기능 카탈로그 — {OUT / 'index.html'}"}
    if thread.isdigit(): fields["message_thread_id"] = thread
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="{path.name}"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + path.read_bytes() + f"\r\n--{bd}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
    print("sent", json.load(urllib.request.urlopen(req, timeout=60)).get("ok"))
