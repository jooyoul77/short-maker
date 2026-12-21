"""앤트로픽 나스닥100 2편(첫날 결과) CNN 6컷 스틸 시안 + 시트. 1편 make_ant_ndx_sheet 의 헤더·푸터·스타일 재사용. 렌더·발행 없음."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_ant_ndx_sheet as p1

D = R / "docs/reports/sian_ant_ndx2_20261222"
HEAD = ["앤트로픽(ANT) 첫날 -4.24% 마감", "금 +12.8% → 월 장중 -11.9%", "하락 이유 2가지", "지수는 강보합, 종목은 약세",
        "종가 148.5달러 · 상장가 +79%", ""]
GOLD = "color:#f6cf55;"


def _chart(opt: dict, h: int = 860, top: int = 270) -> str:
    return (f'<div id="chart" style="position:absolute;top:{top}px;left:40px;width:1000px;height:{h}px;"></div>'
            f"<script>{p1._load_echarts()}</script><script>echarts.init(document.getElementById('chart'))"
            f".setOption({json.dumps(opt, ensure_ascii=False)});</script>")


AX = {"color": "#f2f6fb", "fontSize": 26}


def scene(i: int, line: str, yf: dict, photo: str) -> str:
    box, PANEL, RED = p1._box, p1.PANEL, p1.RED
    body = ""
    if i in (0, 5):
        body = (f'<img src="{photo}" style="position:absolute;top:0;left:0;width:1080px;height:1920px;object-fit:cover;">'
                '<div style="position:absolute;inset:0;background:linear-gradient(rgba(7,11,20,.9),rgba(7,11,20,.7) 50%,rgba(7,11,20,.95) 80%);"></div>')
    if i == 0:
        body += box(300, "속보", 70, RED + "width:240px;left:420px;font-weight:700;")
        body += box(420, "-4.24%", 280, "font-weight:700;color:#ff5a5a;")
        body += box(780, "장중 -11.9% → 종가 -4.24%", 56, PANEL + "padding:24px;", 80, 920)
        body += box(940, "앤트로픽(ANT) · 나스닥100(NDX) 편입 첫날", 40, GOLD)
    elif i == 1:
        def ser(day, name, color, width, dash, lab, off, mark=False):
            vals = [round(v, 2) for _, v in yf[day]]
            d = {"name": name, "type": "line", "symbol": "none", "z": 3 if mark else 2,
                 "lineStyle": {"width": width, "color": color, "type": dash}, "data": vals,
                 "itemStyle": {"color": color}}
            last = len(vals) - 1
            d["markPoint"] = {"symbol": "circle", "symbolSize": 1, "animation": False, "data": [{
                "coord": [last, vals[last]], "label": {
                    "show": True, "formatter": lab, "position": "left", "offset": off, "fontSize": 34,
                    "fontWeight": "bold", "color": "#000" if color != "#ff3b3b" else "#fff",
                    "backgroundColor": color, "padding": [8, 14], "borderRadius": 10}}]}
            if mark:
                lo = min(range(len(vals)), key=lambda k: vals[k])
                d["markPoint"]["data"].append({"coord": [lo, vals[lo]], "symbolSize": 26, "symbol": "circle",
                    "itemStyle": {"color": "#ff3b3b", "borderColor": "#fff", "borderWidth": 3},
                    "label": {"show": True, "formatter": "최저 $136.66 (-11.9%)", "position": "right",
                              "offset": [10, 56], "fontSize": 32, "fontWeight": "bold", "color": "#fff",
                              "backgroundColor": "#b00000", "padding": [6, 12], "borderRadius": 8}})
            return d
        times = [t[11:16] for t, _ in yf["2026-12-18"]]
        fri_lab, mon_lab = "금 12/18 (+12.8%)", "월 12/21 (-4.24%)"
        opt = {"animation": False,
               "legend": {"top": 0, "icon": "roundRect", "itemWidth": 90, "itemHeight": 20, "itemGap": 50,
                          "textStyle": {"color": "#fff", "fontSize": 36, "fontWeight": "bold"}},
               "grid": {"left": 130, "right": 40, "top": 90, "bottom": 130},
               "xAxis": {"type": "category", "data": times, "axisLabel": {**AX, "interval": 12, "margin": 36}},
               "yAxis": {"type": "value", "scale": True, "axisLabel": {**AX, "formatter": "${value}"},
                         "splitLine": {"lineStyle": {"color": "#233247"}}},
               "series": [ser("2026-12-18", fri_lab, "#3fd8ff", 5, "dashed", fri_lab, [-30, 30]),
                          ser("2026-12-21", mon_lab, "#ff3b3b", 8, "solid", mon_lab, [0, 190], True)]}
        body += box(190, "앤트로픽(ANT) 5분봉 · 금 vs 월", 44, "font-weight:700;") + _chart(opt, 820)
        for k, t in enumerate(["금 마감 +12.8% · 거래량 5.6억 주", "월 장중 최저 $136.66 (-11.9%)"]):
            body += box(1110 + k * 92, t, 40, GOLD + "border:3px solid #f6cf55;padding:10px;")
        body += box(1310, "출처 Yahoo Finance(yfinance) 5분봉 · 2026-12-22 조회", 22, "color:#9fb0c3;")
    elif i == 2:
        cards = [("① 셀온(재료 소멸)", "6거래일 +33.5% 선반영<br>금요일 패시브 매수 뒤 차익 매물"),
                 ("② DeClaude 논란", "차기 Claude Opus<br>외부 AI 사전학습 연구 제한 반발")]
        for k, (h, t) in enumerate(cards):
            body += box(300 + k * 480, f'<div style="font-size:64px;font-weight:700;margin-bottom:24px;">{h}</div>{t}', 46,
                        PANEL + "border-left:12px solid #CC0000;height:420px;padding:30px;display:flex;flex-direction:column;"
                        "align-items:center;justify-content:center;line-height:1.5;", 70, 940)
        body += box(1270, "원인은 보도 해석 · 확정 사실 아님", 28, "color:#9fb0c3;")
    elif i == 3:
        vals = [("앤트로픽\n(ANT)", -4.24, "#ff5a5a"), ("나스닥100\n(NDX)", 0.26, "#4ea1ff"), ("코어위브\n(CRWV)", -1.21, "#f6cf55")]
        opt = {"animation": False, "grid": {"left": 60, "right": 60, "top": 120, "bottom": 120},
               "xAxis": {"type": "category", "data": [v[0] for v in vals], "axisLabel": {**AX, "fontSize": 34, "lineHeight": 44}, "axisLine": {"show": False}},
               "yAxis": {"type": "value", "min": -5, "max": 1.5, "show": False},
               "series": [{"type": "bar", "barWidth": 190, "data": [{"value": v, "itemStyle": {"color": c}} for _, v, c in vals],
                           "label": {"show": True, "fontSize": 56, "fontWeight": "bold", "color": "#fff",
                                     "formatter": "{c}%", "position": "outside"}}]}
        body += box(190, "12/21 하루 등락률", 48, "font-weight:700;") + _chart(opt, 900, 260)
        body += box(1190, "나스닥100(NDX) 27,897.92<br>앤트로픽(ANT) 종가 $148.50 · 코어위브(CRWV) $54.84", 30, "color:#9fb0c3;")
    elif i == 4:
        opt = {"animation": False, "grid": {"left": 140, "right": 80, "top": 90, "bottom": 90},
               "xAxis": {"type": "category", "data": ["상장가", "12/18 종가", "12/21 종가"], "axisLabel": {**AX, "fontSize": 34}},
               "yAxis": {"type": "value", "min": 60, "max": 180, "axisLabel": {**AX, "formatter": "${value}"},
                         "splitLine": {"lineStyle": {"color": "#233247"}}},
               "series": [{"type": "line", "step": "end", "symbolSize": 26, "lineStyle": {"width": 6, "color": "#f2f6fb"},
                           "itemStyle": {"color": "#CC0000"}, "data": [83, 155.07, 148.5],
                           "label": {"show": True, "fontSize": 40, "color": "#fff", "position": "top", "formatter": "${c}"}}]}
        body += box(190, "앤트로픽(ANT) 상장가 대비 +78.9%", 46, "font-weight:700;") + _chart(opt, 520, 250)
        for k, (nm, t) in enumerate([("테슬라", "S&P500 편입 첫날<br><b style='font-size:60px;color:#ff5a5a'>-6.5%</b>"),
                                     ("스페이스X", "나스닥100 편입 첫날 -6.8%<br>8/5 저점 <b style='font-size:60px;color:#ff5a5a'>-32.5%</b>")]):
            body += box(790, f'<div style="font-size:34px;color:#f6cf55;font-weight:700;">과거 {nm}</div>{t}', 30,
                        PANEL + "height:220px;padding:14px;line-height:1.3;", 40 + k * 510, 490)
        body += box(1030, "추격 ✕ · 첫 실적 확인 후 분할 매수", 46, RED + "padding:18px;", 60, 960)
        body += box(1140, "테슬라·스페이스X 흔들림 ↔ ANT 대응법 동일 · 출처 Yahoo Finance 종가", 24, "color:#9fb0c3;")
    elif i == 5:
        card = ("background:rgba(10,16,28,.74);border:2px solid rgba(242,246,251,.22);border-radius:36px;"
                "height:720px;backdrop-filter:blur(10px);box-shadow:0 30px 80px rgba(0,0,0,.45);")
        body += box(500, "", 1, card, 70, 940)
        body += box(580, '<span style="display:inline-block;width:14px;height:14px;border-radius:50%;background:#CC0000;'
                    'margin-right:14px;vertical-align:middle;"></span>1편 + 2편 결과 확인 완료', 34,
                    GOLD + "letter-spacing:1px;", 70, 940)
        body += box(690, "다음 이슈도<br>숫자로 먼저", 100, "font-weight:700;line-height:1.3;", 70, 940)
        body += box(1045, '<span style="display:inline-block;padding:24px 44px;border-radius:999px;background:#CC0000;'
                    'font-weight:700;white-space:nowrap;">🔔 구독하고 받아보기</span>', 40, "", 70, 940)
    label = "position:absolute;top:80px;padding:8px 18px;font-size:40px;"
    header = (f'<div style="{label}left:40px;{RED}">마켓 브리핑</div>'
              f'<div style="{label}left:310px;background:#fff;color:#000;">뉴욕증시</div>'
              f'<div style="{label}right:40px;">숫자로 읽는 세상</div>')
    top = 1440 if i != 1 else 1440
    headline = "" if i == 5 else box(top, HEAD[i], 56, "background:#fff;color:#000;font-weight:700;padding:14px;white-space:nowrap;")
    bottom = headline + box(top + 110, line, 34 if len(line) > 100 else 42, PANEL + "padding:18px 30px;line-height:1.35;")
    footer = box(1840, "투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다", 24, "color:#9fb0c3;", 0, 1080)
    return ('<html><head><meta charset="utf-8"><style>body{margin:0;background:#070b14;color:#f2f6fb;overflow:hidden;'
            "font-family:'Malgun Gothic';}</style></head><body>"
            f"{body + header if i == 5 else header + body}{bottom}{footer}</body></html>")


def render(out: Path | None = None) -> Path:
    out = out or (D / "r3")
    out.mkdir(parents=True, exist_ok=True)
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    yf = json.loads((D / "yf_5m.json").read_text(encoding="utf-8"))
    photo = p1._load_photo_uri()
    pngs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(6):
            pg.set_content(scene(i, lines[i], yf, photo), wait_until="load")
            pg.wait_for_timeout(300)
            f = out / f"cut{i + 1:02d}.png"
            pg.screenshot(path=str(f))
            pngs.append(f)
        b.close()
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sp = out / "sheet.jpg"
    sh.save(sp, quality=90)
    return sp


if __name__ == "__main__":
    print(render())
