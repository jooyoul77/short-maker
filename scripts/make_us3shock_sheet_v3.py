"""12/23 美 3중 충격 시안 v3: 검은 텍스트 카드 0 · 실사 PD/CC0 or ECharts 축차트 or 지도 스틸 · 티커 1줄 · 모션 표기. 렌더·발행 없음."""
import base64, json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_ant_ndx_sheet as p1

PUB = R / "studio/fusion/remotion/public/news_us3shock_20261223"
OUT = R / "docs/reports/sian_us3shock_20261223"
PREV = Path(r"D:\shorts_preview")
TICKER = "NVDA -4.60%  |  SOX -4.57%  |  WTI $84.34 +3.3%  |  US10Y 5.01%  |  CB 92.2"
WORLD = (R / "tmp/s6088v2/world.svg").read_text(encoding="utf8")
WORLD = WORLD[WORLD.index("<svg"):]
ECH = p1._load_echarts()
GRAY, GOLD = "#9fb0c3", "#f6cf55"
AX = {"color": "#f2f6fb", "fontSize": 28}
MOTION = {1: "slow zoom · 반도체 칩 실사 + 막대 상승 드로우", 2: "slow zoom · 의사당 실사 → 등급 사다리 하강",
          3: "slow zoom · 호르무즈 실사 + 막대 드로우", 4: "ECharts 라인 드로우 · 축 눈금 페이드인",
          5: "지도 줌인 · 미국→한국 화살표 드로우", 6: "slow zoom · 배지 펀치인 + 2편 예고 페이드"}


def uri(n):
    return "data:image/jpeg;base64," + base64.b64encode((PUB / n).read_bytes()).decode()


def box(top, txt, size, style="", left=60, w=960):
    return p1._box(top, txt, size, style, left, w)


def frame(i, inner, bgs=None, alpha=.55, src=""):
    bg = ""
    if bgs:
        h = 1920 // len(bgs)
        bg = "".join(f'<img src="{uri(n)}" style="position:absolute;top:{k*h}px;left:0;width:1080px;height:{h}px;object-fit:cover;">' for k, n in enumerate(bgs))
        bg += f'<div style="position:absolute;inset:0;background:rgba(7,11,20,{alpha});"></div>'
    top = (f'<div style="position:absolute;top:0;left:0;width:1080px;height:96px;background:linear-gradient(#05080fdd,#05080f00);"></div>'
           + box(28, f"마켓 브리핑 · 컷 {i}/6", 30, "color:#fff;font-weight:700;background:#CC0000;padding:6px 18px;", 40, 330))
    foot = (box(1742, "▶ 모션: " + MOTION[i], 28, f"color:{GOLD};font-weight:700;")
            + (box(1790, src, 20, f"color:#7f8ea3;", 20, 1040) if src else "")
            + f'<div style="position:absolute;left:0;top:1850px;width:1080px;height:56px;background:#05080f;border-top:2px solid #CC0000;'
              f'color:{GOLD};font-size:25px;font-weight:700;line-height:54px;text-align:center;white-space:nowrap;">{TICKER}</div>')
    return (f'<html><head><meta charset="utf-8"></head><body style="margin:0;width:1080px;height:1920px;background:#0b1424;color:#f2f6fb;'
            f"font-family:'Malgun Gothic';position:relative;overflow:hidden;\">{bg}{top}{inner}{foot}</body></html>")


def chart(opt, top, h, left=40, w=1000, cid="c"):
    return (f'<div id="{cid}" style="position:absolute;top:{top}px;left:{left}px;width:{w}px;height:{h}px;background:rgba(7,11,20,.72);border-radius:12px;"></div>'
            f"<script>{ECH}</script><script>echarts.init(document.getElementById('{cid}')).setOption({json.dumps(opt, ensure_ascii=False)});</script>")


def bar(cats, vals, cols, lo, hi, unit, name, extra=None, rot=0):
    o = {"animation": False, "title": {"text": name, "left": 20, "top": 10, "textStyle": {"color": GOLD, "fontSize": 30}},
         "grid": {"left": 120, "right": 50, "top": 90, "bottom": 110},
         "xAxis": {"type": "category", "data": cats, "axisLabel": {**AX, "lineHeight": 38, "rotate": rot, "interval": 0, "fontSize": 24}, "axisLine": {"lineStyle": {"color": "#8aa"}}},
         "yAxis": {"type": "value", "min": lo, "max": hi, "name": unit, "nameTextStyle": {"color": GRAY, "fontSize": 26}, "axisLabel": {**AX, "fontSize": 26},
                   "splitLine": {"lineStyle": {"color": "#ffffff28"}}},
         "series": [{"type": "bar", "barWidth": 110, "data": [{"value": v, "itemStyle": {"color": c}} for v, c in zip(vals, cols)],
                     "label": {"show": True, "fontSize": 36, "fontWeight": "bold", "color": "#fff", "position": "top" if lo >= 0 else "bottom"}}]}
    return o


def map_html():
    css = "<style>#us,#us *{fill:#f6cf55!important}#kr,#kr *,#jp,#jp *{fill:#ff5c5c!important}svg.map path{fill:#27405f}</style>"
    s = WORLD.replace("<svg", '<svg class="map" viewBox="330 200 2000 560" preserveAspectRatio="xMidYMid meet" style="position:absolute;top:360px;left:0;width:1080px;height:860px;"', 1)
    s = s.replace('width="2754" height="1398"', "", 1)
    US, KR = (520, 340), (2221, 389)
    ex = ('<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0L8,4L0,8z" style="fill:#ff5c5c!important"/></marker></defs>'
          f'<path d="M{US[0]},{US[1]} Q1350,40 {KR[0]},{KR[1]}" style="fill:none!important;stroke:#ff5c5c;stroke-width:8;stroke-dasharray:24 12" marker-end="url(#ar)"/>'
          f'<circle cx="{US[0]}" cy="{US[1]}" r="18" style="fill:#f6cf55!important;stroke:#fff;stroke-width:4"/>'
          f'<circle cx="{KR[0]}" cy="{KR[1]}" r="18" style="fill:#ff5c5c!important;stroke:#fff;stroke-width:4"/>'
          '<text x="520" y="290" text-anchor="middle" font-size="56" font-weight="900" style="fill:#fff!important;stroke:#000;stroke-width:6;paint-order:stroke">미국</text>'
          '<text x="2150" y="470" text-anchor="middle" font-size="56" font-weight="900" style="fill:#fff!important;stroke:#000;stroke-width:6;paint-order:stroke">한국</text>')
    return css + s.replace("</svg>", ex + "</svg>")


def scene(i):
    if i == 1:
        o = bar(["필라델피아\n반도체", "엔비디아", "나스닥\n종합", "S&P\n500", "다우"], [-4.57, -4.6, -1.08, -0.42, -0.04],
                ["#ff4d4d", "#ff4d4d", "#ff9f1a", "#ffb84d", "#c9b27a"], -6, 0, "등락률(%)", "12/22 美 증시 등락률")
        o["series"][0]["label"]["formatter"] = "{c}%"
        inner = (box(120, "속보", 56, "background:#CC0000;font-weight:700;width:200px;left:440px;padding:6px;", 440, 200)
                 + box(210, "-4.57%", 230, "font-weight:700;color:#ff5a5a;text-shadow:0 6px 24px #000;")
                 + box(500, "필라델피아 반도체지수 · 악재 3중 충격", 44, "font-weight:700;text-shadow:0 3px 12px #000;")
                 + chart(o, 640, 960))
        return frame(1, inner, ["chip.jpg"], .62, "차트: 자체 제작 · 출처: 뉴스핌 2026-12-23 · 사진: Microchip PIC16C63 (CC0, Wikimedia Commons)")
    if i == 2:
        inner = (box(120, "① 美 하원 수출통제법", 52, f"color:{GOLD};font-weight:700;text-shadow:0 3px 12px #000;")
                 + box(200, "331 : 0", 220, "font-weight:700;text-shadow:0 6px 24px #000;")
                 + box(470, "상원 20일 만장일치 · 트럼프 서명 대기", 36, "text-shadow:0 3px 12px #000;")
                 + box(600, "② S&P 엔비디아 신용등급", 52, f"color:{GOLD};font-weight:700;text-shadow:0 3px 12px #000;")
                 + box(680, '<span style="color:#cfd8e3">AA</span> → <span style="color:#ff5a5a">AA-</span>', 190, "font-weight:700;white-space:nowrap;text-shadow:0 6px 24px #000;")
                 + box(930, "전망 '부정적' · 사유: 내부통제·경영진 감독 결함", 38, "font-weight:700;text-shadow:0 3px 12px #000;background:rgba(7,11,20,.7);padding:16px;", 60, 960)
                 + box(1080, "2031년 만기 회사채 수익률 5.71% (+8bp)", 44, "color:#ff9b9b;font-weight:700;background:rgba(7,11,20,.7);padding:16px;", 60, 960))
        return frame(2, inner, ["capitol.jpg"], .5, "자체 재구성 · S&P 원문 캡처 아님 · 출처: 뉴스핌 2026-12-23 · 사진: US Capitol west front (Public domain, Wikimedia Commons)")
    if i == 3:
        o = bar(["전일 종가\n(역산·계산값)", "12/22 종가"], [81.65, 84.34], ["#8a96a8", "#ff9f1a"], 0, 100, "달러/배럴", "WTI 근월물 (USD/bbl)")
        o["series"][0]["label"]["formatter"] = "${c}"
        o["series"][0]["barWidth"] = 220
        inner = (box(120, "③ 호르무즈 유조선 4척 피격 (IRGC 발표)", 42, "font-weight:700;text-shadow:0 3px 12px #000;")
                 + box(200, "+3.3%", 260, "font-weight:700;color:#ff9f1a;text-shadow:0 6px 24px #000;")
                 + chart(o, 560, 900, 60, 960))
        return frame(3, inner, ["hormuz.jpg"], .66, "출처: 뉴스핌(WSJ 인용) · 전일값=84.34÷1.033 계산 · 사진: USS Taylor, Strait of Hormuz (DPLA, Public domain)")
    if i == 4:
        o = {"animation": False, "title": {"text": "콘퍼런스보드 소비자신뢰지수", "left": 20, "top": 10, "textStyle": {"color": GOLD, "fontSize": 30}},
             "grid": {"left": 120, "right": 70, "top": 100, "bottom": 110},
             "xAxis": {"type": "category", "data": ["11월(수정)", "12월 예상", "12월 실제"], "axisLabel": {**AX}, "axisLine": {"lineStyle": {"color": "#8aa"}}},
             "yAxis": {"type": "value", "min": 80, "max": 110, "interval": 5, "name": "지수 (축 80부터)", "nameTextStyle": {"color": GRAY, "fontSize": 24},
                       "axisLabel": {**AX, "fontSize": 26}, "splitLine": {"lineStyle": {"color": "#ffffff28"}}},
             "series": [{"type": "line", "data": [102.4, 102.0, 92.2], "symbolSize": 22, "lineStyle": {"width": 8, "color": "#ff5a5a"}, "itemStyle": {"color": "#ff5a5a"},
                         "label": {"show": True, "fontSize": 44, "fontWeight": "bold", "color": "#fff", "position": "top", "formatter": "{c}"},
                         "markLine": {"silent": True, "symbol": "none", "lineStyle": {"color": GOLD, "type": "dashed"}, "label": {"color": GOLD, "fontSize": 24, "formatter": "11월 수준", "position": "insideEndTop"}, "data": [{"yAxis": 102.4}]}}]}
        inner = (box(120, "④ 소비자신뢰 급락", 52, f"color:{GOLD};font-weight:700;text-shadow:0 3px 12px #000;")
                 + box(200, "102.4 → 92.2", 150, "font-weight:700;color:#ff5a5a;text-shadow:0 6px 24px #000;")
                 + box(390, "-10.2p · 2020년 4월 이후 최대 낙폭 · 나스닥 -1.08%", 36, "font-weight:700;text-shadow:0 3px 12px #000;")
                 + chart(o, 500, 1000))
        return frame(4, inner, ["capitol.jpg"], .8, "차트: 자체 제작 · 출처: 뉴스핌 2026-12-23(컨퍼런스보드) · 배경: US Capitol (PD)")
    if i == 5:
        inner = (box(120, "한국도 남의 일이 아닙니다", 56, "font-weight:700;text-shadow:0 3px 12px #000;")
                 + box(210, "동맹국 150일 안에 대중 장비 규제 일치 요구", 40, f"color:{GOLD};font-weight:700;")
                 + map_html()
                 + box(1260, "삼성·SK 중국 공장 예외 → <span style='color:#ff9f1a'>미확인</span>", 54, "font-weight:700;background:rgba(7,11,20,.78);padding:20px;", 60, 960)
                 + box(1410, "해석: 기름값·이자는 시차를 두고 올 수 있습니다", 36, f"color:{GRAY};background:rgba(7,11,20,.78);padding:14px;", 60, 960))
        return frame(5, inner, None, 0, "지도: BlankMap-World (Wikimedia Commons, 퍼블릭도메인) · 화살표는 개념도 · 출처: 뉴스핌 2026-12-23")
    inner = (box(150, "오늘 밤 美 11월 PCE가 변수", 46, f"color:{GOLD};font-weight:700;text-shadow:0 3px 12px #000;")
             + box(330, "“국내 증시 방향은?”", 112, "font-weight:700;background:#CC0000;padding:34px 16px;border-radius:20px;line-height:1.25;box-shadow:0 10px 40px #000;")
             + box(760, "삼성전자·SK하이닉스는 버틸까?", 52, "font-weight:700;text-shadow:0 3px 12px #000;")
             + box(900, "2편 예고", 56, f"color:#05080f;background:{GOLD};font-weight:700;padding:10px;width:340px;left:370px;", 370, 340)
             + box(1010, "장 마감 직후 + PCE 결과까지 이어 갑니다", 38, "text-shadow:0 3px 12px #000;")
             + box(1240, "확정된 건 없습니다 · 법안은 대통령 서명 전<br>투자 권유 아닙니다 · 출처는 설명란", 32, f"color:{GRAY};line-height:1.5;"))
    return frame(6, inner, ["chip.jpg", "capitol.jpg"], .7, "사진: Microchip PIC16C63 (CC0) · US Capitol west front (PD) · Wikimedia Commons")


def render():
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = R / "tmp/us3shock_v3"; tmp.mkdir(parents=True, exist_ok=True)
    pngs = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(1, 7):
            pg.set_content(scene(i), wait_until="load"); pg.wait_for_timeout(500)
            f = tmp / f"v3_cut{i:02d}.png"; pg.screenshot(path=str(f)); pngs.append(f)
        b.close()
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    for d in (OUT, PREV):
        sh.save(d / ("sheet_v3.jpg" if d == OUT else "econ_us3shock_20261223_sheet_v3.jpg"), quality=90)
    return PREV / "econ_us3shock_20261223_sheet_v3.jpg"


if __name__ == "__main__":
    print(render())
