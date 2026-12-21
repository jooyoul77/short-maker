"""경제 쇼츠 뉴스 템플릿 5종 스틸 카탈로그 (시안 전용: 실렌더·TTS·업로드 없음).
상승·긴급=코랄/앰버, 하락=시안블루, 정책·기준=골드/화이트, 배경=딥네이비."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont

R = Path(__file__).resolve().parents[1]
D = R / "docs/reports/news_templates_5"
UP, AMB, DN, GOLD, WH, MUTE = "#ff6b5e", "#ffb547", "#38bdf8", "#f6cf55", "#f2f6fb", "#8fa3bd"
PANEL = "background:rgba(16,26,46,.92);border:1px solid rgba(143,163,189,.28);border-radius:20px;"


def page(inner, tag, tagcol):
    return f'''<html><body style="margin:0;width:1080px;height:1920px;position:relative;overflow:hidden;
background:#0B1220;color:{WH};font-family:'Malgun Gothic';font-weight:700;">
<div style="position:absolute;inset:0;background:radial-gradient(circle at 18% 12%,rgba(56,189,248,.14),transparent 45%),radial-gradient(circle at 85% 75%,rgba(246,207,85,.09),transparent 50%),linear-gradient(#0B1220,#101A2E)"></div>
<div style="position:absolute;inset:0;background-image:linear-gradient(rgba(150,180,220,.06) 1px,transparent 1px),linear-gradient(90deg,rgba(150,180,220,.06) 1px,transparent 1px);background-size:60px 60px"></div>
<div style="position:absolute;top:70px;left:60px;font-size:30px;color:#0B1220;background:{tagcol};padding:6px 22px;border-radius:8px">{tag}</div>
{inner}</body></html>'''


def box(top, html, size, style="", left=60, w=960):
    return (f'<div style="position:absolute;top:{top}px;left:{left}px;width:{w}px;box-sizing:border-box;font-size:{size}px;'
            f'text-align:center;word-break:keep-all;{style}">{html}</div>')


def svg(top, h, inner, left=40, w=1000):
    return (f'<svg style="position:absolute;top:{top}px;left:{left}px" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="Malgun Gothic" font-weight="700">{inner}</svg>')


def t(x, y, s, size, fill=WH, anchor="middle"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}">{s}</text>'


def t1():
    tick = ('<div style="position:absolute;top:0;left:0;width:1080px;height:60px;background:#0a1020;border-bottom:3px solid %s;'
            'font-size:28px;line-height:60px;white-space:nowrap;overflow:hidden"><span style="background:%s;color:#fff;padding:0 18px;margin-right:16px">속보</span>'
            '서울 전세지수 6월 대비 <b style="color:%s">+4.8%%</b> · 기준금리 3.25%% · 토허제 ~2027-06-30 ·</div>') % (UP, UP, UP)
    pip = (f'<div style="position:absolute;top:150px;left:60px;width:960px;height:760px;border-radius:24px;border:3px solid {AMB};'
           'background:linear-gradient(135deg,#1b2a44,#0e1626);overflow:hidden">'
           '<div style="position:absolute;inset:0;background:repeating-linear-gradient(45deg,rgba(255,255,255,.03) 0 20px,transparent 20px 40px)"></div>'
           f'<div style="position:absolute;top:340px;width:100%;text-align:center;font-size:44px;color:{MUTE}">▶ 메인 실사 B-roll PIP 슬롯</div>'
           f'<div style="position:absolute;top:18px;left:18px;background:{UP};padding:4px 16px;border-radius:6px;font-size:26px">● LIVE</div></div>')
    ring = svg(950, 440, f'<circle cx="500" cy="220" r="150" fill="none" stroke="{UP}" stroke-width="8" opacity=".9"/>'
               f'<circle cx="500" cy="220" r="195" fill="none" stroke="{UP}" stroke-width="6" opacity=".4"/>'
               f'<circle cx="500" cy="220" r="235" fill="none" stroke="{UP}" stroke-width="4" opacity=".18"/>'
               + t(500, 262, "+4.8%", 150, UP))
    return page(tick + pip + ring + box(1420, "서울 전세지수 6월 대비", 44, f"color:{AMB}")
                + box(1500, f"전세가 <span style='color:{UP}'>또 뛰었다</span>", 64), "T1 · 긴급 속보형", UP)


def t2():
    pts = [(0, 330), (130, 300), (260, 270), (390, 250), (520, 310), (650, 200), (780, 150), (900, 90)]
    line = " ".join(f"{x+50},{y}" for x, y in pts)
    area = f"M50,{pts[0][1]} " + " ".join(f"L{x+50},{y}" for x, y in pts) + " L950,420 L50,420 Z"
    s = (f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{DN}" stop-opacity=".5"/>'
         f'<stop offset="1" stop-color="{DN}" stop-opacity="0"/></linearGradient></defs>'
         f'<line x1="50" y1="420" x2="950" y2="420" stroke="#2a3a55" stroke-width="3"/>'
         f'<line x1="50" y1="250" x2="950" y2="250" stroke="{GOLD}" stroke-width="3" stroke-dasharray="12 10"/>' + t(930, 238, "기준선", 24, GOLD, "end")
         + f'<path d="{area}" fill="url(#g)"/><polyline points="{line}" fill="none" stroke="{DN}" stroke-width="9" stroke-linejoin="round"/>'
         f'<circle cx="570" cy="310" r="16" fill="{AMB}"/>'
         f'<path d="M570 290 L570 200" stroke="{AMB}" stroke-width="6"/><path d="M552 218 L570 192 L588 218 Z" fill="{AMB}"/>'
         + t(570, 180, "변곡점", 30, AMB) + t(950, 70, "▲ 상승 전환", 30, UP, "end"))
    return page(box(170, "나스닥, <span style='color:%s'>바닥 찍고</span> 돌아섰다" % AMB, 62)
                + box(330, "나스닥100 · 최근 8주", 36, f"color:{MUTE}")
                + f'<div style="position:absolute;top:430px;left:40px;width:1000px;height:520px;{PANEL}"></div>' + svg(470, 460, s)
                + box(1020, f"+<span style='color:{UP}'>3.2%</span>", 130, "")
                + box(1190, "한 줄: 하락 끝, 반등 구간 진입", 44, f"color:{GOLD}"), "T2 · 나스닥 딥리서치형", DN)


def t3():
    rows = [("매매", -0.10, DN, "-0.10%"), ("전세", 4.8, UP, "+4.8%")]
    s = f'<line x1="500" y1="20" x2="500" y2="330" stroke="{WH}" stroke-width="4"/>'
    s += t(500, 14, "0", 24, MUTE)
    y = 60
    for name, v, c, lab in rows:
        w = max(abs(v) * 55, 40)
        x = 500 + (w if v > 0 else -w) if False else None
        if v > 0:
            s += f'<rect x="500" y="{y}" width="{w}" height="110" rx="12" fill="{c}"/>' + t(500 + w + 12, y + 75, lab, 54, c, "start")
        else:
            s += f'<rect x="{500-w}" y="{y}" width="{w}" height="110" rx="12" fill="{c}"/>' + t(500 - w - 12, y + 75, lab, 54, c, "end")
        s += t(80 if v > 0 else 920, y + 160, name, 36, MUTE, "middle") if False else ""
        y += 170
    left = (f'<div style="position:absolute;top:440px;left:60px;width:470px;height:90px;background:{DN};border-radius:16px;color:#0B1220;font-size:52px;line-height:90px;text-align:center">매매 ▼</div>'
            f'<div style="position:absolute;top:440px;left:550px;width:470px;height:90px;background:{UP};border-radius:16px;color:#fff;font-size:52px;line-height:90px;text-align:center">전세 ▲</div>')
    vs = f'<div style="position:absolute;top:560px;left:490px;width:100px;height:100px;border-radius:50%;background:{GOLD};color:#0B1220;font-size:44px;line-height:100px;text-align:center;z-index:3">VS</div>'
    return page(box(170, "집값은 <span style='color:%s'>내려도</span><br>전세는 <span style='color:%s'>오른다</span>" % (DN, UP), 80)
                + left + svg(620, 380, s) + vs
                + box(1060, "서울 3주 연속 매매 하락 vs 전세지수 +4.8%", 40, f"color:{MUTE}")
                + box(1180, "온도차 <span style='color:%s'>4.9%%p</span>" % GOLD, 90), "T3 · A vs B 온도차·비교형", AMB)


def t4():
    ev = [("2026-06", "서울 전세지수 기준", WH), ("2026-09", "금리 3.00%", AMB), ("2026-12", "금리 3.25% 인상", UP), ("2027-06-30", "토허제 연장 만료", GOLD)]
    s = f'<line x1="80" y1="120" x2="920" y2="120" stroke="#2a3a55" stroke-width="10"/><line x1="80" y1="120" x2="920" y2="120" stroke="{GOLD}" stroke-width="10"/>'
    cards = ""
    for k, (d, txt, c) in enumerate(ev):
        x = 80 + k * 280
        last = k == 3
        s += f'<circle cx="{x}" cy="120" r="{30 if last else 22}" fill="{c if last else "#101A2E"}" stroke="{c}" stroke-width="7"/>'
        if last:
            s += f'<circle cx="{x}" cy="120" r="48" fill="none" stroke="{GOLD}" stroke-width="4" opacity=".5"/>'
        y = 880 if k % 2 == 0 else 1100
        cards += (f'<div style="position:absolute;top:{y}px;left:{max(20, min(x+40-170, 740))}px;width:320px;{PANEL}border-color:{c};padding:18px 10px;box-sizing:border-box;text-align:center">'
                  f'<div style="font-size:40px;color:{c}">{d}</div><div style="font-size:30px;margin-top:8px">{txt}</div></div>')
    return page(box(170, "전세난, <span style='color:%s'>어디까지</span> 왔나" % AMB, 72)
                + box(300, "정책·금리 6개월 타임라인", 38, f"color:{MUTE}")
                + svg(640, 240, s) + cards
                + box(1400, f"<span style='color:{GOLD}'>2026-12 → 2027-06-30</span>", 64)
                + box(1500, "토허제 연장, 규제는 계속된다", 44, f"color:{WH}"), "T4 · 타임라인·사건 재구성형", GOLD)


def t5():
    import math
    r, cx, cy, p = 150, 250, 250, 0.52
    c = 2 * math.pi * r
    s = (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#2a3a55" stroke-width="46"/>'
         f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{UP}" stroke-width="46" stroke-dasharray="{c*p:.1f} {c:.1f}" transform="rotate(-90 {cx} {cy})"/>'
         + t(cx, cy + 30, "52%", 96, UP) + t(cx, cy + 80, "월세 비중", 30, MUTE))
    blocks = "".join(
        f'<div style="position:absolute;top:{1000 + k*0}px;left:{60 + k*495}px;width:465px;height:300px;{PANEL}border-color:{col};text-align:center">'
        f'<div style="font-size:36px;color:{col};margin-top:30px">{a}</div><div style="font-size:78px;margin-top:20px">{b}</div>'
        f'<div style="font-size:30px;color:{MUTE};margin-top:10px">{c_}</div></div>'
        for k, (a, b, c_, col) in enumerate([("전세 입주", "목돈 ↑", "보증금 부담", AMB), ("월세 입주", "매달 ↓?", "월 고정비", UP)]))
    return page(box(170, "내 월세, <span style='color:%s'>왜 안 내려요?</span>" % AMB, 70)
                + svg(300, 500, s, left=290, w=500)
                + box(830, "신규 계약 중 월세 비중 52.0%", 40, f"color:{MUTE}")
                + blocks
                + f'<div style="position:absolute;top:1400px;left:140px;width:800px;text-align:center;background:{GOLD};color:#0B1220;font-size:50px;padding:22px;border-radius:50px">결론: 전세 줄면 월세가 늘어요</div>',
                "T5 · 내 지갑 팩트체크형", UP)


META = [("T1 속보형", "전세·금리 급변 등 당일 긴급 이슈", t1), ("T2 데이터라인형", "지수·금리 추세 반전 해설", t2),
        ("T3 온도차 비교형", "매매↓ vs 전세↑ 등 A/B 엇갈림", t3), ("T4 타임라인형", "정책·금리 일정·사건 재구성", t4),
        ("T5 지갑 팩트체크형", "월세·생활비 체감 질문 훅", t5)]


def main():
    D.mkdir(parents=True, exist_ok=True)
    fr = []
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        for i, (_, _, fn) in enumerate(META, 1):
            pg.set_content(fn(), wait_until="load")
            f = D / f"T{i}.png"
            pg.screenshot(path=str(f))
            fr.append(f)
        br.close()
    W, H, G = 420, 747, 16
    sh = Image.new("RGB", (5 * W + 6 * G, H + 170), "#0B1220")
    dr = ImageDraw.Draw(sh)
    fb = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 30)
    fs = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 21)
    for k, f in enumerate(fr):
        x = G + k * (W + G)
        sh.paste(Image.open(f).convert("RGB").resize((W, H), Image.LANCZOS), (x, 20))
        dr.text((x, H + 36), META[k][0], font=fb, fill=GOLD)
        dr.text((x, H + 84), "권장: " + META[k][1], font=fs, fill=WH)
    sh.save(D / "templates_5_sheet.jpg", quality=90)
    print(D / "templates_5_sheet.jpg")


if __name__ == "__main__":
    main()
