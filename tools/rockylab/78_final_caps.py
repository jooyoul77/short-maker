"""Bareos/ReaR 최종 누락 캡처(rear_10~12). 실제 VM 출력(logs/*_raw.txt)을 터미널 PNG 로, WebUI 는 실제 브라우저 캡처."""
import re, sys, html
from common import *
from playwright.sync_api import sync_playwright
SRC = Path(r"D:\shorts_preview\astryx_bareos_rear_v3\assets"); SRC.mkdir(parents=True, exist_ok=True)
LOG = Path(r"D:\rockylab\logs")
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\]8;;[^\x1b\x07]*(?:\x1b\\|\x07)|\x1b7|\x1b8|\r")
def clean(t):
    t = ANSI.sub("", t.replace("\r\n", "\n"))
    return [l for l in t.split("\n") if not l.startswith("** ") and "Connection to" not in l]
def term(name, lines, title):
    body = html.escape("\n".join(lines))
    page = f"<body style='margin:0;background:#1e1e1e'><div style='background:#333;color:#ddd;font:14px sans-serif;padding:8px 14px'>{html.escape(title)}</div><pre style='margin:0;padding:14px;color:#e6e6e6;font:15px/1.35 Consolas,monospace;white-space:pre-wrap;width:1500px'>{body}</pre></body>"
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1560, "height": 400}); pg.set_content(page)
        pg.screenshot(path=str(SRC / f"{name}.png"), full_page=True); b.close()
def part(which):
    if which == "10":
        L = clean((LOG / "rear_mkbackup_raw.txt").read_text(encoding="utf-8", errors="replace"))
        L = [re.sub(r"(Archived [^\n]*?KiB/sec\] ?)+$", lambda m: m.group(0)[-60:], l) if l.count("Archived") > 3 else l for l in L]
        L = [l[:190] for l in L if l.strip()]
        arch=[i for i,l in enumerate(L) if l.startswith('Archived') and 'seconds' not in l]
        L=[l for i,l in enumerate(L) if i not in arch[:-1]]
        head, tail = L[:12], L[-20:]
        omitted = len(L) - len(head) - len(tail)
        term("rear_10_mkbackup", head + [f"... (중간 로그 {omitted}줄 생략, 원본 D:\\rockylab\\logs\\rear_mkbackup_raw.txt) ..."] + tail, "rocky@rocky9-bareos-cli  ·  sudo rear -v mkbackup (실제 실행 출력)")
    if which == "11":
        L = [l for l in clean((LOG / "fd_status_raw.txt").read_text(encoding="utf-8", errors="replace")) if l.strip()]
        term("rear_11_services", L, "rocky@rocky9-bareos-cli  ·  재부팅 후 systemctl status bareos-fd (실제 출력)")
def webui():
    srv = VMS["srv"]["ip"]; pw = ssh(srv, "sudo cat /root/webui_admin.txt").stdout.strip()
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1920, "height": 1080})
        pg.goto(f"http://{srv}/bareos/"); pg.wait_for_timeout(2500)
        pg.fill("input[type=password]", pw); pg.click("button[type=submit]"); pg.wait_for_timeout(3500)
        pg.goto(f"http://{srv}/bareos/#/clients"); pg.wait_for_timeout(3500)
        txt = pg.inner_text("main"); print("CLIENTS TEXT:", txt.replace("\n", " | ")[:400])
        pg.screenshot(path=str(SRC / "rear_12_webui_clients.png"), full_page=True); b.close()
for a in sys.argv[1:]:
    part(a) if a in ("10", "11") else webui()
