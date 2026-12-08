"""3호기(작업 지시서 #108) '숫자로 읽는 세상' — 한국차 성장의 역설 vs 테슬라·중국차·유럽차 원가 격차 (기준 2026-12, 뉴스 리포트 톤).

사용 수치는 지시서 §1 의 확정 수치와 그 단순 환산(아래 DERIVED)뿐이다. 이 밖의 숫자·전망·원인 단정은 대본·차트·설명란에 넣지 않는다.
  python -m stats_longform.episodes_auto_ev  → work/stats_03_auto_ev/script.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK_NAME = "stats_03_auto_ev"
BASE_DATE = "2026-12-07"

FACTS = {
    "source": "SNE리서치(12/3)·한국자동차산업협회(KAMA)·가디언(12/6)·폭스바겐 내부 문건 보도·올리버 와이만·각사 실적·언론 보도 종합, 기준 2026-12",
    "sne_1_10": {"hyundai_group_ev_phev": "64만 9,000대", "yoy_pct": 22.3, "share_pct": "3.1→3.5", "rank": 9,
                 "byd": "303.1만 대(16.5%)", "geely": "180.8만 대", "tesla": "143.2만 대(+10.7%)", "chery_pct": 32.5, "leapmotor_pct": 63.1},
    "kia_3q26": {"us_share": 5.8, "kr_share": 36.8, "us_hybrid_growth_pct": 118, "us_hybrid_share": 10.6},
    "margin_h1_2026": {"hyundai": "7.8→5.6", "kia": "10.1→7.7"},
    "hyundai_3q_guidance": {"op_margin_target": "6.3~7.3→5.5~6.5", "sales_target": "415.8만→400만"},
    "kama_1_9": {"domestic_share_ev_below_pct": 50, "tesla_regs": 89148, "tesla_pct": 104.4, "byd_regs": 20137, "byd_pct": 578.7},
    "europe": {"ford_cologne_end": 2028, "cost_gap_eur_per_car": 10000, "vw_cut_max": 100000, "emden_eur": 4850, "tianjin_eur": 1078, "ratio": 4.5,
               "hourly_eur": {"독일": 74, "포르투갈": 37, "중국": 12}, "ow_usd_per_car": {"중국": 597, "스페인": 955, "영국": 2333, "독일": 3307}},
    "sdv": {"42dot_deficit_eok": 9229, "42dot_2025_loss_eok": 3498},
    "avante": {"start_before_man": 2062, "start_after_man": 2398, "hybrid_full_man": 4234, "cluster_option_man": 35, "tucson_hybrid_full_man": 5095, "sales_mom_pct": -21.6},
}

# 지시서에 없는 '단순 환산'. 대본에서 쓴 것만 근거와 함께 적는다.
DERIVED = [
    {"value": "303만 1,000대·180만 8,000대·143만 2,000대·415만 8,000대·8만 9,148대(=89,148)·2만 137대(=20,137)·10만 명(=100,000)", "calc": "303.1만·180.8만·143.2만·415.8만 을 '만 + 천 단위'로 풀어 읽음(같은 수)"},
    {"value": "2,398만-2,062만 = 336만 원", "calc": "지시서에 명시된 +336만 원과 일치"},
    {"value": "독일 엠덴 4,850유로 / 중국 톈진 1,078유로 = 약 4.5배", "calc": "4850/1078 = 4.50 (지시서 명시 4.5배)"},
    {"value": "독일 시간당 인건비 74유로 / 중국 12유로 = 6배 이상", "calc": "74/12 = 6.17 (지시서 명시 6배 이상)"},
    {"value": "독일 대당 인건비 3,307달러 / 중국 597달러 = 약 5.5배", "calc": "3307/597 = 5.54 (이 영상의 단순 환산)"},
    {"value": "국산 50% 미만 → 수입 50% 초과, 두 대 중 한 대 넘게 수입", "calc": "KAMA 1~9월 국산 비중 50% 미만의 여집합"},
    {"value": "테슬라 +104.4% → 1년 새 두 배가 넘게", "calc": "1+1.044 = 2.04배"},
]

EXCLUDED = [
    "모델 Y 가격(지시서에 확정 수치 없음) — 가격표 비교표에서 제외, 소비자 인용문으로만 언급",
    "현대차그룹 한국 공장 원가·인건비(자료 없음) — 유럽·중국 수치와 직접 비교하지 않음",
    "KAMA 국산 비중의 정확한 %(50% 미만만 확인) — 차트에 50% 기준선만 표시",
    "원인의 단일 확정 서술, 주가·판매 전망, 매수·매도·구매 권유",
]

ALLOWED_ENG = {"SNE", "KAMA", "BYD", "SDV", "KBS", "TIGER", "KODEX"}
EXTRA_BANNED = ["사세요", "파세요", "매수하", "매도하", "수익 보장", "반드시 오릅니다", "무조건", "추천", "대박", "구매하세요"]
DISCLAIMER = "본 영상은 투자·구매 권유가 아닌 2026년 12월 공식 보도·통계 기반 정보 정리입니다"

# 대본에 나와도 되는 숫자 토큰 (check_numbers 와 같은 정규화: 쉼표 제거)
_TOKEN_SRC = (
    "2026 2028 12 3 6 7 1 2 4 5 9 10 100 "
    "64만 9,000 22.3 3.1 3.5 5.8 36.8 118 10.6 7.8 5.6 10.1 7.7 6.3 7.3 5.5 6.5 415만 8,000 400만 "
    "303만 1,000 16.5 180만 8,000 143만 2,000 10.7 32.5 63.1 50 89,148 104.4 20,137 578.7 "
    "1만 4,850 1,078 4.5 74 37 12 6 597 79만 955 2,333 3,307 "
    "8만 9,148 2만 137 10만 9,229 3,498 2,062만 2,398만 336만 4,234만 35만 9.9 5,095만 21.6 8 2025 3 "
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
    "ch1": """시청자 여러분, 지금 한국 자동차 시장에 심상치 않은 숫자가 찍혔습니다.
차는 더 많이 팔렸는데, 남는 돈은 오히려 줄었습니다.
같은 시기 독일에서는 100년 된 자동차 공장이 문을 닫기로 했습니다.
오늘 특집 리포트에서는 이 두 장면이 어떻게 이어지는지 숫자로 짚어 보겠습니다.
먼저 기준부터 밝힙니다.
2026년 12월에 나온 공식 통계와 언론 보도만 사용했습니다.
본 영상은 투자나 구매를 권유하는 내용이 아닙니다.
1막, 한국차의 성장과 수익성의 역설입니다.
에스엔이리서치가 12월 3일 발표한 집계입니다.
올해 1월부터 10월까지 전 세계 전기차 판매, 플러그인 하이브리드 포함 기준입니다.
현대차그룹은 64만 9,000대를 팔았습니다.
1년 전보다 22.3% 늘어난 수치입니다.
세계 점유율은 3.1%에서 3.5%로 올랐고, 순위는 9위입니다.
기아도 기록을 세웠습니다.
3분기 미국 점유율은 5.8%, 국내 점유율은 36.8%로 모두 역대 최고입니다.
특히 미국 하이브리드 판매가 118% 늘었고, 점유율은 10.6%에 달했습니다.
겉으로 보면 성적표는 우등생입니다.
그런데 수치를 뜯어보면 이야기가 달라집니다.
올해 상반기 영업이익률입니다.
현대차는 7.8%에서 5.6%로 내려앉았습니다.
기아는 10.1%에서 7.7%로 떨어졌습니다.
두 회사가 나란히 뒷걸음질 쳤습니다.
이 때문에 현대차는 3분기 실적 발표에서 눈높이를 낮췄습니다.
연간 영업이익률 목표를 6.3%에서 7.3%이던 구간에서, 5.5%에서 6.5%로 내렸습니다.
판매 목표도 415만 8,000대에서 400만 대로 줄였습니다.
많이 파는 것과 많이 남기는 것은 다른 이야기라는 뜻입니다.
쉽게 말해 이렇습니다.
식당에 손님이 늘었는데, 재료값과 인건비가 더 크게 올라서 사장님 손에 남는 돈이 줄어든 상황과 비슷합니다.
그렇다면 이익을 깎아 먹는 힘은 어디서 오는 걸까요?
다음 순서로 넘어가겠습니다.""",
    "ch2": """2막, 안방을 잠식한 테슬라와 중국차입니다.
다시 에스엔이리서치 집계입니다.
올해 1월부터 10월까지 세계 전기차 판매 1위는 비와이디, 303만 1,000대입니다.
점유율은 16.5%입니다.
2위는 중국 지리로 180만 8,000대.
3위는 테슬라, 143만 2,000대로 10.7% 늘었습니다.
성장 속도는 중국 업체들이 더 빠릅니다.
체리가 32.5%, 립모터는 63.1% 늘었습니다.
현대차그룹의 64만 9,000대와 비교하면, 상위 업체와의 격차가 한눈에 보입니다.
시선을 국내로 돌려 보겠습니다.
한국자동차산업협회, 카마가 집계한 올해 1월부터 9월 자료입니다.
국내에서 팔린 승용 전기차 가운데 국산 차 비중이 50% 아래로 내려갔습니다.
두 대 중 한 대 넘게 수입 전기차라는 뜻입니다.
중심에는 테슬라가 있습니다.
국내 신규 등록 테슬라는 8만 9,148대로 104.4% 늘었습니다.
1년 새 두 배가 넘게 늘어난 겁니다.
테슬라 모델 Y는 승용차 판매 1위에 올랐습니다.
중국 비와이디도 2만 137대가 등록돼 578.7% 증가했습니다.
이 숫자들이 말해 주는 것은 분명합니다.
소비자들이 국산과 수입 전기차를 같은 저울에 올려놓고 비교하기 시작했다는 신호입니다.
비유하자면 이렇습니다.
오래 단골이던 동네 가게 바로 옆에 해외 대형 매장이 들어선 겁니다.
가격과 상품을 나란히 놓고 따져 보게 되는 거죠.
다만 한계도 있습니다.
국산 비중이 정확히 몇 퍼센트인지는 이번 자료에 나와 있지 않습니다.
50% 아래라는 사실만 확인됩니다.
그렇다면 중국차는 어떻게 이런 가격 경쟁력을 갖췄을까요?
답은 공장 안의 숫자에 있습니다.""",
    "ch3": """3막, 유럽차 붕괴와 4.5배의 원가 격차입니다.
12월 6일 영국 가디언은 포드가 독일 쾰른 공장의 생산을 2028년에 끝낸다고 보도했습니다.
100년 만의 결정입니다.
포드 측은 독일을 세계에서 차 만들기 가장 비싼 곳이라고 밝혔다고 전했습니다.
중국차와 비교하면 한 대당 원가가 1만 유로 불리하다는 설명입니다.
폭스바겐도 비슷한 처지입니다.
내부 문건에는 최대 10만 명을 줄이는 계획이 담겼다고 보도됐습니다.
문건 속 제조원가를 보겠습니다.
독일 엠덴 공장은 한 대에 4,850유로입니다.
중국 톈진 공장은 1,078유로입니다.
4.5배 차이입니다.
인건비는 더 극명합니다.
시간당 인건비는 독일 74유로, 포르투갈 37유로, 중국 12유로입니다.
독일이 중국의 6배 넘는 셈입니다.
컨설팅 업체 올리버 와이만도 차 한 대에 들어가는 인건비를 비교했습니다.
중국은 597달러, 우리 돈으로 약 79만 원입니다.
스페인은 955달러, 영국은 2,333달러입니다.
독일은 3,307달러로 가장 높습니다.
중국의 약 5.5배입니다.
같은 라면을 끓이는데, 한쪽 가게는 가스비와 사람값이 몇 배나 더 드는 상황을 떠올려 보십시오.
같은 값에 팔면 남는 게 없고, 가격을 올리면 손님이 떠납니다.
유럽 제조사들이 마주한 딜레마입니다.
다만 균형 있게 봐야 합니다.
이 수치는 보도된 내부 문건과 컨설팅 자료이고, 공장마다 차종과 설비가 다릅니다.
또 한국 공장의 같은 수치는 이번 자료에 없습니다.
그래서 한국차가 유럽차와 같은 처지라고 단정할 수는 없습니다.
다만 원가 경쟁이 세계 시장의 기본 조건이 됐다는 점은 분명합니다.
그렇다면 한국차는 어떤 승부수를 던졌을까요?""",
    "ch4": """4막, 한국차의 소프트웨어 승부와 가격 인상 논란입니다.
현대차그룹이 미래차의 핵심으로 꼽는 것이 소프트웨어 중심 차량, 에스디브이입니다.
그 중심에 소프트웨어 자회사 포티투닷이 있습니다.
포티투닷의 누적 결손금은 약 9,229억 원입니다.
2025년 한 해 영업손실만 3,498억 원이었습니다.
그만큼 큰돈이 들어가는 승부라는 뜻입니다.
이 소프트웨어가 처음 담긴 것이 플레오스 커넥트입니다.
이 시스템이 탑재된 디 올 뉴 아반떼의 시작가는 2,062만 원에서 2,398만 원으로 올랐습니다.
336만 원이 오른 겁니다.
옵션을 더하면 체감 가격은 더 오릅니다.
하이브리드 풀옵션은 4,234만 원을 넘겼습니다.
운전석 9.9인치 슬림 계기판은 35만 원을 따로 내야 하는 옵션입니다.
투싼 하이브리드 풀옵션은 5,095만 원입니다.
소비자 반응은 차갑습니다.
아반떼의 국내 판매는 전월보다 21.6% 급감했습니다.
온라인에서는 이런 반응이 이어졌습니다.
아반떼가 4천만 원대면 모델 Y랑 겹치는데 왜 사나, 하는 목소리입니다.
폰 미러링만 쓰는데 인포테인먼트를 강제로 넣어서 차값만 올렸다는 불만도 나왔습니다.
이런 반응은 일부 소비자의 의견이어서 전체 민심으로 보기는 어렵습니다.
판매 감소 폭도 한 달 수치라서 흐름이 이어질지는 지켜봐야 합니다.
현대차 측의 입장은 이번 자료에 포함되지 않았습니다.
하지만 숫자가 보여 주는 구도는 선명합니다.
밖에서는 중국차와 테슬라가 가격으로 압박합니다.
안에서는 소프트웨어 투자비가 가격표에 얹히고 있습니다.
소비자는 그 사이에서 값을 따져 보고 있습니다.""",
    "ch5": """5막, 정리와 전망입니다.
오늘 숫자를 세 줄로 요약합니다.
첫째, 현대차그룹은 올해 1월부터 10월까지 전기차를 64만 9,000대 팔며 22.3% 성장했지만, 상반기 영업이익률은 현대차 5.6%, 기아 7.7%로 내려갔습니다.
둘째, 국내에서는 국산 전기차 비중이 50% 아래로 내려갔고, 테슬라는 8만 9,148대로 104.4% 늘었습니다.
셋째, 독일 엠덴 공장의 제조원가는 4,850유로로, 중국 톈진의 1,078유로보다 4.5배 높았습니다.
여기에 아반떼 시작가가 336만 원 오르면서 가격 저항도 나타났습니다.
자동차 산업의 경쟁은 이제 단순한 내연기관 제조가 아닙니다.
원가, 소프트웨어, 서비스망을 함께 겨루는 싸움으로 바뀌고 있습니다.
이번 리포트가 보여 준 것은 결론이 아니라 출발선입니다.
앞으로 한국차의 이익률이 어떻게 움직일지는 이번 자료만으로 말할 수 없습니다.
다음 실적과 월별 판매 통계가 나오면 숫자를 다시 읽어 보겠습니다.
본 영상은 투자나 구매를 권유하는 내용이 아니라, 2026년 12월 공식 보도와 통계를 정리한 정보입니다.
출처와 기준 시점은 설명란과 고정댓글에 적어 두었습니다.
지금까지 숫자로 읽는 세상이었습니다.""",
}

# ---------------------------------------------------------------- 뉴스 그래픽: 챕터별 섹션 태그 / 하단 헤드라인 / 출처
NEWS = {
    "ch1": {"tag": "[특집 리포트 | 1막]", "headline": "전기차 64만 9,000대 +22.3%… 그런데 이익률은 뒷걸음", "src": "SNE리서치(12/3)·각사 실적"},
    "ch2": {"tag": "[특집 리포트 | 2막]", "headline": "국산 전기차 비중 50% 아래로… 테슬라 8만 9,148대", "src": "KAMA(1~9월)·SNE리서치"},
    "ch3": {"tag": "[특집 리포트 | 3막]", "headline": "독일 4,850유로 vs 중국 1,078유로, 4.5배 원가 격차", "src": "가디언(12/6)·폭스바겐 내부 문건 보도·올리버 와이만"},
    "ch4": {"tag": "[특집 리포트 | 4막]", "headline": "아반떼 시작가 +336만 원, 하이브리드 풀옵션 4,234만 원", "src": "언론 보도 종합·온라인 커뮤니티 반응"},
    "ch5": {"tag": "[특집 리포트 | 5막]", "headline": "원가·소프트웨어·서비스망, 자동차 경쟁의 새 공식", "src": "공식 보도·통계 정리 · 투자·구매 권유 아님"},
}


def _chart(kind, title, **kw):
    return {"kind": kind, "title": title, "right_pad": 360, **kw}


CHAPTERS = [
    {"id": "ch1", "title": "성장과 수익성의 역설", "no_title": True,
     "scenes": [
         {"type": "bg", "weight": 1.0, "bg": "studio_a", "cut_bgs": ["studio_a", "road_a"]},
         {"type": "split", "weight": 1.7, "bg": "road_a", "cut_bgs": ["road_a", "line_a"], "split": {
             "title": "팔린 차는 늘고, 남는 돈은 줄고",
             "left": {"bg": "line_a", "tone": "up", "chip": "1~10월 전기차 판매", "label": "현대차그룹", "num": 64.9, "fmt": "{:.1f}", "unit": "만 대", "sub": "+22.3% (점유율 3.1→3.5%)"},
             "right": {"bg": "road_b", "tone": "down", "chip": "상반기 영업이익률", "label": "현대차", "num": 5.6, "fmt": "{:.1f}", "unit": "%", "sub": "7.8% → 5.6%"}}},
         {"type": "chart", "weight": 1.2, "bg": "line_a", "cut_bgs": ["road_a"], "chart": _chart(
             "bars", "글로벌 전기차(PHEV 포함) 점유율 (%)", items=[{"label": "이전", "value": 3.1}, {"label": "1~10월", "value": 3.5, "hi": True}], fmt="{:.1f}%")},
         {"type": "chart", "weight": 1.4, "bg": "road_b", "cut_bgs": ["line_a", "road_a"], "chart": _chart(
             "kpis", "기아 3분기 역대 최고", items=[{"label": "미국 점유율", "value": "5.8%"}, {"label": "국내 점유율", "value": "36.8%"},
                                              {"label": "미국 하이브리드 증가", "value": "+118%"}])},
         {"type": "chart", "weight": 1.6, "bg": "road_a", "cut_bgs": ["line_a", "road_b"], "chart": _chart(
             "bars", "상반기 영업이익률 (%)", items=[{"label": "현대차 이전", "value": 7.8}, {"label": "현대차 상반기", "value": 5.6, "hi": True},
                                               {"label": "기아 이전", "value": 10.1}, {"label": "기아 상반기", "value": 7.7, "hi": True}], fmt="{:.1f}%")},
         {"type": "chart", "weight": 1.4, "bg": "line_a", "cut_bgs": ["road_b"], "chart": _chart(
             "kpis", "현대차 3분기 목표 하향", items=[{"label": "영업이익률 목표", "value": "5.5~6.5%"}, {"label": "기존 목표", "value": "6.3~7.3%"},
                                                {"label": "판매 목표", "value": "415.8만→400만"}])},
         {"type": "bg", "weight": 1.2, "bg": "road_b", "cut_bgs": ["line_a", "road_a"]}]},
    {"id": "ch2", "title": "안방을 잠식한 테슬라·중국차",
     "scenes": [
         {"type": "bg", "weight": 0.7, "bg": "port_a", "cut_bgs": ["showroom_a"]},
         {"type": "chart", "weight": 2.0, "bg": "port_a", "cut_bgs": ["showroom_a", "port_a"], "chart": _chart(
             "bars", "글로벌 전기차 판매 1~10월 (만 대)", items=[{"label": "BYD", "value": 303.1, "hi": True}, {"label": "지리", "value": 180.8},
                                                       {"label": "테슬라", "value": 143.2}, {"label": "현대차그룹", "value": 64.9}], fmt="{:.1f}")},
         {"type": "chart", "weight": 1.2, "bg": "showroom_a", "cut_bgs": ["port_a"], "chart": _chart(
             "kpis", "성장 속도는 중국 업체가 빠르다", items=[{"label": "체리", "value": "+32.5%"}, {"label": "립모터", "value": "+63.1%"},
                                                     {"label": "테슬라", "value": "+10.7%"}])},
         {"type": "chart", "weight": 1.8, "bg": "showroom_a", "cut_bgs": ["port_a", "showroom_b"], "chart": _chart(
             "donut", "국내 승용 전기차 중 국산 비중 (KAMA 1~9월)", value=50, label="국산 50% 미만", rest_label="수입 50% 초과", center="50%↓")},
         {"type": "chart", "weight": 1.7, "bg": "showroom_b", "cut_bgs": ["showroom_a"], "chart": _chart(
             "bars", "국내 신규 등록 (대, 1~9월)", items=[{"label": "테슬라", "value": 89148, "hi": True}, {"label": "BYD", "value": 20137}], fmt="{:,.0f}")},
         {"type": "chart", "weight": 1.2, "bg": "showroom_b", "cut_bgs": ["port_a"], "chart": _chart(
             "kpis", "전년 대비 증가율", items=[{"label": "테슬라", "value": "+104.4%"}, {"label": "BYD", "value": "+578.7%"},
                                         {"label": "모델 Y", "value": "승용 1위"}])},
         {"type": "bg", "weight": 1.0, "bg": "port_a", "cut_bgs": ["showroom_b", "showroom_a"]}]},
    {"id": "ch3", "title": "유럽차 붕괴와 4.5배 원가 격차",
     "scenes": [
         {"type": "bg", "weight": 1.0, "bg": "factory_a", "cut_bgs": ["factory_b"]},
         {"type": "chart", "weight": 1.3, "bg": "factory_a", "cut_bgs": ["factory_b"], "chart": _chart(
             "kpis", "포드 쾰른 공장 (가디언 12/6)", items=[{"label": "생산 종료", "value": "2028년"}, {"label": "역사", "value": "100년 만"},
                                                     {"label": "중국차 대비 대당 원가", "value": "1만 유로 열세"}])},
         {"type": "chart", "weight": 1.2, "bg": "factory_b", "cut_bgs": ["factory_a"], "chart": _chart(
             "kpis", "폭스바겐 내부 문건", items=[{"label": "감원 계획", "value": "최대 10만 명"}, {"label": "독일 엠덴 원가", "value": "4,850유로"},
                                              {"label": "중국 톈진 원가", "value": "1,078유로"}])},
         {"type": "chart", "weight": 2.0, "bg": "factory_b", "cut_bgs": ["factory_a", "factory_b"], "chart": _chart(
             "bars", "제조원가 (유로/대)", items=[{"label": "독일 엠덴", "value": 4850, "hi": True}, {"label": "중국 톈진", "value": 1078}], fmt="{:,.0f}유로")},
         {"type": "chart", "weight": 1.8, "bg": "factory_a", "cut_bgs": ["factory_b"], "chart": _chart(
             "bars", "시간당 인건비 (유로)", items=[{"label": "독일", "value": 74, "hi": True}, {"label": "포르투갈", "value": 37}, {"label": "중국", "value": 12}], fmt="{:,.0f}유로")},
         {"type": "chart", "weight": 2.1, "bg": "factory_b", "cut_bgs": ["factory_a", "factory_b"], "chart": _chart(
             "bars", "대당 인건비 (달러, 올리버 와이만)", items=[{"label": "중국", "value": 597}, {"label": "스페인", "value": 955},
                                                        {"label": "영국", "value": 2333}, {"label": "독일", "value": 3307, "hi": True}], fmt="{:,.0f}달러")},
         {"type": "split", "weight": 1.5, "bg": "factory_a", "cut_bgs": ["factory_b"], "split": {
             "title": "같은 한 대, 다른 인건비",
             "left": {"bg": "factory_b", "tone": "cold", "chip": "중국 (대당)", "label": "인건비", "num": 597, "fmt": "{:,.0f}", "unit": "달러", "sub": "약 79만 원"},
             "right": {"bg": "factory_a", "tone": "down", "chip": "독일 (대당)", "label": "인건비", "num": 3307, "fmt": "{:,.0f}", "unit": "달러", "sub": "중국의 약 5.5배"}}},
         {"type": "bg", "weight": 1.1, "bg": "factory_a", "cut_bgs": ["factory_b", "port_a"]}]},
    {"id": "ch4", "title": "SDV 승부와 가격 인상 논란",
     "scenes": [
         {"type": "bg", "weight": 0.8, "bg": "code_a", "cut_bgs": ["dash_a"]},
         {"type": "chart", "weight": 1.4, "bg": "code_a", "cut_bgs": ["dash_a"], "chart": _chart(
             "kpis", "포티투닷(42dot) 소프트웨어 투자", items=[{"label": "누적 결손금", "value": "약 9,229억 원"}, {"label": "2025년 영업손실", "value": "3,498억 원"},
                                                         {"label": "탑재", "value": "플레오스 커넥트"}])},
         {"type": "chart", "weight": 2.8, "bg": "dash_a", "cut_bgs": ["code_a", "dash_b", "dash_a"], "chart": _chart(
             "table", "가격표 한눈에 (만 원)", cols=["차종 · 구성", "가격"],
             rows=[["아반떼 시작가 (이전)", "2,062만"], ["아반떼 시작가 (플레오스 탑재)", "2,398만 (+336만)", "hi"],
                   ["아반떼 하이브리드 풀옵션", "4,234만 돌파", "hi"], ["  └ 9.9인치 슬림 계기판 옵션", "35만"], ["투싼 하이브리드 풀옵션", "5,095만"]])},
         {"type": "chart", "weight": 1.5, "bg": "dash_b", "cut_bgs": ["dash_a"], "chart": _chart(
             "kpis", "소비자 반응", items=[{"label": "아반떼 국내 판매", "value": "전월比 -21.6%"}, {"label": "커뮤니티 반응", "value": "가격 저항"},
                                      {"label": "해석 주의", "value": "일부 의견·한 달 수치"}])},
         {"type": "split", "weight": 1.9, "bg": "dash_b", "cut_bgs": ["dash_a", "code_a"], "split": {
             "title": "밖에서는 가격 압박, 안에서는 투자비",
             "left": {"bg": "showroom_b", "tone": "cold", "chip": "밖: 경쟁자", "label": "테슬라·중국차", "text": "가격 압박", "sub": "국내 등록 +104.4%"},
             "right": {"bg": "dash_a", "tone": "down", "chip": "안: 소프트웨어", "label": "아반떼 시작가", "num": 336, "fmt": "+{:,.0f}", "unit": "만 원", "sub": "2,062만 → 2,398만"}}},
         {"type": "bg", "weight": 1.2, "bg": "dash_b", "cut_bgs": ["code_a", "dash_a"]}]},
    {"id": "ch5", "title": "정리와 전망",
     "scenes": [
         {"type": "bg", "weight": 0.7, "bg": "studio_b", "cut_bgs": ["road_a"]},
         {"type": "chart", "weight": 3.2, "bg": "studio_b", "cut_bgs": ["road_b", "factory_a", "showroom_b"], "chart": _chart(
             "kpis", "세 줄 요약", items=[{"label": "① 현대차그룹", "value": "+22.3% · 이익률↓"}, {"label": "② 국내 국산 전기차", "value": "비중 50% 미만"},
                                      {"label": "③ 독일 vs 중국 원가", "value": "4.5배"}])},
         {"type": "chart", "weight": 1.6, "bg": "road_a", "cut_bgs": ["dash_b"], "chart": _chart(
             "kpis", "경쟁의 새 공식", items=[{"label": "원가", "value": "공장·인건비"}, {"label": "소프트웨어", "value": "투자 vs 가격"}, {"label": "서비스망", "value": "소비자 신뢰"}])},
         {"type": "bg", "weight": 1.1, "bg": "studio_b", "cut_bgs": ["road_a"]}]},
]

_STYLE = "no text, no letters, no numbers, no logos, no people"
BG_PROMPTS = {
    "studio_a": f"a modern broadcast news studio at night with a curved glowing blue video wall and an empty anchor desk, deep navy and gold, cinematic wide, {_STYLE}",
    "studio_b": f"a quiet broadcast studio with soft golden desk lamps and a large dark display wall, empty anchor desk, navy and gold, cinematic, {_STYLE}",
    "road_a": f"a long row of identical white electric cars parked at an export port at dusk, golden sunset on navy sea, cinematic wide, {_STYLE}",
    "road_b": f"a highway at dusk with light trails of cars under dark blue sky, a single golden glow on the horizon, cinematic, {_STYLE}",
    "line_a": f"a bright modern car assembly line with white car bodies and orange robot arms, deep navy tones, cinematic, {_STYLE}",
    "port_a": f"a huge container port with cranes loading cars onto a ship at blue hour, gold lights on water, cinematic wide, {_STYLE}",
    "showroom_a": f"a sleek minimalist electric car showroom with a white sedan under cool spotlights, large glass windows at night, cinematic, {_STYLE}",
    "showroom_b": f"a glossy showroom floor with a row of compact electric SUVs reflected on dark tiles, navy and gold light, cinematic, {_STYLE}",
    "factory_a": f"an old european car factory hall with a long idle assembly line, cold light through high windows, dust in the air, melancholic, navy tones, cinematic, {_STYLE}",
    "factory_b": f"a vast futuristic electric car factory with rows of robot arms and glowing blue lights, spotless floor, cinematic wide, {_STYLE}",
    "code_a": f"a dark control room with rows of glowing monitors showing only abstract green and blue lines of light, software engineering atmosphere, navy and gold, cinematic, {_STYLE}",
    "dash_a": f"close view of a modern car dashboard with a large dark infotainment screen glowing softly and a slim digital cluster, navy and gold ambient light, cinematic, {_STYLE}",
    "dash_b": f"the interior of a compact sedan seen from the back seat, steering wheel and wide dark touchscreen, golden dusk light through windshield, cinematic, {_STYLE}",
    "thumb": f"split composition: left a closed old european factory gate in cold blue grey light, right a glowing modern compact sedan interior screen in warm gold light, cinematic high contrast, {_STYLE}",
}

TTS_REPLACE = [("SNE", "에스엔이"), ("KAMA", "카마"), ("BYD", "비와이디"), ("SDV", "에스디브이"), ("모델 Y", "모델 와이"), ("모델Y", "모델 와이"),
               # #109 재검수: STT 로 뭉개짐이 확인된 구절만 한글 읽기·띄어쓰기 보정
               ("3막,", "삼 막,"), ("4.5배의 원가", "사 점 오 배의 원가"), ("9.9인치", "구 점 구 인치"),
               ("2,062만 원에서", "이천 영육십이 만 원에서")]
# 숫자 읽기 뒤 '숫자+단위' 붙여쓰기를 띄어쓰기로 (CLAUDE.md)
_UNIT_AFTER = "달러|유로|엔|원|퍼센트|개월|대|명|배|인치|위|년|월|일|조|억|만"


def spoken_fix(s: str) -> str:
    s = re.sub(r"([십백천만억조영일이삼사오육칠팔구])(달러|유로|엔당|엔|원|퍼센트|개월|대|명|배|인치|위)(?![가-힣]*다\b)", r"\1 \2", s)
    s = re.sub(r"(점[영일이삼사오육칠팔구]+)(인치|배|퍼센트)", r"\1 \2", s)
    return s


def build() -> dict:
    sys.path.insert(0, str(ROOT))
    from stats_longform.script_builder import check_numbers
    allowed = allowed_numbers()
    chs, problems = [], []
    for c in CHAPTERS:
        pool = []
        for sc in c["scenes"]:
            for k in [sc.get("bg")] + list(sc.get("cut_bgs") or []):
                if k and k not in pool:
                    pool.append(k)
        for sc in c["scenes"]:
            if sc["type"] == "bg" and not sc.get("cut_bgs"):
                sc["cut_bgs"] = [k for k in pool if k != sc["bg"]]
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
    return {"episode": "stats_longform_03_auto_ev", "title": "한국차는 팔수록 덜 남는다? 테슬라·중국차·유럽차 원가 격차 4.5배 (2026.12 기준)",
            "facts": FACTS, "chapters": chs, "total_chars": sum(c["chars"] for c in chs)}


if __name__ == "__main__":
    w = ROOT / "work" / WORK_NAME
    w.mkdir(parents=True, exist_ok=True)
    s = build()
    (w / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print("총", s["total_chars"], "자", {c["id"]: c["chars"] for c in s["chapters"]})
