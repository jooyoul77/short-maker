"""12/24 美 10년물 5.03% 쇼츠 전용 v2 시안: 8컷(컷당 7초 안팎·56초), 초대형 숫자·텍스트 최소. 스틸+시트+계약서만, 렌더(mp4)·업로드 없음."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

OUT = Path(r"D:\shorts_preview\econ_us10y_503_20261224\v2_shorts")
G, RD, GOLD, GR = "#2ee59d", "#ff5a5a", "#f6cf55", "#9fb0c3"


def t(top, txt, size, color="#fff", extra=""):
    return (f'<div style="position:absolute;top:{top}px;left:0;width:1080px;text-align:center;font-size:{size}px;font-weight:800;'
            f'color:{color};line-height:1.1;text-shadow:0 6px 24px #000;{extra}">{txt}</div>')


def page(inner, bg="#0b1424", n=0):
    tag = (f'<div style="position:absolute;top:30px;right:36px;font-size:30px;color:#fff;background:#CC0000;padding:4px 16px;font-weight:700">{n}/8</div>')
    return (f'<html><head><meta charset="utf-8"></head><body style="margin:0;width:1080px;height:1920px;background:{bg};'
            f"font-family:'Malgun Gothic';position:relative;overflow:hidden;\">{tag}{inner}</body></html>")


def half(top, h, col, txt, num, sub=""):
    return (f'<div style="position:absolute;top:{top}px;left:0;width:1080px;height:{h}px;background:{col};"></div>')


CUTS = [  # (시간, 컷 역할, 나레이션, html)
    ("0-6", "훅 · 세로 반반 대비", "다우는 오르고, 국채금리는 5%를 넘었습니다.",
     '<div style="position:absolute;top:0;left:0;width:1080px;height:960px;background:linear-gradient(#04301f,#0a5a3a);"></div>'
     '<div style="position:absolute;top:960px;left:0;width:1080px;height:960px;background:linear-gradient(#6a0d0d,#2a0505);"></div>'
     '<div style="position:absolute;top:950px;left:0;width:1080px;height:20px;background:#fff;"></div>'
     + t(210, "다우", 130, "#d6ffe9") + t(350, "50,106", 270, G)
     + t(1110, "10년물", 130, "#ffd6d6") + t(1250, "5.03%", 300, "#fff")),
    ("6-13", "주식 웃고 국채 울고", "주식은 웃었고, 국채는 울었습니다. 금리가 오르면 채권값은 떨어집니다.",
     t(300, "주식 ↑", 260, G) + t(680, "국채", 150, RD) + t(850, "금리 ↑", 260, RD)
     + t(1250, "금리↑ = 채권값↓", 90, GOLD)),
    ("13-20", "원인 1 · 일자리", "일자리 지표가 너무 튼튼했습니다. 실업수당 청구는 18만 1천 건, 1969년 이후 최저 수준입니다.",
     t(300, "실업수당 청구", 100, GR) + t(480, "18.1만", 330, G) + t(900, "1969년 이후", 130, "#fff") + t(1060, "최저 수준", 130, GOLD)),
    ("20-27", "원인 2 · 인상 확률", "그래서 시장은 1월 금리 인상 가능성을 약 85%로 봅니다.",
     t(320, "1월 금리 인상", 110, "#fff") + t(480, "85%", 470, GOLD) + t(1020, "CME 선물시장 확률", 70, GR)),
    ("27-34", "확률 ≠ 확정", "다만 이건 시장 확률이지, 연준이 정한 게 아닙니다.",
     t(420, "85%", 300, GOLD) + t(760, "=", 150, GR) + t(960, "시장 예상", 190, "#fff") + t(1200, "연준 결정 아님", 110, RD)),
    ("34-41", "한국 연결 · 금리 전망", "한국 소비자도 금리가 오를 거라 보는 쪽이 늘었습니다.",
     t(360, "금리 오를 것", 120, "#fff") + t(520, "+4p", 400, RD) + t(1080, "한국은행 금리전망지수 128", 62, GR)),
    ("41-48", "내 대출", "미국 금리가 내 대출로 번질지는 간접적이라 지켜봐야 합니다.",
     t(380, "美 금리 ↑", 170, GOLD) + t(620, "↓", 200, GR) + t(900, "내 대출?", 250, "#fff") + t(1250, "영향은 간접적 · 지켜볼 일", 70, GR)),
    ("48-56", "한 줄 결론", "내 대출이 변동금리인지, 먼저 확인해 두세요.",
     t(400, "내 대출", 150, "#fff") + t(580, "변동금리?", 190, GOLD, "white-space:nowrap;") + t(960, "1월 26~27일 FOMC 전에", 80, "#fff")
     + t(1090, "먼저 확인", 160, G) + t(1480, "투자 권유 아님 · 출처는 설명란", 40, GR)),
]


def main():
    pngs = []
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i, (_, _, _, html) in enumerate(CUTS, 1):
            pg.set_content(page(html if i == 1 else f'<div style="position:absolute;top:130px;left:0;width:1080px">{html}</div>', n=i), wait_until="load"); pg.wait_for_timeout(300)
            f = OUT / f"cut{i:02d}_v2.png"; pg.screenshot(path=str(f)); pngs.append(f)
        b.close()
    sh = Image.new("RGB", (1620, 1440), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((405, 720), Image.LANCZOS), (k % 4 * 405, k // 4 * 720))
    sh.save(OUT / "sheet_v2.jpg", quality=90)
    (OUT / "script_v2.txt").write_text("\n".join(c[2] for c in CUTS), encoding="utf-8")


if __name__ == "__main__":
    main()
