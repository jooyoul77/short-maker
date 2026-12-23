"""변형 차트 5종 샘플 PNG + 비교 시트 생성. 사용: python tools/variant_charts_sheet.py"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio.charts import render_svg  # noqa: E402

SAMPLES = [
    ("cliff_line", "1 붉은 절벽 꺾은선", dict(values=[100, 104, 108, 96, 90, 86], label="SOX 지수", end_text="-4.57%")),
    ("pressure_ring", "2 압박 링", dict(ratio=1.0, center_text="331:0", caption="만장일치")),
    ("waterfall_drop", "3 워터폴 낙차", dict(start=102.4, end=92.2)),
    ("impact_treemap", "4 비율 트리맵", dict(items=[("삼성·SK", 60), ("기름값", 25), ("이자", 15)])),
    ("timeline_pin", "5 타임라인 핀", dict(events=["관세", "보복"], deadline_label="D+150")),
]

def main():
    from playwright.sync_api import sync_playwright
    out = ROOT / "assets" / "variant_charts_samples"
    out.mkdir(parents=True, exist_ok=True)
    cards = ""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 800, "height": 600})
        for k, name, kw in SAMPLES:
            svg = render_svg(k, **kw)
            pg.set_content(f'<body style="margin:0">{svg}</body>')
            pg.screenshot(path=str(out / f"{k}.png"))
            cards += f'<div style="margin:12px"><div style="color:#fff;font:700 28px \'Malgun Gothic\';margin-bottom:6px">{name} · {k}</div>{svg}</div>'
        sheet = ROOT.parent / "shorts_preview" / "econ_variant_charts_sheet.png"
        sheet.parent.mkdir(parents=True, exist_ok=True)
        pg2 = b.new_page(viewport={"width": 2540, "height": 1400})
        pg2.set_content(f'<body style="margin:0;background:#05080f;padding:20px;width:2500px;box-sizing:content-box"><div style="display:flex;flex-wrap:wrap">{cards}</div></body>')
        pg2.screenshot(path=str(sheet), full_page=True)
        b.close()
    print(sheet)

if __name__ == "__main__":
    main()
