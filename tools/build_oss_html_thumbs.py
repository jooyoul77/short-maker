"""HTML 데모 썸네일 일괄 촬영: studio\\.venv python tools/build_oss_html_thumbs.py
catalog_meta.json 의 kind=html 항목을 오프라인(외부 요청 차단)으로 열어 2초 뒤 270x480 jpg 로 저장.
shortcut: 1080x1920 고정 뷰포트·2초 고정 대기, 타임라인 길이별 최적 프레임 선택 안 함."""
import asyncio, json, os
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "Test", "all_oss_examples"); TH = os.path.join(OUT, "thumbs")
async def main():
    os.makedirs(TH, exist_ok=True)
    meta = json.load(open(os.path.join(OUT, "catalog_meta.json"), encoding="utf-8"))
    todo = [i for i in meta["items"] if i["kind"] == "html"]
    sem = asyncio.Semaphore(8); ok = 0
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=0.25)
        async def one(i):
            nonlocal ok
            async with sem:
                pg = await ctx.new_page()
                async def gate(r):
                    await (r.continue_() if r.request.url.startswith(("file:", "data:")) else r.abort())
                await pg.route("**/*", gate)
                try:
                    await pg.goto("file:///" + os.path.join(ROOT, i["demo_path"]).replace("\\", "/"), timeout=8000)
                    await pg.wait_for_timeout(2000)
                    rel = f"Test/all_oss_examples/thumbs/{i['id']}.jpg"
                    await pg.screenshot(path=os.path.join(ROOT, rel), type="jpeg", quality=70)
                    i["preview_img"] = rel; i["status"] = "라이브 데모(썸네일 촬영)"; ok += 1
                except Exception as e:
                    i["status"] = "라이브 데모(썸네일 실패)"
                finally: await pg.close()
        await asyncio.gather(*(one(i) for i in todo)); await b.close()
    json.dump(meta, open(os.path.join(OUT, "catalog_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"thumbs ok={ok}/{len(todo)}")
asyncio.run(main())
