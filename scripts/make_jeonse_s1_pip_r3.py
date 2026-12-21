"""12/22 전세난·토허제 시안 r3: S1 만 보완 (PIP 실사 B-roll 슬롯). 실렌더·다운로드·업로드 없음."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from playwright.sync_api import sync_playwright
import make_jeonse_sheet_r2 as m

D = m.D
KW = ["Seoul apartment complex aerial", "Seoul city skyline timelapse"]


def s1(line):
    UP, AMB, GOLD, WH, MUTE = m.UP, m.AMB, m.GOLD, m.WH, m.MUTE
    pip = ('<div style="position:absolute;top:190px;left:60px;width:960px;height:540px;border-radius:36px;overflow:hidden;'
           'border:4px solid #f6cf55;box-shadow:0 0 40px rgba(246,207,85,.25);'
           'background:repeating-linear-gradient(45deg,#16233d,#16233d 24px,#1b2b49 24px,#1b2b49 48px);">'
           '<div style="position:absolute;inset:0;background:linear-gradient(transparent 50%,rgba(11,18,32,.85));"></div>'
           f'<div style="position:absolute;top:18px;left:20px;background:#ff3b30;color:#fff;font-size:28px;padding:4px 16px;border-radius:8px;font-weight:700;">● LIVE</div>'
           f'<div style="position:absolute;top:150px;width:100%;text-align:center;font-size:46px;color:{GOLD};font-weight:700;">[S1 PIP 실사 B-roll 슬롯]</div>'
           f'<div style="position:absolute;top:225px;width:100%;text-align:center;font-size:34px;color:{WH};">서울 아파트 단지·도심 전경 루프 3~5초</div>'
           f'<div style="position:absolute;top:290px;width:100%;text-align:center;font-size:32px;color:{m.MUTE};">'
           f'검색어 ① “{KW[0]}”<br>검색어 ② “{KW[1]}”</div>'
           f'<div style="position:absolute;top:420px;width:100%;text-align:center;font-size:28px;color:{m.MUTE};">Pexels / Pixabay 무료 라이선스 · 출처 표기 확인</div>'
           '</div>')
    s = ""
    rates, xs = ["2.50%", "2.75%", "3.00%", "3.25%"], [110, 370, 630, 890]
    s += '<line x1="110" y1="70" x2="890" y2="70" stroke="#2a3a55" stroke-width="10"/>'
    s += f'<line x1="110" y1="70" x2="890" y2="70" stroke="{AMB}" stroke-width="10"/>'
    for k, (x, r) in enumerate(zip(xs, rates)):
        last = k == 3
        s += f'<circle cx="{x}" cy="70" r="{26 if last else 20}" fill="{AMB if last else "#101A2E"}" stroke="{AMB}" stroke-width="6"/>'
        s += m.t(x, 140, r, 46 if last else 38, AMB if last else WH)
        if k:
            s += m.t((xs[k - 1] + x) // 2, 40, "▲ +0.25", 26, UP)
    gauge = f'<div style="position:absolute;top:750px;left:60px;width:960px;height:210px;background:rgba(16,26,46,.92);border-radius:24px;border:1px solid rgba(143,163,189,.25);"></div>'
    gauge += m.svg(760, 190, s) + m.box(752, "기준금리 3회 인상", 26, f"color:{MUTE};") if False else ""
    gauge = (f'<div style="position:absolute;top:740px;left:60px;width:960px;height:230px;background:rgba(16,26,46,.92);border-radius:24px;'
             'border:1px solid rgba(143,163,189,.25);"></div>' + m.svg(770, 190, s))
    badge = (f'<div style="position:absolute;top:1010px;left:240px;width:600px;height:300px;border-radius:40px;background:rgba(255,107,94,.14);'
             f'border:4px solid {UP};box-shadow:0 0 50px rgba(255,107,94,.45);text-align:center;">'
             f'<div style="font-size:38px;color:{MUTE};margin-top:22px;">서울 전세지수 · 6월 대비</div>'
             f'<div style="font-size:150px;font-weight:700;color:{UP};line-height:1.1;">+4.8%</div>'
             f'<div style="font-size:34px;color:{GOLD};">▲ 카운트업 0 → 4.8</div></div>')
    note = m.box(1330, f"토허제 6개월 연장 · 2027-06-30까지", 36, f"color:{GOLD};")
    chip = "position:absolute;top:80px;padding:8px 18px;font-size:40px;"
    header = (f'<div style="{chip}left:40px;background:#16233d;border:2px solid {m.DN};">부동산 브리핑</div>'
              f'<div style="{chip}left:340px;background:#fff;color:#0B1220;">전세·금리</div>'
              f'<div style="{chip}right:40px;color:{GOLD};">숫자로 읽는 세상</div>')
    head = m.box(1440, m.HEAD[0], 56, "background:#fff;color:#0B1220;font-weight:700;padding:14px;white-space:nowrap;")
    bottom = head + m.box(1550, line, 34 if len(line) > 70 else 42, m.PANEL + "padding:18px 30px;line-height:1.35;")
    foot = m.box(1840, "투자 권유가 아닙니다 · 판단과 책임은 본인에게 있습니다", 24, f"color:{MUTE};", 0, 1080)
    return ('<html><head><meta charset="utf-8"><style>body{margin:0;background:#0B1220;color:#f2f6fb;overflow:hidden;'
            "font-family:'Malgun Gothic';}</style></head><body>" + m.bg() + header + pip + gauge + badge + note + bottom + foot + "</body></html>")


if __name__ == "__main__":
    out = D / "r3"
    out.mkdir(parents=True, exist_ok=True)
    line = (D / "script.txt").read_text(encoding="utf-8").splitlines()[0]
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        pg.set_content(s1(line), wait_until="load")
        pg.wait_for_timeout(200)
        pg.screenshot(path=str(out / "cut01_pip.png"))
        br.close()
    print(out / "cut01_pip.png")
