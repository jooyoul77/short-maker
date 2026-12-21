import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]

# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _load_echarts() -> str:
    p = R / "studio/fusion/remotion/node_modules/echarts/dist/echarts.min.js"
    return p.read_text(encoding="utf-8")


def _load_photo_uri() -> str:
    p = R / "studio/fusion/remotion/public/news_econ_ant_ndx_20261221/nasdaq_tower.jpg"
    b64 = base64.b64encode(p.read_bytes()).decode()
    return f"data:image/jpeg;base64,{b64}"


# ----------------------------------------------------------------------
# HTML generator
# ----------------------------------------------------------------------
def _box(top: int, text: str, size: int, style: str = "", left: int = 60, width: int = 960) -> str:
    return (f'<div style="position:absolute;top:{top}px;left:{left}px;width:{width}px;box-sizing:border-box;'
            f'font-size:{size}px;text-align:center;word-break:keep-all;{style}">{text}</div>')


HEADLINES = ["앤트로픽, 나스닥100 입성", "기관 펀드는 의무 매수", "테슬라: 고점 뒤 -36%",
             "스페이스X: 저점 -32.5%", "오늘 밤 관전 포인트", ""]
PANEL, RED = "background:#0f1723;", "background:#CC0000;"


def scene_html(i: int, line: str, data: dict, echarts_js: str, photo_uri: str) -> str:
    """Return a complete 1080x1920 HTML for scene *i*."""
    body = ""
    if i in (0, 5):
        body = (f'<img src="{photo_uri}" style="position:absolute;top:0;left:0;width:1080px;height:1920px;object-fit:cover;">'
                '<div style="position:absolute;inset:0;background:linear-gradient(rgba(7,11,20,.8),rgba(7,11,20,.45) 50%,'
                'rgba(7,11,20,.95) 80%);"></div>')
    if i == 0:
        body += _box(380, "12/21", 300, "font-weight:700;") + _box(820, "나스닥100 신속 편입", 72, RED)
    elif i == 1:
        body += _box(240, "16조 원", 240, "font-weight:700;") + _box(580, "JP모건 추산 · 127억 달러", 58, RED, 140, 800)
        for k, t in enumerate(["지수에 편입", "추종 펀드는 지수 복제", "새 종목 매수"]):
            body += _box(760 + k * 200, t, 54, PANEL + "padding:34px;", 140, 800)
            if k < 2:
                body += _box(900 + k * 200, "↓", 44, "color:#f6cf55;")
    elif i in (2, 3):
        item = data["tsla" if i == 2 else "spcx"]
        mp = [{"coord": [m["date"], m["value"]], "symbol": "circle", "symbolSize": 24,
               "itemStyle": {"color": "#CC0000", "borderColor": "#fff", "borderWidth": 3},
               "label": {"show": True, "formatter": f"{m['label']}\n${m['value']}", "color": "#fff",
                         "backgroundColor": "#CC0000", "padding": [6, 10], "fontSize": 26, "lineHeight": 32,
                         "position": ("right" if i == 3 else "bottom") if m["label"] == "저점" else "right" if m["label"] == "고점" else
                                     "left" if i == 2 else "top"}}
              for m in item["marks"]]
        ml = [{"xAxis": m["date"]} for m in item["marks"] if m["label"] == "편입일"]
        axis = {"color": "#f2f6fb", "fontSize": 24}
        option = {
            "animation": False,
            "grid": {"left": 140, "right": 40, "top": 80, "bottom": 110},
            "xAxis": {"type": "category", "data": [d for d, _ in item["series"]],
                      "axisLabel": {**axis, "formatter": "__MONTH__", "hideOverlap": True, "margin": 16}},
            "yAxis": {"type": "value", "scale": True, "axisLabel": {**axis, "formatter": "${value}", "margin": 55},
                      "splitLine": {"lineStyle": {"color": "#233247"}}},
            "series": [{"type": "line", "symbol": "none", "data": [v for _, v in item["series"]],
                        "lineStyle": {"width": 5, "color": "#f2f6fb"}, "markPoint": {"data": mp},
                        "markLine": {"symbol": "none", "data": ml,
                                     "lineStyle": {"color": "#f6cf55", "width": 3, "type": "dashed"},
                                     "label": {"formatter": "편입일", "color": "#f6cf55", "fontSize": 28}}}],
        }
        # 축 라벨은 'YY.MM.DD'
        opt = json.dumps(option, ensure_ascii=False).replace('"__MONTH__"', "v=>v.slice(2).replaceAll('-','.')")
        body += _box(190, item["title"], 44, "font-weight:700;")
        body += ('<div id="chart" style="position:absolute;top:270px;left:40px;width:1000px;height:860px;"></div>'
                 f"<script>{echarts_js}</script><script>echarts.init(document.getElementById('chart'))"
                 f".setOption({opt});</script>")
        for k, t in enumerate(item["stats"]):
            body += _box(1155 + k * 92, t, 40, "color:#f6cf55;border:3px solid #f6cf55;padding:10px;")
        body += _box(1350, data.get("source", ""), 22, "color:#9fb0c3;")
    elif i == 4:
        body += _box(240, "오늘 밤 관전 포인트", 80, "font-weight:700;")
        cards = ["① 개장 직후 주가 방향", "② 금요일 마감 실제 체결액<br>(확인 전)",
                 "③ 편입 첫날 종가<br>테슬라 -6.49% · 스페이스X -6.83%"]
        for k, t in enumerate(cards):
            body += _box(470 + k * 270, t, 48, PANEL + "border-left:12px solid #CC0000;height:230px;"
                         "display:flex;align-items:center;justify-content:center;line-height:1.5;")
    elif i == 5:
        card = ("background:rgba(10,16,28,.74);border:2px solid rgba(242,246,251,.22);border-radius:36px;"
                "height:720px;backdrop-filter:blur(10px);box-shadow:0 30px 80px rgba(0,0,0,.45);")
        body += _box(500, "", 1, card, 70, 940)
        body += _box(580, '<span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#CC0000;'
                     'margin-right:14px;vertical-align:middle;"></span>NEXT · 12/22 개장 결과 2편 예고',
                     34, "color:#f6cf55;letter-spacing:1px;", 70, 940)
        body += _box(690, "앤트로픽 첫날,<br>진짜 버틸까?", 100, "font-weight:700;line-height:1.3;", 70, 940)
        body += _box(1045, '<span style="display:inline-block;padding:24px 44px;border-radius:999px;background:#CC0000;'
                     'font-weight:700;white-space:nowrap;">🔔 구독 · 좋아요하고 결과 바로 보기</span>', 40, "", 70, 940)

    label = "position:absolute;top:80px;padding:8px 18px;font-size:40px;"
    header = (f'<div style="{label}left:40px;{RED}">마켓 브리핑</div>'
              f'<div style="{label}left:310px;background:#fff;color:#000;">뉴욕증시</div>'
              f'<div style="{label}right:40px;">숫자로 읽는 세상</div>')
    # 엔딩 카드(6번)는 카드 안 CTA 와 겹치는 흰 헤드라인 띠를 뺀다
    # 자막이 긴 장면은 하단 유의 문구와 겹치지 않게 헤드라인·자막을 올린다
    top = 1300 if len(line) > 140 else 1440
    headline = "" if i == 5 else _box(top, HEADLINES[i], 64,
                                      "background:#fff;color:#000;font-weight:700;padding:14px;white-space:nowrap;")
    bottom = (headline + _box(top + 120, line, 36 if len(line) > 100 else 42, PANEL + "padding:18px 30px;line-height:1.35;"))
    footer = _box(1840, "투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다", 24, "color:#9fb0c3;", 0, 1080)
    return ('<html><head><meta charset="utf-8"><style>body{margin:0;background:#070b14;color:#f2f6fb;'
            "overflow:hidden;font-family:'Malgun Gothic';}</style></head><body>"
            # 6번은 배경 사진이 헤더를 덮지 않게 본문 뒤에 헤더를 얹는다
            f"{body + header if i == 5 else header + body}{bottom}{footer}</body></html>")


# ----------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------
def render(out: Path | None = None) -> Path:
    """Render six scenes, compose a sheet, and return the sheet path."""
    base_dir = R / "docs/reports/sian_ant_ndx_v5_20261221"
    script_path = base_dir / "script.txt"
    data = json.loads((base_dir / "data.json").read_text(encoding="utf-8"))
    lines = [l.rstrip("\n") for l in script_path.read_text(encoding="utf-8").splitlines()]
    echarts_js = _load_echarts()
    photo_uri = _load_photo_uri()

    out_dir = out or base_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # capture PNGs
    png_paths = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(6):
            html = scene_html(i, lines[i] if i < len(lines) else "", data, echarts_js, photo_uri)
            page.set_content(html, wait_until="load")
            page.wait_for_timeout(300)  # give charts a moment
            png_path = out_dir / f"cut{i+1:02d}.png"
            page.screenshot(path=str(png_path))
            png_paths.append(png_path)
        browser.close()

    # compose sheet (3 cols x 2 rows, each thumbnail 540x960)
    sheet = Image.new("RGB", (1620, 1920), "#070b14")
    thumb_w, thumb_h = 540, 960
    for idx, pth in enumerate(png_paths):
        img = Image.open(pth).convert("RGB")
        img = img.resize((thumb_w, thumb_h), Image.LANCZOS)
        col = idx % 3
        row = idx // 3
        sheet.paste(img, (col * thumb_w, row * thumb_h))
    sheet_path = out_dir / "sheet.jpg"
    sheet.save(sheet_path, quality=90)
    return sheet_path


# ----------------------------------------------------------------------
# CLI entry
# ----------------------------------------------------------------------
if __name__ == "__main__":
    render()
