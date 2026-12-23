"""S.6088 롱폼 1단계 시안 시트(렌더 아님). 장표 6 + 썸네일 A/B → sheet.jpg"""
import io, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image

R = Path(__file__).resolve().parents[1]
OUT = R / "docs/reports/longform_s6088_20261223"
PREV = Path("D:/shorts_preview/longform_s6088")
W, H = 960, 540
CSS = """*{margin:0;box-sizing:border-box}body{width:960px;height:540px;background:#0b1730;color:#fff;font-family:'Malgun Gothic',sans-serif;position:relative;overflow:hidden}
.t{position:absolute;left:36px;top:22px;font-size:30px;font-weight:800}.tag{position:absolute;right:30px;top:26px;font-size:18px;color:#8fa3c4}
.g{color:#f6cf55}.r{color:#ff6b6b}.m{color:#8fa3c4}.b{position:absolute}
.box{position:absolute;border:2px solid #2a3f6b;background:#12244a;border-radius:10px;padding:14px;font-size:22px;line-height:1.35}
.src{position:absolute;left:36px;bottom:12px;font-size:14px;color:#6c7fa3}"""
def pg(body): return f"<style>{CSS}</style><body>{body}</body>"
def box(x,y,w,h,t,c="",s=22): return f'<div class="box {c}" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;font-size:{s}px">{t}</div>'

P = {}
P["T0 훅"] = pg('<div class="t">① 훅</div><div class="tag">T0</div>'
 '<div class="b g" style="left:0;width:960px;top:120px;text-align:center;font-size:150px;font-weight:900">331 : 0</div>'
 '<div class="b" style="left:0;width:960px;top:310px;text-align:center;font-size:34px">美 하원, 칩 수출통제법 S.6088 통과 (12/21)</div>'
 '<div class="b r" style="left:0;width:960px;top:380px;text-align:center;font-size:40px;font-weight:800">시행 후 시한 150일 · 서명은 아직 미확인</div>'
 '<div class="src">출처: vlsi.kr S.6088 해설 · 서명 여부 2026-12-23 기준 확인 안 됨</div>')
P["T1 3법 비교표"] = pg('<div class="t">② 3법 해부</div><div class="tag">T2 법안 비교표</div>'
 + box(36,90,280,370,'<b class="g">① 칩 라이선스</b><br>승인 15일 전 의회 통지<br>중국·마카오 물량 ≤ 미국 최종사용 50%<br>1260H 기업 전면 거부',"",20)
 + box(340,90,280,370,'<b class="g">② 장비 MATCH</b><br>초크포인트 목록 90일<br>DUV 침지 포함·건식 제외<br>기존 팹 예외 문구',"",20)
 + box(644,90,280,370,'<b class="g">③ 칩 보안·벌금</b><br>위치 검증(핑)<br>킬스위치 권한 없음<br>벌금 30만→120만 달러<br>거래액 2배→4배',"",20)
 + '<div class="src">출처: vlsi.kr 해설(원문 PDF 대조 전) · 3법 분류는 해설 조항 기준 임시 묶음</div>')
P["T3 타임라인"] = pg('<div class="t">③ 시행 후 타임라인</div><div class="tag">T1/T3</div>'
 '<div class="b" style="left:60px;top:268px;width:840px;height:6px;background:#2a3f6b"></div>'
 + "".join(f'<div class="b g" style="left:{x-60}px;top:190px;width:120px;white-space:nowrap;text-align:center;font-size:44px;font-weight:900">{d}</div><div class="b" style="left:{x-100}px;top:300px;width:220px;text-align:center;font-size:19px">{t}</div><div class="b" style="left:{x-9}px;top:260px;width:18px;height:18px;border-radius:9px;background:#f6cf55"></div>'
   for x,d,t in [(130,"60일","원격접근 최종규정"),(370,"90일","MATCH 목록 제출"),(610,"150일","동맹 인증·국가단위 통제<br>(연장 1회 최대 90일)"),(830,"180일","AI 승리 전략 보고서")])
 + '<div class="b r" style="left:36px;top:440px;font-size:22px">※ 모두 "시행일" 기준 — 시행일은 대통령 서명 시점에 결정(미확인)</div><div class="src">출처: vlsi.kr 해설</div>')
P["T4 VEU 연간허가"] = pg('<div class="t">④ 삼성·SK 중국 공장</div><div class="tag">T4 VEU</div>'
 + box(36,90,430,230,'<b class="g">2025.8</b> VEU 지위 철회<br><b class="g">이후</b> 연간 승인 방식<br>대상: 삼성 시안 NAND<br>SK 우시 DRAM·다롄 NAND',"",22)
 + box(494,90,430,230,'<b class="r">12/31 연간 승인 만료</b><br>2027년 허가 결과 <b class="r">미확인</b><br>법안은 기존 팹 예외 문구 있음<br>(해설사 해석)',"",22)
 + '<div class="b r" style="left:36px;top:350px;font-size:26px;font-weight:700">중국 팹 점유율 30~40% : 1차 출처 미확인 → 대본 사용 전 확인</div>'
 + '<div class="src">출처: 헤럴드경제 12/15(연간 승인 12/31 만료) · vlsi.kr</div>')
P["T5 소부장 득실"] = pg('<div class="t">④ 소부장 양날의 검</div><div class="tag">T5</div>'
 + box(36,90,430,330,'<b class="g">득 (가설)</b><br>동맹 인증 통과 시 장비 수출 질서 명확<br>중국 대체 수요 억제 효과',"",22)
 + box(494,90,430,330,'<b class="r">실 (가설)</b><br>중국 매출 의존 장비사 타격<br>중국 보복 경고 (상무부 12/22)<br>SOX -4.87% (12/22)',"",22)
 + '<div class="src">득실은 기획자 가설 · 수치는 vlsi.kr 12/22 미국장 기준</div>')
P["T6 체크포인트"] = pg('<div class="t">⑤ 확정 vs 미확인</div><div class="tag">체크포인트</div>'
 + box(36,90,430,380,'<b class="g">확정</b><br>하원 331:0 (12/21)<br>상원 만장일치 통과<br>수정 없이 대통령 송부<br>중국 외교부·상무부 반발',"",22)
 + box(494,90,430,380,'<b class="r">미확인</b><br>트럼프 서명/거부권<br>시행일·이송일<br>12/31 이후 VEU 허가<br>1/10 미중 휴전 종료(출처 미확인)<br>의회 종료 1/3 → 소멸 가능',"",22)
 + '<div class="src">2026-12-23 기준</div>')
P["썸네일A"] = pg('<div class="tag" style="left:30px;right:auto">THUMB A</div>'
 '<div class="b g" style="left:0;width:960px;top:90px;text-align:center;font-size:170px;font-weight:900">331:0</div>'
 '<div class="b" style="left:0;width:960px;top:300px;text-align:center;font-size:60px;font-weight:900">칩통제 3법, 시한 <span class="r">150일</span></div>'
 '<div class="b m" style="left:0;width:960px;top:420px;text-align:center;font-size:28px">숫자로 읽는 세상</div>')
P["썸네일B"] = pg('<div class="tag" style="left:30px;right:auto">THUMB B</div>'
 '<div class="b" style="left:0;width:960px;top:80px;text-align:center;font-size:64px;font-weight:900">삼전·하닉 중국 공장</div>'
 '<div class="b r" style="left:0;width:960px;top:170px;text-align:center;font-size:150px;font-weight:900">⚠ 30%?</div>'
 '<div class="b" style="left:0;width:960px;top:370px;text-align:center;font-size:44px;font-weight:800">12/31 허가 만료 <span class="g">경고등</span></div>'
 '<div class="b m" style="left:0;width:960px;top:450px;text-align:center;font-size:20px">※ 30% 수치는 1차 확인 후 사용</div>')

imgs = []
with sync_playwright() as p:
    b = p.chromium.launch(); pgx = b.new_page(viewport={"width": W, "height": H})
    for k, h in P.items():
        pgx.set_content(h); pgx.wait_for_timeout(150)
        im = Image.open(io.BytesIO(pgx.screenshot())).convert("RGB"); imgs.append((k, im))
        im.save(OUT / f"panel_{k.split()[0]}.png")
    b.close()
sh = Image.new("RGB", (W*2+30, (H+10)*4+10), "#05080f")
for i, (k, im) in enumerate(imgs):
    sh.paste(im, (10 + (i % 2)*(W+10), 10 + (i//2)*(H+10)))
sh.save(OUT / "sheet.jpg", quality=90); sh.save(PREV / "sheet.jpg", quality=90)
print(sh.size)
