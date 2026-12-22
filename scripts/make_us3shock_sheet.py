"""12/23 '미국 3중 충격' CNN 6컷 스틸 시안 + 시트. 렌더·발행 없음. 수치는 docs/reports/sian_us3shock_20261223/claims.md 근거."""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
import make_ant_ndx_sheet as p1

D = R / "docs/reports/sian_us3shock_20261223"
OUT = Path(r"D:\shorts_preview\sian_20261223_us3shock")
HEAD = ["반도체지수 -4.57% · 악재 3중 충격", "법안 331:0 + 엔비디아 강등", "호르무즈 피격 · WTI +3.3%",
        "증시↓ · 소비자신뢰 92.2", "한국 반도체 · 내 지갑", ""]
GOLD, GRAY = "color:#f6cf55;", "color:#9fb0c3;"
AX = {"color": "#f2f6fb", "fontSize": 30}


def _chart(opt, h=860, top=270):
    return (f'<div id="chart" style="position:absolute;top:{top}px;left:40px;width:1000px;height:{h}px;"></div>'
            f"<script>{p1._load_echarts()}</script><script>echarts.init(document.getElementById('chart'))"
            f".setOption({json.dumps(opt, ensure_ascii=False)});</script>")


def _bar(cats, vals, colors, lo, hi, fmt="{c}%", fs=52):
    return {"animation": False, "grid": {"left": 60, "right": 60, "top": 110, "bottom": 110},
            "xAxis": {"type": "category", "data": cats, "axisLabel": {**AX, "lineHeight": 42}, "axisLine": {"show": False}},
            "yAxis": {"type": "value", "min": lo, "max": hi, "show": False},
            "series": [{"type": "bar", "barWidth": 170, "data": [{"value": v, "itemStyle": {"color": c}} for v, c in zip(vals, colors)],
                        "label": {"show": True, "fontSize": fs, "fontWeight": "bold", "color": "#fff", "formatter": fmt, "position": "outside"}}]}


def badge(top, txt, left=60, w=960, color="#CC0000", fg="#fff", size=64):
    return p1._box(top, txt, size, f"background:{color};color:{fg};font-weight:700;padding:16px;", left, w)


def scene(i, line, photo):
    box, PANEL, RED = p1._box, p1.PANEL, p1.RED
    body = ""
    if i in (0, 5):
        body = (f'<img src="{photo}" style="position:absolute;top:0;left:0;width:1080px;height:1920px;object-fit:cover;">'
                '<div style="position:absolute;inset:0;background:linear-gradient(rgba(7,11,20,.9),rgba(7,11,20,.7) 50%,rgba(7,11,20,.95) 80%);"></div>')
    if i == 0:
        body += box(300, "속보", 70, RED + "width:240px;left:420px;font-weight:700;")
        body += box(420, "-4.57%", 290, "font-weight:700;color:#ff5a5a;")
        body += box(790, "필라델피아 반도체지수 · 22일 하루", 50, PANEL + "padding:24px;", 80, 920)
        body += box(950, "법안 · 강등 · 호르무즈 — 악재 3개 겹친 날", 40, GOLD)
    elif i == 1:
        for k, (tag, big, sub) in enumerate([("① 美 하원 수출통제법", "331 : 0", "상원 20일 만장일치 · 트럼프 서명 대기"),
                                              ("② S&P 엔비디아 신용등급", "AA → AA-", "전망 '부정적' · 사유: 내부통제·경영진 감독 결함")]):
            body += box(260 + k * 560, f'<div style="font-size:42px;color:#f6cf55;font-weight:700;">{tag}</div>'
                        f'<div style="font-size:150px;font-weight:700;line-height:1.2;color:#fff;">{big}</div>'
                        f'<div style="font-size:32px;{GRAY[:-1]}">{sub}</div>', 40,
                        PANEL + "border-left:12px solid #CC0000;height:500px;padding:30px;display:flex;flex-direction:column;"
                        "align-items:center;justify-content:center;", 70, 940)
        body += box(1380, "엔비디아 주가 당일 -4.6%", 28, GRAY)
    elif i == 2:
        body += box(190, "③ 호르무즈 유조선 4척 피격 (IRGC 발표)", 44, "font-weight:700;")
        body += box(330, "+3.3%", 300, "font-weight:700;color:#ff9f1a;")
        body += box(700, "WTI(서부텍사스산) 근월물", 40, GRAY)
        body += box(800, "$84.34", 150, "font-weight:700;color:#f6cf55;")
        body += box(1010, "예멘 후티, 사우디 에너지시설 공격 재개 · 인플레 우려 재부각", 32, GRAY)
        body += box(1130, "공격 주체는 보도에 명시 안 됨 · 화재 발생은 IRGC 발표", 28, "color:#ff9b9b;")
    elif i == 3:
        body += box(190, "그래서: 증시↓ · 소비자 심리↓", 46, "font-weight:700;")
        body += _chart(_bar(["나스닥\n종합", "S&P500", "반도체\n지수"], [-1.08, -0.42, -4.57], ["#4ea1ff", "#f6cf55", "#ff5a5a"], -5.6, 0.8, "{c}%", 52), 560, 250)
        body += box(830, '<div style="font-size:34px;color:#f6cf55;font-weight:700;">12월 소비자신뢰지수 (컨퍼런스보드)</div>'
                    '<div style="font-size:100px;font-weight:700;line-height:1.2;">102.4 → <span style="color:#ff5a5a">92.2</span></div>'
                    '<div style="font-size:34px;">-10.2p · 2020년 4월 이후 최대 낙폭 (예상 102.0)</div>', 40,
                    PANEL + "padding:24px;", 60, 960)
        body += box(1230, "미 10년물 5.009% · 전 거래일과 동일 (전날 9일 이후 처음 5% 상회)", 28, GRAY)
    elif i == 4:
        body += box(190, "한국 반도체 · 내 지갑 연결", 48, "font-weight:700;")
        cards = [("MATCH법 150일", "동맹국, 대중 장비 규제를\n150일 안에 미국과 일치", "공식"),
                 ("삼성·SK 중국 공장", "예외 조항 유지 여부\n확인되지 않음", "미확인"),
                 ("기름값·이자 (시차)", "유가·금리 상승이\n물가·대출에 닿는 경로", "해석")]
        for k, (h, t, tag) in enumerate(cards):
            c = {"공식": "#CC0000", "미확인": "#7a7a7a", "해석": "#b8860b"}[tag]
            body += box(290 + k * 330, f'<div style="font-size:54px;font-weight:700;">{h}</div><div style="font-size:36px;margin-top:10px;line-height:1.35;">{t.replace(chr(10), "<br>")}</div>',
                        40, PANEL + f"border-left:12px solid {c};height:290px;padding:20px;display:flex;flex-direction:column;align-items:center;justify-content:center;", 70, 940)
            body += box(300 + k * 330, tag, 28, f"background:{c};color:#fff;font-weight:700;padding:6px 14px;width:140px;", 840, 140)
    elif i == 5:
        card = ("background:rgba(10,16,28,.74);border:2px solid rgba(242,246,251,.22);border-radius:36px;"
                "height:760px;backdrop-filter:blur(10px);box-shadow:0 30px 80px rgba(0,0,0,.45);")
        body += box(480, "", 1, card, 70, 940)
        body += box(560, "확정된 것 / 아닌 것", 36, GOLD, 70, 940)
        body += box(650, "✔ 법안 가결 · 강등 · 지수 낙폭<br>✖ 서명 전 · 삼성·SK 예외 미확인<br>? 오늘 밤 PCE(미국 물가)", 46,
                    "line-height:1.6;text-align:left;padding-left:60px;", 70, 940)
        body += box(1060, '<span style="display:inline-block;padding:22px 40px;border-radius:999px;background:#CC0000;font-weight:700;white-space:nowrap;">출처 · 설명란 · 뉴스핌 12/23</span>', 38, "", 70, 940)
    label = "position:absolute;top:80px;padding:8px 18px;font-size:40px;"
    header = (f'<div style="{label}left:40px;{RED}">마켓 브리핑</div>'
              f'<div style="{label}left:310px;background:#fff;color:#000;">뉴욕증시</div>'
              f'<div style="{label}right:40px;">숫자로 읽는 세상</div>')
    top = 1440
    headline = "" if i == 5 else box(top, HEAD[i], 52, "background:#fff;color:#000;font-weight:700;padding:14px;white-space:nowrap;")
    bottom = headline + box(top + 110, line, 34 if len(line) > 90 else 40, PANEL + "padding:18px 30px;line-height:1.35;")
    footer = box(1840, "투자 권유가 아닙니다 · 투자 판단과 책임은 본인에게 있습니다", 24, GRAY, 0, 1080)
    return ('<html><head><meta charset="utf-8"><style>body{margin:0;background:#070b14;color:#f2f6fb;overflow:hidden;'
            "font-family:'Malgun Gothic';}</style></head><body>"
            f"{body + header if i == 5 else header + body}{bottom}{footer}</body></html>")


def render():
    OUT.mkdir(parents=True, exist_ok=True)
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    photo = p1._load_photo_uri()
    pngs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(6):
            html = scene(i, lines[i], photo)
            if i == 0:
                (OUT / "_s1.html").write_text(html, encoding="utf-8")
            pg.set_content(html, wait_until="load")
            pg.wait_for_timeout(300)
            f = OUT / f"cut{i + 1:02d}.png"
            pg.screenshot(path=str(f))
            pngs.append(f)
        b.close()
    (OUT / "_s1.html").unlink(missing_ok=True)
    sh = Image.new("RGB", (1620, 1920), "#070b14")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sp = OUT / "sheet.jpg"
    sh.save(sp, quality=90)
    return sp


if __name__ == "__main__":
    print(render())
