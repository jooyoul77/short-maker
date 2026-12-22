"""12/23 美 3중 충격 시안 v2: v1 레이아웃 유지 + CC/PD 실사 배경 + CDS + 티커 바 + 2편 훅. 렌더·발행 없음."""
import base64, json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_us3shock_sheet as v1
import make_ant_ndx_sheet as p1

OUT = v1.OUT
PUB = R / "studio/fusion/remotion/public/news_us3shock_20261223"
TICKER = "NVDA -4.60%  |  SOX -4.57%  |  WTI $84.34 +3.3%  |  US10Y 5.01%  |  CB 92.2"
HOOK = "오늘 국내장 삼성전자·SK하이닉스는 버틸까? 장 마감 직후 + 오늘 밤 美 11월 PCE 결과까지 2편으로 이어 갑니다!"
CREDIT = {"Capitol": "United States Capitol - west front.jpg (Public domain, Wikimedia Commons)",
          "Chip": "Microchip Technology PIC16C63 EPROM (CC0, Wikimedia Commons)",
          "Hormuz": "USS Taylor passes tanker, Strait of Hormuz, DPLA (Public domain, Wikimedia Commons)"}


def uri(name):
    return "data:image/jpeg;base64," + base64.b64encode((PUB / name).read_bytes()).decode()


def bg(imgs, alpha=.62):
    h = 1920 // len(imgs)
    s = "".join(f'<img src="{u}" style="position:absolute;top:{k*h}px;left:0;width:1080px;height:{h}px;object-fit:cover;">'
                for k, u in enumerate(imgs))
    return (f'<div style="position:absolute;inset:0;overflow:hidden;">{s}</div>'
            f'<div style="position:absolute;inset:0;background:rgba(7,11,20,{alpha});"></div>')


def bars():
    st = ("position:absolute;left:0;width:1080px;height:52px;background:#05080f;border-{e}:2px solid #CC0000;"
          "color:#f6cf55;font-size:24px;font-weight:700;line-height:52px;text-align:center;white-space:nowrap;letter-spacing:1px;")
    return (f'<div style="{st.format(e="bottom")}top:0;">{TICKER}</div>'
            f'<div style="{st.format(e="top")}top:1868px;">{TICKER}</div>')


def scene(i, line, photo):
    h = v1.scene(i, line, photo)
    b = p1._box
    if i == 1:
        h = h.replace("<body>", "<body>" + bg([uri("capitol.jpg"), uri("chip.jpg")]), 1)
        h = h.replace(b(1380, "엔비디아 주가 당일 -4.6%", 28, v1.GRAY), "")
        extra = (b(1336, "엔비디아 -4.6% · 5Y CDS +147bp → 126.852 (CNBC 인용)", 28, "color:#ff9b9b;font-weight:700;")
                 + b(1384, "2031년 만기 회사채 수익률 5.71%", 28, v1.GRAY))
        h = h.replace("</body>", extra + "</body>")
    elif i == 2:
        h = h.replace("<body>", "<body>" + bg([uri("hormuz.jpg")], .72), 1)
    elif i == 5:
        h = h.replace("</body>", b(900, HOOK, 34, "color:#f6cf55;font-weight:700;line-height:1.4;padding:0 20px;", 70, 940)
                      .replace("top:900px", "top:930px") + "</body>")
        h = h.replace("top:1060px", "top:1090px")
    h = h.replace("</body>", bars() + "</body>")
    if i in (1, 2):
        c = "사진: " + (CREDIT["Capitol"].split(" (")[0] + " · " + CREDIT["Chip"].split(" (")[0] if i == 1 else CREDIT["Hormuz"].split(",")[0])
        h = h.replace("</body>", f'<div style="position:absolute;top:1815px;left:20px;font-size:18px;color:#7f8ea3;">{c} (PD/CC0 · Wikimedia Commons)</div></body>')
    return h


def cnn_card():
    html = ('<html><head><meta charset="utf-8"></head><body style="margin:0;width:1080px;height:1920px;background:#070b14;color:#f2f6fb;'
            "font-family:'Malgun Gothic';position:relative;overflow:hidden;\">"
            + bars()
            + p1._box(130, "CNN 인용 컷 · S&P 신용등급", 40, "background:#CC0000;font-weight:700;padding:12px;", 160, 760)
            + p1._box(300, "S&P Global Ratings", 60, "font-weight:700;color:#f6cf55;")
            + p1._box(420, "NVIDIA 장기 신용등급", 48, v1.GRAY)
            + p1._box(560, '<span style="color:#9fb0c3">AA</span> → <span style="color:#ff5a5a">AA-</span>', 200, "font-weight:700;white-space:nowrap;")
            + p1._box(900, "전망: 부정적 (Negative)", 64, "font-weight:700;color:#ff9f1a;")
            + p1._box(1060, "사유: 내부통제·경영진 감독 결함<br>수출통제 위반 및 조사 위험", 44, "line-height:1.5;background:#0f1723;padding:30px;", 80, 920)
            + p1._box(1330, "5Y CDS +147bp → 126.852 (CNBC)<br>2031년 만기 회사채 수익률 5.71%", 40, "line-height:1.5;color:#ff9b9b;font-weight:700;")
            + p1._box(1560, "자체 재구성 카드 · S&P 원문 캡처 아님<br>출처: 뉴스핌 2026-12-23 · CNBC(CDS)", 30, v1.GRAY + "line-height:1.5;")
            + "</body></html>")
    return html


def render():
    OUT.mkdir(parents=True, exist_ok=True)
    lines = (v1.D / "script.txt").read_text(encoding="utf-8").splitlines()
    (v1.D / "script_v2.txt").write_text("\n".join(lines[:5] + [lines[5] + " " + HOOK]) + "\n", encoding="utf-8")
    photo = p1._load_photo_uri()
    pngs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(6):
            pg.set_content(scene(i, lines[i], photo), wait_until="load")
            pg.wait_for_timeout(400)
            f = OUT / f"v2_cut{i + 1:02d}.png"
            pg.screenshot(path=str(f))
            pngs.append(f)
        pg.set_content(cnn_card(), wait_until="load")
        pg.screenshot(path=str(OUT / "cut_cnn_sp_downgrade.png"))
        b.close()
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sh.save(OUT / "sheet_v2.jpg", quality=90)
    man = {"as_of": "2026-12-23", "ticker": TICKER, "cds": {"label": "5Y CDS", "chg_bp": 147, "level": 126.852, "source": "CNBC (주열님 지시서 수치, 원문 미확인)", "bond_2031_yield_pct": 5.71},
           "series_30d": "미확보 — 무료 소스에서 30일 시계열을 확인하지 못해 임의 생성하지 않음",
           "photos": CREDIT}
    (OUT / "data_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    return OUT / "sheet_v2.jpg"


if __name__ == "__main__":
    print(render())
