"""서버 기동된 화면에서 주제 입력→완료 대기→스크린샷."""
import sys
from playwright.sync_api import sync_playwright
topic, out = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1100, "height": 1000})
    pg.goto("http://127.0.0.1:8765/"); pg.fill("#topic", topic); pg.click("#go")
    pg.wait_for_function("document.getElementById('go').disabled===false && document.getElementById('st').textContent!=''", timeout=1500000)
    pg.wait_for_timeout(500); pg.screenshot(path=out, full_page=False); b.close()
print("shot", out)
