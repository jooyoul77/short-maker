"""S.6088 v6 갈등 서사 최종 시안(렌더·업로드 아님) — S00~S12 13컷 → sheet_v6.jpg
이미지·자막·갈등 축·감정 톤·팩트 배지. 사실 상태는 docs/reports/s6088_v6_verified_facts.json 기준."""
import io, base64, sys
from pathlib import Path
from PIL import Image, ImageEnhance, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

R = Path(__file__).resolve().parents[1]
SRC = R / "tmp/s6088v2"
OUT = R / "docs/reports/longform_s6088_20261223"; OUT.mkdir(parents=True, exist_ok=True)
PREV = Path("D:/shorts_preview/s6088_v6_storyboard"); PREV.mkdir(parents=True, exist_ok=True)
W, H = 960, 540
GOLD, RED, GRAY = "#f6cf55", "#ff5c5c", "#9fb0c3"
TONE = {"🔴": ("#ff5c5c", "위기"), "🟡": ("#f6cf55", "노림수"), "⚪": ("#e8edf5", "변수")}


def uri(im, q=86):
    b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
def png(p): return "data:image/png;base64," + base64.b64encode(Path(p).read_bytes()).decode()
def cover(im, w, h, cx=.5, cy=.5):
    s = max(w / im.width, h / im.height); im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = min(max(int(im.width * cx - w / 2), 0), im.width - w); y = min(max(int(im.height * cy - h / 2), 0), im.height - h)
    return im.crop((x, y, x + w, y + h))
def dim(im, d=.5): return Image.blend(ImageEnhance.Brightness(im).enhance(d), Image.new("RGB", im.size, (11, 23, 48)), .25)
def ld(n): return Image.open(SRC / n).convert("RGB")

trump, lee = ld("trump.jpg"), ld("lee.jpg")
T_HALF = trump.crop((0, 300, 960, 1380)).resize((480, 540), Image.LANCZOS)
L_HALF = cover(lee, 480, 540, .5, .42)
BG = {
    "house": dim(cover(ld("house.jpg"), W, H, .5, .55), .5), "wafer": dim(cover(ld("wafer.jpg"), W, H), .4),
    "navy": dim(cover(ld("navy.jpg"), W, H), .38), "kf21": dim(cover(ld("kf21_prod.jpg"), W, H, .5, .5), .6),
    "ship": dim(cover(ld("ship_shi.jpg"), W, H, .5, .3), .5), "cont": dim(cover(ld("cont.jpg"), W, H), .4),
    "tl": dim(cover(ld("trump_lee.jpg"), W, H, .5, .45), .45), "plain": Image.new("RGB", (W, H), (11, 23, 48)),
}
FLAG = {k: png(SRC / f"flag_{k}.png") for k in ("us", "kr", "jp", "nl")}

CSS = """*{margin:0;box-sizing:border-box}body{width:960px;height:540px;position:relative;overflow:hidden;color:#fff;font-family:'Malgun Gothic',sans-serif;background:#0b1730;word-break:keep-all}
.bg{position:absolute;inset:0;width:960px;height:540px}.b{position:absolute}.g{color:#f6cf55}.r{color:#ff5c5c}.m{color:#aab6cf}.big{font-weight:900;text-shadow:0 4px 18px #000;white-space:nowrap}
.tag{position:absolute;left:18px;top:14px;font-size:20px;font-weight:900;padding:2px 12px;border-radius:7px;z-index:9;color:#111}
.cid{position:absolute;right:16px;top:16px;font-size:15px;font-weight:800;color:#0b1730;background:#9fd3ff;padding:2px 10px;border-radius:5px;z-index:9}
.axis{position:absolute;left:18px;right:18px;bottom:78px;z-index:9;font-size:16px;font-weight:800;color:#ffe8a0;background:rgba(0,0,0,.6);border-left:5px solid #f6cf55;padding:4px 12px;border-radius:4px}
.sub{position:absolute;left:0;right:0;bottom:26px;text-align:center;z-index:9;font-size:26px;font-weight:800;text-shadow:0 2px 10px #000,0 0 4px #000;line-height:1.25}
.src{position:absolute;left:18px;bottom:6px;font-size:10.5px;color:#c3cbdc;text-shadow:0 1px 3px #000;z-index:9}
.fact{position:absolute;right:16px;bottom:6px;z-index:10;font-size:12px;font-weight:800;padding:1px 8px;border-radius:4px}
.beat{position:absolute;left:0;bottom:0;height:5px;width:100%;z-index:10}
.card{background:rgba(7,11,20,.82);border-radius:12px;border:3px solid #f6cf55}"""

FS = {"v": ("#2e9e5b", "#fff", "팩트 검증됨"), "s": ("#b8860b", "#fff", "팩트 2차확인"), "x": ("#c0392b", "#fff", "수치 교체 필요"),
      "u": ("#6b7a90", "#fff", "미확인 라벨"), "n": ("#444", "#ddd", "")}


def page(cid, tone, body, sub, axis, src="", fact="n", fact_txt="", bg="plain"):
    col, tn = TONE[tone]; fc, ft, fl = FS[fact]
    return (f"<style>{CSS}</style><body><img class='bg' src='{uri(BG[bg])}'>"
            f"<div class='tag' style='background:{col}'>{tone} {tn}</div><div class='cid'>{cid}</div>{body}"
            f"<div class='axis'>⚔ {axis}</div><div class='sub'>{sub}</div><div class='src'>{src}</div>"
            + (f"<div class='fact' style='background:{fc};color:{ft}'>{fl}{(' · ' + fact_txt) if fact_txt else ''}</div>" if fact != "n" else "")
            + f"<div class='beat' style='background:{col}'></div></body>")


def split(big, l1, l2, label_l="미국 · 트럼프", label_r="한국 · 이재명"):
    return (f"<img class='b' src='{uri(T_HALF)}' style='left:0;top:0;width:480px;height:540px'>"
            f"<img class='b' src='{uri(L_HALF)}' style='left:480px;top:0;width:480px;height:540px'>"
            "<div class='b' style='left:0;right:0;top:0;height:200px;background:linear-gradient(180deg,rgba(0,0,0,.7),transparent)'></div>"
            "<div class='b' style='left:0;right:0;bottom:0;height:300px;background:linear-gradient(0deg,rgba(0,0,0,.88),transparent)'></div>"
            "<div class='b' style='left:479px;top:0;width:2px;height:540px;background:rgba(255,255,255,.55)'></div>"
            f"<div class='b big g' style='left:0;right:0;top:70px;text-align:center;font-size:{big}px;line-height:1'>{l1}</div>"
            f"<div class='b big' style='left:0;right:0;top:{70 + int(big * 1.05)}px;text-align:center;font-size:36px'>{l2}</div>"
            f"<div class='b big' style='left:24px;top:58px;font-size:17px;color:#ffe8a0'>{label_l}</div>"
            f"<div class='b big' style='right:24px;top:58px;font-size:17px;color:#a9d6ff'>{label_r}</div>")


def cards(items, top=130, h=210, w=270, gap=20, left=None):
    n = len(items); left = left if left is not None else (W - n * w - (n - 1) * gap) // 2; s = ""
    for i, (t1, t2, t3, c) in enumerate(items):
        s += (f"<div class='b card' style='left:{left + i * (w + gap)}px;top:{top}px;width:{w}px;height:{h}px;border-color:{c};text-align:center;padding:16px 8px'>"
              f"<div style='font-size:26px;font-weight:900;color:{c}'>{t1}</div><div style='font-size:44px;font-weight:900;margin:6px 0'>{t2}</div>"
              f"<div class='m' style='font-size:16px'>{t3}</div></div>")
    return s


P = {}
# S00
P["S00"] = page("S00 콜드오픈 0:00", "🔴", split(170, "331:0", "서명 한 장이 남았다"), "반대표 0장, 그런데 아직 법이 아닙니다",
                "트럼프(유예 본능) ↔ 의회(봉쇄)  ▸  왜 331:0 으로 대통령 손을 묶었나?",
                "사진: Trump 공식초상(PD) · 이재명 Wikimedia · 표결: House Clerk 12/21(美)", "v", "331:0")
# S01
body = ("<div class='b' style='left:0;top:0;width:480px;height:540px;background:rgba(40,60,90,.55)'></div>"
        "<div class='b' style='left:480px;top:0;width:480px;height:540px;background:rgba(120,90,10,.45)'></div>"
        "<div class='b big' style='left:40px;top:120px;font-size:96px;color:#cfd8e6'>벽</div><div class='b big m' style='left:40px;top:240px;font-size:28px'>의회 · 규칙을 못 박는다</div>"
        "<div class='b big g' style='left:520px;top:120px;font-size:96px'>문</div><div class='b big' style='left:520px;top:240px;font-size:28px;color:#ffe8a0'>대통령 · 규칙을 흥정한다</div>"
        "<div class='b card' style='left:350px;top:300px;width:260px;height:90px;text-align:center;padding-top:12px;font-size:22px;font-weight:800'>S.6088<br><span class='m' style='font-size:15px'>Export Controls Modernization Act</span></div>")
P["S01"] = page("S01 두 사람의 거래 0:40", "🟡", body, "같은 칩, 한쪽은 벽 한쪽은 문", "규칙(의회) vs 거래(대통령)  ▸  그 벽에는 구체적으로 뭐가 적혀 있나?", "법안: govinfo S.6088", "v", "법안명")
# S02
body = cards([("의회 통지", "15일", "승인 前 · 대상 칩", GOLD), ("중국행 물량", "≤50%", "美 내 물량 대비(승인 조건)", GOLD), ("벌금 기준", "×4", "2배→4배 · 법문 미열람", RED)], top=100, h=170) \
    + "<div class='b card' style='left:60px;top:288px;width:840px;height:92px;border-color:#ff5c5c;padding:10px 20px'><div class='big r' style='font-size:44px;display:inline-block'>12/31</div><span class='big' style='font-size:22px;margin-left:16px'>삼성·SK 중국 공장 연간 승인 만료</span><br><span class='g' style='font-size:20px;font-weight:800'>▸ 갱신 결과 : 미확인 (헤럴드경제 보도)</span></div>"
P["S02"] = page("S02 시한폭탄 1:30", "🔴", body, "숫자보다 급한 건 달력입니다", "법의 조임 vs 한국 공장의 시한  ▸  12/31 에 승인이 끊기면 어디가 멈추나?",
                "15일·50%: S.6088 §1758A(b) 확인 · ×4: 2차 자료(Sec.5 미열람)", "s", "15일·50% 검증 / ×4 2차")
# S03
tri = ("<svg class='b' style='left:230px;top:70px' width='500' height='330' viewBox='0 0 500 330'><polygon points='250,20 470,300 30,300' fill='rgba(7,11,20,.7)' stroke='#f6cf55' stroke-width='5'/>"
       "<line x1='250' y1='20' x2='30' y2='300' stroke='#ff9f1a' stroke-width='8'/><line x1='250' y1='20' x2='470' y2='300' stroke='#46a0ff' stroke-width='8'/><line x1='30' y1='300' x2='470' y2='300' stroke='#3ddc84' stroke-width='8'/></svg>"
       f"<div class='b big' style='left:395px;top:70px;font-size:20px;color:#ff9f1a'><img src='{FLAG['nl']}' style='width:46px;vertical-align:middle;border:1px solid #fff'> EUV</div>"
       f"<div class='b big' style='left:150px;top:380px;font-size:20px;color:#46a0ff'><img src='{FLAG['jp']}' style='width:46px;vertical-align:middle;border:1px solid #fff'> 소재·장비</div>"
       f"<div class='b big' style='left:700px;top:380px;font-size:20px;color:#3ddc84'><img src='{FLAG['kr']}' style='width:46px;vertical-align:middle;border:1px solid #fff'> 메모리</div>"
       "<div class='b big r' style='left:0;right:0;top:230px;text-align:center;font-size:34px'>한 변만 끊겨도 멈춘다</div>")
P["S03"] = page("S03 급소 트라이앵글 2:30", "🟡", body := tri, "세 곳이 서로의 급소입니다", "3국 상호의존(1곳 이탈=정지) vs 美 동시 압박 '분석'  ▸  시장은 이미 알았나?",
                "국기: Wikimedia PD · 美 동시 압박은 분석(공식 발표 아님)", "s", "구조는 2차 · 압박은 분석", bg="wafer")
# S04 (수치 교체)
body = ("<div class='b card' style='left:60px;top:90px;width:520px;height:300px;border-color:#ff4d4d'>"
        "<div class='b' style='left:40px;top:40px;font-size:18px;font-weight:800;color:#f6cf55'>美 반도체 장비주 · 12/21~22</div>"
        "<div class='b' style='left:60px;top:190px;width:60px;height:80px;background:#ff4d4d'></div><div class='b' style='left:150px;top:150px;width:60px;height:120px;background:#ff4d4d'></div>"
        "<div class='b' style='left:240px;top:180px;width:60px;height:90px;background:#ff4d4d'></div><div class='b m' style='left:50px;top:274px;font-size:15px;width:460px'>어플라이드 · 램리서치 · KLA 일제히 급락(정성)</div></div>"
        "<div class='b card' style='left:610px;top:90px;width:300px;height:300px;border-style:dashed;border-color:#ff7b7b;text-align:center;padding-top:22px'>"
        "<div class='big' style='font-size:26px;text-decoration:line-through;color:#888'>-4.57%</div><div class='r' style='font-size:20px;font-weight:900;margin:8px 0'>근거 없음 → 삭제</div>"
        "<div class='m' style='font-size:15px;line-height:1.5'>확인된 값<br>SOX 12/21 <b style='color:#fff'>-0.67%</b><br>(vlsi.kr 집계)<br><br>12/22 마감값은<br>Nasdaq 확인 후 기입</div></div>")
P["S04"] = page("S04 시장의 선반응 3:50", "🔴", body, "돈이 먼저 움직였습니다 (수치 교체)", "시장의 불안 vs 아직 없는 확정  ▸  미국이 요구하는 건 칩뿐인가?",
                "출처: 뉴데일리 12/22 · vlsi.kr daily-silicon 12/22 · 대본 -4.57% 는 출처 못 찾음", "x", "-4.57% 근거 없음", bg="navy")
# S05
body = cards([("방위비", "수치 없음", "공식 수치 미확보", GRAY), ("조선", "수치 없음", "클락슨 원자료 대조 전", GRAY), ("방산", "수치 없음", "방사청 발표 전", GRAY), ("반도체", "331:0", "법안 통과", GOLD)], top=110, h=190, w=205, gap=14) \
    + "<div class='b big' style='left:0;right:0;top:318px;text-align:center;font-size:26px;color:#ffe8a0'>네 장의 청구서 → 한 테이블</div><div class='b' style='left:640px;top:365px;border:2px dashed #aab6cf;padding:2px 10px;font-size:16px;font-weight:800;color:#aab6cf;background:rgba(0,0,0,.6)'>교차 요구 · 확인 전</div>"
P["S05"] = page("S05 동맹 4대 현안 4:40", "🟡", body, "청구서는 네 장, 테이블은 하나", "4개 현안이 한 협상 테이블로  ▸  내줄 카드와 받을 카드는 맞바꿔지나?", "교차 요구 보도 없음(확인된 건 동시 개방뿐) · 수치 칸은 점선", "u", "수치 없음 3칸", bg="tl")
# S06
body = ("<div class='b' style='left:0;top:0;width:480px;height:540px;overflow:hidden'><img src='" + uri(BG["ship"]) + "' style='width:960px;height:540px;margin-left:-240px'></div>"
        "<div class='b' style='left:480px;top:0;width:480px;height:540px;overflow:hidden'><img src='" + uri(BG["kf21"]) + "' style='width:960px;height:540px;margin-left:-240px'></div>"
        "<div class='b' style='left:479px;top:0;width:2px;height:540px;background:#fff'></div>"
        "<div class='b big' style='left:30px;top:90px;font-size:34px'>조선 <span class='m' style='font-size:20px'>수주잔량</span></div><div class='b big m' style='left:30px;top:140px;font-size:30px;border:2px dashed #aab6cf;padding:2px 12px'>수치 없음</div>"
        "<div class='b big' style='left:510px;top:90px;font-size:34px'>방산 <span class='m' style='font-size:20px'>수출 실적</span></div><div class='b big m' style='left:510px;top:140px;font-size:30px;border:2px dashed #aab6cf;padding:2px 12px'>수치 없음</div>")
P["S06"] = page("S06 조선·방산 번짐 5:30", "⚪", body, "강점이 약점이 될 수도 있습니다", "한국의 강점(조선·방산) vs 규제 번짐 가설  ▸  강점인 카드가 약점이 되나?",
                "사진: 삼성중공업 거제 LNG선 CC BY-SA(Asfreeas) · KF-21 국방부 KOGL 1유형", "u", "공식 수치 미확보")
# S07
body = ("<div class='b big' style='left:0;right:0;top:78px;text-align:center;font-size:30px;color:#9fd3ff'>미국 의회 · 봉쇄</div>"
        "<div class='b big r' style='left:40px;top:250px;font-size:30px'>중국 · 보복?</div><div class='b big g' style='right:40px;top:250px;font-size:30px'>트럼프 · 거래</div>"
        "<svg class='b' style='left:0;top:0' width='960' height='540'><g stroke-width='7' fill='none'><line x1='480' y1='140' x2='480' y2='215' stroke='#9fd3ff'/><line x1='250' y1='265' x2='415' y2='265' stroke='#ff5c5c'/><line x1='710' y1='265' x2='545' y2='265' stroke='#f6cf55'/></g></svg>"
        f"<div class='b card' style='left:410px;top:222px;width:140px;height:84px;text-align:center;padding-top:20px;border-color:#fff'><img src='{FLAG['kr']}' style='width:70px;border:2px solid #fff'></div>"
        "<div class='b big' style='left:0;right:0;top:340px;text-align:center;font-size:30px'>어느 쪽을 택해도 둘이 칼을 든다</div>")
P["S07"] = page("S07 삼각 진퇴양난 6:15", "🔴", body, "한국이 낀 자리", "중국 압박 vs 의회 봉쇄 vs 트럼프 거래  ▸  한국은 어느 쪽 칼을 맞을 각오를 해야 하나?", "중국 보복은 가설(공식 발표 아님) · 중·일·EU 반대는 보도", "u", "중국 보복 ⚪가설", bg="plain")
# S08
body = ("<div class='b card' style='left:50px;top:110px;width:860px;height:110px;border-color:#ff5c5c;padding:14px 26px'><span class='big r' style='font-size:34px'>① 달력 시계</span><span class='big' style='font-size:28px;margin-left:24px'>12/22 ━━━━━━ 12/31</span><span class='big r' style='font-size:22px;margin-left:12px'>만료</span></div>"
        "<div class='b card' style='left:50px;top:250px;width:860px;height:110px;border:3px dashed #8a97ab;padding:14px 26px'><span class='big m' style='font-size:34px'>② 서명 시계</span><span class='big m' style='font-size:28px;margin-left:24px'>D+0 ─ 60 ─ 90 ─ 150 ─ 180</span><span class='big m' style='font-size:20px;margin-left:12px'>대기</span></div>"
        "<div class='b big g' style='left:60px;top:372px;font-size:20px'>서명이 없으면 두 번째 시계는 시작도 안 한다 · 150일은 면제 시 최대 +90일</div>")
P["S08"] = page("S08 두 개의 시계 7:30", "🔴", body, "서명 없으면 두 번째 시계는 멈춤", "달력 시계(고정) vs 서명 시계(미정)  ▸  서명 안 하면 영영 안 도나?", "D+60/90/150/180: S.6088 §1758A(f)·Sec.3 법문 확인(제정일 기준)", "v", "150일·60·90·180", bg="plain")
# S09
body = ("<svg class='b' style='left:0;top:0' width='960' height='540'><g stroke='#fff' stroke-width='4' fill='none'><path d='M480 110 L260 230'/><path d='M480 110 L700 230' stroke-dasharray='10 8'/></g></svg>"
        "<div class='b big' style='left:380px;top:80px;font-size:30px'>대통령</div>"
        "<div class='b card' style='left:80px;top:230px;width:360px;height:100px;text-align:center;padding-top:14px;border-color:#7dffb0'><div class='big' style='font-size:28px;color:#7dffb0'>서명</div><div class='m' style='font-size:18px'>→ D+0 시계 시작</div></div>"
        "<div class='b card' style='left:520px;top:230px;width:360px;height:100px;text-align:center;padding-top:14px;border-style:dashed;border-color:#ff7b7b'><div class='big r' style='font-size:28px'>거부권</div><div class='m' style='font-size:18px'>→ 재의결 · 양원 2/3 <b>가능성</b></div></div>"
        "<div class='b' style='left:520px;top:345px;border:2px dashed #aab6cf;padding:2px 12px;font-size:17px;font-weight:800;color:#e8edf5;background:rgba(0,0,0,.6)'>중국 보복 시나리오? ⚪ 확정 아님</div>")
P["S09"] = page("S09 거부권 분기 8:10", "⚪", body, "331표가 거부권을 넘을까", "대통령 거부권 vs 의회 331표(재의결 계산)  ▸  331표가 거부권을 실제로 뚫을까?", "재의결: 美 헌법 1조 7항 · 불참 101 · 상원은 기록표결 없음 → 단정 금지", "s", "가능성 표기", bg="house")
# S10
body = cards([("① 서명 / 거부", "?", "미확인", GOLD), ("② 12/31 갱신", "?", "미확인", GOLD), ("③ 지수·환율", "?", "미확인", GOLD)], top=120, h=200, w=270) \
    + "<div class='b big' style='left:0;right:0;top:345px;text-align:center;font-size:26px;color:#ff9a9a'>모르는 것이 곧 위험의 크기</div>"
P["S10"] = page("S10 확인할 3가지 8:55", "🟡", body, "내 지갑에서 볼 건 세 가지", "확인된 것 vs 모르는 것의 격차  ▸  세 가지 중 먼저 터지는 건?", "12/24 기준 서명·갱신 결과 공식 확인 안 됨", "u", "전부 미확인")
# S11
L = "".join(f"<div style='margin:6px 0'>✔ {t}</div>" for t in ("331:0 하원 통과", "12/31 승인 만료일(보도)", "15일·50%·150일 법문 확인", "SOX 12/21 -0.67%(집계)"))
Rr = "".join(f"<div style='margin:6px 0'>? {t}</div>" for t in ("서명 여부", "거부권", "승인 갱신", "시행 세부·×4 법문"))
body = (f"<div class='b card' style='left:50px;top:100px;width:410px;height:290px;padding:22px 26px;font-size:26px;font-weight:800'><div class='g' style='font-size:30px;font-weight:900'>확정 4</div>{L}</div>"
        f"<div class='b card' style='left:500px;top:100px;width:410px;height:290px;padding:22px 26px;font-size:26px;font-weight:800;border:3px dashed #8a97ab;color:#aab6cf'><div style='font-size:30px;font-weight:900'>미확인 4</div>{Rr}</div>")
P["S11"] = page("S11 확정 vs 미확인 9:20", "⚪", body, "모르는 쪽이 더 무겁습니다", "확정된 사실 vs 더 무거운 미확인  ▸  미확인 4개가 풀리는 순간 무엇이 터지나?", "-4.57% 는 확정 목록에서 제외(근거 없음)", "s", "검증 반영")
# S12
P["S12"] = page("S12 열린 결말 9:45", "🟡", split(120, "서명? 거부권?", "12/31 · 카운트다운 정지", "미국 · 트럼프", "한국 · 이재명"), "결과 나오는 대로 이어 갑니다",
                "서명(해소 보류) → 2편으로 이월  ▸  12/31 에 어느 쪽으로 터지나?", "다음 편 예고 · 정리표는 설명란·고정댓글", "n")

# ---- 렌더
imgs = {}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": W, "height": H})
    for k, h in P.items():
        pg.set_content(h); pg.wait_for_timeout(250)
        im = Image.open(io.BytesIO(pg.screenshot())).convert("RGB"); imgs[k] = im; im.save(OUT / f"v6_{k}.png")
    b.close()

F = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 26); F2 = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 19)
HEAD = 100; keys = list(P); rows = (len(keys) + 1) // 2
sh = Image.new("RGB", (W * 2 + 30, HEAD + (H + 10) * rows + 10), "#05080f"); dr = ImageDraw.Draw(sh)
dr.text((14, 8), "S.6088 v6 갈등 서사 시안 S00~S12 — 이미지·자막·갈등 축·감정 톤 (렌더·업로드 금지)", font=F, fill="#fff")
arc = [("1막 발단 S00~S02", "#ff5c5c", 3), ("2막 확전 S03~S07", "#f6cf55", 5), ("3막 클라이맥스 S08~S12", "#b3122b", 5)]
x = 14; full = W * 2 + 2; tot = sum(a[2] for a in arc)
for n, c, wv in arc:
    w_ = int(full * wv / tot); dr.rectangle((x, 52, x + w_ - 4, 90), fill=c); dr.text((x + 8, 58), n, font=F2, fill="#111" if c != "#b3122b" else "#fff"); x += w_
for i, k in enumerate(keys):
    sh.paste(imgs[k], (10 + (i % 2) * (W + 10), HEAD + (i // 2) * (H + 10)))
sh.save(OUT / "sheet_v6.jpg", quality=88); sh.save(PREV / "sheet_v6.jpg", quality=88)
for k, im in imgs.items(): im.save(PREV / f"v6_{k}.png")
print(sh.size)
