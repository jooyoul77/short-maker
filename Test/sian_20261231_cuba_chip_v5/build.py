# template: econ_cnn_v5  — 12/27 선례(sian_20261227_econ_muse_cnn/build.py) 구조 + broadcast_modules 모듈 ID(I01·M01·M02·M06·O03·O01)
import json, re, base64, sys
from pathlib import Path
sys.path.insert(0, "D:/shorts-maker/Test/gh_top18_custom/demolab_lint")
import demolab_lint as DL
O = Path(__file__).parent
P = Path("D:/shorts_preview/econ_sian_20261231_cuba_chip_v5")
P.mkdir(parents=True, exist_ok=True)
v4 = Path("D:/shorts_preview/econ_sian_20261229_cuba_chip_v4_muse_visual.html").read_text(encoding="utf-8")
m = re.search(r'alt="opening"', v4); st = v4.rfind('src="', 0, m.start()) + 5
OPEN = v4[st:v4.find('"', st)]          # v4 오프닝 합성(퍼블릭 도메인 실사진 2장, AI 인물 없음)
import io
from PIL import Image as _I
_im = _I.open(io.BytesIO(base64.b64decode(OPEN.split(",", 1)[1]))).convert("RGB")
_im = _im.crop((0, 0, _im.width, int(_im.height * 0.66)))      # 하단의 옛 배너('코스피 5,139')와 작은 글씨 제거 — 사진 부분만
_b = io.BytesIO(); _im.save(_b, "JPEG", quality=88); OPEN = "data:image/jpeg;base64," + base64.b64encode(_b.getvalue()).decode()
C = [
 dict(id="C0", sec=3, mod="I01", tag="속보", kind="img", h="미국, 쿠바 공습", big="", chip="합성 연출용 · 사건 현장 사진 아님",
      sub="미국 쿠바 공습\n한국 증시 진짜 변수는?", src="사진: Wikimedia Commons(Official Presidential Portrait 2025) · U.S. Navy 221009-N-TL968-1248 (퍼블릭 도메인)"),
 dict(id="C1", sec=8, mod="M01", tag="속보", kind="big", h="12/28 새벽 쿠바 공습", big="32발", chip="F-35A 4대 · 쿠바 영공 밖 투하",
      sub="12/28 새벽 F-35A 4대\n정밀유도폭탄 32발 투하\n대응 사격 아직 없다고 알려짐", src="출처: YTN 12/28(CNN 인용·트럼프 발표)"),
 dict(id="C2", sec=10, mod="M06", tag="분석", kind="lr", h="12/30 폐장일 지수", big="5,177.80", chip="코스피 -1.16% · 연간 +22.9%",
      lr=[("코스피", -1.16, "-1.16%"), ("코스닥", 2.27, "+2.27%")],
      sub="코스피 5,177.80 -1.16%\n연간으로는 22.9% 상승\n코스닥 779.11 +2.27%", src="출처: 뉴시스·파이낸셜뉴스·포인트데일리 12/30"),
 dict(id="C3", sec=14, mod="M02", tag="분석", kind="vs", h="반도체 두 종목 동반 하락", big="", chip="삼성전자 176,100원 · SK하이닉스 1,124,000원",
      vs=[("삼성전자", "176,100원", "-2.76%"), ("SK하이닉스", "1,124,000원", "-2.85%")],
      sub="반도체법 새해 첫날 자동 발효\nAI칩 중국 도입 18개월 차단\n삼성·SK 중국공장 5년 예외", src="출처: 파이낸셜뉴스 12/30 · 헤럴드경제 12/31 · 장비 반입은 매년 허가(아주경제 12/28)"),
 dict(id="C4", sec=11, mod="M06", tag="분석", kind="lr", h="희토류 의존도", big="92.8%", chip="금속 영구자석 중국산 비중 · 올해 1~8월",
      lr=[("2024년", 87.4, "87.4%"), ("2026년 1~8월", 92.8, "92.8%")], pos=True,
      sub="중국 희토류 수출 전면 금지 검토\n규제 유예는 1/10 종료\n한국 영구자석 중국산 92.8%", src="출처: 국회예산정책처 보고서 인용 이투데이 12/28"),
 dict(id="C5", sec=7, mod="O03", tag="마감", kind="board", h="12/30 장마감 보드", big="", chip="휴장 전 마지막 거래일",
      board=[("코스피", "5,177.80", "-1.16%"), ("코스닥", "779.11", "+2.27%"), ("삼성전자", "176,100", "-2.76%"), ("SK하이닉스", "1,124,000", "-2.85%"), ("원/달러", "1,333.0", "15:30")],
      sub="원·달러 환율은\n1,333원으로 마감", src="출처: 포인트데일리·파이낸셜뉴스 12/30"),
 dict(id="C6", sec=7, mod="O01", tag="내 지갑", kind="cta", h="내 지갑으로 번역하면", big="변동 주의", chip="투자 권유 아님",
      sub="반도체 비중 큰 계좌일수록\n새해 첫 장 변동이 클 수 있어요\n자세한 수치는 설명란·고정댓글", src="구독: 숫자로 읽는 세상"),
]
t = 0
for c in C: c["start"] = t; t += c["sec"]; c["end"] = t
spec = dict(schema="shorts_html_sian_v1", slug="econ_sian_20261231_cuba_chip_v5", brand="숫자로 읽는 세상", format=dict(w=1080, h=1920, fps=30, duration_s=t), audio=None,
            note="시안 전용 — 음성(VoxCPM2)·Remotion·업로드 없음", scenes=C)
json.dump(spec, open(O / "scene_spec.json", "w", encoding="utf8"), ensure_ascii=False, indent=1)
html = '''<!doctype html><html lang="ko"><meta charset="utf-8"><title>econ_cnn_v5 12/31 쿠바·반도체법 시안</title><!-- template: econ_cnn_v5 --><style>
*{box-sizing:border-box;margin:0}body{background:#000;font-family:'Malgun Gothic','Noto Sans KR',sans-serif}
#st{width:1080px;height:1920px;position:relative;overflow:hidden;background:#0A1A2F;color:#fff;transform-origin:0 0}
.sc{position:absolute;inset:0;opacity:0;transition:opacity .33s}.sc.on{opacity:1}
.L{font-size:150px;font-weight:900;line-height:1}.M{font-size:64px;font-weight:800;line-height:1.25}.S{font-size:36px;font-weight:700;color:#9fb0c3}
.bar{position:absolute;left:0;top:0;width:100%;height:130px;background:#CC0000;display:flex;align-items:center;padding:0 56px;font-weight:900}
.bar i{font-style:normal;background:#fff;color:#CC0000;padding:4px 16px;margin-right:22px}
.h{position:absolute;left:64px;top:190px;width:952px}
.big{position:absolute;left:64px;top:330px;width:952px;color:#ffd84a;white-space:nowrap}
.chip{position:absolute;left:64px;top:510px;width:952px}
.viz{position:absolute;left:64px;top:600px;width:952px;height:700px}
.sub{white-space:pre-line;position:absolute;left:40px;right:40px;top:1340px;text-align:center;background:#000a;padding:22px 26px}
.src{position:absolute;left:64px;bottom:110px;width:952px}
.tick{position:absolute;left:0;bottom:0;width:100%;height:90px;background:#0f1723;border-top:4px solid #CC0000;display:flex;align-items:center;padding:0 56px}
.photo{width:100%;height:700px;object-fit:contain;background:#000}
.row{display:flex;align-items:center;height:110px;border-bottom:2px solid #1b2a42}.row b{flex:1}.row span{width:260px;text-align:right}
.lr .r{display:flex;align-items:center;height:150px}.lr .r em{width:300px;font-style:normal}.lr .r u{display:block;height:90px;text-decoration:none}
.vs{display:flex;gap:30px;height:100%;align-items:center}.vs div{flex:1;text-align:center;padding:60px 10px;border:6px solid #ff5a5a;color:#ff5a5a}
.bb{position:absolute;right:20px;top:140px;z-index:9;background:#000c;color:#fff;font-size:36px;padding:6px 14px;border:1px solid #475569;cursor:pointer}
#rp{display:none;position:fixed;inset:0;overflow:auto;background:#05070c;color:#cbd5e1;padding:30px;z-index:99;font-size:36px;white-space:pre-wrap}
</style><div id="st"></div><button class="bb" onclick="rp.style.display=rp.style.display=='block'?'none':'block'">출처·린트</button><div id="rp">__REPORT__</div><script>
const SPEC=__SPEC__,OPEN="__OPEN__";const st=document.getElementById('st'),rp=document.getElementById('rp');
function viz(c){
 if(c.kind=='img')return `<img class="photo" src="${OPEN}">`;
 if(c.kind=='big')return `<div class="L" style="text-align:center;margin-top:160px;color:#ff5a5a">${c.big}</div>`;
 if(c.kind=='lr'){const mx=Math.max(...c.lr.map(x=>Math.abs(x[1])));return `<div class="lr M">${c.lr.map(x=>`<div class="r"><em>${x[0]}</em><u style="width:${Math.abs(x[1])/mx*430}px;background:${(x[1]<0&&!c.pos)?'#ff5a5a':'#22c55e'}"></u><span style="margin-left:16px">${x[2]}</span></div>`).join('')}</div>`}
 if(c.kind=='vs')return `<div class="vs M">${c.vs.map(x=>`<div>${x[0]}<br>${x[2]}<br><span class="S">${x[1]}</span></div>`).join('')}</div>`;
 if(c.kind=='board')return `<div class="M">${c.board.map(x=>`<div class="row"><b>${x[0]}</b><span>${x[1]}</span><span style="color:${x[2].startsWith('-')?'#ff5a5a':x[2].startsWith('+')?'#22c55e':'#9fb0c3'}">${x[2]}</span></div>`).join('')}</div>`;
 return `<div class="L" style="text-align:center;margin-top:200px;color:#ffd84a">${c.big}</div>`}
SPEC.scenes.forEach(c=>{const d=document.createElement('div');d.className='sc';d.id=c.id;d.innerHTML=`<div class="bar M"><i class=S>${c.tag}</i>숫자로 읽는 세상 · ${c.mod}</div><div class="h M">${c.h}</div>${c.kind=='big'||c.kind=='cta'||c.kind=='img'||!c.big?'':`<div class="big L">${c.big}</div>`}<div class="chip S">${c.chip}</div><div class="viz">${viz(c)}</div><div class="sub M">${c.sub}</div><div class="src S">${c.src}</div><div class="tick S">시안 전용 · 음성·본 렌더 없음</div>`;st.appendChild(d)});
function seek(t){let cur=SPEC.scenes.find(c=>t>=c.start&&t<c.end)||SPEC.scenes.at(-1);document.querySelectorAll('.sc').forEach(e=>e.classList.toggle('on',e.id==cur.id))}
function fit(){st.style.transform=`scale(${Math.min(innerWidth/1080,innerHeight/1920)})`}fit();onresize=fit;
const q=new URLSearchParams(location.search);if(q.has('t'))seek(+q.get('t'));else{let t0=performance.now();(function f(){seek(((performance.now()-t0)/1000)%SPEC.format.duration_s);requestAnimationFrame(f)})()}
</script></html>'''
# ---- 숫자 재대조(F-id) + 린트
claims = [dict(id="F1", value=5177.80, unit="pt", source_id="S_kospi"), dict(id="F3", value=779.11, unit="pt", source_id="S_kosdaq"),
          dict(id="F4", value=-2.76, unit="%", source_id="S_sec"), dict(id="F5", value=-2.85, unit="%", source_id="S_sk"),
          dict(id="F6", value=1333.0, unit="원", source_id="S_fx"), dict(id="F14", value=92.8, unit="%", source_id="S_magnet")]
sources = {"S_kospi": dict(value=5177.80, unit="pt", url="https://www.fnnews.com/news/202612301815459274", date="2026-12-30"),
           "S_kosdaq": dict(value=779.11, unit="pt", url="https://www.pointdaily.co.kr/news/articleView.html?idxno=331838", date="2026-12-30"),
           "S_sec": dict(value=-2.76, unit="%", url="https://www.fnnews.com/news/202612301815459274", date="2026-12-30"),
           "S_sk": dict(value=-2.85, unit="%", url="https://www.fnnews.com/news/202612301815459274", date="2026-12-30"),
           "S_fx": dict(value=1333.0, unit="원", url="https://www.pointdaily.co.kr/news/articleView.html?idxno=331838", date="2026-12-30"),
           "S_magnet": dict(value=92.8, unit="%", url="https://www.etoday.co.kr/news/view/2665977", date="2026-12-28")}
vc = DL.verify_claims(claims, sources)
tmp = html.replace("__SPEC__", json.dumps(spec, ensure_ascii=False)).replace("__OPEN__", OPEN).replace("__REPORT__", "")
lint = DL.lint_html(tmp)
lint_core = DL.lint_html(re.sub(r"data:image/[^\"']+", "", tmp))
report = ("컷별 구성·사용 코드 출처\n" + "\n".join(f"{c['id']} {c['sec']}초 · 모듈 {c['mod']} · {c['h']}" for c in C) +
          "\n\n사용한 오픈소스/자체 코드: broadcast_modules(I01 속보바·M01 빅넘버·M02 1:1 비교·M06 좌우 막대·O03 장마감 보드·O01 행동유도, 자체 22종 HTML 모듈 구성 적용) · "
          "sian_20261227_econ_muse_cnn 빌드 구조 · gh_top18_custom/demolab_lint(Apache-2.0 google-gemini/demolab 패턴) · playwright 캡처 · Pillow 컨택트시트. "
          "미사용: explainer-video(Three.js)·sphyrex-vox-skill·motionforge·html-ppt-skill(이번 컷에 3D·키네틱 포스터가 필요 없어 실행하지 않음).\n"
          "오프닝 사진: 퍼블릭 도메인 실사진 2장 합성(AI 생성 인물 없음) — 합성 연출용 · 사건 현장 사진 아님.\n"
          f"\nverify_claims(숫자·단위·출처 날짜): {'PASS' if not vc else 'FAIL ' + str(vc)}\nlint_html(폰트 3단계·금지 효과): {'PASS' if not lint_core else 'FAIL ' + str(lint_core)}")
final = html.replace("__SPEC__", json.dumps(spec, ensure_ascii=False)).replace("__OPEN__", OPEN).replace("__REPORT__", report)
(O / "index.html").write_text(final, encoding="utf8"); (P / "index.html").write_text(final, encoding="utf8")
print(report[-260:])
from playwright.sync_api import sync_playwright
from PIL import Image
pngs = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
    for i, c in enumerate(C):
        pg.goto((P / "index.html").as_uri() + f"?t={c['start'] + 1}"); pg.wait_for_timeout(900)
        f = P / f"cut{i + 1:02d}.png"; pg.screenshot(path=str(f)); pngs.append(f)
    b.close()
sh = Image.new("RGB", (2160, 1920), "#070b14")
for k, f in enumerate(pngs): sh.paste(Image.open(f).convert("RGB").resize((540, 960)), (k % 4 * 540, k // 4 * 960))
sh.save(P / "contact_sheet.jpg", quality=85)
print("cuts", len(pngs))
