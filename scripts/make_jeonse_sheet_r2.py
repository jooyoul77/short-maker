"""12/22 전세난·토허제 CNN 6컷 시안 r2 (컬러 분리 + 컷별 인포그래픽). 실렌더·TTS·업로드 없음.
상승=코랄/앰버, 하락=시안블루, 정책·기준=골드/화이트, 배경=딥네이비. 스틸에는 시안주석 없음."""
import math, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
D = R / "docs/reports/sian_jeonse_20261222"
UP, AMB, DN, GOLD, WH, MUTE = "#ff6b5e", "#ffb547", "#38bdf8", "#f6cf55", "#f2f6fb", "#8fa3bd"
PANEL = "background:rgba(16,26,46,.92);border:1px solid rgba(143,163,189,.25);border-radius:18px;"
HEAD = ["금리 3.25% · 전세 +4.8%", "서울 전세지수 6월 대비 +4.8%", "전세 매물 경기 -24.3%", "매매는 3주 연속 하락", "월세 비중 52.0%", ""]
TICK = (f'기준금리 3.25% <b style="color:{UP}">▲</b> · 서울 전세지수 +4.8% <b style="color:{UP}">▲</b> · 경기 전세매물 -24.3% '
        f'<b style="color:{DN}">▼</b> · 서울 매매 -0.10% <b style="color:{DN}">▼</b> · 월세 비중 52.0% <b style="color:{UP}">▲</b> · '
        f'<b style="color:{GOLD}">토허제 ~2027-06-30</b> · ')


def box(top, text, size, style="", left=60, width=960):
    return (f'<div style="position:absolute;top:{top}px;left:{left}px;width:{width}px;box-sizing:border-box;'
            f'font-size:{size}px;text-align:center;word-break:keep-all;{style}">{text}</div>')


def bg():
    return ('<div style="position:absolute;inset:0;background:radial-gradient(circle at 18% 12%,rgba(56,189,248,.13),transparent 45%),'
            'radial-gradient(circle at 85% 72%,rgba(246,207,85,.08),transparent 50%),linear-gradient(#0B1220,#101A2E);"></div>'
            '<div style="position:absolute;inset:0;background-image:linear-gradient(rgba(150,180,220,.06) 1px,transparent 1px),'
            'linear-gradient(90deg,rgba(150,180,220,.06) 1px,transparent 1px);background-size:60px 60px;"></div>'
            f'<div style="position:absolute;top:0;left:0;width:1080px;height:54px;background:#0a1020;border-bottom:2px solid {GOLD};'
            'overflow:hidden;white-space:nowrap;font-size:26px;line-height:54px;">'
            f'<span style="color:#0B1220;background:{GOLD};padding:0 16px;margin-right:16px;font-weight:700;">LIVE</span>{TICK}{TICK}</div>')


def svg(top, h, inner, left=40, w=1000):
    return (f'<svg style="position:absolute;top:{top}px;left:{left}px" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="Malgun Gothic" font-weight="700">{inner}</svg>')


def t(x, y, s, size, fill=WH, anchor="middle", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" {extra}>{s}</text>'


def pulse(cx, cy, r, col):
    return "".join(f'<circle cx="{cx}" cy="{cy}" r="{r + k * 40}" fill="none" stroke="{col}" stroke-width="6" opacity="{a}"/>'
                   for k, a in enumerate((.9, .4)))


def scene(i, line):
    b = ""
    if i == 0:  # 금리 스텝 게이지 + 전세 카운트업 배지
        s = ""
        rates = ["2.50%", "2.75%", "3.00%", "3.25%"]
        xs = [110, 370, 630, 890]
        s += f'<line x1="110" y1="90" x2="890" y2="90" stroke="#2a3a55" stroke-width="10"/>'
        s += f'<line x1="110" y1="90" x2="890" y2="90" stroke="{AMB}" stroke-width="10"/>'
        for k, (x, r) in enumerate(zip(xs, rates)):
            last = k == 3
            s += f'<circle cx="{x}" cy="90" r="{26 if last else 20}" fill="{AMB if last else "#101A2E"}" stroke="{AMB}" stroke-width="6"/>'
            s += t(x, 160, r, 46 if last else 38, AMB if last else WH)
            if k:
                s += t((xs[k - 1] + x) // 2, 60, "▲ +0.25", 26, UP)
        s += t(500, 30, "기준금리 3회 인상", 30, MUTE)
        b += svg(190, 190, s)
        b += svg(420, 640, pulse(500, 330, 190, UP) +
                 f'<circle cx="500" cy="330" r="190" fill="rgba(255,107,94,.12)"/>' + t(500, 215, "서울 전세지수", 40, MUTE) +
                 t(500, 400, "+4.8%", 170, UP, extra='style="filter:drop-shadow(0 0 30px rgba(255,107,94,.6))"') +
                 t(500, 520, "▲ 6월 대비", 44, GOLD))
        b += box(1060, f"기준금리 <b style='color:{AMB}'>2.5% → 3.25%</b> (3회 인상)", 48, PANEL + "padding:22px;", 80, 920)
        b += box(1210, "토허제 6개월 연장 · 2027-06-30까지", 38, f"color:{GOLD};")
    elif i == 1:  # 꺾은선 + 면적 + 화살표 콜아웃
        x0, y0, x1, y1 = 150, 520, 830, 150
        s = (f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{UP}" stop-opacity=".5"/>'
             f'<stop offset="1" stop-color="{UP}" stop-opacity="0"/></linearGradient></defs>')
        for gy in (150, 280, 410, 540):
            s += f'<line x1="60" y1="{gy}" x2="960" y2="{gy}" stroke="#233247" stroke-width="2"/>'
        s += f'<polygon points="{x0},{y0} {x1},{y1} {x1},600 {x0},600" fill="url(#g)"/>'
        s += f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{UP}" stroke-width="12" stroke-linecap="round"/>'
        s += f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}" stroke="{GOLD}" stroke-width="3" stroke-dasharray="12 10"/>'
        s += f'<circle cx="{x0}" cy="{y0}" r="16" fill="#101A2E" stroke="{WH}" stroke-width="8"/>'
        s += f'<circle cx="{x1}" cy="{y1}" r="18" fill="{UP}"/>' + pulse(x1, y1, 34, UP)
        s += t(x0, y0 + 70, "104.532", 54, WH) + t(x0, 665, "6월", 40, MUTE)
        s += t(x1 - 20, y1 - 50, "109.536", 62, UP) + t(x1, 665, "11월", 40, MUTE)
        s += (f'<path d="M{x1 + 70} {y0} L{x1 + 70} {y1 + 40}" stroke="{GOLD}" stroke-width="6"/>'
              f'<polygon points="{x1 + 70},{y1 + 20} {x1 + 54},{y1 + 54} {x1 + 86},{y1 + 54}" fill="{GOLD}"/>')
        b += box(190, "서울 아파트 전세가격지수", 50, "font-weight:700;")
        b += svg(260, 700, s)
        b += box(1000, f"<span style='color:{UP}'>▲ +4.8%</span> <span style='color:{MUTE};font-size:38px'>(6월 대비)</span>", 84, "font-weight:700;")
        b += box(1150, "출처 KB부동산", 28, f"color:{MUTE};")
    elif i == 2:  # 서울 vs 경기 좌우 대비 + 도트 감소
        def panel(cx, name, big, before, lost, col, bright):
            o = "" if bright else "opacity:.55;"
            q = f'<rect x="{cx - 240}" y="0" width="480" height="700" rx="20" fill="rgba(16,26,46,.9)" stroke="{col}" stroke-opacity="{.8 if bright else .3}" stroke-width="3"/>'
            q += t(cx, 70, name, 50) + t(cx, 190, big, 100, col)
            for n in range(20):
                dx, dy = cx - 150 + (n % 5) * 75, 290 + (n // 5) * 75
                gone = n >= 20 - lost
                q += (f'<circle cx="{dx}" cy="{dy}" r="26" fill="none" stroke="{col}" stroke-width="3" stroke-dasharray="6 6" opacity=".5"/>' if gone
                      else f'<circle cx="{dx}" cy="{dy}" r="26" fill="{col}"/>')
            q += t(cx, 640, before, 30, MUTE)
            return f'<g style="{o}">{q}</g>'
        s = panel(255, "서울", "-5.8%", "22,800건 (●1점≈전체의 5%)", 1, DN, False)
        s += panel(755, "경기", "-24.3%", "18,449 → 13,962건", 5, DN, True)
        b += box(190, "전세 매물 증감률", 50, "font-weight:700;")
        b += svg(270, 720, s, 40, 1010)
        b += box(1030, f"경기 <b style='color:{DN}'>4,487건 증발</b>", 70, PANEL + "padding:18px;", 100, 880)
        b += box(1190, "출처 아실 · 점선 원 = 사라진 매물", 28, f"color:{MUTE};")
    elif i == 3:  # 양방향(다이버징) 막대: 매매 하락 왼쪽 블루
        gu = [("송파", -0.76), ("강남", -0.45), ("서초", -0.27), ("서울 전체", -0.10)]
        ax = 680
        s = f'<line x1="{ax}" y1="0" x2="{ax}" y2="560" stroke="{WH}" stroke-width="4"/>'
        for k, (g, v) in enumerate(gu):
            y = 20 + k * 135
            w = abs(v) / 0.76 * 420
            s += f'<rect x="{ax - w}" y="{y}" width="{w}" height="96" rx="8" fill="{DN}" opacity="{1 if k == 0 else .6}"/>'
            s += t(ax - w - 18, y + 68, f"{v:.2f}%", 50, DN if k == 0 else WH, "end")
            s += t(ax + 24, y + 66, g, 44, WH, "start")
        b += box(190, "12월 둘째 주 매매가격 변동", 50, "font-weight:700;")
        b += svg(280, 580, s)
        b += box(900, f"<span style='color:{UP}'>전세 ▲ +4.8%</span> <span style='color:{MUTE}'>vs</span> <span style='color:{DN}'>매매 ▼ -0.10%</span>", 52,
                 PANEL + "padding:22px;", 80, 920)
        b += box(1060, f"3주 연속 하락 · 11월 거래 3,526건 (-21.3%)", 40, f"color:{GOLD};")
        b += box(1170, "전세는 오르는데 매매는 내린다 · 엇갈린 신호", 28, f"color:{MUTE};")
    elif i == 4:  # 도넛 + 입주 물량 블록
        c, r, sw = 500, 200, 70
        L = 2 * math.pi * r
        s = f'<circle cx="{c}" cy="260" r="{r}" fill="none" stroke="#c9d3e0" stroke-opacity=".55" stroke-width="{sw}"/>'
        s += (f'<circle cx="{c}" cy="260" r="{r}" fill="none" stroke="{UP}" stroke-width="{sw}" stroke-dasharray="{L * .52:.1f} {L}" '
              f'transform="rotate(-90 {c} 260)"/>')
        s += t(c, 285, "52.0%", 104, UP) + t(c, 350, "월세", 36, MUTE)
        s += t(c, 540, "월세 8,424건", 46, UP) + t(c, 600, "전세 7,765건", 46, WH)
        b += box(190, "11월 서울 신규 임대차 계약", 46, "font-weight:700;")
        b += svg(230, 640, s)
        sq = ""
        for n in range(26):
            x, y = 40 + (n % 13) * 36, 20 + (n // 13) * 40
            sq += f'<rect x="{x}" y="{y}" width="28" height="28" rx="4" fill="{DN if n < 22 else "none"}" stroke="{DN}" stroke-width="3" stroke-dasharray="{"0" if n < 22 else "5 4"}"/>'
        b += box(920, "내년 서울 입주 물량", 42, "font-weight:700;")
        b += box(990, f"2.6만 → 2.2만 가구 <b style='color:{DN}'>▼ -15%</b>", 52, "")
        b += svg(1070, 120, sq, 280, 520)
        b += box(1210, "월세 비중 = 신규 계약 건수 기준 · 전체 임대차 아님", 26, f"color:{MUTE};")
    elif i == 5:  # 타임라인 + 엔딩 카드
        s = f'<line x1="80" y1="100" x2="920" y2="100" stroke="#2a3a55" stroke-width="12" stroke-linecap="round"/>'
        s += f'<line x1="270" y1="100" x2="920" y2="100" stroke="{GOLD}" stroke-width="16" stroke-linecap="round"/>'
        s += f'<circle cx="270" cy="100" r="20" fill="#101A2E" stroke="{WH}" stroke-width="8"/><circle cx="920" cy="100" r="24" fill="{GOLD}"/>'
        s += t(270, 40, "2026-12", 40, WH) + t(920, 40, "2027-06-30", 40, GOLD, "end")
        s += t(595, 190, "토허제 연장 구간 (6개월)", 38, GOLD)
        b += svg(170, 240, s)
        b += box(470, "", 1, "background:rgba(10,16,28,.8);border:2px solid rgba(242,246,251,.22);border-radius:36px;height:740px;", 70, 940)
        b += box(540, "토허제 ~2027-06-30 연장", 38, f"color:{GOLD};", 70, 940)
        b += box(660, "다음 이슈도<br>숫자로 먼저", 104, "font-weight:700;line-height:1.3;", 70, 940)
        b += box(1010, f'<span style="display:inline-block;padding:24px 48px;border-radius:999px;background:{GOLD};color:#0B1220;font-weight:700;white-space:nowrap;">🔔 구독하고 받아보기</span>', 42, "", 70, 940)
    chip = "position:absolute;top:80px;padding:8px 18px;font-size:40px;"
    header = (f'<div style="{chip}left:40px;background:#16233d;border:2px solid {DN};">부동산 브리핑</div>'
              f'<div style="{chip}left:340px;background:#fff;color:#0B1220;">전세·금리</div>'
              f'<div style="{chip}right:40px;color:{GOLD};">숫자로 읽는 세상</div>')
    head = "" if i == 5 else box(1440, HEAD[i], 56, "background:#fff;color:#0B1220;font-weight:700;padding:14px;white-space:nowrap;")
    bottom = head + box(1550, line, 34 if len(line) > 70 else 42, PANEL + "padding:18px 30px;line-height:1.35;")
    foot = box(1840, "투자 권유가 아닙니다 · 판단과 책임은 본인에게 있습니다", 24, f"color:{MUTE};", 0, 1080)
    return ('<html><head><meta charset="utf-8"><style>body{margin:0;background:#0B1220;color:#f2f6fb;overflow:hidden;'
            "font-family:'Malgun Gothic';}</style></head><body>" + bg() + header + b + bottom + foot + "</body></html>")


def render():
    out = D / "r2"
    out.mkdir(parents=True, exist_ok=True)
    lines = (D / "script.txt").read_text(encoding="utf-8").splitlines()
    pngs = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        for i in range(6):
            pg.set_content(scene(i, lines[i]), wait_until="load")
            pg.wait_for_timeout(200)
            f = out / f"cut{i + 1:02d}.png"
            pg.screenshot(path=str(f))
            pngs.append(f)
        br.close()
    sh = Image.new("RGB", (1620, 1920), "#0B1220")
    for k, f in enumerate(pngs):
        sh.paste(Image.open(f).convert("RGB").resize((540, 960), Image.LANCZOS), (k % 3 * 540, k // 3 * 960))
    sp = out / "sheet.jpg"
    sh.save(sp, quality=90)
    return sp


if __name__ == "__main__":
    print(render())
