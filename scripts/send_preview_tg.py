"""초안 미리보기를 TG_TOPIC_PREVIEW(🎬 검수 미리보기)로 발송. 사용: send_preview_tg.py "캡션" 파일.png|파일.html ...
html 은 원본 .html 그대로 문서 첨부(기본). --png 를 주면 playwright 캡처 PNG 발송. 공개·발행 아님."""
import sys, json, uuid, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools")); import telegram_notify as tn

def to_png(p: Path) -> Path:
    if p.suffix.lower() != ".html": return p
    from playwright.sync_api import sync_playwright
    out = p.with_suffix(".tg.png")
    with sync_playwright() as pw:
        br = pw.chromium.launch(); pg = br.new_page(viewport={"width": 960, "height": 900})
        pg.goto(p.resolve().as_uri()); pg.wait_for_timeout(1200); pg.screenshot(path=str(out), full_page=True); br.close()
    return out

def send(cap: str, png: Path):
    mime = "text/html" if png.suffix.lower() == ".html" else "image/png"
    env = tn._read_env(); tok, chat = tn._creds(); th = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
    f = {"chat_id": chat, "caption": cap}
    if th.isdigit(): f["message_thread_id"] = th
    bd = uuid.uuid4().hex
    body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in f.items())
    body += (f'--{bd}\r\nContent-Disposition: form-data; name="document"; filename="{png.name}"\r\nContent-Type: {mime}\r\n\r\n').encode() + png.read_bytes() + f"\r\n--{bd}--\r\n".encode()
    r = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendDocument", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
    return json.load(urllib.request.urlopen(r, timeout=120)).get("ok"), th

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--png"]; as_png = "--png" in sys.argv
    cap = args[0]
    for a in args[1:]:
        p = Path(a); print(a, send(cap, to_png(p) if as_png else p))
