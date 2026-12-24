"""12/24 美 10년물 5.03% 시안: StoryGenNews 라인 CNN 스타일 6컷 스틸 + 시트 + HTML + sian_contract.json. 렌더(mp4)·업로드 없음."""
import base64, json, shutil, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_us3shock_sheet_v3 as V

SLUG = "econ_us10y_503_20261224"
PUB = R / "studio/fusion/remotion/public/news_us10y503_20261224"
OUT = R / "docs/reports/sian_us10y503_20261224"
PREV = Path(r"D:\shorts_preview") / SLUG
SRC_NASDAQ = R / "studio/fusion/remotion/public/news_econ_nasdaq_20261220"
V.PUB = PUB
V.TICKER = "DOW 50,106 +0.65%  |  US10Y 5.03%  |  1월 인상 85%  |  근원PCE 3.4%  |  USD/KRW 1,338"
V.MOTION = {1: "첫 프레임 반반 대비 · 숫자 카운트업 · 85% 배지 펀치인", 2: "막대 3개 아래→위 드로우 · 4.3% 강조",
            3: "라인 드로우 80.4→85.0 · 85% 펄스", 4: "좌 막대 상승 / 우 막대 상승 동시 · 5% 점선 와이프",
            5: "카드 3장 순차 슬라이드 · 공식/해석 배지", 6: "체크리스트 한 줄씩 등장 · 면책 페이드인"}
GREEN, RED, GOLD, GRAY = "#2ee59d", "#ff5a5a", "#f6cf55", "#9fb0c3"
box, chart, bar, frame = V.box, V.chart, V.bar, V.frame
CREDIT1 = "사진: NYSE (Arild Vågen, CC BY-SA 4.0, Wikimedia Commons)"
CREDIT3 = "사진: NYSE (Carlos Delgado, CC BY-SA 3.0, Wikimedia Commons)"


def badge(top, txt, color, left, w, size=40, fg="#05080f"):
    return box(top, txt, size, f"background:{color};color:{fg};font-weight:700;padding:8px 0;border-radius:10px;", left, w)


def uri(p):
    return "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()


def scene(i):
    if i == 1:
        top = (f'<div style="position:absolute;top:96px;left:0;width:1080px;height:790px;overflow:hidden;"><img src="{V.uri("nyse1.jpg")}" style="width:100%;height:100%;object-fit:cover;"></div>'
               f'<div style="position:absolute;top:96px;left:0;width:1080px;height:790px;background:rgba(5,60,40,.72);"></div>')
        bot = (f'<div style="position:absolute;top:886px;left:0;width:1080px;height:780px;background:linear-gradient(#5a0d0d,#2a0505);"></div>')
        inner = (top + bot
                 + badge(130, "사상 첫 돌파", GREEN, 40, 270, 36)
                 + box(250, "다우 50,106", 170, f"font-weight:700;color:{GREEN};text-shadow:0 6px 24px #000;")
                 + box(450, "(+0.65%)", 120, f"font-weight:700;color:{GREEN};text-shadow:0 6px 24px #000;")
                 + box(640, "다우존스 · 12/23 뉴욕 마감", 36, "color:#dff;text-shadow:0 3px 12px #000;")
                 + f'<div style="position:absolute;top:866px;left:0;width:1080px;height:40px;background:#fff;"></div>'
                 + box(930, "美 10년물", 80, f"font-weight:700;color:{RED};")
                 + box(1020, "5.03%", 260, "font-weight:700;color:#fff;text-shadow:0 6px 24px #000;")
                 + badge(1330, "1월 인상 확률 85%", GOLD, 140, 800, 78)
                 + box(1500, "2년물 4.865% · 30년물 5.427% · 엔/달러 161.8", 36, f"color:{GRAY};font-weight:700;"))
        return frame(1, inner, None, 0, "출처: 연합인포맥스 12/24 · CME 페드워치 · 美 재무부 · " + CREDIT1)
    if i == 2:
        o = bar(["3분기\n실질 GDP", "근원 PCE\n(11월)", "헤드라인\nPCE(11월)"], [4.3, 3.4, 3.8], [GREEN, RED, "#ff9f1a"], 0, 5, "전년비·연율 %", "성장 vs 물가")
        o["series"][0]["label"]["formatter"] = "{c}%"
        inner = (badge(120, "경제 과열 신호", RED, 40, 300, 34, "#fff")
                 + box(200, "4.3% vs 3.4%", 140, "font-weight:700;text-shadow:0 6px 24px #000;")
                 + box(430, "성장 3년 최고 · 근원 물가 3년 만에 최고", 40, f"color:{GOLD};font-weight:700;text-shadow:0 3px 12px #000;")
                 + chart(o, 520, 860)
                 + badge(1410, "실업수당 18.1만 건 · 57년 만에 최저", GREEN, 60, 960, 40))
        return frame(2, inner, ["capitol.jpg"], .8, "차트: 자체 제작 · 출처: BEA(PCE·GDP)·美 노동부 · 연합인포맥스 12/24 · 사진: US Capitol (PD)")
    if i == 3:
        o = {"animation": False, "title": {"text": "CME 페드워치 · 1월 +25bp 인상 확률", "left": 20, "top": 10, "textStyle": {"color": GOLD, "fontSize": 30}},
             "grid": {"left": 120, "right": 70, "top": 100, "bottom": 110},
             "xAxis": {"type": "category", "data": ["1주 전", "전일", "12/23"], "axisLabel": {**V.AX}, "axisLine": {"lineStyle": {"color": "#8aa"}}},
             "yAxis": {"type": "value", "min": 75, "max": 90, "interval": 5, "name": "% (축 75부터)", "nameTextStyle": {"color": GRAY, "fontSize": 24},
                       "axisLabel": {**V.AX, "fontSize": 26}, "splitLine": {"lineStyle": {"color": "#ffffff28"}}},
             "series": [{"type": "line", "data": [80.4, 82.7, 85.0], "symbolSize": 24, "lineStyle": {"width": 9, "color": GOLD}, "itemStyle": {"color": GOLD},
                         "label": {"show": True, "fontSize": 44, "fontWeight": "bold", "color": "#fff", "position": "top", "formatter": "{c}%"}}]}
        inner = (badge(120, "그래서", RED, 40, 220, 36, "#fff")
                 + box(200, "85%", 300, f"font-weight:700;color:{GOLD};text-shadow:0 6px 24px #000;")
                 + box(520, "1월 26~27일 FOMC · 금리 인상 가능성", 42, "font-weight:700;text-shadow:0 3px 12px #000;")
                 + chart(o, 620, 880)
                 + badge(1530, "해석: 시장 확률이지 연준 결정 아님", GRAY, 60, 960, 34))
        return frame(3, inner, ["chip.jpg"], .86, "차트: 자체 제작 · 출처: CME FedWatch (2026-12-23~24 보도) · 배경: 사진 대체 가능 슬롯")
    if i == 4:
        o1 = {"animation": False, "title": {"text": "주식 (등락률)", "left": 16, "top": 8, "textStyle": {"color": GREEN, "fontSize": 30}},
              "grid": {"left": 70, "right": 20, "top": 90, "bottom": 100},
              "xAxis": {"type": "category", "data": ["다우", "S&P", "나스닥"], "axisLabel": {**V.AX, "fontSize": 24}},
              "yAxis": {"type": "value", "min": 0, "max": 1.5, "axisLabel": {**V.AX, "fontSize": 22}, "splitLine": {"lineStyle": {"color": "#ffffff28"}}},
              "series": [{"type": "bar", "barWidth": 80, "data": [{"value": v, "itemStyle": {"color": GREEN}} for v in (0.65, 0.82, 1.14)],
                          "label": {"show": True, "position": "top", "fontSize": 30, "fontWeight": "bold", "color": "#fff", "formatter": "+{c}%"}}]}
        o2 = {"animation": False, "title": {"text": "국채 (금리)", "left": 16, "top": 8, "textStyle": {"color": RED, "fontSize": 30}},
              "grid": {"left": 70, "right": 20, "top": 90, "bottom": 100},
              "xAxis": {"type": "category", "data": ["2년", "10년", "30년"], "axisLabel": {**V.AX, "fontSize": 24}},
              "yAxis": {"type": "value", "min": 4, "max": 5.8, "axisLabel": {**V.AX, "fontSize": 22}, "splitLine": {"lineStyle": {"color": "#ffffff28"}}},
              "series": [{"type": "bar", "barWidth": 80, "data": [{"value": v, "itemStyle": {"color": RED}} for v in (4.865, 5.028, 5.427)],
                          "label": {"show": True, "position": "top", "fontSize": 28, "fontWeight": "bold", "color": "#fff", "formatter": "{c}%"},
                          "markLine": {"silent": True, "symbol": "none", "lineStyle": {"color": GOLD, "type": "dashed"}, "label": {"color": GOLD, "fontSize": 24, "formatter": "5%", "position": "insideStartTop"}, "data": [{"yAxis": 5}]}}]}
        inner = (box(120, "같은 날, 온도차", 80, "font-weight:700;text-shadow:0 4px 16px #000;")
                 + box(230, "주식은 웃고 · 국채는 울었다", 52, f"color:{GOLD};font-weight:700;text-shadow:0 3px 12px #000;")
                 + chart(o1, 340, 800, 30, 500, "c1") + chart(o2, 340, 800, 550, 500, "c2")
                 + box(1180, "금리 ↑ = 이미 산 채권 값 ↓", 56, "font-weight:700;background:rgba(7,11,20,.8);padding:18px;", 60, 960)
                 + badge(1330, "10년물 장중 5.042% · 30년물 5.427%", RED, 60, 960, 38, "#fff")
                 + box(1450, "'울었다'는 비유 · 채권값 하락은 금리 상승의 일반 원리(해석)", 28, f"color:{GRAY};"))
        return frame(4, inner, ["chip.jpg"], .88, "차트: 자체 제작 · 출처: 연합인포맥스 12/24 · 美 재무부 일드커브")
    if i == 5:
        def card(top, tag, tc, big, label, sub):
            return (f'<div style="position:absolute;top:{top}px;left:50px;width:980px;height:230px;background:rgba(10,18,32,.9);border-left:14px solid {tc};border-radius:14px;"></div>'
                    + box(top + 14, tag, 30, f"background:{tc};color:#05080f;font-weight:700;padding:4px 0;border-radius:8px;", 80, 130)
                    + box(top + 14, label, 40, "font-weight:700;text-align:left;", 240, 760)
                    + box(top + 78, big, 50, f"font-weight:700;color:{tc};", 70, 940)
                    + box(top + 190, sub, 28, f"color:{GRAY};", 70, 940))
        inner = (box(120, "내 지갑 팩트체크", 70, "font-weight:700;text-shadow:0 4px 16px #000;")
                 + box(215, "한국은행 12월 소비자동향조사 (12/24)", 34, f"color:{GOLD};font-weight:700;")
                 + card(300, "공식", GREEN, "원/달러 1,338원대 · 엔/달러 161엔대", "환율", "달러인덱스 106.4 안팎")
                 + card(550, "공식", GREEN, "금리수준전망지수 128 (+4p)", "금리 전망", "소비자심리 CCSI 102.0 (-1.1p) · 8개월 최저")
                 + card(800, "공식", GREEN, "주택가격전망 106 (-12p)", "집값 전망", "9개월 최대 하락")
                 + card(1050, "해석", GOLD, "美 금리↑ → 내 대출 부담?", "가정값", "한국 대출금리는 한은·시장금리에 연동 · 영향은 간접")
                 + box(1330, "확정 아님 · 시차·경로에 따라 다릅니다", 36, f"color:{GRAY};"))
        return frame(5, inner, ["capitol.jpg"], .9, "출처: 한국은행 소비자동향조사 12월(12/24 06:00) · 연합인포맥스 · 사진 슬롯: 서울 금융가 대체 가능(CC)")
    inner = (box(150, "정리: 확정 vs 미확정", 62, "font-weight:700;text-shadow:0 3px 12px #000;")
             + box(290, "✔ 확정 · 다우 5만 · 10년물 5.03%<br>근원 PCE 3.4%", 40, f"color:{GREEN};font-weight:700;background:rgba(7,11,20,.78);padding:20px;", 60, 960)
             + box(470, "? 85%는 선물시장 확률", 52, f"color:{GOLD};font-weight:700;background:rgba(7,11,20,.78);padding:20px;", 60, 960)
             + box(640, "✖ 미확정 · 1/26~27 FOMC 결정 · 내 대출 영향", 42, f"color:{RED};font-weight:700;background:rgba(7,11,20,.78);padding:20px;", 60, 960)
             + box(840, "다음 변수는 1월 FOMC", 56, f"color:#05080f;background:{GOLD};font-weight:700;padding:14px;", 100, 880)
             + box(1000, "설명란에서 출처 확인", 40, "text-shadow:0 3px 12px #000;")
             + box(1240, "투자 권유 아닙니다 · 시안(본 렌더 전)", 32, f"color:{GRAY};"))
    return frame(6, inner, ["nyse3.jpg"], .78, CREDIT3)


def render():
    OUT.mkdir(parents=True, exist_ok=True); PREV.mkdir(parents=True, exist_ok=True); PUB.mkdir(parents=True, exist_ok=True)
    for n, s in (("nyse1.jpg", "S1_01.jpg"), ("nyse3.jpg", "S3_01.jpg")):
        shutil.copy(SRC_NASDAQ / s, PUB / n)
    for n in ("capitol.jpg", "chip.jpg"):
        shutil.copy(R / "studio/fusion/remotion/public/news_us3shock_20261223" / n, PUB / n)
    pngs = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(1, 7):
            pg.set_content(scene(i), wait_until="load"); pg.wait_for_timeout(600)
            f = PREV / f"cut{i:02d}.png"; pg.screenshot(path=str(f)); pngs.append(f)
        b.close()
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sh.save(PREV / "sheet_sian_20261224.jpg", quality=90); sh.save(OUT / "sheet_sian_20261224.jpg", quality=90)
    return pngs


if __name__ == "__main__":
    print(render())
