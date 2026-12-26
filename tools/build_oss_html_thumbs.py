"""HTML 데모 썸네일 일괄 촬영: studio\\.venv python tools/build_oss_html_thumbs.py
catalog_meta.json 의 kind=html 항목을 오프라인(외부 요청 차단)으로 열어 2초 뒤 270x480 jpg 로 저장.
shortcut: 1080x1920 고정 뷰포트·2초 고정 대기, 타임라인 길이별 최적 프레임 선택 안 함."""
import asyncio, json, os, subprocess, shutil
from PIL import Image, ImageStat
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "Test", "all_oss_examples"); TH = os.path.join(OUT, "thumbs")
GSAP = os.path.join(ROOT, "Test", "design_engines", "_smoke", "mf_proj", "node_modules", "gsap", "dist", "gsap.min.js")  # CDN gsap 요청만 로컬 파일로 대체(그 외 외부는 계속 차단)
def blank(path):  # 빈 화면 판정: 밝기 표준편차 4 미만
    return ImageStat.Stat(Image.open(path).convert("L")).stddev[0] < 4
def video_thumbs(meta):  # 영상은 중간 프레임 1장 추출(ffmpeg), 실패하면 건너뜀
    ff = shutil.which("ffmpeg"); n = 0
    for i in meta["items"]:
        if i["kind"] != "video": continue
        rel = f"Test/all_oss_examples/thumbs/{i['id']}.jpg"; dst = os.path.join(ROOT, rel)
        for ss in ("1", "0"):
            if ff: subprocess.run([ff, "-y", "-v", "error", "-ss", ss, "-i", os.path.join(ROOT, i["demo_path"]), "-frames:v", "1", "-vf", "scale=480:-2", dst], capture_output=True)
            if os.path.exists(dst) and os.path.getsize(dst) > 1000: break
        if os.path.exists(dst) and os.path.getsize(dst) > 1000: i["preview_img"] = rel; n += 1
    return n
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
                    u = r.request.url
                    if u.startswith(("file:", "data:", "blob:")): await r.continue_()
                    elif "gsap" in u and u.endswith(".js") and os.path.exists(GSAP): await r.fulfill(path=GSAP, content_type="application/javascript")
                    else: await r.abort()
                await pg.route("**/*", gate)
                try:
                    await pg.goto("file:///" + os.path.join(ROOT, i["demo_path"]).replace("\\", "/"), timeout=8000)
                    await pg.wait_for_timeout(2000)
                    rel = f"Test/all_oss_examples/thumbs/{i['id']}.jpg"
                    fp = os.path.join(ROOT, rel)
                    await pg.screenshot(path=fp, type="jpeg", quality=70)
                    if blank(fp): os.remove(fp); i["preview_img"] = ""; i["status"] = "라이브 데모(빈 화면·단독 렌더 불가)"
                    else: i["preview_img"] = rel; i["status"] = "라이브 데모(썸네일 촬영)"; ok += 1
                except Exception as e:
                    i["status"] = "라이브 데모(썸네일 실패)"
                finally: await pg.close()
        await asyncio.gather(*(one(i) for i in todo)); await b.close()
    nv = video_thumbs(meta)
    json.dump(meta, open(os.path.join(OUT, "catalog_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(f"thumbs ok={ok}/{len(todo)} blank={sum(1 for i in todo if not i['preview_img'])} video_thumbs={nv}")
asyncio.run(main())
