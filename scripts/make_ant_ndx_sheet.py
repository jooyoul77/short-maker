import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

R = Path(__file__).resolve().parents[1]
D = R / "docs/reports/sian_ant_ndx_v5_20261221"

def scene_html(i: int, line: str, data: dict, echarts_js: str, photo_uri: str) -> str:
    if i == 0:
        html = f"""
        <html>
        <head><style>body{{background:#070b14;}}.panel{{background:#0f1723;}}</style></head>
        <body>
        <div style="position:absolute;top:80px;left:0px;color:#CC0000;font-size:40px;">마켓 브리핑</div>
        <div style="position:absolute;top:80px;right:0px;color:#f2f6fb;font-size:40px;">뉴욕증시</div>
        <div style="position:absolute;top:80px;right:200px;color:#f6cf55;font-size:40px;">숫자로 읽는 세상</div>
        <div style="position:absolute;top:1440px;left:0px;width:100%;height:300px;background:#f2f6fb;color:#000000;font-size:64px;line-height:300px;text-align:center;">{line}</div>
        <div style="position:absolute;top:1740px;left:0px;width:100%;height:300px;background:#0f1723;color:#f2f6fb;font-size:42px;line-height:1.5;text-align:center;word-break:keep-all;">앤트로픽, 나스닥100 입성</div>
        <div style="position:absolute;top:1840px;left:0px;width:100%;text-align:center;font-size:24px;color:#9fb0c3;">투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다</div>
        <img src="{photo_uri}" style="position:absolute;top:180px;left:0px;width:100%;height:1220px;object-fit:cover;">
        <div style="position:absolute;top:400px;left:440px;font-size:300px;color:#f2f6fb;text-align:center;">12/21</div>
        <div style="position:absolute;top:700px;left:440px;font-size:300px;color:#f2f6fb;text-align:center;">나스닥100 신속 편입</div>
        </body>
        </html>
        """
    elif i == 1:
        html = f"""
        <html>
        <head><style>body{{background:#070b14;}}.panel{{background:#0f1723;}}</style></head>
        <body>
        <div style="position:absolute;top:80px;left:0px;color:#CC0000;font-size:40px;">마켓 브리핑</div>
        <div style="position:absolute;top:80px;right:0px;color:#f2f6fb;font-size:40px;">뉴욕증시</div>
        <div style="position:absolute;top:80px;right:200px;color:#f6cf55;font-size:40px;">숫자로 읽는 세상</div>
        <div style="position:absolute;top:1440px;left:0px;width:100%;height:300px;background:#f2f6fb;color:#000000;font-size:64px;line-height:300px;text-align:center;">{line}</div>
        <div style="position:absolute;top:1740px;left:0px;width:100%;height:300px;background:#0f1723;color:#f2f6fb;font-size:42px;line-height:1.5;text-align:center;word-break:keep-all;">지수 펀드는 사야 합니다</div>
        <div style="position:absolute;top:1840px;left:0px;width:100%;text-align:center;font-size:24px;color:#9fb0c3;">투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다</div>
        <div style="position:absolute;top:180px;left:440px;font-size:120px;color:#f2f6fb;text-align:center;">16조 원</div>
        <div style="position:absolute;top:300px;left:440px;font-size:120px;color:#f2f6fb;text-align:center;">127억 달러</div>
        <div style="position:absolute;top:420px;left:440px;font-size:42px;color:#f2f6fb;text-align:center;">JP모건 추산</div>
        <div style="position:absolute;top:540px;left:440px;font-size:42px;color:#f2f6fb;text-align:center;">지수에 편입 → 추종 펀드는 지수 복제 → 새 종목 매수</div>
        </body>
        </html>
        """
    elif i == 2:
        series = data["tsla"]["series"]
        marks = data["tsla"]["marks"]
        stats = data["tsla"]["stats"]
        mark_points = []
        for mark in marks:
            pos = "top" if mark["label"] not in ["저점"] else "bottom"
            mark_points.append({
                "name": mark["label"],
                "coord": [mark["date"], mark["value"]],
                "symbol": "circle",
                "symbolSize": 8,
                "label": {
                    "show": True,
                    "formatter": f"{mark['label']}\n${mark['value']}",
                    "position": pos,
                    "textStyle": {
                        "color": "#f2f6fb",
                        "backgroundColor": "#CC0000"
                    }
                }
            })
        mark_line = None
        for mark in marks:
            if mark["label"] == "편입일":
                mark_line = {
                    "name": "편입일",
                    "xAxis": mark["date"],
                    "lineStyle": {
                        "type": "dashed",
                        "color": "#f6cf55"
                    }
                }
        echarts_config = json.dumps({
            "animation": False,
            "xAxis": {
                "type": "category",
                "data": [item[0] for item in series]
            },
            "yAxis": {
                "type": "value",
                "scale": True
            },
            "series": [{
                "name": "tsla",
                "type": "line",
                "data": [item[1] for item in series],
                "markPoint": {"data": mark_points},
                "markLine": {"data": [mark_line] if mark_line else []}
            }],
            "title": {
                "text": "테슬라: 고점 뒤 -36%",
                "left": "center",
                "top": "10%",
                "textStyle": {
                    "fontSize": 44,
                    "color": "#f2f6fb"
                }
            },
            "grid": {
                "top": "20%",
                "bottom": "20%"
            }
        }, ensure_ascii=False)
        html = f"""
        <html>
        <head><style>body{{background:#070b14;}}.panel{{background:#0f1723;}}</style></head>
        <body>
        <div style="position:absolute;top:80px;left:0px;color:#CC0000;font-size:40px;">마켓 브리핑</div>
        <div style="position:absolute;top:80px;right:0px;color:#f2f6fb;font-size:40px;">뉴욕증시</div>
        <div style="position:absolute;top:80px;right:200px;color:#f6cf55;font-size:40px;">숫자로 읽는 세상</div>
        <div style="position:absolute;top:1440px;left:0px;width:100%;height:300px;background:#f2f6fb;color:#000000;font-size:64px;line-height:300px;text-align:center;">{line}</div>
        <div style="position:absolute;top:1740px;left:0px;width:100%;height:300px;background:#0f1723;color:#f2f6fb;font-size:42px;line-height:1.5;text-align:center;word-break:keep-all;">테슬라: 고점 뒤 -36%</div>
        <div style="position:absolute;top:1840px;left:0px;width:100%;text-align:center;font-size:24px;color:#9fb0c3;">투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다</div>
        <div id="chart" style="position:absolute;top:180px;left:0px;width:100%;height:1220px;"></div>
        <script type="text/javascript">
        {echarts_js}
        var chart = echarts.init(document.getElementById('chart'));
        chart.setOption({echarts_config});
        </script>
        </body>
        </html>
        """
    elif i == 3:
        series = data["tsla"]["series"]
        marks = data["tsla"]["marks"]
        stats = data["tsla"]["stats"]
        mark_points = []
        for mark in marks:
            pos = "top" if mark["label"] not in ["저점"] else "bottom"
            mark_points.append({
                "name": mark["label"],
                "coord": [mark["date"], mark["value"]],
                "symbol": "circle",
                "symbolSize": 8,
                "label": {
                    "show": True,
                    "formatter": f"{mark['label']}\n${mark['value']}",
                    "position": pos,
                    "textStyle": {
                        "color": "#f2f6fb",
                        "backgroundColor": "#CC0000"
                    }
                }
            })
        mark_line = None
        for mark in marks:
            if mark["label"] == "편입일":
                mark_line = {
                    "name": "편입일",
                    "xAxis": mark["date"],
                    "lineStyle": {
                        "type": "dashed",
                        "color": "#f6cf55"
                    }
                }
        echarts_config = json.dumps({
            "animation": False,
            "xAxis": {
                "type": "category",
                "data": [item[0] for item in series]
            },
            "yAxis": {
                "type": "value",
                "scale": True
            },
            "series": [{
                "name": "tsla",
                "type": "line",
                "data": [item[1] for item in series],
                "markPoint": {"data": mark_points},
                "markLine": {"data": [mark_line] if mark_line else []}
            }],
            "title": {
                "text": "테슬라: 고점 뒤 -36%",
                "left": "center",
                "top": "10%",
                "textStyle": {
                    "fontSize": 44,
                    "color": "#f2f6fb"
                }
            },
            "grid": {
                "top": "20%",
                "bottom": "20%"
            }
        }, ensure_ascii=False)
        html = f"""
        <html>
        <head><style>body{{background:#070b14;}}.panel{{background:#0f1723;}}</style></head>
        <body>
        <div style="position:absolute;top:80px;left:0px;color:#CC0000;font-size:40px;">마켓 브리핑</div>
        <div style="position:absolute;top:80px;right:0px;color:#f2f6fb;font-size:40px;">뉴욕증시</div>
        <div style="position:absolute;top:80px;right:200px;color:#f6cf55;font-size:40px;">숫자로 읽는 세상</div>
        <div style="position:absolute;top:1440px;left:0px;width:100%;height:300px;background:#f2f6fb;color:#000000;font-size:64px;line-height:300px;text-align:center;">{line}</div>
        <div style="position:absolute;top:1740px;left:0px;width:100%;height:300px;background:#0f1723;color:#f2f6fb;font-size:42px;line-height:1.5;text-align:center;word-break:keep-all;">{stats}</div>
        <div style="position:absolute;top:1840px;left:0px;width:100%;text-align:center;font-size:24px;color:#9fb0c3;">투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다</div>
        <div id="chart" style="position:absolute;top:180px;left:0px;width:100%;height:1220px;"></div>
        <script type="text/javascript">
        {echarts_js}
        var chart = echarts.init(document.getElementById('chart'));
        chart.setOption({echarts_config});
        </script>
        </body>
        </html>
        """
    else:
        html = f"<html><body>{line}</body></html>"
    return html

def render_html_to_image(html: str, output_path: str):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html)
        page.screenshot(path=output_path, full_page=True)
        browser.close()

def main():
    data = json.load(open(D / "data.json"))
    echarts_js = open(R / "echarts.min.js").read()
    photo_uri = "data:image/png;base64," + open(D / "photo.png", "rb").read().encode("base64")
    
    for i in range(4):
        line = open(D / f"line_{i}.txt").read()
        html = scene_html(i, line, data, echarts_js, photo_uri)
        render_html_to_image(html, f"output_{i}.png")

if __name__ == "__main__":
    main()
