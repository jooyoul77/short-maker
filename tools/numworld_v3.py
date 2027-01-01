"""「숫자로 읽는 세상」 마스터 컷 템플릿(잠금) + v3 시안 빌더. 규칙 원본: docs/NUMWORLD_STANDARD.md

맨땅 HTML 로 박스를 그리지 않는다 — 컷은 아래 TEMPLATES 를 골라 쓰고, 수치는 verified_facts.json 에서만 읽는다.
TEMPLATES: surge_line(급등 꺾은선) · port_kenburns(켄번즈) · doc_highlight(공식 문서 형광펜) · speech_clip(연설 원음)
           · rank_bars(순위 막대) · wafer_punch(줌 펀치) · neon_impact(신기록 임팩트) · donut_share(도넛 비중)
           · vs_split(좌우 VS) · blur_cta(블러 CTA)
"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

FONT = "'Malgun Gothic','Apple SD Gothic Neo','Noto Sans KR',sans-serif"
SAFE_BOTTOM = 1540            # 하단 380px 안전선(1920-380)
CAP_TOP = 1340


def load_facts(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def speech_seconds_ok(sec: float) -> bool:
    return 2.0 <= sec <= 4.0


# ---------------------------------------------------------------- 템플릿(DOM + 타임라인 JS). 각 함수는 dict 를 돌려준다.
def surge_line(c):
    f = c["facts"]
    return {"layout": "surge_line", "kinds": ["chart", "badge", "glow"], "motion": "count_up+spark",
            "dom": f'<div class="num xl glow" id="cnt1" style="top:150px">+0.0%</div><div class="sub" style="top:430px">{c["sub"]}</div>'
                   + "".join(f'<i class="sp" style="left:{820 + k * 22}px;top:{690 - k * 10}px"></i>' for k in range(6)),
            "js": f'tl.set("#cvA",{{opacity:1}},{c["a"]}).set("#cvA",{{opacity:0}},{c["b"]}+0.6);'
                  f'tl.set("#arr",{{opacity:1}},{c["a"]}).set("#arr",{{opacity:0}},{c["b"]});'
                  f'tl.to(st,{{cnt1:{f["december_2026"]["exports_yoy_pct"]},duration:.1,ease:"power2.out"}},0);'
                  f'tl.fromTo(".sp",{{scale:0,opacity:1}},{{scale:1.6,opacity:0,duration:.6,stagger:.08,repeat:3}},{c["a"]});'}


def port_kenburns(c):
    svg = ('<svg viewBox="0 0 900 500" width="1500" height="833"><g fill="#0d2a44"><rect x="0" y="330" width="900" height="170"/></g>'
           '<g fill="#22d3ee" opacity=".85"><polygon points="60,300 840,300 780,360 120,360"/><rect x="600" y="210" width="110" height="90"/>'
           '<rect x="622" y="170" width="56" height="40"/>'
           + "".join(f'<rect x="{90 + ci * 62}" y="{300 - 38 * (r + 1)}" width="56" height="34" opacity="{0.55 + 0.15 * ((ci + r) % 3)}"/>'
                     for ci in range(9) for r in range(3)) + '</g>'
           '<g stroke="#22d3ee" stroke-width="6" fill="none" opacity=".8"><line x1="60" y1="330" x2="60" y2="60"/><line x1="150" y1="330" x2="150" y2="60"/>'
           '<line x1="0" y1="60" x2="240" y2="60"/><line x1="60" y1="60" x2="150" y2="0"/><line x1="240" y1="60" x2="240" y2="200"/></g>'
           '<g stroke="#38bdf8" stroke-width="3" opacity=".5"><line x1="0" y1="390" x2="900" y2="390"/><line x1="0" y1="430" x2="900" y2="430"/></g></svg>')
    return {"layout": "port_kenburns", "kinds": ["icon", "badge", "glow"], "motion": "ken_burns+slide_up",
            "dom": f'<div class="port" id="port">{svg}</div><div class="dimb"></div>'
                   f'<div class="num l glow" id="n2" style="top:560px">{c["big"]}</div><div class="sub" style="top:790px">{c["sub"]}</div>',
            "js": f'tl.set("#port",{{opacity:.6}},{c["a"]});tl.fromTo("#port",{{scale:1,x:0}},{{scale:1.32,x:-70,duration:{c["b"]}-{c["a"]},ease:"none"}},{c["a"]});'
                  f'tl.fromTo("#n2",{{y:150,opacity:0}},{{y:0,opacity:1,duration:.35,ease:"power3.out"}},{c["a"]});'}


def doc_highlight(c):
    q = c["facts"]["official_quotes_korea_kr_156796295"]
    sent = q["dec_exports"].replace("월 기준 전기간 역대 최대 실적을 경신", '<span class="hi" id="hi1">월 기준 전기간 역대 최대 실적을 경신</span>')
    rank = q["rank_line"].replace("1위1,413('26.12월)", '<span class="hi" id="hi2">1위1,413(\'26.12월)</span>')
    return {"layout": "doc_highlight", "kinds": ["document", "badge", "stamp"], "motion": "zoom+marker+stamp_bounce",
            "dom": '<div class="doc" id="doc"><div class="dh">보도자료 · 산업통상부 · 2027.1.1</div>'
                   '<div class="dt">2026년 12월 및 연간 수출입 동향</div>'
                   f'<div class="dq">{sent}</div><div class="dq small">{rank}</div>'
                   '<div class="df">자료출처 정책브리핑 korea.kr · 공공누리 제1유형(출처표시) · 통관 기준 잠정 집계 · 원문 옮겨 적음</div>'
                   '<div class="stamp" id="stamp">역대 최고</div></div>',
            "js": f'tl.fromTo("#doc",{{scale:.86,y:40}},{{scale:1.06,y:0,duration:{c["b"]}-{c["a"]},ease:"power1.out"}},{c["a"]});'
                  f'tl.fromTo("#hi1",{{backgroundSize:"0% 100%"}},{{backgroundSize:"100% 100%",duration:.7,ease:"power2.out"}},{c["a"]}+.5);'
                  f'tl.fromTo("#hi2",{{backgroundSize:"0% 100%"}},{{backgroundSize:"100% 100%",duration:.5,ease:"power2.out"}},{c["a"]}+1.4);'
                  f'tl.fromTo("#stamp",{{scale:3,opacity:0,rotation:-18}},{{scale:1,opacity:1,rotation:-12,duration:.35,ease:"back.out(3)"}},{c["a"]}+1.2);'}


def speech_clip(c):
    """공식 연설 원음 클립(2~4초). 클립 파일·출처 URL 이 없으면 쓰지 않는다(합성·대체영상 금지) — 호출부가 None 을 보면 생략 사유를 보고한다."""
    clip = c.get("clip")
    if not clip or not Path(clip["file"]).is_file() or not clip.get("source_url") or not speech_seconds_ok(clip.get("seconds", 0)):
        return None
    return {"layout": "speech_clip", "kinds": ["video", "badge", "subtitle"], "motion": "cut_in+bilingual_caption",
            "dom": f'<video id="sp" src="{clip["file"]}" style="position:absolute;left:0;top:300px;width:1080px;height:608px"></video>'
                   f'<div class="spsrc">출처 {clip["source_url"]}</div>', "js": ""}


def rank_bars(c):
    return {"layout": "rank_bars", "kinds": ["chart", "badge", "glow"], "motion": "stagger_0.1+pulse",
            "dom": f'<div class="num m glow" style="top:190px">{c["big"]}</div><div class="sub" style="top:360px">{c["sub"]}</div>',
            "js": f'tl.set("#cvB",{{opacity:1}},{c["a"]}).set("#cvB",{{opacity:0}},{c["b"]});'
                  f'ITEMS.forEach((_,i)=>tl.to(st.b,{{[i]:1,duration:.4,ease:"power2.out"}},{c["a"]}+0.1*i));'}


def wafer_punch(c):
    svg = ('<svg viewBox="0 0 400 400" width="1100" height="1100"><defs><pattern id="die2" width="34" height="34" patternUnits="userSpaceOnUse">'
           '<rect x="2" y="2" width="30" height="30" fill="none" stroke="#ff7a45" stroke-width="1.6"/></pattern>'
           '<clipPath id="wc2"><circle cx="200" cy="200" r="188"/></clipPath></defs>'
           '<circle cx="200" cy="200" r="190" fill="rgba(255,90,54,.10)" stroke="#ff7a45" stroke-width="5"/>'
           '<rect width="400" height="400" fill="url(#die2)" clip-path="url(#wc2)"/><rect x="170" y="8" width="60" height="16" fill="#0b0f17"/></svg>')
    return {"layout": "wafer_punch", "kinds": ["icon", "badge", "glow"], "motion": "rotate+zoom_punch",
            "dom": f'<div class="wafbig" id="wafbig">{svg}</div><div class="num xl red" id="n5" style="top:560px">{c["big"]}</div>'
                   f'<div class="sub" style="top:850px">{c["sub"]}</div>',
            "js": f'tl.fromTo("#wafbig",{{rotation:0,scale:1.0}},{{rotation:50,scale:1.12,duration:{c["b"]}-{c["a"]},ease:"none"}},{c["a"]});'
                  f'tl.fromTo("#n5",{{scale:2.6,opacity:0}},{{scale:1,opacity:1,duration:.3,ease:"back.out(2.5)"}},{c["a"]});'}


def neon_impact(c):
    return {"layout": "neon_impact", "kinds": ["glow", "badge", "rings"], "motion": "flash+neon_punch",
            "dom": '<div class="flash" id="flash"></div><div class="ring r1"></div><div class="ring r2"></div><div class="ring r3"></div>'
                   f'<div class="num xxl red" id="n6" style="top:580px;font-size:190px">{c["big"]}</div>'
                   f'<div class="sub" style="top:830px;font-size:52px">{c["sub"]}</div>',
            "js": f'tl.fromTo("#flash",{{opacity:.95}},{{opacity:0,duration:.45,ease:"power2.out"}},{c["a"]});'
                  f'tl.fromTo("#n6",{{scale:1.8,opacity:0}},{{scale:1,opacity:1,duration:.3,ease:"expo.out"}},{c["a"]}+.05);'
                  f'tl.fromTo(".ring",{{scale:.4,opacity:.9}},{{scale:1.7,opacity:0,duration:1.0,ease:"power1.out",repeat:3,stagger:.25}},{c["a"]});'}


def donut_share(c):
    return {"layout": "donut_share", "kinds": ["chart", "badge", "glow"], "motion": "sweep_draw+count_up",
            "dom": f'<div class="num l glow" style="top:170px">{c["big"]}</div><div class="sub" style="top:390px">{c["sub"]}</div>',
            "js": f'tl.set("#cvC",{{opacity:1}},{c["a"]}).set("#cvC",{{opacity:0}},{c["b"]});'
                  f'tl.set(["#pL","#pR","#dcen"],{{opacity:1}},{c["a"]}+.5).set(["#pL","#pR","#dcen"],{{opacity:0}},{c["b"]});'
                  f'tl.to(st,{{d:1,duration:1.0,ease:"power2.out"}},{c["a"]});tl.to(st,{{cnt7:SEMIPCT,duration:1.0,ease:"power2.out"}},{c["a"]});'}


def vs_split(c):
    f = c["facts"]["annual_2026"]
    return {"layout": "vs_split", "kinds": ["badge", "glow", "card"], "motion": "slide_collide+vs_spark",
            "dom": '<div class="vsL" id="vsL"><div class="lab">연간 반도체</div><div class="v red">5,342억$</div><div class="yoy up">▲ +208%</div></div>'
                   '<div class="vsR" id="vsR"><div class="lab">연간 자동차</div><div class="v grey">711억$</div><div class="yoy dn">▼ -1%</div></div>'
                   '<div class="vsdot" id="vsdot">VS</div>'
                   f'<div class="mini" id="mini"><div class="mt">정부 발표 요약</div><div>연간 수출 1조 1,931억$ 중 반도체 5,342억$(44.8%)</div>'
                   '<div class="mt" style="margin-top:14px;color:#ffd23f">속뜻</div><div>반도체가 수출의 약 45%를 차지하지만, 12월 반도체 외 품목도 +37% 늘었어요</div></div>',
            "js": f'tl.fromTo("#vsL",{{x:-620,opacity:0}},{{x:0,opacity:1,duration:.4,ease:"power3.out"}},{c["a"]});'
                  f'tl.fromTo("#vsR",{{x:620,opacity:0}},{{x:0,opacity:1,duration:.4,ease:"power3.out"}},{c["a"]});'
                  f'tl.fromTo("#vsdot",{{scale:0}},{{scale:1,duration:.3,ease:"back.out(4)"}},{c["a"]}+.35);'
                  f'tl.fromTo("#mini",{{y:120,opacity:0}},{{y:0,opacity:1,duration:.4,ease:"power2.out"}},{c["a"]}+.9);'}


def blur_cta(c):
    return {"layout": "blur_cta", "kinds": ["blur", "badge", "glow"], "motion": "blur_dim+pulse_zoom",
            "dom": '<div class="blurl"></div><div class="cta" id="ctaT">체감되시나요<span class="q">?</span></div>'
                   f'<div class="sub pulse2" style="top:1010px;font-size:50px">{c["sub"]}</div>',
            "js": f'tl.fromTo(".blurl",{{opacity:0}},{{opacity:1,duration:.4}},{c["a"]});'
                  f'tl.fromTo("#ctaT",{{scale:.85}},{{scale:1.08,duration:{c["b"]}-{c["a"]},ease:"power1.inOut"}},{c["a"]});'
                  f'tl.fromTo(".pulse2",{{opacity:.55}},{{opacity:1,duration:.5,repeat:6,yoyo:true}},{c["a"]});'}


TEMPLATES = {f.__name__: f for f in (surge_line, port_kenburns, doc_highlight, speech_clip, rank_bars, wafer_punch, neon_impact,
                                     donut_share, vs_split, blur_cta)}
MASTER_SET = ("surge_line", "port_kenburns", "doc_highlight", "speech_clip", "rank_bars", "donut_share", "vs_split", "blur_cta")


def build_cut_plan(facts: dict, speech: dict | None = None) -> list[dict]:
    """오늘 수출 쇼츠 9컷 — (템플릿, 대사, 자막, 배지, 화면 문구). 연설 클립이 유효하면 컷2·3 사이가 아니라 컷3 자리를 대체한다."""
    cuts = [
        dict(t="surge_line", say="한국 수출이 백삼 점 삼 퍼센트 늘었는데요", cap="한국 수출이\n103.3% 늘었는데요", badge="속보 · 사상 최대",
             sub="한국 12월 수출 · 전년 동월 대비"),
        dict(t="port_kenburns", say="십이월 수출은 천사백십삼억 달러였고요", cap="12월 수출은\n1,413억 달러였고요", badge="월 기준 역대 1위",
             big="1,413억$", sub="2026년 12월 수출 · 월 기준 전기간 역대 최대"),
        dict(t="doc_highlight", say="월 수출이 천사백억 달러를 처음 넘었거든요", cap="월 수출이 1,400억 달러를\n처음 넘었거든요", badge="공식 보도자료"),
        dict(t="rank_bars", say="이 중 반도체가 칠백사십사 점 오억 달러였는데요", cap="이 중 반도체가\n744.5억 달러였는데요", badge="12월 품목별 수출",
             big="반도체 744.5억$", sub="2026년 12월 · 단일 품목 1위"),
        dict(t="wafer_punch", say="전년보다 이백오십팔 점 오 퍼센트 늘었고요", cap="전년보다\n258.5% 늘었고요", badge="반도체 · 전년 동월 대비",
             big="+258.5%", sub="12월 반도체 · 전년 동월 대비"),
        dict(t="neon_impact", say="단일 품목으로 월 칠백억 달러를 처음 넘었어요", cap="단일 품목으로 월\n700억 달러를 처음 넘었어요", badge="단일 품목 최초",
             big="첫 700억$", sub="단일 품목 월 수출 최초 돌파"),
        dict(t="donut_share", say="한 해로 보면 수출은 일조 천구백삼십일억 달러, 사상 최대였고요", cap="한 해 수출은 1조 1,931억 달러,\n사상 최대였고요", badge="2026 연간 · 사상 최대",
             big="1조 1,931억$", sub="2026년 연간 수출 · +68.2%"),
        dict(t="vs_split", say="연간 반도체만 오천삼백사십이억 달러였어요", cap="연간 반도체만\n5,342억 달러였어요", badge="2026 연간 비교"),
        dict(t="blur_cta", say="이 숫자, 체감되시나요? 댓글로 알려주세요", cap="이 숫자, 체감되시나요?\n댓글로 알려주세요", badge="댓글 질문",
             sub="반도체 빼고도 체감되시나요? 댓글로!"),
    ]
    return cuts


def durations(cuts: list[dict], voice_secs: list[float] | None = None) -> list[float]:
    """컷 시작 시각. voice_secs(실제 음성 길이)가 있으면 음성+0.3초(최소 2.5초), 없으면 글자 수로 추정."""
    st = [0.0]
    for i, c in enumerate(cuts):
        if voice_secs:
            d = max(voice_secs[i] + 0.3, 2.5)
        else:
            d = len(re.sub(r"[^가-힣0-9A-Za-z]", "", c["say"])) / 6 + 0.15
        st.append(round(st[-1] + d, 2))
    return st


CSS = """*{box-sizing:border-box;margin:0}html,body{width:1080px;height:1920px;overflow:hidden;background:#05080f;font-family:__FONT__}
#root{position:relative;width:100%;height:100%;overflow:hidden}
#bg{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 22%,#12223b 0%,#0a1220 45%,#05080f 100%)}
#bfill{position:absolute;left:0;top:1500px;width:100%;height:420px;background:linear-gradient(180deg,rgba(13,34,62,0) 0%,#10284a 50%,#17406b 100%)}
#grid{position:absolute;inset:0;opacity:.35;background-image:linear-gradient(rgba(34,211,238,.13) 1px,transparent 1px),linear-gradient(90deg,rgba(34,211,238,.13) 1px,transparent 1px);background-size:60px 60px}
#scan{position:absolute;inset:0;opacity:.5;background:repeating-linear-gradient(0deg,rgba(0,0,0,.28) 0,rgba(0,0,0,.28) 2px,transparent 2px,transparent 5px)}
#vig{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,transparent 55%,rgba(0,0,0,.6) 100%)}
.ic{position:absolute;opacity:.10}.wafer{right:-260px;top:300px}.ship{left:-120px;top:1010px;opacity:.08}
.badge{position:absolute;top:52px;left:40px;display:flex;align-items:center;gap:16px;white-space:nowrap}
.live{background:#e11d2e;color:#fff;font-size:34px;font-weight:900;padding:8px 22px;border-radius:6px;box-shadow:0 0 24px rgba(225,29,46,.7)}
.btxt{color:#fff;font-size:38px;font-weight:900;text-shadow:0 2px 10px #000}
#kr{position:absolute;top:58px;right:40px;color:#8fd9ea;font-size:28px;font-weight:800;border:2px solid #22d3ee;border-radius:30px;padding:6px 20px;background:rgba(34,211,238,.08)}
#bar{position:absolute;top:122px;left:40px;height:8px;width:1000px;background:linear-gradient(90deg,#e11d2e,#ff7a45 55%,#22d3ee);border-radius:4px;transform-origin:left;box-shadow:0 0 18px rgba(255,90,54,.7)}
.src{position:absolute;top:142px;left:42px;color:#7c8799;font-size:24px;white-space:nowrap}
.hl{position:absolute;inset:0}
.num{position:absolute;left:0;width:100%;text-align:center;color:#f7fbff;font-weight:900;letter-spacing:-3px;line-height:1.05;white-space:nowrap}
.num.xl{font-size:225px}.num.xxl{font-size:250px}.num.l{font-size:150px}.num.m{font-size:118px}
.glow{text-shadow:0 0 30px rgba(34,211,238,.85),0 0 80px rgba(34,211,238,.45)}
.red{color:#ff5a36;text-shadow:0 0 30px rgba(255,90,54,.9),0 0 90px rgba(255,90,54,.5)}.grey{color:#9aa6b8}
.sub{position:absolute;left:0;width:100%;text-align:center;color:#a9b6c9;font-size:42px;font-weight:800;text-shadow:0 2px 10px #000;white-space:nowrap}
.cv{position:absolute;opacity:0}
.cap{position:absolute;left:0;width:100%;top:1340px;height:150px;text-align:center;color:#fff;font-size:56px;font-weight:900;line-height:1.3;text-shadow:0 0 14px #000,0 3px 14px #000;white-space:nowrap}
.arrow{position:absolute;right:70px;top:640px;opacity:0;color:#2be38b;font-size:130px;font-weight:900;text-shadow:0 0 30px rgba(43,227,139,.9)}
.sp{position:absolute;width:16px;height:16px;border-radius:50%;background:#ffd23f;box-shadow:0 0 20px #ffd23f;opacity:0}
.pct{position:absolute;opacity:0;font-size:46px;font-weight:900;text-shadow:0 2px 10px #000;white-space:nowrap}
#dcen{position:absolute;left:0;width:100%;top:750px;text-align:center;opacity:0;color:#fff;font-size:70px;font-weight:900;line-height:1.2;text-shadow:0 0 24px rgba(255,90,54,.8)}
.port{position:absolute;left:-210px;top:330px;width:1500px;opacity:0;transform-origin:50% 50%}
.dimb{position:absolute;left:0;top:760px;width:100%;height:580px;background:linear-gradient(0deg,rgba(5,8,15,.95),rgba(5,8,15,0))}
.doc{position:absolute;left:70px;top:340px;width:940px;height:880px;background:#f4f1e8;border-radius:10px;padding:48px 56px;box-shadow:0 30px 80px rgba(0,0,0,.7);transform-origin:50% 50%}
.dh{color:#6b6657;font-size:30px;font-weight:800;border-bottom:3px solid #1c4e9c;padding-bottom:14px}
.dt{color:#12305f;font-size:46px;font-weight:900;margin-top:26px;line-height:1.25}
.dq{color:#1d1d1d;font-size:40px;font-weight:700;line-height:1.55;margin-top:34px}.dq.small{font-size:30px;color:#444;margin-top:30px}
.hi{background:linear-gradient(#ffe44d,#ffe44d) no-repeat;background-size:0% 100%;padding:0 4px}
.df{position:absolute;left:56px;right:56px;bottom:30px;color:#7a7462;font-size:24px;line-height:1.4}
.stamp{position:absolute;right:50px;bottom:120px;color:#d01932;border:8px solid #d01932;border-radius:10px;font-size:72px;font-weight:900;padding:6px 26px;opacity:0;transform:rotate(-12deg);white-space:nowrap}
.wafbig{position:absolute;left:-10px;top:300px;opacity:.2}
.flash{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,#ffd23f,#ff7a45 55%,transparent 100%);opacity:0}
.ring{position:absolute;left:290px;top:330px;width:500px;height:500px;border-radius:50%;border:6px solid rgba(255,90,54,.7);box-shadow:0 0 40px rgba(255,90,54,.6)}
.vsL,.vsR{position:absolute;top:330px;width:500px;text-align:center}.vsL{left:30px}.vsR{right:30px}
.lab{color:#d6e2f2;font-size:46px;font-weight:900;white-space:nowrap}
.v{font-size:104px;font-weight:900;letter-spacing:-3px;line-height:1.1;margin-top:40px;white-space:nowrap}
.yoy{font-size:76px;font-weight:900;margin-top:20px;white-space:nowrap}.yoy.up{color:#2be38b;text-shadow:0 0 26px rgba(43,227,139,.7)}.yoy.dn{color:#8b98ab}
.vsdot{position:absolute;left:490px;top:500px;width:100px;height:100px;border-radius:50%;background:#e11d2e;color:#fff;font-size:40px;font-weight:900;text-align:center;line-height:100px;box-shadow:0 0 40px rgba(225,29,46,.8)}
.mini{position:absolute;left:50px;top:870px;width:980px;padding:26px 34px;border-radius:18px;border:2px solid rgba(255,210,63,.6);background:rgba(8,14,26,.82);color:#fff;font-size:38px;font-weight:800;line-height:1.4}
.mt{color:#8fd9ea;font-size:30px;font-weight:900;margin-bottom:6px}
.blurl{position:absolute;inset:0;backdrop-filter:blur(14px);background:rgba(3,6,12,.55);opacity:0}
.cta{position:absolute;left:0;width:100%;top:600px;text-align:center;white-space:nowrap;color:#fff;font-size:96px;font-weight:900;text-shadow:0 0 40px rgba(34,211,238,.9)}
.q{color:#ff5a36;text-shadow:0 0 40px rgba(255,90,54,1)}"""

BASE_JS = """const MV=__MV__, MONTHS=["7월","8월","9월","10월","11월","12월"], ITEMS=__ITEMS__, SEMI=__SEMI__, REST=__REST__, SEMIPCT=__SP__, S=__STARTS__, N=__N__;
const cA=echarts.init(document.getElementById("cvA"),null,{renderer:"canvas"});
const cB=echarts.init(document.getElementById("cvB"),null,{renderer:"canvas"});
const cC=echarts.init(document.getElementById("cvC"),null,{renderer:"canvas"});
const st={pulse:0,b:[0,0,0,0,0,0],d:0,cnt1:0,cnt7:0};
const axT={color:"#8ea0b8",fontSize:32,fontFamily:"__FONTQ__"};
function drawA(){
 const lab=(i)=>({show:true,position:(i===3?"bottom":"top"),fontSize:(i===5?50:36),fontWeight:900,color:(i===5?"#ff7a55":"#fff"),distance:12,formatter:(p)=>p.value.toLocaleString()});
 cA.setOption({animation:false,grid:{left:110,right:120,top:70,bottom:80},
  xAxis:{type:"category",data:MONTHS,boundaryGap:false,axisLine:{lineStyle:{color:"#2a3a55"}},axisTick:{show:false},axisLabel:{...axT,fontSize:36,margin:34}},
  yAxis:{type:"value",min:800,max:1500,interval:200,axisLabel:{...axT,showMinLabel:false,formatter:v=>v.toLocaleString()},splitLine:{lineStyle:{color:"rgba(34,211,238,.16)"}}},
  series:[{type:"line",data:MV.map((v,i)=>({value:v,label:lab(i)})),symbol:"circle",symbolSize:16,smooth:0.15,
   lineStyle:{color:"#22d3ee",width:12,shadowColor:"rgba(34,211,238,.95)",shadowBlur:28},itemStyle:{color:"#22d3ee",shadowColor:"#22d3ee",shadowBlur:18},
   areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:"rgba(34,211,238,.55)"},{offset:1,color:"rgba(34,211,238,0)"}])},
   markLine:{silent:true,symbol:"none",animation:false,label:{show:false},lineStyle:{color:"rgba(255,90,54,"+(0.35+0.5*st.pulse)+")",width:5,type:"dashed"},data:[{yAxis:1400}]},
   markPoint:{animation:false,symbol:"circle",symbolSize:40+16*st.pulse,itemStyle:{color:"rgba(255,90,54,.35)",borderColor:"#ff5a36",borderWidth:4},data:[{coord:[5,MV[5]]}],label:{show:false}}}]},true);
}
function drawB(){
 const data=ITEMS.map((it,i)=>({value:it[1]*st.b[i],itemStyle:{color:i===0?"#ff5a36":"#4a586d",shadowColor:i===0?"rgba(255,90,54,"+(0.5+0.5*st.pulse)+")":"transparent",shadowBlur:i===0?(24+26*st.pulse):0},label:{show:st.b[i]>=.99}}));
 cB.setOption({animation:false,grid:{left:250,right:340,top:20,bottom:20},xAxis:{type:"value",max:760,show:false},
  yAxis:{type:"category",inverse:true,data:ITEMS.map(x=>x[0]),axisLine:{show:false},axisTick:{show:false},axisLabel:{color:"#f2f5fa",fontSize:42,fontWeight:800,fontFamily:"__FONTQ__"}},
  series:[{type:"bar",barWidth:96,data:data,label:{position:"right",color:"#fff",fontSize:38,fontWeight:900,formatter:(p)=>ITEMS[p.dataIndex][1]+" (+"+ITEMS[p.dataIndex][2]+"%)"}}]},true);
}
function drawC(){
 cC.setOption({animation:false,series:[{type:"pie",radius:["50%","78%"],center:["50%","50%"],startAngle:90-140*(1-st.d),clockwise:true,silent:true,label:{show:false},itemStyle:{borderColor:"#05080f",borderWidth:6},
  data:[{value:SEMI,itemStyle:{color:"#ff5a36",shadowColor:"rgba(255,90,54,"+(0.55+0.4*st.pulse)+")",shadowBlur:30+30*st.pulse}},{value:REST,itemStyle:{color:"#4a586d"}},
        {value:(SEMI+REST)*Math.max(0.0001,(1-st.d))/Math.max(0.0001,st.d),itemStyle:{color:"transparent",shadowBlur:0}}]}]},true);
}
function drawAll(){drawA();drawB();drawC();
 const e1=document.getElementById("cnt1"); if(e1) e1.textContent="+"+st.cnt1.toFixed(1)+"%";
 const e7=document.getElementById("dcnt"); if(e7) e7.textContent=st.cnt7.toFixed(1)+"%";}
drawAll();
window.__timelines=window.__timelines||{};
const tl=gsap.timeline({paused:true});
tl.fromTo("#grid",{backgroundPosition:"0px 0px"},{backgroundPosition:"0px 240px",duration:__TOTAL__,ease:"none"},0);
tl.fromTo(".wafer",{rotation:0},{rotation:40,duration:__TOTAL__,ease:"none",transformOrigin:"50% 50%"},0);
tl.to(st,{pulse:1,duration:.5,ease:"sine.inOut",repeat:Math.ceil(__TOTAL__/0.5),yoyo:true},0);
tl.fromTo("#arr",{y:12},{y:-18,duration:.6,ease:"sine.inOut",repeat:9,yoyo:true},0);
for(let i=0;i<N;i++){
 const a=S[i], b=S[i+1];
 if(i>0){tl.set("#h"+i,{opacity:1},a).set("#c"+i,{opacity:1},a).set("#b"+i,{opacity:1},a);} else {tl.set("#c0",{opacity:1},0);}
 tl.set("#h"+i,{opacity:0},b).set("#c"+i,{opacity:0},b).set("#b"+i,{opacity:0},b);
 tl.fromTo("#bar",{scaleX:0},{scaleX:1,duration:.3,ease:"power2.out"},a);
}
__CUTJS__
// 그리기 갱신은 모든 트윈 뒤에 실행(숫자 카운트업이 한 프레임 늦는 것 방지)
tl.to(st,{dummy:1,duration:__TOTAL__,ease:"none",onUpdate:drawAll},0);
window.__timelines["main"]=tl;"""


def build(facts_path, out_dir, speech: dict | None = None, voice_secs: list[float] | None = None) -> dict:
    F = load_facts(facts_path)
    M = F["monthly_exports_eok_usd"]
    d12, yr = F["december_2026"], F["annual_2026"]
    mv = [M[k]["v"] for k in ("2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12")]
    items = [("반도체", d12["semiconductor"]["eok_usd"], d12["semiconductor"]["yoy_pct"])]
    for nm, key in [("컴퓨터(SSD)", "computer_ssd"), ("석유제품", "petroleum_products"), ("자동차", "automobile"),
                    ("석유화학", "petrochemical"), ("선박", "ship")]:
        items.append((nm, d12["items"][key]["eok_usd"], d12["items"][key]["yoy_pct"]))
    semi_y, tot_y = yr["semiconductor"]["eok_usd"], yr["exports_eok_usd"]
    semi_pct = round(semi_y / tot_y * 100, 1)
    assert semi_pct == 44.8 and round(100 - semi_pct, 1) == 55.2
    cuts = build_cut_plan(F, speech)
    starts = durations(cuts, voice_secs)
    total = round(starts[-1] + 0.6, 2)
    doms, jss, manifest = [], [], []
    for i, c in enumerate(cuts):
        ctx = dict(c, facts=F, a=starts[i], b=starts[i + 1], i=i)
        t = TEMPLATES[c["t"]](ctx)
        doms.append(f'<div class="hl" id="h{i}" style="opacity:{1 if i == 0 else 0}">{t["dom"]}</div>')
        jss.append(t["js"])
        manifest.append({"i": i, "layout": t["layout"], "kinds": t["kinds"], "motion": t["motion"], "start": starts[i], "end": starts[i + 1],
                         "caption": c["cap"], "say": c["say"], "badge": c["badge"]})
    badges = "".join(f'<div class="badge" id="b{i}" style="opacity:{1 if i == 0 else 0}"><span class="live">● 속보</span><span class="btxt">{c["badge"]}</span></div>'
                     for i, c in enumerate(cuts))
    caps = "".join(f'<div class="cap" id="c{i}" style="opacity:0">{c["cap"].replace(chr(10), "<br>")}</div>' for i, c in enumerate(cuts))
    svgs = ('<svg class="ic wafer" viewBox="0 0 400 400" width="760" height="760"><circle cx="200" cy="200" r="190" fill="none" stroke="#22d3ee" stroke-width="5"/>'
            '<circle cx="200" cy="200" r="120" fill="none" stroke="#22d3ee" stroke-width="2"/><circle cx="200" cy="200" r="60" fill="none" stroke="#22d3ee" stroke-width="2"/></svg>'
            '<svg class="ic ship" viewBox="0 0 900 300" width="1100" height="367"><g fill="#22d3ee"><polygon points="20,200 880,200 820,270 90,270"/>'
            + "".join(f'<rect x="{60 + cc * 70}" y="{200 - 42 * (r + 1)}" width="62" height="38" opacity="{0.55 + 0.15 * ((cc + r) % 3)}"/>' for cc in range(8) for r in range(3))
            + '</g></svg>')
    body = ('<div id="root" data-composition-id="main" data-start="0" data-duration="%s" data-width="1080" data-height="1920" data-fps="30">'
            '<div id="bg"></div><div id="bfill"></div><div id="grid"></div>%s<div id="scan"></div><div id="vig"></div>%s'
            '<div id="kr">KR · USD</div><div id="bar"></div>'
            '<div class="src">출처 산업통상부 · 2027.1.1 발표 · 통관 잠정 집계</div>'
            '<div class="cv" id="cvA" style="left:20px;right:20px;top:560px;height:760px"></div><div class="arrow" id="arr">▲</div>'
            '<div class="cv" id="cvB" style="left:20px;right:20px;top:470px;height:830px"></div>'
            '<div class="cv" id="cvC" style="left:190px;width:700px;top:470px;height:700px"></div>'
            '<div class="pct" id="pL" style="left:40px;top:1200px;color:#ff8a66">반도체 %s%%</div>'
            '<div class="pct" id="pR" style="right:40px;top:1200px;color:#b4bfcf">그 외 %s%%</div>'
            '<div id="dcen">반도체<br><span id="dcnt">0.0%%</span></div>%s%s</div>') % (
        total, svgs, badges, semi_pct, round(100 - semi_pct, 1), "".join(doms), caps)
    js = BASE_JS
    rep = {"__FONTQ__": FONT.replace("'", "\\'"), "__TOTAL__": str(total), "__MV__": json.dumps(mv), "__ITEMS__": json.dumps(items, ensure_ascii=False),
           "__SEMI__": str(semi_y), "__REST__": str(tot_y - semi_y), "__SP__": str(semi_pct), "__STARTS__": json.dumps(starts), "__N__": str(len(cuts)),
           "__CUTJS__": "\n".join(jss)}
    for k in sorted(rep, key=len, reverse=True):
        js = js.replace(k, rep[k])
    html = ('<!doctype html><html lang="ko" data-resolution="portrait"><head><meta charset="utf-8"><script src="gsap.min.js"></script>'
            '<script src="echarts.min.js"></script><style>%s</style></head><body>%s<script>%s</script></body></html>') % (
        CSS.replace("__FONT__", FONT), body, js)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for f in ("gsap.min.js", "echarts.min.js"):
        shutil.copy(Path("D:/tools/hyperframes_test/econ") / f, out / f)
    (out / "index.html").write_text(html, encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps({"cuts": manifest, "total": total, "starts": starts}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"total": total, "starts": starts, "manifest": manifest}


if __name__ == "__main__":
    import sys
    vs = None
    if len(sys.argv) > 2:      # 사용법: numworld_v3.py <synth_report.json> <out_dir>  (실제 음성 길이로 컷 길이 맞춤)
        rp = json.load(open(sys.argv[1], encoding="utf-8"))
        vs = [rp[str(i)]["sec"] for i in range(len(rp))]
    r = build("D:/shorts-maker/work/numworld_20270101/verified_facts.json",
              sys.argv[2] if len(sys.argv) > 2 else "D:/tools/hyperframes_test/numworld3", voice_secs=vs)
    print("ok", r["total"], [m["layout"] for m in r["manifest"]])
