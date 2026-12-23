"""변형 차트 v2 — Apache ECharts(MIT, tools/vendor/echarts.min.js) 로 렌더. 손코딩 SVG 폐기.
규칙: 실측 없는 수치 금지(면적=위계 라벨), 강조색 1개, Bloomberg/Astryx 절제 팔레트, 출처 필수.
사용: python tools/variant_charts_sheet_v2.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ECHARTS_JS = ROOT / "tools" / "vendor" / "echarts.min.js"
P = dict(bg="#0B0F14", panel="#141A22", red="#E5484D", amber="#F5A623", grey="#8B949E",
         text="#E6EDF3", grid="rgba(139,148,158,0.08)")
FONT = "'Malgun Gothic','Apple SD Gothic Neo',sans-serif"
BANNED = {"#FF0000", "#0066FF", "#00CC99"}


def _axis(name=None, fmt=None, **kw):
    d = dict(axisLine=dict(lineStyle=dict(color=P["grey"], opacity=.5)),
             axisLabel=dict(color=P["grey"], fontSize=24, fontFamily=FONT, formatter=fmt),
             splitLine=dict(show=True, lineStyle=dict(color="#8B949E", opacity=0.08, width=2)),
             axisTick=dict(show=False))
    if name:
        d.update(name=name, nameTextStyle=dict(color=P["grey"], fontSize=22, fontFamily=FONT))
    d.update(kw)
    return d


def _base(**kw):
    o = dict(animation=False, backgroundColor="transparent", textStyle=dict(fontFamily=FONT),
             grid=dict(left=200, right=90, top=70, bottom=70))
    o.update(kw)
    return o


def spec_dayret():
    cats = ["WTI 원유", "나스닥", "SOX 반도체", "엔비디아"]
    vals = [3.3, -1.08, -4.57, -4.60]
    data = [dict(value=v, itemStyle=dict(color=P["red"] if c == "SOX 반도체" else "#4B5563"))
            for c, v in zip(cats, vals)]
    opt = _base(
        xAxis=_axis("등락률(%)", "{value}%", min=-6, max=4, interval=2, nameLocation="middle", nameGap=52),
        yAxis=dict(type="category", data=cats, axisLabel=dict(color=P["text"], fontSize=26, fontFamily=FONT),
                   axisLine=dict(lineStyle=dict(color=P["grey"], opacity=.5)), axisTick=dict(show=False)),
        series=[dict(type="bar", data=data, barWidth=46,
                     label=dict(show=True, position="right", color=P["text"], fontSize=28, fontWeight="bold",
                                formatter="{c}%"))])
    opt["xAxis"]["type"] = "value"
    return dict(tag="MARKETS · 일간 등락", head="반도체지수, 하루 -4.57%",
                sub="2026-12-23 미국장 마감 기준 · 전일 대비 %", src="출처: 시장 마감 시세(2026-12-23)",
                opt=opt, bg="v2_cut01.png")


def spec_vote():
    opt = _base(grid=None, series=[dict(type="pie", radius=["56%", "78%"], center=["50%", "50%"], startAngle=90,
        label=dict(show=False), itemStyle=dict(borderColor=P["panel"], borderWidth=4),
        data=[dict(name="찬성", value=331, itemStyle=dict(color=P["amber"])),
              dict(name="반대", value=0, itemStyle=dict(color="#4B5563"))])],
        graphic=[dict(type="text", left="center", top="40%", style=dict(text="331 : 0", fill=P["text"],
                      font=f"bold 96px {FONT}")),
                 dict(type="text", left="center", top="56%", style=dict(text="찬성 : 반대 (하원 표결)",
                      fill=P["grey"], font=f"26px {FONT}"))])
    return dict(tag="POLICY · 수출통제법", head="하원, 반대 0표로 통과",
                sub="2026-12-22 하원 표결 · 투표 참여분 기준 비율 100%", src="출처: 미 하원 표결 결과(보도, 지시서 수치)",
                opt=opt, bg="v2_cut02.png")


def spec_waterfall():
    opt = _base(
        xAxis=dict(type="category", data=["직전", "낙폭", "이번"], axisLabel=dict(color=P["text"], fontSize=26, fontFamily=FONT),
                   axisLine=dict(lineStyle=dict(color=P["grey"], opacity=.5)), axisTick=dict(show=False)),
        yAxis=_axis("지수(pt)", "{value}", type="value", min=80, max=110, interval=10),
        series=[dict(type="bar", stack="w", data=[dict(value=0, itemStyle=dict(color="transparent")),
                     dict(value=92.2, itemStyle=dict(color="transparent")), dict(value=0, itemStyle=dict(color="transparent"))],
                     silent=True),
                dict(type="bar", stack="w", barWidth=120, data=[
                    dict(value=102.4, itemStyle=dict(color="#4B5563"), label=dict(show=True, position="top", formatter="102.4", color=P["text"], fontSize=30, fontWeight="bold")),
                    dict(value=10.2, itemStyle=dict(color=P["red"]), label=dict(show=True, position="inside", formatter="-10.2pt", color="#fff", fontSize=30, fontWeight="bold")),
                    dict(value=92.2, itemStyle=dict(color="#4B5563"), label=dict(show=True, position="top", formatter="92.2", color=P["text"], fontSize=30, fontWeight="bold"))])])
    # 투명 받침 + 막대: 첫·셋째는 0 받침, 낙폭은 92.2 받침
    opt["series"][0]["data"] = [0, 92.2, 0]
    opt["series"][0]["data"] = [dict(value=v, itemStyle=dict(color="transparent")) for v in (0, 92.2, 0)]
    opt["yAxis"]["min"] = 0; opt["yAxis"]["max"] = 120; opt["yAxis"]["interval"] = 30
    return dict(tag="ECONOMY · 소비심리", head="소비자신뢰지수 102.4 → 92.2",
                sub="2020년 4월 이후 최대 낙폭 · 단위 pt", src="출처: 소비자신뢰지수(Conference Board 보도, 지시서 수치)",
                opt=opt, bg="v2_cut04.png")


def spec_treemap():
    items = [("삼성·SK 중국 공장", "예외 여부 미확인", P["amber"], 5), ("기름값", "시차 반영 가능", "#2A323D", 3),
             ("이자(금리)", "시차 반영 가능", "#2A323D", 3)]
    data = [dict(name=f"{n}\n{d}", value=v, itemStyle=dict(color=c, borderColor=P["panel"], borderWidth=6))
            for n, d, c, v in items]
    opt = _base(grid=None, series=[dict(type="treemap", data=data, roam=False, nodeClick=False, breadcrumb=dict(show=False),
        width="100%", height="100%", top=40, label=dict(show=True, color="#fff", fontSize=28, fontWeight="bold",
        fontFamily=FONT, lineHeight=44), itemStyle=dict(gapWidth=6))])
    return dict(tag="KOREA · 파급 경로", head="한국 파급: 공장 → 기름값 → 이자",
                sub="면적 = 위계 표시 (실측 비중 아님 · 예시, 실측 대체 예정)", src="출처: 법안 조항·시장 보도 정성 정리(수치 없음)",
                opt=opt, bg="v2_cut05.png")


def spec_timeline():
    pts = [(20, "12/20", "상원 만장일치", 1), (22, "12/22", "하원 331:0", -1), (31, "12/31", "VEU 만료", 1)]
    data = [dict(value=[d, 0], label=dict(show=True, position="top" if up > 0 else "bottom", distance=22, offset=[-70 if d == 22 else 0, 0],
           formatter=f"{{a|{dt}}}\n{{b|{ev}}}", rich=dict(a=dict(color=P["grey"], fontSize=24, lineHeight=34),
           b=dict(color=P["text"], fontSize=28, fontWeight="bold", lineHeight=38)))) for d, dt, ev, up in pts]
    opt = _base(grid=dict(left=60, right=190, top=150, bottom=150),
        xAxis=_axis("12월(일)", "{value}일", type="value", min=19, max=33, interval=2, nameLocation="middle", nameGap=56),
        yAxis=dict(type="value", min=-1, max=1, show=False, splitLine=dict(show=False)),
        series=[dict(type="line", data=data, symbolSize=26, lineStyle=dict(color=P["grey"], width=4, opacity=.6),
                     itemStyle=dict(color=P["grey"]),
                     markLine=dict(symbol="none", silent=True, lineStyle=dict(color=P["amber"], width=5, type="solid"),
                                   label=dict(formatter="오늘 12/23", color=P["amber"], fontSize=26, fontWeight="bold", position="insideEndTop"),
                                   data=[dict(xAxis=23)])),
                dict(type="scatter", data=[dict(value=[33, 0], symbol="triangle", symbolSize=40, symbolRotate=-90,
                     itemStyle=dict(color=P["amber"]), label=dict(show=True, position="bottom", distance=24,
                     formatter="D+150", color=P["amber"], fontSize=30, fontWeight="bold"))])])
    return dict(tag="TIMELINE · 시한", head="12/31 VEU 만료, 이후 D+150",
                sub="상원 통과 → 하원 통과 → 예외 만료 → 150일 · D+150 기산일은 서명일 기준(미정)",
                src="출처: 상·하원 표결 보도, 지시서 사건 일정", opt=opt, bg="v2_cut06.png")


SPECS = dict(dayret=spec_dayret, vote=spec_vote, waterfall=spec_waterfall, treemap=spec_treemap, timeline=spec_timeline)
ORDER = list(SPECS)


def frame_html(kind, bg_url="", w=1080, h=1920):
    """9:16 프레임: 배경 컷(어둡게) + 에디토리얼 카드(도트그리드+래디얼 글로우) + 차트."""
    s = SPECS[kind]()
    opt = json.dumps(s["opt"], ensure_ascii=False)
    js = ECHARTS_JS.read_text(encoding="utf-8")
    bg = f"background:url('{bg_url}') center/cover;" if bg_url else f"background:{P['bg']};"
    return f"""<!doctype html><meta charset=utf-8><style>
*{{box-sizing:border-box}}body{{margin:0;width:{w}px;height:{h}px;{bg}font-family:{FONT};position:relative;overflow:hidden}}
.shade{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(11,15,20,.86),rgba(11,15,20,.94))}}
.card{{position:absolute;left:40px;right:40px;top:430px;height:1010px;border-radius:28px;overflow:hidden;
background:radial-gradient(ellipse at 85% 0%,rgba(245,166,35,.10),transparent 55%),
radial-gradient(circle,rgba(139,148,158,.14) 1.5px,transparent 2px) 0 0/28px 28px,{P['panel']};
border:1px solid rgba(139,148,158,.25);padding:36px 44px}}
.tag{{color:{P['grey']};font-size:24px;letter-spacing:3px;font-weight:700}}
.head{{color:{P['text']};font-size:50px;font-weight:900;line-height:1.25;margin-top:14px}}
.sub{{color:{P['grey']};font-size:26px;margin-top:10px}}
#c{{position:absolute;left:30px;right:30px;top:215px;height:690px}}
.src{{position:absolute;left:44px;bottom:26px;color:{P['grey']};font-size:22px}}
</style><body><div class=shade></div><div class=card>
<div class=tag>{s['tag']}</div><div class=head>{s['head']}</div><div class=sub>{s['sub']}</div>
<div id=c></div><div class=src>{s['src']}</div></div>
<script>{js}</script><script>
var ch=echarts.init(document.getElementById('c'),null,{{renderer:'canvas'}});ch.setOption({opt});</script>"""
