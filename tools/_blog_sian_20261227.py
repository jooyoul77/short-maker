# 일회성: 네이버 정보글 12/31 시안 (카드 4장 + 모바일 index + contact_sheet). 외부 게시 없음.
import sys, json, html
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
OUT = Path(r"D:\shorts_preview\blog_sian_20261227_dec31")
CSS = """*{box-sizing:border-box;margin:0}body{width:1080px;height:1080px;background:#F3F4F6;font-family:'Noto Sans KR','Malgun Gothic',sans-serif;color:#111;padding:60px}
.card{width:960px;height:960px;background:#fff;border-radius:48px;padding:64px;position:relative;box-shadow:0 2px 24px rgba(0,0,0,.06);display:flex;flex-direction:column}
.tag{font-size:30px;font-weight:700;color:var(--ac);letter-spacing:-.5px}.big{font-weight:900;letter-spacing:-4px;color:var(--ac);line-height:1}
.sub{font-size:34px;color:#555;font-weight:500}.pill{border-radius:28px;background:#F3F4F6;padding:28px 34px}.foot{margin-top:auto;font-size:25px;color:#8A8F98;line-height:1.5}
.row{display:flex;gap:24px}.grow{flex:1;min-width:0}.b{font-weight:800}"""
def page(ac, body): return f"<html><head><meta charset=utf-8><style>{CSS}:root{{--ac:{ac}}}</style></head><body><div class=card>{body}</div></body></html>"
R,B="#F2452D","#2B6BF3"
cards = {
"card1_dday": page(R, """<div class=tag>올해 안에 챙기기</div>
<div style="margin-top:30px" class=sub>12월 27일 오늘 → 12월 31일 마감</div>
<div class=big style="font-size:330px;margin:40px 0 36px">D-4</div>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:18px;font-size:34px;font-weight:700">
<div class=pill>국가건강검진</div><div class=pill>스케일링</div><div class=pill>고향사랑기부</div><div class=pill>연금저축·IRP</div></div>
<div class=foot>12월 31일이 지나면 그냥 사라지는 4가지</div>"""),
"card2_agencies": page(B, """<div class=tag>공식 기관 · 절차</div>
<div style="font-size:54px;font-weight:900;margin:18px 0 8px;letter-spacing:-2px">nhis.or.kr</div><div class=sub>국민건강보험공단에서 확인</div>
<div class=pill style="margin-top:34px"><div class=b style="font-size:38px">국가건강검진</div><div class=sub style="margin-top:8px">2026년 짝수년생 · 마감 <b style="color:#F2452D">12/31</b><br>놓치면 2027년 추가신청</div></div>
<div class=pill style="margin-top:22px"><div class=b style="font-size:38px">스케일링</div><div class=sub style="margin-top:8px">만 19세 이상 연 1회 · <b style="color:#F2452D">이월 불가</b><br>본인부담 약 30%</div></div>
<div class=foot>※ 스케일링 약 30%는 2022년 공단 소식지 기준<br>※ 건강검진 대상·추가신청 경로는 nhis.or.kr 확인 필요</div>"""),
"card3_hometown": page(B, """<div class=tag>고향사랑기부제 · 내 지갑 체감</div>
<div class=row style="margin-top:40px;flex:1;align-items:stretch">
<div class="pill grow" style="display:flex;flex-direction:column"><div class=sub>10만원 기부</div><div class=sub style="margin-top:36px">공제</div><div class=big style="font-size:112px;color:#555">10만</div><div class=sub style="margin-top:auto">100% 공제</div></div>
<div class="pill grow" style="display:flex;flex-direction:column;background:#EAF1FF;border:4px solid #2B6BF3"><div class=sub style="color:#2B6BF3;font-weight:700">20만원 기부</div><div class=sub style="margin-top:36px">공제</div><div class=big style="font-size:112px">14.4만</div><div class=sub style="margin-top:auto">+ 최대 6만원 답례품</div></div></div>
<div class=foot style="margin-top:34px">※ 결정세액이 충분하다고 가정한 계산입니다<br>출처 · 고향사랑e음</div>"""),
"card4_pension": page(B, """<div class=tag>연금저축 · IRP 세액공제</div>
<div class=sub style="margin-top:18px">한도 연금저축 <b>600만</b> · IRP 합산 <b>900만</b></div>
<div class=row style="margin-top:36px;flex:1">
<div class="pill grow" style="display:flex;flex-direction:column;background:#EAF1FF;border:4px solid #2B6BF3"><div class=sub style="color:#2B6BF3;font-weight:700">총급여 5,500만원 이하</div><div class=big style="font-size:108px;margin-top:40px">16.5%</div><div class=sub style="margin-top:auto">최대 <b>148.5만</b></div></div>
<div class="pill grow" style="display:flex;flex-direction:column"><div class=sub>총급여 5,500만원 초과</div><div class=big style="font-size:108px;margin-top:40px;color:#555">13.2%</div><div class=sub style="margin-top:auto">최대 <b>118.8만</b></div></div></div>
<div class=foot style="margin-top:34px">※ 2차 자료 일치 · 국세청 원문 확인 전</div>"""),
}
md = Path(r"D:\shorts-maker\docs\scripts\muse_naver_dec31_deadline_20261227.md").read_text(encoding="utf-8")
meta = json.loads(Path(r"D:\shorts-maker\docs\blog_drafts\20261227_naver_info_dec31_deadline.meta.json").read_text(encoding="utf-8"))
def esc(s): return html.escape(s)
img = lambda n: f'<img src="{n}.png" style="width:100%;border-radius:12px;margin:14px 0">'
def para(lines): return "<p>"+"<br>".join(esc(l) for l in lines)+"</p>"
def quote(t): return f'<blockquote><span>“</span>{esc(t)}</blockquote>'
body = ""
body += f'<h1>{esc(meta["title"])}</h1><div class=meta>정보 · 2026.12.27</div><hr>'
body += para(["냉장고에 넣어둔 우유도 유통기한이 지나면 버려야 하는데요.","올해 안에만 쓸 수 있는 혜택도 마찬가지입니다."])
body += para(["12월 31일이 지나면 그냥 사라지는 것들이 있어요.","오늘 네 가지만 챙겨보시면 됩니다."]) + img("card1_dday")
body += quote("올해 검진 대상이면 12월 31일까지입니다")+para(["국가건강검진은 2026년 짝수년생이 대상인데요.","마감은 12월 31일입니다."])+para(["놓치면 2027년에 추가신청을 해야 해요.","예약이 몰릴 수 있으니 먼저 확인하세요."])
body += quote("스케일링은 이월이 안 됩니다")+para(["만 19세 이상이면 연 1회 스케일링을 받을 수 있는데요.","기간은 1월 1일부터 12월 31일까지입니다."])+para(["올해 못 받으면 내년으로 넘어가지 않아요.","동네 치과의원 기준 본인부담은 약 30%입니다."])+img("card2_agencies")+'<p class=note>※ 약 30%는 2022년 공단 소식지 기준이라 현행 비율은 공단에서 확인하세요.</p>'
body += quote("고향사랑기부는 20만원까지 계산이 달라집니다")+para(["10만원 이하는 100% 세액공제인데요.","10만원 초과 20만원 구간은 44%입니다."])+para(["20만원 초과는 16.5%, 특별재난지역은 33%예요.","답례품은 기부금의 30% 한도입니다."])+img("card3_hometown")
body += quote("연금저축과 IRP는 합산 900만원이 한도입니다")+para(["연금저축은 600만원까지인데요.","IRP와 합치면 900만원 한도입니다."])+para(["총급여 5,500만원 이하는 16.5%, 최대 148.5만원이에요.","초과하면 13.2%, 최대 118.8만원입니다."])+img("card4_pension")+'<p class=note>※ 연금 수치는 2차 자료 일치 기준이며 국세청 원문 확인 전입니다.</p>'
body += '<hr><p class=key><b>올해 마감 4가지, 한 번에 보면 이렇습니다</b></p><table><tr><th>항목</th><th>마감</th><th>핵심</th></tr>'
for r in [("국가건강검진","12/31","짝수년생"),("스케일링","12/31","연 1회, 이월 불가"),("고향사랑기부","12/31","20만원 구간 44%"),("연금저축/IRP","12/31","합산 900만원")]:
    body += "<tr>"+"".join(f"<td>{esc(c)}</td>" for c in r)+"</tr>"
body += "</table>"
body += quote("내 지갑 체감 계산")+para(["고향사랑기부 20만원이면 10만원 전액과 다음 10만원의 44%를 합쳐 14.4만원 공제인데요.","답례품까지 받으면 체감은 더 커집니다."])+para(["연금저축/IRP 900만원이면 총급여 구간에 따라 최대 148.5만원 또는 118.8만원입니다."])
body += '<p class=note>※ 가정: 결정세액이 충분하고, 공제 한도와 소득 조건을 충족한 경우입니다.</p><hr>'
body += quote("반대 입장도 있습니다")+para(["기부나 연금은 당장 현금이 묶이는데요.","결정세액이 부족하면 공제를 다 못 받을 수 있어요."])+para(["생활비가 빠듯하면 무리해서 넣지 않는 게 맞습니다."])
body += '<p class=key><b>올해 혜택은 올해 안에 챙기는 게 제일 싸게 먹힙니다.</b></p><hr><p class=tags>'+" ".join(esc(t) for t in meta["tags"])+"</p>"
PAGE = f"""<!doctype html><html lang=ko><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>시안</title><style>
body{{margin:0;background:#fff;font-family:'Noto Sans KR','Malgun Gothic',sans-serif;color:#222;font-size:16px;line-height:1.85}}
.w{{max-width:400px;margin:0 auto;padding:22px 18px 40px}}h1{{font-size:22px;line-height:1.4;margin:6px 0}}.meta{{font-size:12px;color:#999}}
hr{{border:0;border-top:1px solid #e5e5e5;margin:18px 0}}p{{margin:0 0 14px}}blockquote{{margin:30px 0 14px;padding:14px 8px;text-align:center;font-size:18px;font-weight:700;border-top:2px solid #333;border-bottom:1px solid #ccc}}
blockquote span{{display:block;font-size:30px;line-height:.8;color:#03C75A}}.note{{font-size:13px;color:#777}}.key{{font-size:17px;text-align:center}}
table{{width:100%;border-collapse:collapse;font-size:14px;text-align:center;margin:10px 0 20px}}th,td{{border:1px solid #d6d6d6;padding:9px 4px}}th{{background:#f4f4f4}}.tags{{font-size:13px;color:#03A94D;line-height:1.7}}</style></head><body><div class=w>{body}</div></body></html>"""
(OUT/"index.html").write_text(PAGE, encoding="utf-8")
with sync_playwright() as p:
    br = p.chromium.launch()
    c = br.new_context(viewport={"width":1080,"height":1080}, device_scale_factor=2)
    pg = c.new_page()
    for n,h in cards.items():
        pg.set_content(h); pg.wait_for_timeout(300); pg.screenshot(path=str(OUT/f"{n}.png"))
    c2 = br.new_context(viewport={"width":400,"height":900}, device_scale_factor=1.5)
    m = c2.new_page(); m.goto((OUT/"index.html").as_uri()); m.wait_for_timeout(500)
    m.screenshot(path=str(OUT/"_full.png"), full_page=True); br.close()
im = Image.open(OUT/"_full.png").convert("RGB"); W,H = im.size
n = 4; seg = -(-H//n); sheet = Image.new("RGB",(W*n+20*(n+1), seg+40),(220,220,220))
for i in range(n): sheet.paste(im.crop((0,i*seg,W,min(H,(i+1)*seg))),(20+i*(W+20),20))
sheet.save(OUT/"contact_sheet.jpg", quality=88); (OUT/"_full.png").unlink()
for f in sorted(OUT.iterdir()): print(f.name, f.stat().st_size)
print(sheet.size)
