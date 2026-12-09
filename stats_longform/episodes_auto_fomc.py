"""5호기(작업 지시서 #159) '숫자로 읽는 세상' — 2026년 12월 FOMC 확정 결과 (기준 2026-12-10).

사용 수치는 지시서 §1 의 값과 그 계산(아래 DERIVED)뿐이다. 이 밖의 숫자는 대본·차트·설명란에 넣지 않는다.
  python -m stats_longform.episodes_auto_fomc  → work/stats_05_fomc/script.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from stats_longform.episodes_auto_ev import spoken_fix  # noqa: F401  (읽기 보정 — longform_render 가 사용)

ROOT = Path(__file__).resolve().parent.parent
WORK_NAME = "stats_05_fomc"
BASE_DATE = "2026-12-10"
EPISODE_ID = "stats_longform_05_fomc"
TITLE = "미국 금리 4.00~4.25% 인상, 진짜 변수는 2027년 4.6% 점도표 (2026.12.10 FOMC 결과)"

FACTS = {
    "source": "연준 FOMC 성명서·경제전망요약(SEP) 2026-12-09, 연합뉴스·CNBC·Reuters·스트레이트뉴스 2026-12-10, 기준 2026-12-10",
    "decision": {"range_pct": "4.00~4.25", "hike_pp": 0.25, "vote": "12 대 0", "korea_pct": 3.25, "gap_top_pp": "0.75 → 1.00"},
    "dots": {"2027_median_pct": 4.6, "sep_prev_pct": 4.1, "up_pp": 0.5, "range_2027": "4.50~4.75", "2028_pct": 4.1, "longrun_pct": 3.4,
             "participants": 19, "submitted": 18, "hawkish": 17, "two": 9, "three": 8, "cut_two": 1},
    "sep": {"gdp_2026": 2.9, "gdp_2027": 2.5, "core_pce_2026": 3.3, "core_pce_2027": 2.7, "pce_2026": 3.7, "pce_2027": 2.4,
            "unemp_2026": 4.1, "unemp_2027": 4.2},
    "market": {"sp500": "7,258.07 (+0.01%)", "nasdaq": "24,063.38 (+0.16%)", "dow": "50,735.17 (-0.01%)", "us10y_pct": 4.939, "us10y_bp": -6.88,
               "intraday": "S&P -1.4%, 나스닥 -1.5%, 다우 -600포인트"},
    "next": "2026-12-10 22:30 KST 미국 11월 CPI",
    "chart_rule": "RSI(14) 30 이하 + 볼린저밴드 하단 재진입 확인 후 분할, 반등 시 20일선 유지 확인",
}

DERIVED = [
    {"value": "한미 금리차 1.00%p (상단 기준)", "calc": "미국 상단 4.25% - 한국 3.25%"},
    {"value": "2027년 말 점도표 +0.5%p", "calc": "4.6% - 9월 4.1%"},
    {"value": "0.25%p씩 두 차례 추가 인상", "calc": "내년 말 목표 범위 4.50~4.75%"},
]

EXCLUDED = [
    "사용자의 개인 보유 종목·계좌·수익률(어디에도 쓰지 않음)",
    "지시서 §1 표 밖의 모든 숫자",
]

ALLOWED_ENG = {"FOMC", "CPI", "PCE", "RSI", "SOXX"}
EXTRA_BANNED = ["사세요", "파세요", "매수하", "매도하", "수익 보장", "반드시 오릅니다", "무조건", "추천", "대박", "구매하세요"]
DISCLAIMER = "본 영상은 투자 권유가 아닌 2026년 12월 10일 기준 공개 자료 정리입니다"

# 대본에 나와도 되는 숫자 토큰 (check_numbers 와 같은 정규화: 쉼표 제거)
_TOKEN_SRC = (
    "4.00 4.25 0.25 12 9 10 3 2 3.25 1.00 3.8 2 500 2027 4.6 4.1 0.5 18 17 8 1 2028 3.4 2.3 2.9 2.4 2.5 2.7 3.3 52 4.2 4.50 4.75 19 "
    "1.4 1.5 600 0.01 0.16 7,258.07 24,063.38 50,735.17 3.63 4.939 6.88 22 30 11 14 20 2026"
)


def allowed_numbers() -> set[str]:
    from stats_longform.script_builder import _norm_num
    out = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?만?", _TOKEN_SRC):
        n = _norm_num(m.group(0))
        out.add(n)
        out.add(n.lstrip("0"))
    return out


NARRATION = {
    "ch1": """시청자 여러분, 오늘 새벽 네 시, 미국 연준이 금리를 또 올렸습니다.
기준금리는 연 4.00에서 4.25퍼센트로, 0.25퍼센트포인트 인상입니다.
표결은 열두 명 전원 찬성이었습니다.
지난 9월에 인상을 시작하고 10월에 한 번 쉬었으니, 올해 두 번째 인상입니다.
연준은 지난해 세 차례 금리를 내린 뒤, 올해 다섯 번을 동결했습니다. 방향을 바꾼 것은 9월이었습니다.
한국은행 기준금리는 3.25퍼센트입니다.
한미 금리차는 상단 기준으로 1.00퍼센트포인트까지 벌어졌습니다.
이 차이는 숫자 하나로 끝나지 않습니다. 달러가 상대적으로 매력해지면서 원화가 약해질 압력이 커지고, 수입 물가와 외국인 자금 흐름에도 영향을 줍니다.
그래서 다음 한국은행 결정도 함께 보게 됩니다.
왜 올렸을까요. 연준이 보는 물가는 아직 목표의 두 배 수준입니다.
지난 10월 개인소비지출 물가는 3.8퍼센트로, 2퍼센트 목표를 크게 웃돌았습니다.
성명서는 경제가 강한 속도로 확장하고 있고, 물가는 여전히 높다고 적었습니다.
최근 고용 지표가 부진했는데도 연준은 물가 쪽에 무게를 실었습니다. 경기 둔화보다 물가 안정이 급하다고 판단한 것입니다.
연준은 노동시장에 대해서도 일자리 증가세가 노동력 증가세와 보조를 맞추고 있고, 실업률에는 큰 변화가 없다고 평가했습니다.
열두 명 전원이 찬성했다는 것은, 위원들 사이에서도 물가를 잡아야 한다는 공감대가 그만큼 강했다는 뜻입니다.
시장도 이번 인상을 기정사실로 봤습니다. 지난달 고용이 예상 밖으로 줄면서 더 큰 폭 인상 가능성은 오히려 낮아졌고, 0.25퍼센트포인트 인상이 유력했습니다.
여기까지는 시장이 예상한 그대로였습니다.
문제는 그다음 문장, 내년 이후의 금리 경로였습니다.""",
    "ch2": """두 번째로 볼 것은 점도표입니다.
연준 위원들이 적어 낸 내년 말 금리 전망의 중간값은 4.6퍼센트였습니다.
지난 9월에는 4.1퍼센트였으니, 석 달 만에 0.5퍼센트포인트 올라갔습니다.
금리를 0.25퍼센트포인트씩 두 번을 더 올린다는 뜻입니다.
여기서 중간값의 의미를 짚고 가겠습니다. 이 숫자는 금리 목표 범위의 상단이 아니라 중간입니다.
내년 말 목표 범위가 4.50에서 4.75퍼센트에 이르는 경로를 위원들의 중간 생각으로 적은 것입니다.
점도표 참가자는 모두 열아홉 명인데, 그중 한 명은 전망을 내지 않았습니다. 워시 의장이 자신은 점도표에 참여하지 않았다고 밝혔습니다.
전망을 낸 위원 열여덟 명 가운데 열일곱 명이 내년에 두 차례 이상 인상을 봤습니다.
아홉 명은 두 차례, 여덟 명은 세 차례, 두 차례 인하를 본 사람은 한 명뿐이었습니다.
세 차례 인상까지는 딱 한 명 차이였습니다.
2028년 말 전망은 4.1퍼센트로, 그다음 해에는 두 차례 인하 가능성을 남겼습니다.
장기 중립금리는 3.4퍼센트입니다. 물가가 안정된 뒤 금리가 돌아갈 자리로 연준이 보는 수준입니다.
이 숫자를 지난 9월과 나란히 놓으면 달라진 것이 보입니다.
9월에는 올해와 내년 전망이 모두 4.1퍼센트였습니다. 내년에는 금리를 그대로 두겠다는 뜻이었습니다.
석 달 만에 그 판단이 뒤집혔습니다.
점도표는 약속이 아니라 전망입니다. 인상 시점과 횟수는 물가와 고용에 따라 달라집니다.
그래도 방향은 분명합니다. 연준은 금리를 오래 높게 두는 쪽으로 기울었습니다.""",
    "ch3": """세 번째는 경제 전망입니다.
연준은 올해 성장률 전망을 2.3퍼센트에서 2.9퍼센트로 크게 올렸습니다.
내년 성장률도 2.4퍼센트에서 2.5퍼센트로 높였습니다.
금리를 올리는데도 경제가 버틸 힘이 있다고 본 것입니다. 소비와 설비투자가 예상보다 견조하다는 평가가 배경에 있습니다.
실업률 전망은 내년 4.2퍼센트로 조금 높아졌습니다. 고용은 식으면서도 무너지지는 않는다는 그림입니다.
반대로 물가 전망은 더 끈적해졌습니다.
내년 근원 물가 상승률 전망은 2.5퍼센트에서 2.7퍼센트로 올랐습니다.
올해 근원 물가 전망은 3.4퍼센트에서 3.3퍼센트로 조금 내렸지만, 목표 2퍼센트와는 아직 거리가 있습니다.
전체 물가 전망도 내년 2.4퍼센트로, 9월의 2.3퍼센트에서 조금 올랐습니다.
성장은 올리고 물가는 잘 안 내려가니, 연준이 금리를 서둘러 내릴 이유가 줄어든 셈입니다.
워시 의장은 기자회견에서 인플레이션이 지나치게 높다고 말했습니다.
연준이 보는 물가 항목의 52퍼센트가 아직 연 3퍼센트를 넘는 속도로 오르고 있다는 설명도 덧붙였습니다.
대신 물가 상황이 더 나빠지고 있다고 보지는 않는다고 했습니다. 일부 업종의 금융 여건은 꽤 긴축됐지만, 전체로 보면 아직 긴축적이라고 하기 어렵다는 말도 했습니다.
그는 내년에 점도표를 둘러싼 소통 방식을 바꾸겠다고 예고했습니다.
트럼프 대통령의 인하 압박에는 연준이 독립적으로 행동한다고 선을 그었습니다.""",
    "ch4": """네 번째는 시장의 반응입니다.
발표 직후 미국 증시는 크게 흔들렸습니다.
장중에 S&P 500은 1.4퍼센트, 나스닥은 1.5퍼센트까지 밀렸고, 다우는 600포인트 넘게 빠졌습니다.
그런데 장 마감을 앞두고 낙폭을 거의 다 되돌렸습니다.
S&P 500은 0.01퍼센트, 나스닥은 0.16퍼센트 오르며 보합권에 마감했습니다.
다우는 0.01퍼센트 내렸습니다.
반도체 관련 종목은 3퍼센트대 상승으로 버텼습니다. 금리 부담이 큰 성장주가 오히려 강했다는 점이 눈에 띕니다.
국채 시장에서는 10년물 금리가 4.939퍼센트로, 하루에 6.88베이시스포인트 내렸습니다.
짧은 만기와 긴 만기의 금리차는 발표 뒤 좁혀졌습니다.
금리를 올렸는데 장기 금리가 내린 것은, 시장이 이번 인상을 이미 알고 있었다는 뜻으로 읽힙니다.
금리 인상은 이미 가격에 반영돼 있었고, 시장이 소화한 것은 내년 경로였다는 해석이 나옵니다.
매파적인 점도표에도 지수가 버틴 이유는, 경기 침체보다 물가와의 싸움이 길어진다는 쪽으로 받아들였기 때문입니다.
투자자들이 본 것은 금리 수준 자체보다, 그 금리가 얼마나 오래 높게 유지되는지였습니다.
달러도 발표 뒤에는 오히려 약해졌습니다. 금리를 올렸는데 달러가 힘을 쓰지 못했다는 점도, 시장이 이번 결정을 미리 알고 있었다는 쪽에 힘을 싣습니다.
다만 다음 날 물가 지표가 예상보다 강하면 이 해석은 다시 흔들릴 수 있습니다.""",
    "ch5": """끝으로, 오늘 밤에 볼 것과 차트 대응 원칙입니다.
오늘 밤 10시 30분, 미국 11월 소비자물가지수가 나옵니다.
금리를 올린 당일에 새 물가 지표가 나오는 일정이라,
내년 인상 횟수를 다시 계산하는 재료가 됩니다.
물가가 예상보다 강하면 내년 인상 전망에 힘이 실리고, 둔화가 확인되면 해석이 달라집니다.
숫자 하나로 결론을 내리기보다, 근원 물가가 어느 방향으로 움직이는지를 보는 편이 낫습니다.
한 번의 발표로 방향을 정하기보다, 지표가 확인될 때까지 기다리는 것도 방법입니다.
차트로 대응할 때는 순서를 지키는 편이 낫습니다.
급락이 나와도 첫 음봉에서 바로 사는 것은 피합니다.
RSI가 과매도 구간까지 내려오고, 볼린저밴드 하단에 다시 들어온 것을 확인한 뒤에 나눠서 대응합니다.
반등이 나오면 20일선, 즉 볼린저밴드 중심선을 지키는지 봅니다.
중심선을 못 지키면 반등이 아니라 되돌림일 수 있으니, 그때는 한 번 더 확인합니다.
한 번에 다 사지 않고 나눠서 사는 이유도 같습니다. 확인이 틀렸을 때 되돌릴 여지를 남기는 것입니다.
이 영상은 투자 권유가 아니라 공개 자료를 숫자로 정리한 것입니다.
출처와 기준일은 설명란과 고정댓글에 적어 두었습니다.
지금까지 숫자로 읽는 세상이었습니다.""",
}


def _chart(kind, title, **kw):
    return {"kind": kind, "title": title, "right_pad": 360, **kw}


def _scene(kind, title, bg, cuts, weight=1.0, **kw):
    return {"type": "chart", "weight": weight, "bg": bg, "cut_bgs": cuts, "chart": _chart(kind, title, **kw)}


def _kpi(*pairs):
    return [{"label": a, "value": b} for a, b in pairs]


def _bar(*rows):
    return [{"label": r[0], "value": r[1], **({"hi": True} if len(r) > 2 else {})} for r in rows]


def _split(title, bg, cuts, left, right, weight=1.0):
    return {"type": "split", "weight": weight, "bg": bg, "cut_bgs": cuts, "split": {"title": title, "left": left, "right": right}}


NEWS = {
    "ch1": {"tag": "[속보 | 1막]", "headline": "연준, 기준금리 4.00~4.25%로 인상… 표결 12 대 0", "src": "연준 FOMC 성명서 · 2026-12-09"},
    "ch2": {"tag": "[속보 | 2막]", "headline": "2027년 말 4.6%로 상향… 두 차례 추가 인상 시사", "src": "연준 경제전망요약(SEP) · 2026-12-09"},
    "ch3": {"tag": "[분석 | 3막]", "headline": "성장률 2.9%로 올리고, 근원 물가 2.7%로 더 높게", "src": "연준 SEP 중간값 · 2026-12-09"},
    "ch4": {"tag": "[시장 | 4막]", "headline": "장중 1.5% 급락 뒤 보합 마감… 10년물 4.939%", "src": "CNBC·Reuters 마감 보도 · 2026-12-09"},
    "ch5": {"tag": "[전망 | 5막]", "headline": "오늘 밤 22시 30분 11월 CPI… 대응 원칙 3단계", "src": "연준·미 노동통계국 일정 · 2026-12-10"},
}

_STYLE = "no text, no letters, no numbers, no logos, no people, no hands, no faces"
BG_PROMPTS = {
    "fed": f"a central bank marble facade at dawn, tall columns, cold blue light with gold accents, cinematic wide, {_STYLE}",
    "room": f"an empty formal boardroom, long polished table, leather chairs, green banker lamps, deep navy and gold, cinematic wide, {_STYLE}",
    "board": f"a dark meeting room wall with blank framed panels and a single warm spotlight, navy and gold, cinematic, {_STYLE}",
    "floor": f"a dark empty trading floor with large blank screens and desks, blue monitor glow, gold accents, cinematic wide, {_STYLE}",
    "ticker": f"a big empty electronic display frame in a dark hallway, blank dark panels, blue and gold light, cinematic, {_STYLE}",
    "desk": f"a tidy analyst desk with a closed folder, a fountain pen, reading glasses and a cup of black coffee, warm lamp, navy and gold, cinematic, {_STYLE}",
    "chart": f"an abstract golden line rising over deep navy paper with a pencil and a ruler, soft warm light, cinematic, {_STYLE}",
    "bank": f"an empty modern bank counter with glass partitions and warm lighting, deep navy interior with gold accents, cinematic wide, {_STYLE}",
    "night": f"a late night office window with city lights, a single warm lamp and an empty chair, deep navy and gold, cinematic wide, {_STYLE}",
    "thumb": f"a dark navy desk with a golden rising line on paper, a single lamp, high contrast, cinematic, {_STYLE}",
}
CHAPTERS = [
    {"id": "ch1", "title": "1막 · 0.25%p 인상, 4.00~4.25%", "no_title": True, "scenes": [
        _scene("kpis", "2026년 12월 FOMC 결정", "fed", ["room"], items=_kpi(("기준금리", "4.00~4.25%"), ("인상 폭", "0.25%p"), ("표결", "12 대 0"))),
        _scene("table", "올해의 금리 경로", "room", ["fed"], 1.3, cols=["시점", "결정"],
               rows=[["2026년 9월", "인상 (3년 2개월 만)", "hi"], ["2026년 10월", "동결"], ["2026년 12월", "0.25%p 인상", "hi"]]),
        _scene("kpis", "한미 금리차 (상단 기준)", "bank", ["desk"], 1.2, items=_kpi(("미국", "4.25%"), ("한국", "3.25%"), ("격차", "1.00%p"))),
        _scene("bars", "물가 상승률 (%)", "desk", ["chart"], 1.4, fmt="{:.1f}%",
               items=_bar(("10월 PCE", 3.8, True), ("연준 목표", 2.0))),
        _split("예상대로였던 결정", "chart", ["desk"],
               {"bg": "chart", "tone": "cold", "chip": "시장 예상", "label": "0.25%p 인상", "text": "그대로", "sub": "발표 전에 반영"},
               {"bg": "night", "tone": "down", "chip": "변수", "label": "내년 경로", "text": "여기서 갈렸다", "sub": "점도표가 핵심"}),
    ]},
    {"id": "ch2", "title": "2막 · 2027년 4.6%, 두 차례 더", "scenes": [
        _scene("line", "2027년 말 금리 전망 중간값 (%)", "fed", ["chart"], 1.5, fmt="{:g}",
               points=[{"x": "2026년", "y": 4.1}, {"x": "2027년", "y": 4.6}, {"x": "2028년", "y": 4.1}, {"x": "장기", "y": 3.4}]),
        _scene("kpis", "9월 전망과 비교", "room", ["chart"], 1.2, items=_kpi(("2027년 9월 전망", "4.1%"), ("2027년 12월 전망", "4.6%"), ("상향 폭", "0.5%p"))),
        _scene("bars", "위원 18명의 내년 전망 (명)", "board", ["room"], 1.4, fmt="{:.0f}명",
               items=_bar(("두 차례 인상", 9, True), ("세 차례 인상", 8), ("두 차례 인하", 1))),
        _scene("kpis", "세 차례까지 한 명 차이", "board", ["desk"], 1.2, items=_kpi(("두 차례 이상", "17명"), ("세 차례", "8명"), ("인하 전망", "1명"))),
        _split("점도표가 말한 것", "chart", ["night"],
               {"bg": "chart", "tone": "down", "chip": "방향", "label": "금리", "text": "오래 높게", "sub": "내년 두 차례 더"},
               {"bg": "night", "tone": "cold", "chip": "단서", "label": "점도표", "text": "약속 아님", "sub": "물가·고용에 따라"}),
    ]},
    {"id": "ch3", "title": "3막 · 성장은 올리고, 물가는 더", "scenes": [
        _scene("bars", "실질 GDP 성장률 전망 (%)", "fed", ["night"], 1.3, fmt="{:.1f}%",
               items=_bar(("2026년", 2.9, True), ("2027년", 2.5))),
        _scene("bars", "근원 PCE 물가 전망 (%)", "desk", ["chart"], 1.3, fmt="{:.1f}%",
               items=_bar(("2026년", 3.3), ("2027년", 2.7, True))),
        _scene("kpis", "9월 전망에서 바뀐 것", "room", ["desk"], 1.5, items=_kpi(("2026년 성장", "2.3%→2.9%"), ("2027년 성장", "2.4%→2.5%"), ("2027년 근원 물가", "2.5%→2.7%"))),
        _scene("kpis", "워시 의장 기자회견", "board", ["room"], 1.3, items=_kpi(("인플레이션", "지나치게 높다"), ("PCE 항목", "52%가 3% 초과"), ("점도표 소통", "2027년 변화 예고"))),
        _scene("table", "연준이 본 경제", "chart", ["desk"], 1.4, cols=["항목", "2026년", "2027년"],
               rows=[["성장률", "2.9%", "2.5%"], ["근원 물가", "3.3%", "2.7%"], ["실업률", "4.1%", "4.2%"]]),
    ]},
    {"id": "ch4", "title": "4막 · 장중 급락, 보합 마감", "scenes": [
        _scene("kpis", "발표 직후 장중", "floor", ["ticker"], 1.2, items=_kpi(("S&P 500", "-1.4%"), ("나스닥", "-1.5%"), ("다우", "-600포인트"))),
        _scene("bars", "12월 9일 마감 등락 (%)", "floor", ["ticker"], 1.3, fmt="{:+.2f}",
               items=_bar(("S&P 500", 0.01, True), ("나스닥", 0.16, True), ("다우", -0.01))),
        _scene("kpis", "마감 지수", "floor", ["desk"], 1.2, items=_kpi(("S&P 500", "7,258.07"), ("나스닥", "24,063.38"), ("다우", "50,735.17"))),
        _scene("kpis", "국채·반도체", "bank", ["chart"], 1.2, items=_kpi(("10년물", "4.939%"), ("하루 변화", "-6.88bp"), ("반도체 ETF", "+3%대"))),
        _split("장중 급락, 마감은 보합", "floor", ["night"],
               {"bg": "floor", "tone": "down", "chip": "장중", "label": "낙폭", "text": "최대 -1.5%", "sub": "다우 -600포인트"},
               {"bg": "night", "tone": "up", "chip": "마감", "label": "지수", "text": "보합권", "sub": "낙폭 대부분 만회"}),
        _scene("table", "왜 버텼나", "board", ["room"], 1.2, cols=["구분", "해석"],
               rows=[["금리 인상", "이미 반영"], ["점도표", "예상보다 매파적"], ["마감", "소화하고 보합"]]),
    ]},
    {"id": "ch5", "title": "5막 · 오늘 밤 CPI와 대응 원칙", "scenes": [
        _scene("table", "오늘 밤 일정", "night", ["desk"], 1.2, cols=["지표", "시간"],
               rows=[["미 11월 CPI", "12월 10일 22시 30분", "hi"], ["관전 포인트", "근원 물가 흐름"]]),
        _scene("kpis", "차트 대응 2단계", "chart", ["desk"], 1.4, items=_kpi(("1단계", "RSI 과매도 확인"), ("2단계", "밴드 하단 재진입"), ("반등 시", "20일선 유지"))),
        _scene("table", "RSI와 볼린저밴드", "chart", ["night"], 1.2, cols=["항목", "기준"],
               rows=[["RSI(14)", "30 이하"], ["볼린저밴드", "하단 재진입"], ["중심선", "20일선"]]),
        _split("급락할 때", "floor", ["night"],
               {"bg": "floor", "tone": "down", "chip": "하지 않기", "label": "첫 음봉", "text": "바로 매수", "sub": "확인 전 진입"},
               {"bg": "night", "tone": "up", "chip": "하기", "label": "확인 후", "text": "분할 대응", "sub": "RSI·밴드 확인"}),
        _scene("kpis", "안내", "night", ["desk"], 1.4, items=_kpi(("성격", "투자 권유 아님"), ("기준", "2026년 12월 10일"), ("출처", "연준·언론 보도"))),
    ]},
]

TTS_REPLACE = [("FOMC", "에프오엠씨"), ("CPI", "씨피아이"), ("PCE", "피씨이"), ("RSI", "알에스아이"), ("S&P 500", "에스앤피 오백"), ("SOXX", "속스")]


def build() -> dict:
    sys.path.insert(0, str(ROOT))
    from stats_longform.script_builder import check_numbers
    allowed = allowed_numbers()
    chs, problems = [], []
    for c in CHAPTERS:
        t = NARRATION[c["id"]].strip()
        bad = check_numbers(t, allowed)
        ban = [b for b in EXTRA_BANNED + ["링크", "을 통해", "측면에서", "제공합니다"] if b in t]
        eng = sorted(set(re.findall(r"[A-Za-z]{2,}", t)) - ALLOWED_ENG)
        if bad or ban or eng:
            problems.append(f"{c['id']}: 허용 밖 숫자 {bad} / 금지어 {ban} / 영어 {eng}")
        chs.append({"id": c["id"], "title": c["title"], "no_title": c.get("no_title", False), "narration": t,
                    "chars": len(t.replace("\n", "")), "scenes": c["scenes"], "news": NEWS[c["id"]], "model": "hand_written",
                    "unverified_numbers": [], "anti_ai": {}})
    if problems:
        raise SystemExit("\n".join(problems))
    return {"episode": EPISODE_ID, "title": TITLE, "facts": FACTS, "chapters": chs, "total_chars": sum(c["chars"] for c in chs)}


if __name__ == "__main__":
    w = ROOT / "work" / WORK_NAME
    w.mkdir(parents=True, exist_ok=True)
    s = build()
    (w / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print("총", s["total_chars"], "자", {c["id"]: c["chars"] for c in s["chapters"]})
