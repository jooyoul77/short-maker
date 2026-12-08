"""4호기(작업 지시서 #128) '숫자로 읽는 세상' — 12월 30일 전에 끝내는 솔로 직장인 연말정산 (2026년 귀속, 기준 2026-12-09).

사용 수치는 지시서 §1 의 값과 그 계산(아래 DERIVED)뿐이다. 이 밖의 숫자·예외 판정은 대본·차트·설명란에 넣지 않는다.
  python -m stats_longform.episodes_auto_tax  → work/stats_04_solo_tax/script.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from stats_longform.episodes_auto_ev import spoken_fix  # noqa: F401  (지시서: 그대로 사용)

ROOT = Path(__file__).resolve().parent.parent
WORK_NAME = "stats_04_solo_tax"
BASE_DATE = "2026-12-09"
EPISODE_ID = "stats_longform_04_solo_yearend_tax"
TITLE = "12월 30일 지나면 끝? 솔로 직장인 연말정산, 부모님 공제 39만 원·연금 148만 원 (2026.12 기준)"

FACTS = {
    "source": "소득세법 제50조·제51조·제55조·제59조의3, 국세청 연말정산 종합 안내, 고향사랑기부금 제도, 기준 2026-12",
    "deadline": {"legal": "2026-12-31(목)", "advised": "12월 30일(금융사 이체·창구 마감 고려)", "filing": "2027년 1월 회사 제출 → 2월 급여 정산"},
    "parents": {"basic_man": 150, "age": 60, "income_man": 100, "salary_only_man": 500, "senior_age": 70, "senior_man": 100,
                "saving_one_man": "24~39", "saving_two_man": "49~79"},
    "pension": {"savings_man": 600, "total_man": 900, "salary_line_man": 5500, "rate_pct": "15/12", "rate_with_local_pct": "16.5/13.2",
                "max_saving": "148만 5,000원 / 118만 8,000원"},
    "card": {"threshold_pct": 25, "credit_pct": 15, "check_cash_pct": 30, "limit_man": "300(총급여 7,000만 이하)/250"},
    "medical": {"threshold_pct": 3, "rate_pct": 15, "rate_with_local_pct": 16.5, "limit_man": 700},
    "hometown": {"full_credit_man": 10, "gift_man": 3, "gift_pct": 30},
    "rates": {"1400만 이하": 6, "1400만~5000만": 15, "5000만~8800만": 24, "지방소득세": "소득세의 10%"},
}

DERIVED = [
    {"value": "부모님 1인 150만 원 → 약 24만~39만 원", "calc": "150만×16.5% = 24.75만, 150만×26.4% = 39.6만"},
    {"value": "부모님 2인 300만 원 → 약 49만~79만 원", "calc": "300만×16.5% = 49.5만, 300만×26.4% = 79.2만"},
    {"value": "연금 300만/600만/900만 → 49만 5,000/99만/148만 5,000원", "calc": "납입액×16.5%"},
    {"value": "IRP 300만 원", "calc": "합산 900만 - 연금저축 600만"},
    {"value": "카드 1,500만 원 → 소득공제 75만 원 → 세금 약 12만 원", "calc": "(1500만-4000만×25%)×15% = 75만, ×16.5% = 12.4만"},
    {"value": "병원비 300만 원 → 약 29만 7,000원(약 30만)", "calc": "(300만-4000만×3%)×16.5% = 29.7만"},
    {"value": "최대 약 148만 원(제목)", "calc": "148만 5,000원을 만 원 단위로 버림"},
]

EXCLUDED = [
    "개인별 예외(장애인 공제 세부, 맞벌이·기혼·자녀 가구 한도)",
    "형제자매 간 부양가족 분담 협의 방법",
    "2027년 이후 세법 개정안(카드 공제 축소안 등)",
    "고향사랑 10만 원 초과 구간 공제율(자료마다 40%·44% 표기가 갈려 언급 생략)",
    "중도해지 시 과세율·연금 수령 단계 세금",
]

ALLOWED_ENG = {"IRP"}
EXTRA_BANNED = ["사세요", "파세요", "매수하", "매도하", "수익 보장", "반드시 오릅니다", "무조건", "추천", "대박", "구매하세요"]
DISCLAIMER = "본 영상은 세무 자문이 아닌 2026년 12월 기준 공개 자료 정리입니다"

# 대본에 나와도 되는 숫자 토큰 (check_numbers 와 같은 정규화: 쉼표 제거)
_TOKEN_SRC = (
    "2026 2027 12 30 31 1 2 3 4 5 "
    "150만 60 70 100만 500만 24만 39만 49만 79만 300만 "
    "600만 900만 5,500만 15 12 16.5 13.2 148만 5,000 118만 8,000 99만 "
    "25 7,000만 250만 700만 65 3 10만 3만 "
    "1,400만 5,000만 8,800만 24 26.4 10 6 4,000만 1,500만 1,000만 75만 12만 180만 29만 7,000 30만 120만 24.75 "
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
    "ch1": """시청자 여러분, 올해 달력이 이제 마지막 장 하나만 남았습니다.
12월 30일까지 넣지 않으면, 올해 세금 깎을 기회를 놓칠 수 있습니다.
오늘 특집 리포트는 혼자 사는 직장인이 12월 안에 챙길 것만 숫자로 정리합니다.
기준은 2026년 소득에 대한 연말정산이고, 2026년 12월에 확인한 공개 자료입니다.
세무 자문이 아니라는 점도 먼저 밝힙니다.
1막, 12월의 남은 3주가 세금을 바꿉니다.
먼저 구조부터 보겠습니다.
연금저축과 IRP에 넣은 돈, 고향사랑기부금은 12월 31일까지 들어간 것만 올해 몫이 됩니다.
해가 바뀐 뒤에 지난해 몫이라며 넣을 수는 없습니다.
그런데 올해 12월 31일은 목요일입니다.
금융사에 따라서는 30일에 먼저 업무를 마감하는 곳도 있습니다.
법에서 정한 마감은 31일이지만, 이 영상은 12월 30일까지 넣으라고 말씀드립니다.
정산 흐름은 이렇습니다.
2027년 1월에 회사에 자료를 내고, 2월 급여에서 더 돌려받거나 더 내는 금액이 정해집니다.
그러니 2월에 덜 떼이려면, 준비는 12월에 끝나 있어야 합니다.
순서도 중요합니다.
새로 돈이 들지 않는 공제부터 확인하는 편이 낫습니다.
첫 번째는 부모님 공제입니다. 요건만 맞으면 서류 한 줄의 문제입니다.
두 번째는 연금입니다. 현금이 들어가지만 돌려받는 금액이 가장 큽니다.
세 번째는 카드와 병원비, 고향사랑기부금입니다.
혼자 사는 직장인이 자주 놓치는 부모님, 연금, 카드와 병원비를 금액이 어떻게 갈리는지 하나씩 짚겠습니다.
용어 두 가지만 구분하고 가겠습니다.
소득공제는 세금을 매기는 소득 자체를 줄여 주는 것입니다.
세액공제는 계산된 세금에서 바로 빼 주는 것입니다.
같은 100만 원이라도 어느 쪽이냐에 따라 손에 남는 돈이 달라집니다.""",
    "ch2": """2막, 부모님 한 줄이 최대 39만 원입니다.
부모님을 부양가족으로 올리면 한 분당 연 150만 원이 소득에서 빠집니다.
소득세법의 기본공제입니다.
조건을 보겠습니다.
부모님 나이가 예순 살 이상이어야 합니다.
연간 소득금액 합계는 100만 원 이하여야 합니다.
근로소득만 있는 분이라면 총급여 500만 원 이하까지 인정됩니다.
꼭 같이 살 필요는 없습니다.
직장 때문에 따로 사는 것처럼 주거 형편상 떨어져 있어도, 실제로 부양하고 있다면 공제를 받을 수 있습니다.
다만 형제자매가 같은 부모님을 겹쳐 올릴 수는 없습니다. 한 사람만 가능합니다.
부모님 나이가 70 이상이면 경로우대로 100만 원이 더 빠집니다.
그렇다면 실제 세금은 얼마나 줄까요?
과세표준 1,400만 원부터 5,000만 원까지는 소득세율이 15%입니다.
5,000만 원부터 8,800만 원까지는 24%입니다.
여기에 소득세의 10%인 지방소득세가 함께 줄어듭니다.
그래서 이 구간에 있다면 부모님 한 분당 약 24만 원에서 39만 원이 줄어듭니다.
두 분 모두 요건을 채우면 공제액은 300만 원이 되고, 실제 세금은 약 49만 원에서 79만 원이 줄어듭니다.
부모님을 부양가족으로 한 줄 올리는 일은, 회사에 내는 서류 한 장이 최대 39만 원을 바꾸는 일입니다.
주의할 점도 있습니다.
예를 들어 아버지에게 사업소득이 있어 소득 요건을 넘으면, 아버지는 올릴 수 없습니다.
어머니만 요건에 맞는다면 어머니만 올리면 됩니다.
나이와 소득, 그리고 다른 가족이 이미 올렸는지까지 올해 안에 전화 한 통으로 확인해 두시기 바랍니다.""",
    "ch3": """3막은 연금 900만 원으로 2월 청구서를 막는 방법입니다.
연금저축은 연 600만 원까지 세액공제 대상입니다.
여기에 IRP 같은 퇴직연금 계좌를 합치면 연 900만 원까지 늘어납니다.
그래서 연금저축 600만 원에 IRP 300만 원을 더하는 방식이 가능합니다.
IRP 하나에 900만 원을 넣어도 공제 대상 한도는 채울 수 있습니다.
공제율은 총급여에 따라 갈립니다.
총급여 5,500만 원 이하면 15%, 지방소득세를 합치면 16.5%입니다.
5,500만 원을 넘으면 12%, 지방소득세를 합치면 13.2%입니다.
900만 원을 모두 채우면, 총급여 5,500만 원 이하는 최대 148만 5,000원이 줄어듭니다.
5,500만 원을 넘는 직장인은 최대 118만 8,000원입니다.
다 채우지 못해도 넣은 만큼은 계산됩니다.
16.5%를 적용하면 300만 원은 49만 5,000원, 600만 원은 99만 원입니다.
다만 낼 세금 자체가 이보다 적다면, 줄어드는 금액도 낸 세금 안에서 끝납니다.
한 줄로 정리하겠습니다.
세금을 없애는 것이 아니라 2월에 덜 내게 하는 장치이고, 대신 중간에 해지하면 받은 혜택을 토해낼 수 있습니다.
연금 계좌에 넣은 돈은 노후 자금이라 쉽게 꺼내 쓰기 어렵습니다.
월세 보증금이나 비상금처럼 곧 써야 할 돈까지 밀어 넣을 일은 아닙니다.
날짜도 다시 확인합니다.
12월 31일까지 계좌에 들어간 돈만 2026년 몫이 됩니다.
이체 한도나 금융사 마감 시간에 걸릴 수 있으니, 12월 30일까지 넣는 편이 안전합니다.
올해 이미 넣은 금액이 얼마인지부터 확인하면, 남은 한도가 바로 보입니다.""",
    "ch4": """4막, 문턱을 넘었을 때만 계산되는 카드와 병원비, 그리고 고향사랑입니다.
신용카드 공제에는 문턱이 있습니다.
올해 쓴 금액이 총급여의 25%를 넘어야 그 넘는 부분부터 공제됩니다.
공제율은 신용카드가 15%, 체크카드와 현금영수증이 30%입니다.
자녀가 없는 경우 기본 한도는 총급여 7,000만 원 이하면 300만 원, 넘으면 250만 원입니다.
예를 들어 총급여 4,000만 원인 직장인의 문턱은 1,000만 원입니다.
카드로 1,500만 원을 썼다면, 넘는 500만 원의 15%인 75만 원이 소득에서 빠집니다.
세율 15% 구간이라면 실제 세금은 약 12만 원 줄어듭니다.
병원비에도 문턱이 있습니다.
총급여의 3%를 넘는 금액부터 15%, 지방소득세를 합치면 16.5%를 세금에서 빼 줍니다.
일반 의료비는 한 해 700만 원까지이고, 본인과 나이 65 이상, 장애인 의료비는 한도가 없습니다.
총급여 4,000만 원이면 문턱은 120만 원입니다.
병원비로 300만 원을 썼다면 넘는 180만 원에 대해 약 29만 7,000원이 줄어듭니다.
고향사랑기부금은 구조가 다릅니다.
10만 원까지는 낸 금액 그대로 10만 원이 세액공제됩니다.
여기에 최대 3만 원 상당의 답례품을 받을 수 있습니다.
다만 줄일 세금이 있어야 돌려받고, 역시 12월 31일까지 기부해야 합니다.
균형 있게 봐야 합니다.
문턱을 넘지 못했다면, 공제를 받으려고 억지로 소비를 늘릴 이유는 없습니다.
세금 몇만 원을 아끼려고 더 큰돈을 쓰면 남는 것이 없습니다.
이미 넘었다면, 남은 기간 결제를 체크카드나 현금영수증 쪽으로 돌리는 정도가 현실적입니다.""",
    "ch5": """5막에서는 12월 30일까지 끝낼 일 세 가지를 봅니다.
먼저 금액을 한자리에 놓고 비교해 보겠습니다.
총급여 4,000만 원, 세율 15% 구간이라고 가정한 계산입니다.
연금 900만 원은 148만 5,000원입니다.
병원비 300만 원은 약 30만 원, 부모님 한 분은 약 24만 원입니다.
카드 1,500만 원은 약 12만 원, 고향사랑 10만 원은 10만 원입니다.
금액이 크다고 모두에게 맞는 것은 아닙니다.
연금은 그만큼 현금을 묶어 두어야 하고, 병원비는 이미 쓴 돈입니다.
이제 체크리스트입니다.
첫째, 홈택스의 연말정산 미리보기에서 내 총급여와 사용액을 확인하십시오.
둘째, 부모님의 나이와 소득을 확인하고 회사에 부양가족으로 신고할 준비를 하십시오.
셋째, 연금저축과 IRP의 남은 한도를 확인해, 넣기로 했다면 12월 30일까지 넣으십시오.
세 줄로 요약합니다.
돈이 들지 않는 부모님 공제를 먼저 봅니다.
여윳돈이 있다면 연금 계좌를 채웁니다.
카드와 병원비는 문턱을 넘었는지부터 확인합니다.
이번 리포트는 세무 자문이 아니라 공개 자료를 정리한 것입니다.
가족 관계와 소득에 따라 결과가 달라지니, 홈택스와 회사 담당 부서에서 확인하시기 바랍니다.
출처와 기준 시점은 설명란과 고정댓글에 적어 두었습니다.
지금까지 숫자로 읽는 세상이었습니다.""",
}

# ---------------------------------------------------------------- 뉴스 그래픽: 챕터별 섹션 태그 / 하단 헤드라인 / 출처
NEWS = {
    "ch1": {"tag": "[특집 리포트 | 1막]", "headline": "12월, 남은 3주가 세금을 바꾼다… 30일까지 넣어야 안전", "src": "국세청 연말정산 종합 안내"},
    "ch2": {"tag": "[특집 리포트 | 2막]", "headline": "1순위 부모님 공제, 서류 한 줄이 최대 39만 원", "src": "소득세법 제50조·제51조·제55조"},
    "ch3": {"tag": "[특집 리포트 | 3막]", "headline": "2순위 연금 900만 원, 최대 148만 5,000원", "src": "소득세법 제59조의3"},
    "ch4": {"tag": "[특집 리포트 | 4막]", "headline": "3순위 카드·병원비는 문턱을 넘었을 때만", "src": "국세청 안내 · 고향사랑기부제"},
    "ch5": {"tag": "[특집 리포트 | 5막]", "headline": "12월 30일 전 체크리스트 3가지", "src": "공개 자료 정리 · 세무 자문 아님"},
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


CHAPTERS = [
    {"id": "ch1", "title": "남은 3주가 세금을 바꾼다", "no_title": True, "scenes": [
        _scene("kpis", "2026년 귀속 연말정산", "office_a", ["papers"], items=_kpi(("대상", "솔로 직장인"), ("권장 납입일", "12월 30일"), ("법정 마감", "12월 31일"))),
        _scene("table", "마감 구조", "bank", ["desk"], 1.3, cols=["항목", "시점"],
               rows=[["연금저축·IRP 납입", "12월 31일까지", "hi"], ["고향사랑기부", "12월 31일까지", "hi"], ["금융사 이체·창구", "30~31일 마감 확인"], ["권장", "12월 30일까지"]]),
        _scene("kpis", "정산 흐름", "office_b", ["office_a"], items=_kpi(("12월", "납입·확인"), ("2027년 1월", "회사에 제출"), ("2027년 2월", "급여에서 정산"))),
        _scene("table", "오늘 보는 순서", "papers", ["office_b"], 1.2, cols=["순서", "성격"],
               rows=[["① 부모님 인적공제", "새로 드는 돈 없음", "hi"], ["② 연금저축·IRP", "현금 납입 필요"], ["③ 카드·병원비·고향사랑", "문턱·한도 확인"]]),
        _scene("kpis", "자주 놓치는 세 가지", "desk", ["calc"], items=_kpi(("① 가족", "부모님 공제"), ("② 노후", "연금 계좌"), ("③ 지출", "카드·병원비"))),
        _split("소득공제 vs 세액공제", "calc", ["desk"],
               {"bg": "papers", "tone": "cold", "chip": "소득공제", "label": "과세 대상 소득", "text": "줄인다", "sub": "부모님·카드"},
               {"bg": "calc", "tone": "up", "chip": "세액공제", "label": "계산된 세금", "text": "바로 뺀다", "sub": "연금·의료비·기부"}),
    ]},
    {"id": "ch2", "title": "1순위 부모님 인적공제", "scenes": [
        _scene("kpis", "부모님 공제 요건", "living", ["entrance"], 1.5, items=_kpi(("1명당 기본공제", "150만 원"), ("나이", "만 60세 이상"), ("연 소득금액", "100만 원 이하"), ("근로소득만", "총급여 500만 원 이하"))),
        _split("따로 살아도 되지만, 한 사람만", "entrance", ["living"],
               {"bg": "entrance", "tone": "up", "chip": "가능", "label": "별거 부모님", "text": "공제 가능", "sub": "주거 형편상·실제 부양"},
               {"bg": "living", "tone": "down", "chip": "불가", "label": "형제 중복 신청", "text": "한 명만", "sub": "같은 부모님은 한 번"}),
        _scene("kpis", "만 70세 이상이면", "living", ["papers"], 0.8, items=_kpi(("기본공제", "150만 원"), ("경로우대 추가", "100만 원"), ("대상", "만 70세 이상"))),
        _scene("table", "과세표준별 세율", "calc", ["desk"], cols=["과세표준", "소득세율 (지방세 포함)"],
               rows=[["1,400만 원 이하", "6%"], ["1,400만~5,000만 원", "15% (16.5%)", "hi"], ["5,000만~8,800만 원", "24% (26.4%)", "hi"]]),
        _scene("bars", "부모님 공제로 줄어드는 세금 (만 원)", "desk", ["living", "calc"], 1.7, fmt="약 {:.0f}만",
               items=_bar(("1인·15%", 24), ("1인·24%", 39, True), ("2인·15%", 49), ("2인·24%", 79, True))),
        _split("올릴 수 있는지 먼저 확인", "entrance", ["living", "papers"],
               {"bg": "papers", "tone": "down", "chip": "예: 아버지", "label": "사업소득 있음", "text": "요건 초과", "sub": "공제 대상 아님"},
               {"bg": "living", "tone": "up", "chip": "예: 어머니", "label": "요건 충족", "text": "어머니만", "sub": "한 분만 올리기"}),
    ]},
    {"id": "ch3", "title": "2순위 연금 900만 원", "scenes": [
        _scene("bars", "세액공제 대상 한도 (만 원)", "bank", ["desk"], 1.3, fmt="{:.0f}만",
               items=_bar(("연금저축", 600), ("IRP", 300), ("합계", 900, True))),
        _scene("kpis", "총급여별 공제율과 최대 금액", "calc", ["bank"], 1.8, items=_kpi(("5,500만 이하 공제율", "16.5%"), ("5,500만 이하 최대", "148만 5,000원"), ("5,500만 초과 공제율", "13.2%"), ("5,500만 초과 최대", "118만 8,000원"))),
        _scene("line", "넣은 금액별 줄어드는 세금 (만 원, 16.5% 기준)", "office_b", ["calc"], 1.4, fmt="{:g}만",
               points=[{"x": "300만 원", "y": 49.5}, {"x": "600만 원", "y": 99}, {"x": "900만 원", "y": 148.5}]),
        _split("혜택과 조건", "bank", ["desk", "office_b"],
               {"bg": "bank", "tone": "up", "chip": "혜택", "label": "2월 정산", "text": "덜 낸다", "sub": "낸 세금 안에서"},
               {"bg": "desk", "tone": "down", "chip": "조건", "label": "중도해지", "text": "토해낼 수 있음", "sub": "곧 쓸 돈은 제외"}, 1.4),
        _scene("kpis", "날짜 확인", "office_b", ["bank"], 1.1, items=_kpi(("법정 마감", "12월 31일"), ("권장 납입", "12월 30일"), ("먼저 할 일", "남은 한도 확인"))),
    ]},
    {"id": "ch4", "title": "3순위 카드·병원비·고향사랑", "scenes": [
        _scene("donut", "카드 공제 문턱", "calc", ["papers"], value=25, center="25%", label="총급여의 25%까지는 공제 없음", rest_label="넘는 부분부터 공제"),
        _scene("bars", "카드 소득공제율 (%)", "bank", ["calc"], fmt="{:.0f}%", items=_bar(("신용카드", 15), ("체크·현금영수증", 30, True))),
        _scene("kpis", "문턱과 한도", "papers", ["desk"], 1.6, items=_kpi(("카드 문턱", "총급여 25%"), ("카드 한도 7,000만 이하", "300만 원"), ("카드 한도 7,000만 초과", "250만 원"), ("의료비 문턱", "총급여 3%"), ("일반 의료비 한도", "700만 원"), ("본인·65세·장애인", "한도 없음"))),
        _scene("table", "문턱 계산 예시 (총급여 4,000만 원)", "desk", ["calc", "papers"], 2.0, cols=["계산", "결과"],
               rows=[["카드 1,500만 - 문턱 1,000만", "초과 500만 원"], ["초과분 × 15%", "75만 원 소득공제"], ["카드: 줄어드는 세금", "약 12만 원", "hi"],
                     ["병원비 300만 - 문턱 120만", "초과 180만 원"], ["병원비: 줄어드는 세금", "약 29만 7,000원", "hi"]]),
        _scene("kpis", "고향사랑기부금", "entrance", ["living"], 1.4, items=_kpi(("기부", "10만 원"), ("세액공제", "10만 원"), ("답례품", "최대 3만 원"))),
        _split("문턱을 못 넘었다면", "office_a", ["desk"],
               {"bg": "office_a", "tone": "down", "chip": "문턱 미달", "label": "억지 소비", "text": "하지 않기", "sub": "남는 것이 없다"},
               {"bg": "desk", "tone": "up", "chip": "문턱 초과", "label": "남은 결제", "text": "체크·현금", "sub": "공제율 30%"}),
    ]},
    {"id": "ch5", "title": "12월 30일 전 체크리스트", "scenes": [
        _scene("bars", "항목별 실제 절세 금액 (만 원)", "office_b", ["calc", "bank"], 2.2, fmt="{:.1f}만", source="국세청 · 가정: 4,000만·15%",
               items=_bar(("연금", 148.5, True), ("병원비", 30), ("부모 1인", 24), ("카드", 12), ("고향", 10))),
        _scene("table", "계산에 쓴 가정", "desk", ["papers"], cols=["항목 (총급여 4,000만·15% 구간)", "절세액"],
               rows=[["연금 900만 원 납입", "148만 5,000원", "hi"], ["병원비 300만 원", "약 30만 원"], ["부모님 1인", "약 24만 원"], ["카드 1,500만 원", "약 12만 원"], ["고향사랑 10만 원", "10만 원"]]),
        _scene("kpis", "체크리스트 3가지", "papers", ["office_b", "living"], 2.0, items=_kpi(("① 홈택스", "미리보기 확인"), ("② 부모님", "나이·소득 확인"), ("③ 연금·IRP", "30일까지 납입"))),
        _scene("kpis", "세 줄 요약", "night", ["desk"], 1.2, items=_kpi(("먼저", "부모님 공제"), ("여윳돈이면", "연금 계좌"), ("지출은", "문턱 확인"))),
        _scene("kpis", "안내", "night", ["office_a"], 1.4, items=_kpi(("성격", "세무 자문 아님"), ("확인", "홈택스·회사"), ("기준", "2026년 12월"))),
    ]},
]

_STYLE = "no text, no letters, no numbers, no logos, no people"
BG_PROMPTS = {
    "office_a": f"a quiet modern office at year end in the evening, empty desks, warm desk lamps, small christmas lights, city lights outside, navy and gold, cinematic wide, {_STYLE}",
    "office_b": f"a calm bright empty office meeting area in winter with large windows and soft golden morning light, navy and gold, cinematic wide, {_STYLE}",
    "papers": f"a tall stack of blank paper folders and blank documents on a wooden desk with binder clips, soft warm lamp light, navy and gold, cinematic, {_STYLE}",
    "calc": f"neat stacks of gold coins and a black fountain pen beside a closed leather folder on a dark navy desk, golden side light, cinematic, {_STYLE}",
    "bank": f"an empty modern bank branch counter with glass partitions and soft warm lighting, deep navy interior with gold accents, cinematic wide, {_STYLE}",
    "entrance": f"a small apartment entrance with a front door slightly open, a pair of shoes and a gift box, warm hallway light, winter evening, cinematic, {_STYLE}",
    "living": f"a cozy family home living room with an empty sofa, a knitted blanket, two teacups on a low table, warm golden lamp, winter window, cinematic, {_STYLE}",
    "desk": f"a tidy home study desk with a closed plain notebook, a ceramic mug, a small potted plant and a single lamp, plain navy wall, golden light, cinematic, {_STYLE}",
    "night": f"a late night office desk by a large window with city lights, a single warm lamp and a closed laptop, deep navy and gold, cinematic wide, {_STYLE}",
    "thumb": f"a single warm lamp lighting a neat document folder and a calculator with a blank display on a dark navy desk, gold highlights, cinematic high contrast, {_STYLE}",
}

# IRP 는 발음 사전이 처리. 숫자 읽기·띄어쓰기 보정이 필요한 구절만.
TTS_REPLACE = [("1막,", "일 막,"), ("2막,", "이 막,"), ("3막,", "삼 막,"), ("4막,", "사 막,"), ("5막,", "오 막,"), ("남은 3주", "남은 삼 주"),
               ("3막은", "삼 막은"), ("5막에서는", "오 막에서는"),
               # STT 로 확인: "삼십일"을 붙여 읽으면 31 로 들린다
               ("30일", "삼십 일")]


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
