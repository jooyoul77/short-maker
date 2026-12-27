import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True)
    pg=b.new_page(viewport={"width":1080,"height":1920})
    pg.goto("file:///D:/shorts-maker/Test/real_oss_run/ppt/templates/single-page/stat-highlight.html")
    pg.wait_for_timeout(3000)
    print(pg.inner_text(".counter"))
    pg.screenshot(path="ppt.png"); b.close()
