"""변형 차트 v2 시트: 9:16 실전 컷 위 ECharts 5종 → D:\\shorts_preview\\econ_variant_charts_v2_sheet.png"""
import sys, re
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.charts.echarts_v2 import ORDER, frame_html, SPECS  # noqa: E402

CUTS = Path("D:/shorts_preview/sian_20261223_us3shock")
OUT = Path("D:/shorts_preview")

def main():
    from playwright.sync_api import sync_playwright
    tmp = ROOT / "work" / "variant_v2"; tmp.mkdir(parents=True, exist_ok=True)
    frames = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for k in ORDER:
            bg = (CUTS / SPECS[k]()["bg"]).as_uri()
            f = tmp / f"{k}.html"; f.write_text(frame_html(k, bg), encoding="utf-8")
            pg.goto(f.as_uri()); pg.wait_for_timeout(600)
            png = tmp / f"{k}.png"; pg.screenshot(path=str(png)); frames.append(png)
        imgs = "".join(f'<img src="{f.as_uri()}" style="width:540px;height:960px;margin:8px">' for f in frames)
        sh = b.new_page(viewport={"width": 2800, "height": 1000})
        hf = tmp / "sheet.html"
        hf.write_text(f'<body style="margin:0;background:#05080f;padding:12px;display:flex">{imgs}</body>', encoding="utf-8")
        sh.goto(hf.as_uri())
        sh.wait_for_timeout(500)
        sheet = OUT / "econ_variant_charts_v2_sheet.png"
        sh.screenshot(path=str(sheet), full_page=True); b.close()
    print(sheet)

if __name__ == "__main__":
    main()
