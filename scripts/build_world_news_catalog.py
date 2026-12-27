"""세계 방송사 그래픽 문법 카탈로그(오리지널 샘플, 로고·상표 복제 없음). --send 시 TG_TOPIC_PREVIEW 전송."""
import html, json, sys, urllib.request, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = Path(r"D:\shorts_preview\world_news_broadcast_catalog")
SANS = "'Malgun Gothic','Segoe UI',Arial,sans-serif"
SERIF = "Georgia,'Batang','Times New Roman',serif"
MONO = "Consolas,'Courier New',monospace"
# id,label,tag,bg,fg,accent,accent2,font,mast,chart,banner,grain,fit,channel,fonts,bar,notes
S = [
 dict(id="cnn",name="CNN",tone="고대비 속보",bg="#111111",fg="#ffffff",ac="#cc0000",ac2="#ffffff",font=SANS,mast="tag",chart="bar",banner="redfull",fit=4,
  ch="속보·정치·사건 이슈 쇼츠",fs="헤드라인 굵은 산세리프 56 / 부제 30 / 티커 22",bar="빨간 풀폭 배너+흰 BREAKING 라벨, 하단 흐르는 티커",ctx="막대 1개 강조(빨강), 나머지 회색"),
 dict(id="bbc",name="BBC News",tone="차콜+레드 클린",bg="#222222",fg="#ffffff",ac="#bb1919",ac2="#e6e6e6",font=SANS,mast="box",chart="line",banner="lefttag",fit=4,
  ch="국제·사회·정책 해설",fs="헤드라인 중간 굵기 52 / 부제 28 / 하단 24",bar="좌측 빨간 사각 라벨+차콜 하단 바, 여백 넉넉",ctx="얇은 선 1개+끝점 라벨, 격자 최소"),
 dict(id="bloomberg",name="Bloomberg",tone="데이터 터미널",bg="#000000",fg="#ffa028",ac="#ff6a00",ac2="#00d4ff",font=MONO,mast="term",chart="multi",banner="ticker2",fit=3,
  ch="증시·환율·원자재 숫자 밀도형",fs="모노/컨덴스드 헤드 44 / 수치 34 / 티커 18",bar="2단 티커(종목·등락 색), 시안 보조선",ctx="다중 선·격자·우측 수치열(밀도 높음)"),
 dict(id="cnbc",name="CNBC",tone="네이비+골드/그린",bg="#06204a",fg="#ffffff",ac="#f2b705",ac2="#1fb25a",font=SANS,mast="tag",chart="bigstat",banner="ticker2",fit=5,
  ch="시황·실적·금리 속보",fs="큰 숫자 96 / 헤드 46 / 티커 22",bar="네이비 바+골드 라벨+초록/빨강 등락 티커",ctx="초대형 수치+등락 화살표, 미니 스파크라인"),
 dict(id="ft",name="Financial Times",tone="연어 페이퍼 세리프",bg="#fff1e5",fg="#33302e",ac="#990f3d",ac2="#0f5499",font=SERIF,mast="serifrule",chart="line",banner="thinrule",fit=5,
  ch="거시경제·금융 분석",fs="세리프 헤드 54 / 부제 28 / 출처 20",bar="가는 룰+작은 출처 캡션, 연어색 종이 배경",ctx="미니멀 라인1개, 주석 텍스트, 점 강조"),
 dict(id="economist",name="The Economist",tone="레드 마스트헤드",bg="#ffffff",fg="#1a1a1a",ac="#e3120b",ac2="#006ba2",font=SERIF,mast="redbar",chart="bar",banner="thinrule",fit=5,
  ch="국가 비교·통계 해설 (본 채널 핵심)",fs="세리프 헤드 52 / 차트 제목 굵은 산세리프 26 / 주석 20",bar="좌상단 빨간 짧은 바+차트 제목, 하단 출처 한 줄",ctx="가로/세로 막대 1색 강조, 청록 보조"),
 dict(id="vox",name="Vox",tone="종이+형광펜",bg="#f4efe3",fg="#1b1b1b",ac="#ffe600",ac2="#3ee6b0",font=SERIF,mast="highlight",chart="doodle",banner="stickers",fit=5,
  ch="'왜 그럴까' 설명형 스토리",fs="굵은 세리프 56 / 라벨 스트립 28 / 캡션 22",bar="형광펜 스와이프+라벨 스트립, 종이 질감",ctx="손그림 느낌 화살표·원 강조, 컷아웃"),
 dict(id="wsj",name="WSJ",tone="크림 세리프+블루",bg="#fbf8f1",fg="#111111",ac="#0274b6",ac2="#111111",font=SERIF,mast="serifrule",chart="stipple",banner="thinrule",fit=4,
  ch="기업·시장·정책 심층",fs="세리프 헤드 52 / 부제 26 / 캡션 20",bar="흑백 절제+포인트 블루 가는 룰",ctx="점묘 일러스트 느낌 면 차트, 포인트 블루 1색"),
 dict(id="reuters",name="Reuters / AP",tone="무채색 팩트",bg="#f2f2f2",fg="#202020",ac="#ff8000",ac2="#6b6b6b",font=SANS,mast="box",chart="bar",banner="lefttag",fit=4,
  ch="팩트 속보·통계 발표",fs="산세리프 중간 50 / 부제 28 / 출처 20",bar="회색 바+작은 오렌지 포인트, 출처·시각 표기",ctx="회색 막대+1개 포인트, 저채도"),
 dict(id="aje",name="Al Jazeera English",tone="블랙/골드 풀블리드",bg="#0b0b0b",fg="#ffffff",ac="#e6a817",ac2="#9a7210",font=SANS,mast="gold",chart="fullbleed",banner="goldbar",fit=3,
  ch="다큐형·지정학·현장 스토리",fs="헤드 52 / 골드 라벨 26 / 캡션 22",bar="골드 얇은 라인+좌하단 락업, 풀블리드 이미지 위",ctx="이미지 위 반투명 수치 오버레이"),
 dict(id="nhk",name="NHK World",tone="저채도 블루 인포",bg="#eef3f8",fg="#1c2b3a",ac="#2a6fb0",ac2="#9bb7d4",font=SANS,mast="box",chart="donut",banner="lefttag",fit=4,
  ch="통계·재난·생활 정보 인포그래픽",fs="헤드 48 / 라벨 28 / 주석 20",bar="연블루 라운드 패널, 아이콘+도넛/픽토",ctx="도넛·픽토그램, 단색 계열 그라데이션"),
 dict(id="kr",name="한국 경제·뉴스 톤",tone="딥네이비+레드/블루",bg="#0a1a3a",fg="#ffffff",ac="#e8192c",ac2="#2d7ff9",font=SANS,mast="tag",chart="updown",banner="redfull",fit=5,
  ch="세로 쇼츠 숫자 이슈 (숫자로 읽는 세상)",fs="헤드 64 굵게 / 수치 120 / 자막 36(16자 이내)",bar="상단 속보 라벨+하단 자막 존, 상승 빨강·하락 파랑",ctx="상승=빨강/하락=파랑(한국식), 큰 수치 1개"),
]
def chart(s):
    a,b,fg=s["ac"],s["ac2"],s["fg"]; k=s["chart"]
    if k=="bar":
        v=[40,55,35,90,50];  return "<svg viewBox='0 0 200 110'>"+"".join(f"<rect x='{10+i*38}' y='{105-h}' width='28' height='{h}' fill='{a if i==3 else (b if s['id']=='reuters' else '#8888')}' opacity='{1 if i==3 else .7}'/>" for i,h in enumerate(v))+f"<line x1='5' x2='195' y1='105' y2='105' stroke='{fg}' opacity='.5'/></svg>"
    if k=="line": return f"<svg viewBox='0 0 200 110'><polyline points='5,85 40,70 75,76 110,45 150,50 190,20' fill='none' stroke='{a}' stroke-width='3'/><circle cx='190' cy='20' r='5' fill='{a}'/><line x1='5' x2='195' y1='100' y2='100' stroke='{fg}' opacity='.4'/></svg>"
    if k=="multi": return f"<svg viewBox='0 0 200 110'>"+"".join(f"<line x1='0' x2='200' y1='{y}' y2='{y}' stroke='{a}' opacity='.18'/>" for y in range(10,110,20))+f"<polyline points='0,80 30,60 60,70 90,40 120,50 150,25 200,35' fill='none' stroke='{a}' stroke-width='2'/><polyline points='0,90 40,85 80,60 120,72 160,55 200,60' fill='none' stroke='{b}' stroke-width='2'/></svg>"
    if k=="bigstat": return f"<div style='font-size:46px;font-weight:900;color:{a};line-height:1'>▲3.25%</div><svg viewBox='0 0 200 40'><polyline points='0,35 30,30 60,32 90,18 130,22 170,8 200,4' fill='none' stroke='{b}' stroke-width='3'/></svg>"
    if k=="doodle": return f"<svg viewBox='0 0 200 110'><rect x='15' y='45' width='40' height='60' fill='#1b1b1b' opacity='.8'/><rect x='80' y='20' width='40' height='85' fill='#1b1b1b' opacity='.8'/><rect x='145' y='65' width='40' height='40' fill='#1b1b1b' opacity='.8'/><ellipse cx='100' cy='45' rx='42' ry='34' fill='none' stroke='#e03030' stroke-width='3' stroke-dasharray='6 3'/><path d='M165 15 q-20 5 -30 30' stroke='#e03030' stroke-width='3' fill='none'/></svg>"
    if k=="stipple": return f"<svg viewBox='0 0 200 110'><path d='M0 90 L40 70 L80 78 L120 40 L160 50 L200 20 L200 105 L0 105Z' fill='{a}' opacity='.25'/><polyline points='0,90 40,70 80,78 120,40 160,50 200,20' fill='none' stroke='{a}' stroke-width='3'/></svg>"
    if k=="fullbleed": return f"<div style='height:100px;background:linear-gradient(135deg,#3a3a3a,#111 60%,#6b4e10);display:flex;align-items:flex-end;padding:6px'><span style='font-size:34px;font-weight:800;color:{a}'>41%</span></div>"
    if k=="donut": return f"<svg viewBox='0 0 120 110'><circle cx='55' cy='55' r='38' fill='none' stroke='{b}' stroke-width='18'/><circle cx='55' cy='55' r='38' fill='none' stroke='{a}' stroke-width='18' stroke-dasharray='140 240' transform='rotate(-90 55 55)'/><text x='55' y='61' text-anchor='middle' font-size='18' font-weight='700' fill='{fg}'>58%</text></svg>"
    if k=="updown": return f"<div style='font-size:54px;font-weight:900;color:{a};line-height:1'>▲ 2.4%</div><div style='font-size:22px;font-weight:800;color:{b};margin-top:4px'>▼ 환율 -0.8%</div>"
def card(s):
    mast={"tag":f"<div class=m style='background:{s['ac']};color:#fff'>BREAKING · 속보</div>","box":f"<div class=m style='background:{s['ac']};color:#fff'>NEWS</div>","term":f"<div class=m style='color:{s['ac']};border-bottom:1px solid {s['ac']}'>MKT&gt; LIVE 09:00</div>","serifrule":f"<div class=m style='color:{s['ac']};border-bottom:2px solid {s['fg']};font-style:italic'>Markets · 시장</div>","redbar":f"<div style='width:46px;height:8px;background:{s['ac']}'></div><div class=m style='color:{s['ac']};padding:2px 0'>그래프 해설</div>","highlight":f"<div class=m style='color:#1b1b1b'><span style='background:{s['ac']};padding:0 4px'>왜 오를까?</span></div>","gold":f"<div class=m style='color:{s['ac']};border-left:4px solid {s['ac']}'>특집 보도</div>"}[s["mast"]]
    head={"bar":"수출 90, 한 해 만에 급증","line":"금리 인하, 시장은 이미 반영","multi":"원·달러 1,430 돌파","bigstat":"국채 금리 급등","doodle":"물가는 왜 안 잡힐까","stipple":"기업 이익 3분기 연속 증가","fullbleed":"에너지 전쟁의 이면","donut":"고령 인구 58% 돌파","updown":"코스피 2,640 상승"}[s["chart"]]
    if s["id"]=="reuters": head="실업률 3.8% 발표"
    if s["id"]=="economist": head="나라별 수출, 누가 웃나"
    b=s["banner"]
    banner={"redfull":f"<div class=bn style='background:{s['ac']};color:#fff'>핵심 한 줄 요약 · 설명란 참고</div>","lefttag":f"<div class=bn style='background:{'#333' if s['bg'] in('#222222',) else s['ac2']};color:{s['fg'] if s['bg']=='#222222' else '#fff'}'><b style='background:{s['ac']};color:#fff;padding:2px 6px;margin-right:6px'>속보</b>핵심 한 줄</div>","ticker2":f"<div class=bn style='background:{s['ac']};color:#000'>KOSPI ▲0.8 · USD/KRW ▲6.2 · WTI ▼1.1 ·</div>","thinrule":f"<div class=bn style='border-top:2px solid {s['fg']};color:{s['fg']};font-size:10px;background:transparent'>Source: 통계청 · 숫자로 읽는 세상</div>","stickers":f"<div class=bn style='background:transparent'><span style='background:{s['ac2']};padding:2px 6px;color:#111;font-weight:800'>소비↑</span> <span style='background:{s['ac']};padding:2px 6px;color:#111;font-weight:800'>물가↑</span></div>","goldbar":f"<div class=bn style='border-top:3px solid {s['ac']};color:{s['ac']};background:#000'>현장 · 분석 · 배경</div>"}[b]
    return f"""<article class='card' data-fit='{s['fit']}' data-tone='{html.escape(s['tone'])}' data-dark='{1 if s['bg'][1]<'5' else 0}'>
<div class='phone' style='background:{s['bg']};color:{s['fg']};font-family:{s['font']}'>
{mast}<div class='hd' style='font-size:20px'>{head}</div><div class='ch'>{chart(s)}</div>{banner}</div>
<div class='info'><h3>{s['name']} <small>{s['tone']}</small></h3>
<p><b>추천</b> {s['ch']}</p>
<p><b>색상</b> {' '.join(f"<i class='sw' style='background:{c}'></i>{c}" for c in dict.fromkeys([s['bg'],s['fg'],s['ac'],s['ac2']]))}</p>
<p><b>폰트</b> {s['fs']}</p><p><b>하단바</b> {s['bar']}</p><p><b>차트</b> {s['ctx']}</p>
<p><b>적합도</b> <span class=stars>{'★'*s['fit']}{'☆'*(5-s['fit'])}</span></p></div></article>"""
page=f"""<!doctype html><html lang=ko><meta charset=utf-8><title>세계 뉴스·경제 방송사 그래픽 카탈로그</title>
<style>*{{box-sizing:border-box}}body{{margin:0;background:#15171c;color:#e8e8e8;font-family:{SANS}}}
header{{padding:18px 24px;position:sticky;top:0;background:#15171cee;z-index:9;border-bottom:1px solid #333}}
h1{{margin:0 0 4px;font-size:20px}}.sub{{font-size:12px;color:#9aa}}
.f button{{margin:6px 6px 0 0;padding:5px 12px;border:1px solid #556;background:#222833;color:#ddd;border-radius:14px;cursor:pointer}}.f button.on{{background:#e8192c;border-color:#e8192c;color:#fff}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px;padding:20px 24px}}
.card{{background:#1e222b;border-radius:10px;padding:12px}}
.phone{{width:216px;height:384px;margin:0 auto 10px;position:relative;overflow:hidden;border-radius:8px;border:1px solid #444;padding:26px 12px 54px;display:flex;flex-direction:column;gap:10px}}
.m{{font-size:11px;font-weight:800;padding:3px 8px;align-self:flex-start;letter-spacing:.5px}}.hd{{font-weight:900;line-height:1.25}}
.ch{{flex:1;display:flex;flex-direction:column;justify-content:center}}.ch svg{{width:100%}}
.bn{{position:absolute;left:0;right:0;bottom:0;padding:10px 12px;font-size:11px;font-weight:700;white-space:nowrap;overflow:hidden}}
.info h3{{margin:0 0 6px;font-size:15px}}.info small{{color:#8ab;font-weight:400;font-size:11px}}.info p{{margin:3px 0;font-size:11.5px;line-height:1.45;color:#cbd}}.info b{{color:#fff;margin-right:4px}}
.sw{{display:inline-block;width:11px;height:11px;border:1px solid #888;vertical-align:-1px;margin:0 3px 0 6px}}.stars{{color:#ffc83d}}
.hide{{display:none}}table{{margin:8px 24px 30px;border-collapse:collapse;font-size:12px;width:calc(100% - 48px)}}td,th{{border:1px solid #333;padding:6px 8px;text-align:left}}th{{background:#222833}}h2{{margin:0 24px;font-size:16px}}
</style><header><h1>세계 주요 뉴스·경제 방송사 그래픽 스타일 카탈로그 (9:16)</h1>
<div class=sub>실제 로고·상표·저작권 이미지 미사용 — 색·레이아웃·타이포·티커·차트 관례를 재구성한 오리지널 교육용 샘플. 브랜드명은 스타일 레퍼런스 라벨.</div>
<div class=f><button class=on data-f=all>전체</button><button data-f=dark>다크 톤</button><button data-f=light>라이트 톤</button><button data-f=fit>적합도 ★5</button><button data-f=chart>차트 중심</button></div></header>
<main>{''.join(card(s) for s in S)}</main>
<h2>규칙 비교표</h2><table><tr><th>스타일</th><th>배경/강조</th><th>폰트</th><th>하단바</th><th>적합도</th></tr>
{''.join(f"<tr><td>{s['name']}</td><td>{s['bg']} / {s['ac']}</td><td>{'모노' if s['font']==MONO else ('세리프' if s['font']==SERIF else '산세리프')}</td><td>{s['bar']}</td><td>{s['fit']}/5</td></tr>" for s in S)}</table>
<script>document.querySelectorAll('.f button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('.f button').forEach(x=>x.classList.remove('on'));b.classList.add('on');const f=b.dataset.f;
document.querySelectorAll('.card').forEach(c=>{{const d=c.dataset;let ok=f=='all'||(f=='dark'&&d.dark=='1')||(f=='light'&&d.dark=='0')||(f=='fit'&&d.fit=='5')||(f=='chart'&&/차트|통계|막대|라인/.test(c.textContent)&&d.fit>=4);c.classList.toggle('hide',!ok)}})}})</script></html>"""
(OUT/"index.html").write_text(page,encoding="utf-8")
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    br=p.chromium.launch(); pg=br.new_page(viewport={"width":1500,"height":900}); errs=[]
    pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.goto((OUT/"index.html").as_uri()); pg.wait_for_timeout(800)
    print("cards",pg.locator(".card").count(),"errs",errs)
    pg.add_style_tag(content="header{position:static!important}"); pg.locator("main").screenshot(path=str(OUT/"contact_sheet.jpg"),type="jpeg",quality=82)
    br.close()
if "--send" in sys.argv:
    sys.path.insert(0,str(ROOT/"tools")); import telegram_notify as tn
    env=tn._read_env(); tok,chat=tn._creds(); th=str(env.get("TG_TOPIC_PREVIEW","")).strip()
    path=OUT/"contact_sheet.jpg"; bd=uuid.uuid4().hex
    f={"chat_id":chat,"caption":f"세계 방송사 그래픽 카탈로그 12종 — {OUT/'index.html'}"}
    if th.isdigit(): f["message_thread_id"]=th
    body=b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k,v in f.items())
    body+=(f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="{path.name}"\r\nContent-Type: image/jpeg\r\n\r\n').encode()+path.read_bytes()+f"\r\n--{bd}--\r\n".encode()
    rq=urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto",data=body,headers={"Content-Type":f"multipart/form-data; boundary={bd}"})
    print("sent",json.load(urllib.request.urlopen(rq,timeout=60)).get("ok"), "thread", th.isdigit())
