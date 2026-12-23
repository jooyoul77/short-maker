"""UrBackup 누락 캡처 5~8: 실제 VM/호스트 PowerShell 출력(D:\\rockylab\\logs\\urbk_*.txt)을 PS 터미널 PNG 로."""
import html
from pathlib import Path
from playwright.sync_api import sync_playwright
LOG = Path(r"D:\rockylab\logs"); DST = Path(r"D:\shorts_preview\astryx_urbackup_v2\assets")
JOBS = [("s6_01_client_service.png", "urbk_cli_svc.txt", "CLIENT · Windows PowerShell — Get-Service UrBackupClientBackend / 설치 버전 (실제 실행 출력)", "PS C:\\> Get-Service UrBackupClientBackend; Get-CimInstance Win32_Product -Filter \"Name like 'UrBackup%'\""),
        ("s6_02_server_store.png", "urbk_srv_store.txt", "SERVER · Windows PowerShell — C:\\urbackup_store 와 .vhdz (실제 실행 출력)", "PS C:\\> dir C:\\urbackup_store; dir C:\\urbackup_store\\Client; Get-ChildItem -Recurse -Filter *.vhdz"),
        ("s6_03_host_urbackuptest.png", "urbk_host_dir.txt", "호스트 PC · Windows PowerShell — D:\\urbackuptest (실제 실행 출력)", "PS D:\\> dir D:\\urbackuptest")]
def lines(p):
    b = p.read_bytes(); t = b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")
    out = []; 
    for l in t.replace("\r", "").split("\n"):
        if l.strip() or (out and out[-1].strip()): out.append(l.rstrip())
    return out
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for name, src, title, cmd in JOBS:
        body = html.escape(cmd + "\n" + "\n".join(lines(LOG / src)))
        pg = b.new_page(viewport={"width": 1280, "height": 300})
        pg.set_content(f"<body style='margin:0;background:#012456'><div style='background:#222;color:#ddd;font:14px sans-serif;padding:8px 14px'>{html.escape(title)}</div><pre style='margin:0;padding:16px;color:#eee;font:15px/1.35 Consolas,monospace;white-space:pre-wrap;width:1240px'>{body}</pre></body>")
        pg.screenshot(path=str(DST / name), full_page=True); pg.close()
    b.close()
