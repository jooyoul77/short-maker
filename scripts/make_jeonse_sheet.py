"""12/22 전세난·토허제 연장 CNN 6컷 스틸 시안 + 시트. 실렌더·TTS·업로드 없음.
그래픽 강화 3종(카운팅·펄스링 / 핵심1곳 하이라이트·딤 / 모션 다크 배경·라이브 틱커)을 정지 프레임에 반영(애니메이션은 [주석]으로 표기)."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_ant_ndx_sheet as p1

D = R / "docs/reports/sian_jeonse_20261222"
box, PANEL, RED = p1._box, p1.PANEL, p1.RED
GOLD, DIM, MUTE = "color:#f6cf55;", "opacity:.28;filter:grayscale(.6);", "color:#9fb0c3;"
HEAD = ["금리 3.25% · 전세 +4.8%", "서울 전세지수 +4.8%", "전세 매물 경기 -24.3%", "매매는 3주 연속 하락", "월세 비중 52.0%", ""]
TICK = "기준금리 3.25% ▲ · 서울 전세지수 +4.8% ▲ · 경기 전세매물 -24.3% ▼ · 서울 매매 -0.10% ▼ · 월세 비중 52.0% ▲ · 토허제 ~2027-06-30 · "
AX = {"color": "#f2f6fb", "fontSize": 28}


def bg() -> str:  # 모션 다크 배경: 미세 그리드 + 글로우 + 상단 라이브 틱커(정지컷=위치 스냅샷)
    return ('<div style="position:absolute;inset:0;background:radial-gradient(circle at 20% 15%,rgba(204,0,0,.22),transparent 45%),'
            'radial-gradient(circle at 85% 70%,rgba(60,130,255,.20),transparent 50%),#070b14;"></div>'
            '<div style="position:absolute;inset:0;background-image:linear-gradient(rgba(150,180,220,.07) 1px,transparent 1px),'
            'linear-gradient(90deg,rgba(150,180,220,.07) 1px,transparent 1px);background-size:60px 60px;"></div>'
            '<div style="position:absolute;top:0;left:0;width:1080px;height:54px;background:#111a28;border-bottom:2px solid #CC0000;'
            'overflow:hidden;white-space:nowrap;font-size:26px;line-height:54px;color:#f2f6fb;">'
            f'<span style="color:#fff;background:#CC0000;padding:0 16px;margin-right:16px;font-weight:700;">LIVE</span>{TICK}{TICK}</div>')


def ring(cx: int, cy: int, r: int = 70) -> str:  # 변곡점 펄스 링(2겹)
    s = ""
    for k, a in enumerate((1, .45)):
        rr = r + k * 46
        s += (f'<div style="position:absolute;left:{cx - rr}px;top:{cy - rr}px;width:{2 * rr}px;height:{2 * rr}px;border-radius:50%;'
              f'border:6px solid rgba(255,90,90,{a});box-shadow:0 0 40px rgba(255,60,60,{a * .7});"></div>')
    return s


def note(top: int, t: str) -> str:  # 시안 전용 주석(렌더에는 안 들어감)
    return box(top, f"[시안주석] {t}", 22, "color:#7fe0a0;border:2px dashed #3fa36a;padding:6px;", 60, 960)


def chart(opt: dict, h: int, top: int, extra: str = "") -> str:
    return (f'<div id="chart" style="position:absolute;top:{top}px;left:40px;width:1000px;height:{h}px;{extra}"></div>'
            f"<script>{p1._load_echarts()}</script><script>echarts.init(document.getElementById('chart'))"
            f".setOption({json.dumps(opt, ensure_ascii=False)});</script>")


def lbl(**k):
    return {"show": True, "fontWeight": "bold", "color": "#fff", **k}


def scene(i: int, line: str) -> str:
    b = ""
    if i == 0:
        b += box(180, "속보", 64, RED + "width:240px;left:420px;font-weight:700;")
        b += box(300, "+4.8%", 300, "font-weight:700;color:#ff5a5a;text-shadow:0 0 60px rgba(255,60,60,.6);")
        b += ring(540, 470, 200)
        b += box(700, "서울 아파트 전세가격지수 · 지난달 대비", 44, GOLD)
        b += box(820, "기준금리 2.5% → <b style='color:#f6cf55'>3.25%</b> (3회 인상)", 52, PANEL + "padding:24px;", 80, 920)
        b += box(990, "토허제 6개월 연장 · 2027-06-30까지", 40, MUTE)
        b += note(1100, "숫자 0→4.8 카운트업 1.2초 + 줌 108% · 펄스링 '쿵' 효과음(저음 임팩트)")
    elif i == 1:
        opt = {"animation": False, "grid": {"left": 150, "right": 60, "top": 150, "bottom": 100},
               "xAxis": {"type": "category", "data": ["기준 시점", "지난달"], "axisLabel": {**AX, "fontSize": 36}},
               "yAxis": {"type": "value", "min": 100, "max": 112, "axisLabel": AX, "splitLine": {"lineStyle": {"color": "#233247"}}},
               "series": [{"type": "bar", "barWidth": 220, "label": lbl(fontSize=64, position="top"),
                           "data": [{"value": 104.532, "itemStyle": {"color": "#33445c", "opacity": .35}},
                                    {"value": 109.536, "itemStyle": {"color": "#ff5a5a", "shadowBlur": 40, "shadowColor": "#ff3b3b"}}]}]}
        b += box(190, "서울 아파트 전세가격지수", 48, "font-weight:700;") + chart(opt, 760, 270)
        b += ring(700, 560, 90)
        b += box(1060, "104.532 → 109.536", 56, GOLD + "border:3px solid #f6cf55;padding:12px;", 120, 840)
        b += box(1190, "출처 KB부동산 · 이번 컷 핵심=오른쪽 막대 1곳(나머지 딤)", 24, MUTE)
    elif i == 2:
        opt = {"animation": False, "grid": {"left": 60, "right": 60, "top": 110, "bottom": 130},
               "xAxis": {"type": "category", "data": ["서울\n22,800건", "경기\n18,449→13,962건"], "axisLabel": {**AX, "fontSize": 34, "lineHeight": 46}, "axisLine": {"show": False}},
               "yAxis": {"type": "value", "min": -30, "max": 3, "show": False},
               "series": [{"type": "bar", "barWidth": 240, "label": lbl(fontSize=72, position="bottom", formatter="{c}%"),
                           "data": [{"value": -5.8, "itemStyle": {"color": "#4a5a73", "opacity": .35}},
                                    {"value": -24.3, "itemStyle": {"color": "#ff5a5a", "shadowBlur": 40, "shadowColor": "#ff3b3b"}}]}]}
        b += box(190, "전세 매물 증감률", 48, "font-weight:700;") + chart(opt, 800, 260)
        b += box(1090, "경기 매물 4,487건 증발", 52, RED + "padding:18px;", 120, 840)
        b += box(1210, "출처 아실 · 서울 -5.8%는 딤 처리, 경기 -24.3%만 강조", 24, MUTE)
    elif i == 3:
        gu = [("송파", -0.76), ("강남", -0.45), ("서초", -0.27), ("서울 전체", -0.10)]
        opt = {"animation": False, "grid": {"left": 190, "right": 140, "top": 60, "bottom": 40},
               "yAxis": {"type": "category", "inverse": True, "data": [g for g, _ in gu], "axisLabel": {**AX, "fontSize": 44}, "axisLine": {"show": False}},
               "xAxis": {"type": "value", "min": -1, "max": 0, "show": False},
               "series": [{"type": "bar", "barWidth": 110, "label": lbl(fontSize=48, position="left", formatter="{c}%"),
                           "data": [{"value": v, "label": {"formatter": f"{v:.2f}%"}, "itemStyle": {"color": "#ff5a5a" if k == 0 else "#33445c", "opacity": 1 if k == 0 else .35,
                                                              "shadowBlur": 40 if k == 0 else 0, "shadowColor": "#ff3b3b"}} for k, (_, v) in enumerate(gu)]}]}
        b += box(190, "12월 둘째 주 매매가격 변동", 48, "font-weight:700;") + chart(opt, 760, 270)
        b += box(1060, "3주 연속 하락 · 11월 거래 3,526건 (-21.3%)", 42, GOLD + "border:3px solid #f6cf55;padding:12px;", 60, 960)
        b += box(1190, "전세는 오르는데 매매는 내린다 · 엇갈린 신호", 26, MUTE)
    elif i == 4:
        b += box(200, "11월 서울 임대차 계약", 48, "font-weight:700;")
        b += box(300, "52.0%", 300, "font-weight:700;color:#ff5a5a;text-shadow:0 0 60px rgba(255,60,60,.6);")
        b += ring(540, 470, 200)
        b += box(700, "월세 8,424건 vs 전세 7,765건", 52, PANEL + "padding:24px;", 80, 920)
        b += box(860, "내년 서울 입주 약 2.2만 가구 (올해 2.6만, <b style='color:#ff5a5a'>-15%</b>)", 40, MUTE)
        b += box(990, "월세 비중 = 신규 계약 건수 기준 · 전체 임대차 아님", 28, MUTE)
        b += note(1100, "52.0 카운트업 + 도넛 채움 · 변곡 펄스링")
    elif i == 5:
        card = ("background:rgba(10,16,28,.74);border:2px solid rgba(242,246,251,.22);border-radius:36px;height:720px;"
                "box-shadow:0 30px 80px rgba(0,0,0,.45);")
        b += box(500, "", 1, card, 70, 940)
        b += box(580, "토허제 ~2027-06-30 연장", 36, GOLD, 70, 940)
        b += box(690, "다음 이슈도<br>숫자로 먼저", 100, "font-weight:700;line-height:1.3;", 70, 940)
        b += box(1045, '<span style="display:inline-block;padding:24px 44px;border-radius:999px;background:#CC0000;font-weight:700;white-space:nowrap;">🔔 구독하고 받아보기</span>', 40, "", 70, 940)
    label = "position:absolute;top:80px;padding:8px 18px;font-size:40px;"
    header = (f'<div style="{label}left:40px;{RED}">부동산 브리핑</div>'
              f'<div style="{label}left:340px;background:#fff;color:#000;">전세·금리</div>'
              f'<div style="{label}right:40px;">숫자로 읽는 세상</div>')
    headline = "" if i == 5 else box(1440, HEAD[i], 56, "background:#fff;color:#000;font-weight:700;padding:14px;white-space:nowrap;")
    bottom = headline + box(1550, line, 34 if len(line) > 70 else 42, PANEL + "padding:18px 30px;line-height:1.35;")
    footer = box(1840, "투자 권유가 아닙니다 · 판단과 책임은 본인에게 있습니다", 24, MUTE, 0, 1080)
    return ('<html><head><meta charset="utf-8"><style>body{margin:0;background:#070b14;color:#f2f6fb;overflow:hidden;'
            "font-family:'Malgun Gothic';}</style></head><body>" + bg() + header + b + bottom + footer + "</body></html>")


def render() -> Path:
    out = D / "r1"
    out.mkdir(parents=True, exist_ok=True)
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    pngs = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(6):
            pg.set_content(scene(i, lines[i]), wait_until="load")
            pg.wait_for_timeout(300)
            f = out / f"cut{i + 1:02d}.png"
            pg.screenshot(path=str(f))
            pngs.append(f)
        br.close()
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sp = out / "sheet.jpg"
    sh.save(sp, quality=90)
    return sp


if __name__ == "__main__":
    print(render())
