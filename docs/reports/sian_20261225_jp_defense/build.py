import json, html
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
D = Path(__file__).parent
S = lambda n, u: {"name": n, "url": u}
U = {
 "heraldcorp": S("헤럴드경제(국방비 직전 계획 1.5배)", "https://biz.heraldcorp.com/article/10974430"),
 "defpost": S("The Defense Post 2026-12-18", "https://thedefensepost.com/2026/12/18/japan-new-defense-strategy/"),
 "maritime": S("Maritime Executive", "https://maritime-executive.com/article/japan-s-defense-budget-increased-54-as-it-ponders-nuclear-submarines"),
 "latin": S("Latin Times", "https://latintimes.com/japan-defense-overhaul-nuclear-submarine-study-603029"),
 "akahata": S("しんぶん赤旗 2026-12-19", "https://www.jcp.or.jp/akahata/aik26/2026-12-19/2026121901_01_0.php"),
 "nhk": S("NHK 高市首相 방침 표명", "https://news.web.nhk/newsweb/na/nd-20261212de90493"),
 "scmp_cn": S("SCMP 중국 반응", "https://www.scmp.com/news/china/diplomacy/article/3378651/wary-china-warns-japan-nuclear-weapons-after-tokyo-revises-defence-policy"),
 "anews": S("Anadolu/anews 중국 외교부", "https://www.anews.com.tr/world/2026/12/18/china-says-japans-security-strategy-overhaul-violates-defense-oriented-policy"),
 "star": S("The Star 북한 '전쟁국가'", "https://www.thestar.com.my/aseanplus/aseanplus-news/2026/12/18/north-korea-says-japan-readying-to-become-039war-state039-with-nuclear-powered-subs"),
 "scmp_nk": S("SCMP 북한 반응", "https://www.scmp.com/news/asia/east-asia/article/3378626/north-korea-blasts-japans-conspiratorial-way-build-nuclear-submarines"),
 "kc1": S("코리안센터(외교부 초치·역내 평화)", "https://www.koreancenter.or.kr/news/articleView.html?idxno=1456352"),
 "kc2": S("코리안센터(독도 항의)", "https://www.koreancenter.or.kr/news/articleView.html?idxno=1456370"),
 "sbs": S("SBS 독도·국방부 항의", "https://biz.sbs.co.kr/amp/article/20000353815"),
}
def F(i, claim, value, unit, kind, srcs, **kw):
    d = {"id": i, "claim": claim, "value": value, "unit": unit, "kind": kind,
         "sources": [U[s] for s in srcs], "cross_ok": True,
         "status": "verified_derived" if kind in ("computed",) else ("assumption" if kind == "assumed" else "verified")}
    d.update(kw); return d
facts = [
 F("F01","향후 5년(FY2027~31) 방위력 정비 총액",66.3,"조 엔","official",["nhk","heraldcorp","defpost","maritime"]),
 F("F02","직전 계획(2022) 5년 총액",43,"조 엔","official",["maritime","latin","heraldcorp"]),
 F("F03","증가율",54.2,"%","computed",[],formula="66.3/43-1",derived_from=["F01","F02"]),
 F("F04","증가액",23.3,"조 엔","computed",[],formula="66.3-43",derived_from=["F01","F02"]),
 F("F05","연평균(5년)",13.26,"조 엔/년","computed",[],formula="66.3/5",derived_from=["F01"]),
 F("F06","안보 관련 경비 포함 총액(F01과 겹침, 합산 금지)",90,"조 엔(약)","official",["akahata","defpost","maritime"],note="66.3조는 이 90조의 일부. 더하면 안 됨"),
 F("F07","달러 환산(언론 환산)",410,"십억 달러","official",["defpost","maritime","latin"],note="환율은 언론 환산값, 렌더 시 '약'"),
 F("F08","2031회계연도 안보 관련 경비 GDP 대비 목표",3,"%(약)","official",["nhk","heraldcorp","maritime"]),
 F("F09","원자력 추진 잠수함: 도입 '검토'만 명기, 결론은 2027회계연도 내(확정 아님)","검토·2027FY 결론","","official",["akahata","defpost","scmp_nk"]),
 F("F10","개정 간격(2022.12→2026.12)",4,"년","official",["akahata","defpost"]),
 F("F11","중국: 외교부 강력 반대·엄중 항의, 국방부 '신군국주의' 비난","반발","","official",["scmp_cn","anews","defpost"]),
 F("F12","북한: '전쟁국가·침략국가', 핵잠 검토를 '위험한 전쟁 도박'으로 비난","반발","","official",["star","scmp_nk"]),
 F("F13","한국 외교부: 역내 평화·안정에 기여하는 방향이어야 / 독도 영유권 주장 포함에 일본 공사 초치","입장","","official",["kc1","kc2","sbs"]),
 F("F14","미국·필리핀은 지지",  "지지","","official",["defpost"],status_override=True),
]
# F14 단일 출처 → 제외
facts = [f for f in facts if f["id"] != "F14"]
out = {"slug":"econ_jp_defense_20261225","checked_at":"2026-12-25",
 "gate":{"unverified":0,"single_source":0,"unverified_ids":[],"single_ids":[]},
 "kinds":{"official":"공식값(정부·당사자 발표/복수 보도 일치)","computed":"계산값(공식값에서 산식 도출)","assumed":"가정값(이번 시안 0건 사용)"},
 "dropped":{
  "일본 금리 1.5% 30년 최고":"검색상 30년물 약 4.1~4.2%대로 보도 → 주문 수치와 불일치, 미사용",
  "엔/달러 ~162엔":"12월 환율 신뢰 출처 미확인 → 미사용",
  "러시아 반응":"세부 내용 단일·불명확 → 미사용",
  "미국·필리핀 지지":"단일 출처 → 미사용",
  "재원 1/5 미정(법인세 등)":"단일 출처(赤旗) → 미사용",
  "한국 방산 수혜(K-방산)":"검증된 수치 없음 → 수치 주장 금지, 질문형으로만",
  "연 약 20조 엔":"기사별 표현 상이 → 미사용"},
 "facts":facts}
(D/"verified_facts.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")

# 6컷 이중 대본
cuts = [
 dict(n=1,role="훅",head="日 국방비 66.3조 엔",sub=["일본이 5년 동안 쓸 국방비","66조 3천억 엔입니다"],
  tts="일본이 앞으로 오 년 동안 쓸 국방비가 육십육조 삼천억 엔입니다. 사 년 전 계획은 사십삼조 엔이었습니다.",facts="F01·F02",big="66.3조 엔",chart="bar2"),
 dict(n=2,role="실측",head="4년 새 +54%",sub=["43조 엔에서 66.3조 엔으로","54% 늘었습니다"],
  tts="그런데 늘어난 폭이 큽니다. 이십삼조 엔이 더해져서, 오십사 퍼센트가 늘었습니다.",facts="F03·F04",big="+54%",chart="bar2"),
 dict(n=3,role="규모",head="관련 경비 합계 약 90조",sub=["안보 관련 경비까지 묶으면","약 90조 엔입니다"],
  tts="안보 관련 경비까지 묶으면 약 구십조 엔입니다. 육십육조는 이 안에 들어 있는 몫이라, 둘을 더하면 안 됩니다.",facts="F06·F07",big="약 90조 엔",chart="nest"),
 dict(n=4,role="핵잠",head="핵추진 잠수함 검토",sub=["원자력 추진 잠수함 검토","결론은 내년 안에"],
  tts="그래서 더 눈길을 끄는 게 있습니다. 원자력 추진 잠수함을 검토한다고 문서에 적었습니다. 도입이 정해진 건 아니고, 결론은 이천이십칠 회계연도 안에 냅니다.",facts="F09",big="검토 · 확정 아님",chart="timeline"),
 dict(n=5,role="파장",head="중·북 강력 반발",sub=["중국은 엄중 항의","북한은 '전쟁국가'라 비난"],
  tts="그러자 반응이 바로 나왔습니다. 중국은 강하게 반대하며 엄중히 항의했고, 북한은 일본을 전쟁국가라고 불렀습니다.",facts="F11·F12",big="中 항의 · 北 비난",chart="reaction"),
 dict(n=6,role="한국",head="한국 외교부 입장",sub=["한국 외교부 \"역내 평화에","기여하는 방향이어야\""],
  tts="한국 정부는 일본의 방위력 강화가 역내 평화와 안정에 기여하는 방향이어야 한다고 밝혔습니다. 독도 영유권 주장이 문서에 들어간 건 따로 항의했습니다. 핵잠 결론과 이천삼십일 회계연도 국내총생산 삼 퍼센트 목표, 둘을 지켜보세요. 출처는 설명란, 정리는 고정댓글에 있습니다.",facts="F13·F08",big="GDP 3% 목표",chart="gdp"),
]
(D/"script_6cuts.json").write_text(json.dumps({"slug":"econ_jp_defense_20261225","cuts":[
 {"cut":c["n"],"role":c["role"],"subtitle_text":c["sub"],"tts_text":c["tts"],"facts":c["facts"]} for c in cuts],
 "uncertain":["러시아 반응(미사용)","한국 지갑·K-방산 연결: 수치 근거 없어 대본에서 뺌. 필요하면 주열님 별도 지시로 추가 검증","금리 1.5%·162엔: 검증 실패로 제외"]},ensure_ascii=False,indent=1),encoding="utf-8")

# 시각 시안 (CNN 스타일, 카툰 아님)
W,H=540,960; FB="C:/Windows/Fonts/malgunbd.ttf"; FR="C:/Windows/Fonts/malgun.ttf"
f=lambda p,s:ImageFont.truetype(p,s)
RED="#CC0000";NAVY="#0A1A2F";WH="#FFFFFF";SUB="#9fb0c3"
def cut(c):
    im=Image.new("RGB",(W,H),NAVY);d=ImageDraw.Draw(im)
    d.rectangle([32,88,32+168,88+30],fill=RED);d.text((42,90),"속보 · 방산·안보",font=f(FB,18),fill=WH)
    d.text((32,130),c["head"],font=f(FB,46),fill=WH)
    # chart zone
    d.rectangle([32,330,W-32,620],outline="#243a57",width=2)
    t=c["chart"]
    if t=="bar2":
        d.rectangle([70,560-int(43*3.2),170,560],fill="#5b7794");d.rectangle([260,560-int(66.3*3.2),360,560],fill=RED)
        d.text((70,568),"2022 계획 43조",font=f(FR,16),fill=SUB);d.text((260,568),"2026 계획 66.3조",font=f(FB,16),fill=WH)
    elif t=="nest":
        d.rectangle([70,360,W-70,590],fill="#5b7794");d.rectangle([70,360+int(230*(1-66.3/90)),W-70,590],fill=RED)
        d.text((90,370),"안보 관련 경비 약 90조",font=f(FB,20),fill=WH);d.text((90,540),"방위력 정비 66.3조(포함)",font=f(FB,20),fill=WH)
    elif t=="timeline":
        d.line([70,480,W-70,480],fill=SUB,width=4)
        for x,l in [(90,"2026.12 검토 명기"),(400,"FY2027 내 결론")]:
            d.ellipse([x-10,470,x+10,490],fill=RED);d.text((x-45,500),l,font=f(FR,16),fill=WH)
    elif t=="reaction":
        for y,(a,b) in zip([370,480],[("중국","외교부 엄중 항의 · 국방부 '신군국주의'"),("북한","'전쟁국가' · 핵잠 '위험한 도박'")]):
            d.rectangle([60,y,W-60,y+90],fill="#13263f");d.text((76,y+8),a,font=f(FB,26),fill=RED);d.text((76,y+48),b,font=f(FR,16),fill=WH)
    else:
        d.arc([150,380,390,620],180,360,fill="#243a57",width=28);d.arc([150,380,390,620],180,180+54,fill=RED,width=28)
        d.text((200,520),"GDP 3%",font=f(FB,40),fill=WH);d.text((190,572),"2031회계연도 목표",font=f(FR,16),fill=SUB)
    d.text((32,640),c["big"],font=f(FB,40),fill="#ffd54a")
    d.rectangle([0,780,W,840],fill=RED)
    for i,l in enumerate(c["sub"]):d.text((24,784+i*28),l,font=f(FB,24),fill=WH)
    d.rectangle([0,880,W,920],fill="#06101d");d.text((16,888),"日 국방비 5년 66.3조 엔 · 4년 새 +54% · 핵잠은 '검토' 단계 · 투자 권유 아님",font=f(FR,13),fill=SUB)
    d.text((32,930),f"CUT {c['n']} · {c['role']} · 숫자로 읽는 세상",font=f(FR,13),fill=SUB)
    return im
ims=[cut(c) for c in cuts]
for c,im in zip(cuts,ims): im.save(D/f"cut{c['n']:02d}.png")
sheet=Image.new("RGB",(W*3+40,H*2+30+60),"#000");sd=ImageDraw.Draw(sheet)
sd.text((10,12),"12/25 일본 국방비 66.3조 엔(+54%)·핵잠 검토 — CNN 스타일 시안 시트 (렌더 전)",font=f(FB,28),fill=WH)
for i,im in enumerate(ims): sheet.paste(im,(10+(i%3)*(W+10),60+(i//3)*(H+10)))
sheet.save(D/"sheet.jpg",quality=88)

# 패키징 + HTML 계약서
titles=["日, 5년간 국방비 66.3조 엔…4년 새 54% 폭증, 이웃 나라가 들끓는 이유",
        "핵잠수함까지 꺼낸 일본, 중국·북한은 왜 같은 날 반발했나",
        "66조 엔 vs 90조 엔, 일본 국방비 숫자 2개 헷갈리면 안 되는 이유"]
html_doc=f"""<!doctype html><meta charset=utf-8><title>시안 계약서 20261225</title>
<body style="font-family:Malgun Gothic;background:#0A1A2F;color:#fff;padding:24px">
<h1>12/25 일본 국방비 66.3조 엔 + 핵잠 검토 — 시안 계약서</h1>
<p>상태: <b>시안 단계 · 렌더/발행 금지</b>. 컨펌 후에만 VoxCPM2 + clean_ref.wav 본 렌더(StoryGenNews, 6컷, 전환 10프레임).</p>
<img src="sheet.jpg" style="max-width:100%">
<h2>제목 3안</h2><ol>{''.join(f'<li>{html.escape(t)}</li>' for t in titles)}</ol>
<h2>대본(자막/낭독)</h2>{''.join(f"<h3>컷{c['n']} {c['role']}</h3><p>자막: {html.escape(' / '.join(c['sub']))}</p><p>낭독: {html.escape(c['tts'])}</p><p>근거: {c['facts']}</p>" for c in cuts)}
<h2>계약</h2><ul><li>모든 수치는 verified_facts.json 의 F-id 만 사용</li><li>90조와 66.3조는 합산 금지(포함 관계)</li><li>핵잠은 '검토'만, 확정 표현 금지</li><li>카툰 금지, CNN 뉴스 톤</li></ul></body>"""
(D/"sian_contract.html").write_text(html_doc,encoding="utf-8")
(D/"packaging.md").write_text("# 포장지 (베리타시움 원칙)\n\n## 제목 3안\n"+"\n".join(f"{i+1}. {t}" for i,t in enumerate(titles))+
"""

## 썸네일/첫 프레임 A/B
- A(숫자 충격): 붉은 띠 '속보' + 거대한 `66.3조 엔` + 작게 `4년 새 +54%`. 호기심: 얼마나 큰 돈인가.
- B(갈등 구도): `핵잠 검토` 큰 글씨 + 하단 `中 항의 · 北 '전쟁국가'`. 호기심: 이웃이 왜 들끓나.
- 공통: 첫 1초 안에 숫자 1개, 카툰·AI 손 금지, 과장 금지('핵무장' 같은 확정 표현 X).
""",encoding="utf-8")
