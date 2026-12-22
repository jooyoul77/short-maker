"""Bareos v3 시안: 개요 허브(SVG) + Dashboard 1페이지. 사용: python scripts/build_bareos_v3_preview.py"""
import json, pathlib
SRC = pathlib.Path(r"D:\shorts_preview\astryx_bareos_rear_v3")
OUT = pathlib.Path(r"D:\shorts_preview\astryx_bareos_rear_v3_preview")
shot = next(s for s in json.loads((SRC / "coords.json").read_text(encoding="utf-8"))["shots"] if s["key"] == "01_dashboard")

ROWS = {
 1: ("Dashboard 탭", "현재 화면. 24시간 작업 집계와 최근 작업 상태 표시", "로그인 직후 기본 진입 화면"),
 2: ("Jobs 탭", "작업 목록, 실행, 재실행, 타임라인", "최신 ID 순 정렬"),
 3: ("Restore 탭", "복구 마법사. Client → 시점 → 파일 → 복구 위치 순서", "6단계 진행"),
 4: ("Clients 탭", "백업 대상 서버(File Daemon) 목록과 상세", "등록 2대"),
 5: ("Schedules 탭", "백업 실행 시각 규칙 목록과 상태", "규칙 단위 활성·비활성 표시"),
 6: ("Storages 탭", "저장소, 디바이스, 풀, 볼륨 확인", "NFS 저장소 1개"),
 7: ("Director 탭", "서버 상태, 메시지, 카탈로그 관리, 구독 정보", "상태는 Status 하위 탭"),
 8: ("Analytics 탭", "작업 이력 통계 화면", "기간 기본값 사용"),
 9: ("bareos-dir 표시", "현재 연결된 Director 이름", "포트 9101 접속 대상"),
 10: ("요약 새로고침", "24시간 요약 수동 갱신 버튼", "자동 갱신 3초 간격"),
}
pins = shot["pins"]
assert len(pins) == len(ROWS) and all(p["n"] in ROWS for p in pins)

def box(x, y, w, h, n, title, sub):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#FFFFFF" stroke="#1F3450" stroke-width="2"/>'
            f'<circle cx="{x}" cy="{y}" r="18" fill="#1F3450"/><text x="{x}" y="{y+6}" class="n" text-anchor="middle">{n}</text>'
            f'<text x="{x+w/2}" y="{y+h/2-2}" class="t" text-anchor="middle">{title}</text>'
            f'<text x="{x+w/2}" y="{y+h/2+22}" class="s" text-anchor="middle">{sub}</text>')
def pill(cx, cy, txt, w=96):
    return (f'<rect x="{cx-w/2}" y="{cy-15}" width="{w}" height="30" rx="15" fill="#3F7C7E"/>'
            f'<text x="{cx}" y="{cy+5}" class="p" text-anchor="middle">{txt}</text>')
L = lambda d: f'<path d="{d}" fill="none" stroke="#1F3450" stroke-width="3"/>'
W, H = 1400, 400
svg = f'''<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Bareos 구성도">
<style>.n{{font:700 17px 'Malgun Gothic',sans-serif;fill:#fff}}.t{{font:700 20px 'Malgun Gothic',sans-serif;fill:#1F3450}}.s{{font:14px 'Malgun Gothic',sans-serif;fill:#3F7C7E}}.p{{font:700 14px 'Malgun Gothic',sans-serif;fill:#fff}}</style>
<rect width="{W}" height="{H}" fill="#E9F0EF"/>
{L("M240 90 H340")}{L("M540 90 H640")}
{L("M740 130 V190 M540 190 H940 M540 190 V250 M940 190 V250")}
{L("M640 290 H840")}{L("M1040 290 H1140")}
{box(60,60,180,60,1,"브라우저","사용자 PC")}
{box(340,60,200,60,2,"WebUI","Apache + PHP")}
{box(640,60,200,60,3,"Director","백업 총괄 · bareos-dir")}
{box(440,250,200,80,4,"File Daemon","백업 대상 서버")}
{box(840,250,200,80,5,"Storage Daemon","백업 데이터 기록")}
{box(1140,250,200,80,6,"NFS 저장소","백업 파일 보관")}
{pill(290,90,"TCP 80",80)}{pill(590,90,"TCP 9101",90)}
{pill(540,220,"TCP 9102",90)}{pill(940,220,"TCP 9103",90)}
{pill(740,290,"TCP 9103",90)}{pill(1090,290,"NFS 2049",90)}
</svg>'''
FLOW = [("1","브라우저","WebUI 접속","TCP 80"),("2","WebUI","Director 호출","TCP 9101"),
        ("3","Director","File Daemon에 백업 지시","TCP 9102"),("3","Director","Storage Daemon에 기록 지시","TCP 9103"),
        ("4","File Daemon","Storage Daemon으로 데이터 전송","TCP 9103"),("5","Storage Daemon","NFS 저장소에 파일 저장","NFS 2049")]
flow = "".join(f"<tr><td><b class=nb>{a}</b></td><td>{b}</td><td>{c}</td><td><span class=pl>{d}</span></td></tr>" for a,b,c,d in FLOW)
pin_html = "".join(f'<i class="pin" id="pin{p["n"]}" data-n="{p["n"]}" style="left:{p["x_pct"]}%;top:{round(p["y_pct"]*1080/560,2)}%" title="{p["label"]}">{p["n"]}</i>' for p in pins)
row_html = "".join(f'<tr id="row{p["n"]}" data-n="{p["n"]}"><td><b class=nb>{p["n"]}</b></td><td>{ROWS[p["n"]][0]}</td><td>{ROWS[p["n"]][1]}</td><td>{ROWS[p["n"]][2]}</td></tr>' for p in pins)

html = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><title>Bareos · Astryx v2 시안</title>
<style>
:root{{--bg:#F6F3EE;--card:#FFFFFF;--navy:#1F3450;--sage:#3F7C7E;--mint:#E9F0EF;--blue:#2D6BB4}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--navy);font:15px/1.6 'Malgun Gothic',sans-serif}}
nav{{background:var(--navy);display:flex;gap:4px;padding:0 24px}}
nav a{{color:#fff;text-decoration:none;padding:14px 20px;font-weight:700}}nav a:hover{{background:var(--sage)}}
main{{max-width:1440px;margin:0 auto;padding:32px 24px}}h1{{margin:0 0 4px;font-size:28px}}.lead{{color:var(--sage);margin:0 0 20px;font-weight:700}}
section{{background:var(--card);border:1px solid #d9dfdc;padding:24px;margin-bottom:32px}}h2{{margin:0 0 16px;font-size:22px;border-left:6px solid var(--blue);padding-left:12px}}
svg{{width:100%;height:auto;display:block}}
table{{width:100%;border-collapse:collapse;margin-top:20px}}th{{background:var(--navy);color:#fff;text-align:left;padding:10px 12px}}td{{padding:10px 12px;border-bottom:1px solid var(--mint)}}
tbody tr:nth-child(even){{background:var(--mint)}}.nb{{display:inline-block;width:28px;height:28px;border-radius:50%;background:var(--navy);color:#fff;text-align:center;line-height:28px;font-size:14px}}
.pl{{background:var(--sage);color:#fff;border-radius:14px;padding:3px 12px;font-weight:700;font-size:13px;white-space:nowrap}}
.shot{{position:relative;border:1px solid #cfd8d5;aspect-ratio:1920/560;overflow:hidden}}.shot img{{display:block;width:100%}}
.pin{{position:absolute;transform:translate(-50%,-50%);width:28px;height:28px;border-radius:50%;background:var(--navy);color:#fff;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.45);font:700 14px/24px sans-serif;text-align:center;font-style:normal;cursor:pointer;transition:transform .15s}}
.pin:hover{{transform:translate(-50%,-50%) scale(1.15)}}
.pin.hl{{background:var(--blue);box-shadow:0 0 0 6px rgba(45,107,180,.35),0 2px 6px rgba(0,0,0,.45)}}
tr[data-n]{{cursor:pointer}}tr.hl{{background:#cfe0f3!important;outline:2px solid var(--blue);outline-offset:-2px}}
</style>
<nav><a href="#hub">개요 허브</a><a href="#dashboard">Dashboard</a></nav>
<main>
<h1>Bareos 백업 서버 화면 안내</h1><p class="lead">시안 · 개요 허브 + Dashboard 1페이지</p>
<section id="hub"><h2>개요 허브 · 구성도</h2>{svg}
<table><thead><tr><th style="width:60px">순서</th><th>보내는 쪽</th><th>동작</th><th style="width:140px">포트</th></tr></thead><tbody>{flow}</tbody></table></section>
<section id="dashboard"><h2>Dashboard</h2>
<div class="shot">
<img src="assets/01_dashboard.png" alt="Dashboard 화면">{pin_html}</div>
<table><thead><tr><th style="width:60px">번호</th><th style="width:180px">위치</th><th>기능</th><th style="width:240px">기본값</th></tr></thead><tbody>{row_html}</tbody></table></section>
</main>
<script>
var timers={{}};
function hl(el){{el.classList.add('hl');clearTimeout(timers[el.id]);timers[el.id]=setTimeout(function(){{el.classList.remove('hl')}},2000)}}
function jump(n,from){{var t=document.getElementById(from==='pin'?'row'+n:'pin'+n);
t.scrollIntoView({{behavior:'smooth',block:'center'}});hl(t);hl(document.getElementById(from==='pin'?'pin'+n:'row'+n))}}
document.querySelectorAll('.pin').forEach(function(e){{e.onclick=function(){{jump(e.dataset.n,'pin')}}}});
document.querySelectorAll('tr[data-n]').forEach(function(e){{e.onclick=function(){{jump(e.dataset.n,'row')}}}});
</script></html>'''
(OUT / "index.html").write_text(html, encoding="utf-8")
(OUT / "preview_open.bat").write_text('@echo off\r\nstart "" "%~dp0index.html"\r\n', encoding="ascii")
bad = [w for w in ("니다","세요","주의","권장","조언","어디서 무엇을","보고 싶은") if w in html]
print("금칙어:", bad or "0건")
