"""6호기(작업 지시서 #293) '숫자로 읽는 세상' — 일본 금리 31년 만에 최고, 100엔 816원 (기준 2026-12-14).

사용 수치는 지시서 §1 의 값과 그 계산(아래 DERIVED)뿐이다. 이 밖의 숫자는 대본·차트·설명란에 넣지 않는다.
  python -m stats_longform.episodes_auto_jp_rates  → work/stats_06_jp_rates/script.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from stats_longform.episodes_auto_ev import spoken_fix  # noqa: F401  (읽기 보정 — longform_render 가 사용)

ROOT = Path(__file__).resolve().parent.parent
WORK_NAME = "stats_06_jp_rates"
BASE_DATE = "2026-12-14"
EPISODE_ID = "stats_longform_06_jp_rates"
TITLE = "일본 금리 31년 만에 최고, 그런데 엔화는 19년 만에 최저 (차트 4장)"

FACTS = {
    "source": "일본은행·재무성·연준, 교도통신·연합뉴스·닛케이·파이낸셜뉴스·이데일리 2026-12-06~14, 기준 2026-12-14",
    "boj": {"from_pct": 1.25, "to_pct": 1.50, "hike_pp": 0.25, "meeting": "2026-12-17~18", "years_high": 31, "third_hike_years": 37,
            "path": "0.75→1.00(6월)→1.25(9월)", "survey": "32명 중 31명(97%)", "final_rate": "1.75% 15명·2.00% 12명"},
    "fx": {"usdjpy": 161.72, "usdjpy_prev_peak": 163.315, "krw_per_100jpy": 816.28, "krw_per_100jpy_1211": 822.26, "usdkrw": "1,310~1,320"},
    "us": {"fed_range_pct": "4.00~4.25", "cpi_nov_pct": 3.7},
    "debt": {"total_jpy": "1,323조 3,632억 엔", "per_capita_jpy": "1,079만 엔", "intervention": "15조 3,993억 엔",
             "jgb10y": "2.083(1/8) 3.006(9/2) 3.111(10/7) 2.681(12/10)"},
    "budget_2027": {"request": "143조 656억 엔", "debt_service": "36조 6,386억 엔", "interest": "16조 5,888억 엔",
                    "assumed_rate": "3.0→3.8%", "gdp_debt_ratio_2026": 186.6},
    "korea": {"current_account_oct": "503억 6,000만 달러", "visitors_oct": "103만 명(+19.4%)"},
    "chart_rule": "차트 4종: 미·일 금리 bars / 10년물 line / 국채비 donut / 한국 지표 table",
}

DERIVED = [
    {"value": "미·일 금리차 2.50~2.75%p", "calc": "미국 4.00~4.25% - 일본 1.50%"},
    {"value": "국채비 비중 25.6%", "calc": "36조 6,386억 ÷ 143조 656억"},
    {"value": "이자 증가 3조 5,517억 엔(+27%)", "calc": "16조 5,888억 - 13조 371억"},
    {"value": "1인당 빚 약 1,079만 엔", "calc": "1,323조 3,632억 ÷ 1억 2,269만 명"},
    {"value": "10만 엔 약 82만 2,260원", "calc": "100엔 = 822.26원 기준"},
    {"value": "하루 약 1,000억 엔 (가정)", "calc": "36조 6,386억 ÷ 365"},
]

EXCLUDED = [
    "일본 부채가 GDP의 200% 넘는다 → 186.6%·192.8% 만 쓴다",
    "10년물이 지금 3.11%다 → 10월 7일 값, 12월 10일은 2.681%",
    "원·엔 700원대 간다 · 일본은행이 2.0%로 올린다 → 지시서 §1 에 없으므로 쓰지 않는다",
    "1,680억 달러 개입 → 15조 3,993억 엔만",
    "2027년도 예산 확정 → 개산요구 / 일본은행 결정 확정 → 방침·전망",
]

ALLOWED_ENG: set[str] = set()
EXTRA_BANNED = ["사세요", "파세요", "매수하", "매도하", "매수", "매도", "수익 보장", "반드시 오릅니다", "무조건", "추천", "대박", "구매하세요"]
DISCLAIMER = "본 영상은 투자 권유가 아닌 2026년 12월 14일 기준 공개 자료 정리입니다"

# 대본에 나와도 되는 숫자 토큰 (check_numbers 와 같은 정규화: 쉼표 제거). 지시서 §1 표·파생값·읽기 표(§1-4)의 숫자만.
_TOKEN_SRC = (
    "1.25 1.50 0.25 0.75 1.00 31 37 1995 1989 2026 2027 2025 2024 12 17 18 6 9 3 2 1 32 97 1.75 2.00 15 47 38 1.1 2.5 4.00 4.25 2.50 2.75 3.7 "
    "161.72 161.40 163.315 816.28 822.26 100 2007 19 1,310 1,320 1,327.7 503.6 103 19.4 1,323 3,632 1,079 23 3,201 3,993 2.083 3.006 3.111 "
    "2.681 3.1 2.7 30 1996 143 656 122 4,454 36 6,386 16 5,888 13 371 5,000 2,758 25.6 3.0 3.8 186.6 192.8 193.5 679 4,595 691 9,000 3.5 7.7 "
    "365 1,000 82 2,260 8,222 250 13.04 16.59 10 "
    "7 8 11 13 14 4 27 161 816 822 3.11 2.68 "                       # 날짜(7월 30일·12월 7일…)·4개월·읽기 표(§1-4)
    "5 3,000 "                                                        # 5조 3,000억(국채비 증가)
    "10만 82만 1,079만 103만 250만 503억6000만"                             # 만 단위 결합 표기
)


def allowed_numbers() -> set[str]:
    from stats_longform.script_builder import _norm_num
    out = set()
    for m in re.finditer(r"\d+억\d+만|\d[\d,]*(?:\.\d+)?만?", _TOKEN_SRC):
        n = _norm_num(m.group(0))
        out.add(n)
        out.add(n.lstrip("0"))
    return out


NARRATION = {
    "ch1": """일본 금리가 31년 만에 가장 높은 곳까지 올라갑니다.
일본은행이 12월 17일부터 18일까지 회의에서 기준금리를 1.25퍼센트에서 1.50퍼센트로 올릴 방침이에요. 인상 폭은 0.25퍼센트포인트고요.
아직 결정은 아닙니다. 방침이고 전망이라는 점부터 짚고 갈게요.
1.50퍼센트는 1995년 이후 31년 만에 가장 높은 수준이거든요.
올해만 세 번째 인상이죠. 6월에 1.00퍼센트로, 9월에 1.25퍼센트로 올렸고, 이번이 석 달 만입니다.
한 해에 이렇게 자주 올리는 건 1989년 이후 37년 만이에요.
대출 이자가 올해 내내 오른다고 생각해 보세요. 매달 나가는 돈의 느낌이 달라지잖아요. 숫자 자체보다 방향이 더 중요하다는 걸 먼저 말씀드리고 싶어요.
시장은 벌써 준비하는 분위기입니다. 전문가 32명에게 물었더니 31명이 12월 인상을 예상했어요. 97퍼센트나 되죠.
최종 금리는 1.75퍼센트를 본 사람이 15명, 2.00퍼센트를 본 사람이 12명이었어요. 각각 47퍼센트와 38퍼센트고요.
일본은행이 중립으로 보는 금리는 1.1에서 2.5퍼센트 사이로 추정됩니다. 범위가 넓다는 건 아직 끝을 모른다는 뜻이에요.
그런데 보통은 금리를 올리면 그 나라 돈이 강해져요. 높은 이자를 찾아 돈이 몰리니까요.
이번엔 반대예요. 금리를 올리는 일본의 엔화가 오히려 약해지고 있거든요.
기준일은 12월 14일이고, 일본은행의 결정은 12월 17일부터 18일까지 열리는 회의에서 나옵니다. 지금 보시는 숫자는 전망이라는 점, 기억해 주세요.
이번 영상은 차트 네 장으로 갑니다. 일본 금리, 환율, 나랏빚, 그리고 한국에 오는 숫자예요.
일본은 오랫동안 금리를 영에 가깝게 눌러 온 나라거든요. 그런 나라가 금리를 올린다는 건 돈의 값이 바뀐다는 신호예요.
일본에 맡겨 둔 돈도, 일본에서 빌린 돈도 영향을 받아요. 여행 갈 때 바꾸는 엔화도 마찬가지고요.
그 방향이 지금 어디로 가고 있는지 하나씩 볼 거예요. 그럼 엔화는 얼마나 약해졌을까요? 환율부터 숫자로 확인해 볼게요.""",
    "ch2": """두 번째는 환율이에요.
장중에 엔·달러 환율이 161.72엔까지 올랐습니다. 소수점 아래는 줄여서 161엔이라고 읽을게요.
달러 한 장을 사려면 161엔이 필요하다는 뜻이에요. 엔화가 그만큼 약해졌다는 얘기죠.
7월 말 이후 약 4개월 만에 가장 약한 엔화입니다.
환율 읽는 법부터 짚을게요. 원·엔 환율 숫자가 내려갈수록 엔화가 싸지는 거예요.
반대로 숫자가 올라가면 엔화가 비싸지고요. 같은 일본 여행이라도 환전한 시기에 따라 쓸 수 있는 돈이 달라지거든요.
이제 우리 돈으로 바꿔 볼까요? 원·엔 환율은 100엔당 816원까지 내려갔어요.
12월 7일 장중 값이고, 2007년 12월 이후 약 19년 만에 가장 낮습니다.
최근에는 822원이었어요. 조금 올랐지만 여전히 낮은 자리죠.
일본에서 쓰는 돈이 우리 돈으로는 싸졌다는 뜻이에요. 마트에서 세일 딱지가 붙은 것과 비슷하죠. 환전소 앞에서 숫자를 보면 바로 느껴지는 차이예요.
다만 세일은 영원하지 않아요. 환율은 하루에도 움직이니까요.
하루의 숫자만 보고 판단하기보다는 여러 날의 흐름을 같이 보는 게 좋습니다.
엔화 약세는 두 얼굴이에요. 여행과 직구를 하는 쪽에는 유리하죠.
하지만 일본 안에서는 수입 물가가 오르는 부담이 됩니다.
같은 금액을 환전해도 816원일 때와 822원일 때 받는 돈이 달라져요. 며칠 차이로도 수천 원이 움직이더라고요. 여행 계획이 있다면 이 숫자가 꽤 와닿을 거예요.
일본의 10월 소비자물가는 신선식품과 정부 보조금을 뺀 값으로 전년보다 3.5퍼센트 올랐어요.
11월 기업물가지수는 7.7퍼센트였고요. 기업이 사 오는 물건값이 그만큼 뛰었다는 뜻이죠.
원·달러는 1,310원에서 1,320원대에 있어요. 우리 원화는 비교적 버티는데 엔화만 유독 약하죠.
그런데 금리를 올리는 나라의 돈이 왜 약할까요? 진짜 문제는 그 이유예요.
답은 나랏빚과 금리차, 두 가지에 있습니다. 먼저 나랏빚부터 볼게요.""",
    "ch3": """세 번째는 일본의 나랏빚이에요.
2026년 9월 말 기준으로 국채와 차입금을 합친 빚은 1,323조 3,632억 엔입니다. 숫자가 너무 커서 감이 잘 안 오죠.
6월 말보다 23조 3,201억 엔 줄었어요. 엔화를 지키려는 시장 개입이 영향을 줬죠.
나라 전체 부담을 국민 한 사람당으로 나눠 보면 꽤 큰 금액이에요. 갓 태어난 아기까지 포함한 계산이고요.
국내총생산과 비교하면 어떨까요? 국가와 지방의 장기 채무는 2024년도 193.5퍼센트, 2025년도 192.8퍼센트였어요.
내각부는 2026년도를 186.6퍼센트로 봅니다. 줄고는 있지만 여전히 경제 규모보다 빚이 크죠.
이 빚이 문제가 되는 이유는 금리예요. 빚이 크면 이자가 조금만 올라도 부담이 확 커지거든요.
일본 10년물 금리를 따라가 볼게요. 1월 8일 2.083퍼센트가 올해 가장 낮은 값이었어요.
9월 2일에는 3.006퍼센트, 10월 7일에는 3.11퍼센트까지 올랐고요. 1996년 이후 약 30년 만의 최고 수준이죠.
그 뒤 내려와서 지금은 2.68퍼센트예요. 고점은 지났지만 1월보다는 훨씬 높습니다.
이제 내년 예산을 볼게요. 2027년도 일반회계 개산요구는 143조 656억 엔으로 4년 연속 사상 최대예요. 확정이 아니라 요구 단계고요.
그중 국채비가 36조 6,386억 엔이에요. 예산의 25.6퍼센트, 네 칸 중 한 칸이 빚 갚는 데 들어가는 셈이죠.
국채비는 올해보다 5조 3,000억 엔 늘었어요.
이자만 16조 5,888억 엔입니다. 올해 13조 371억 엔에서 3조 5,000억 엔, 약 27퍼센트 늘었어요.
이유는 상정금리예요. 정부가 예산을 짤 때 쓰는 금리를 3.0퍼센트에서 3.8퍼센트로 올렸거든요.
국채비를 365일로 나누면 하루 약 1,000억 엔이에요. 가정한 계산이지만 규모는 짐작이 되죠.
가계로 치면 월급의 네 분의 일이 대출 상환에 나가는 집이에요. 금리가 오르면 그 집이 먼저 흔들리죠.
빚이 비싸지면 정부가 먼저 아파요. 그런데 이 정부가 금리를 더 올리는 중앙은행을 마주하고 있습니다.""",
    "ch4": """네 번째는 금리차예요.
미국 연준은 12월 9일 기준금리를 0.25퍼센트포인트 올려 4.00에서 4.25퍼센트가 됐어요. 내년에도 두세 차례 더 올릴 수 있다는 신호를 줬죠.
일본은 1.50퍼센트입니다. 그래서 금리차는 2.50에서 2.75퍼센트포인트예요. 미국 금리에서 일본 금리를 뺀 계산이고요.
돈은 금리가 높은 곳으로 흐르는 성질이 있어요. 일본이 금리를 올려도 미국이 더 높으니 엔화가 약해지는 거죠. 엔화가 약한 이유를 한 줄로 줄이면 이 금리차예요.
이 흐름을 이용하는 방법이 엔캐리예요. 싼 돈을 빌려서 이자가 높은 곳에 맡기는 거라고 기억하시면 돼요.
가정으로 계산해 볼게요.
금리가 싼 엔화로 1억 엔을 빌려서 달러로 바꿉니다. 금리차 2.5퍼센트포인트만큼 이자를 더 받으면 1년에 250만 엔이에요.
환율 변동은 뺀 계산이에요. 환율이 반대로 움직이면 이 이익은 순식간에 사라지거든요.
편의점에서 싸게 사서 옆 가게에 비싸게 파는 장사와 비슷하죠. 가격 차이가 줄면 장사도 멈춰요.
일본도 이 흐름이 거세질까 봐 손을 썼어요. 7월 말과 8월 초에 정부와 일본은행이 엔화를 지키려고 15조 3,993억 엔을 시장에 풀었습니다.
이 개입은 엔화 약세를 늦췄지만 방향을 바꾸지는 못했어요. 금리차가 그대로니까요.
10월 발행 10년물 국채의 표면금리는 2.7퍼센트에서 3.1퍼센트로 올랐고, 1996년 8월 이후 가장 높습니다.
금리가 오르면 웃는 쪽과 걱정하는 쪽이 갈려요. 은행과 보험사는 이자 수익이 늘어서 웃죠.
재정은 이자 부담이 늘어서 걱정이에요. 앞서 본 국채비 사상 최대가 바로 그 부담이잖아요.
미국도 안심할 수는 없어요. 11월 소비자물가가 전년보다 3.7퍼센트 올랐으니 인상이 더 이어질 수 있거든요.
미국이 올리고 일본이 천천히 따라가는 동안 격차는 쉽게 줄지 않아요.
그래서 일본은행이 올려도 엔화가 곧바로 강해지기는 어렵습니다.
이 돈의 흐름이 우리 쪽으로 오면 어떻게 될까요? 마지막으로 한국의 숫자를 볼게요.""",
    "ch5": """마지막은 한국에 오는 숫자예요.
우선 100엔은 822원이에요. 12월 7일에는 816원까지 내려갔고요.
원·달러는 1,310원에서 1,320원대입니다. 한 주를 마친 값은 1,327.7원이었어요.
우리 쪽 사정은 나쁘지 않아요. 10월 경상수지는 503억 6,000만 달러 흑자로 역대 2위였죠.
나라 밖에서 벌어 오는 돈이 많으니 원화가 급하게 무너지지는 않았어요.
여행 숫자도 있어요. 10월에 일본을 찾은 한국인은 전년보다 19.4퍼센트 늘었습니다. 이 수치는 2차 보도를 따랐어요.
엔화가 싸지니 가는 사람도 늘어난 셈이죠. 엔화 약세가 우리에게 나쁜 소식만은 아니라는 뜻이에요.
여행 경비를 바꿀 때는 환전하는 날의 환율을 꼭 확인하세요. 그래도 환율은 계속 움직이니 날짜별로 확인하는 습관이 필요해요.
이 숫자를 읽는 방법도 짚을게요. 일본 금리가 올라도 엔화가 바로 강해지지는 않았어요.
금리 하나만 보면 안 되고 금리차와 나랏빚, 개입을 함께 봐야 해요.
앞으로 확인할 날짜는 세 개예요.
첫째, 12월 17일부터 18일까지 열리는 일본은행 결정이에요. 인상이면 1.50퍼센트로 31년 만의 최고죠.
둘째, 1월 미국 연준 회의예요. 미국이 더 올리면 금리차가 다시 벌어질 수 있어요.
셋째, 일본 10년물이에요. 10월의 3.11퍼센트 고점과 지금의 2.68퍼센트 사이 어디쯤 가는지 보면 돼요.
숫자 하나만 보고 결론을 내리지 않는 게 중요합니다. 금리와 환율과 빚을 나란히 놓고 보면 흐름이 훨씬 잘 보이거든요.
정리해 볼까요. 일본 금리는 31년 만에 최고인데, 엔화는 19년 만에 최저거든요.
금리를 올려도 돈이 따라오지 않는 이유, 그게 바로 금리차와 나랏빚이에요.
숫자는 시간이 지나면 달라집니다. 이 영상은 12월 14일 기준이고, 12월 17일부터 18일 결정이 나오면 그림이 또 바뀌겠죠.
투자 권유는 아니고, 공개 자료를 숫자로 정리한 것뿐입니다.
다음에 궁금한 숫자 있으면 댓글로 알려 주세요.""",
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
    "ch1": {"tag": "[속보 | 1막]", "headline": "일본은행, 12월 17~18일 1.50% 인상 방침… 31년 만에 최고", "src": "교도통신·닛케이 · 2026-12-10"},
    "ch2": {"tag": "[환율 | 2막]", "headline": "100엔 816원, 19년 만에 최저… 엔·달러 161엔", "src": "이데일리·연합뉴스 · 2026-12-14"},
    "ch3": {"tag": "[분석 | 3막]", "headline": "일본 국채비 36조 6,386억 엔, 예산의 25.6%", "src": "재무성 개산요구 · 2026-09-04"},
    "ch4": {"tag": "[시장 | 4막]", "headline": "미·일 금리차 2.50~2.75%p, 엔화 방어 개입 15조 3,993억 엔", "src": "연준·닛케이 · 2026-12-11"},
    "ch5": {"tag": "[전망 | 5막]", "headline": "한국에 오는 숫자: 100엔 822원, 경상수지 503억 6,000만 달러", "src": "이데일리·머니투데이 · 2026-12-14"},
}

_STYLE = "no text, no letters, no numbers, no logos, no people, no hands, no faces"
BG_PROMPTS = {
    "tokyo": f"night skyline of tall glass skyscrapers in a big Asian capital, warm window lights, deep navy and gold, cinematic wide, {_STYLE}",
    "boj": f"a stone central bank building facade with heavy columns at dusk, plain smooth blank stone frieze with no inscription and no carved lettering, cold blue light with gold accents, cinematic wide, {_STYLE}",
    "bond": f"a dark dealing room with large blank glowing monitors and empty chairs, blue glow and gold accents, cinematic wide, {_STYLE}",
    "yen": f"a tabletop with stacks of paper bank notes and a calculator, soft warm lamp, deep navy and gold, cinematic, {_STYLE}",
    "diet": f"a stately parliament building with a central tower seen at twilight, navy sky with gold light, cinematic wide, {_STYLE}",
    "desk": f"a tidy analyst desk with folders, loose papers and a cup of black coffee, warm lamp, navy and gold, cinematic, {_STYLE}",
    "chart": f"an abstract golden line rising over deep navy paper with a pencil and a ruler, soft warm light, cinematic, {_STYLE}",
    "seoul": f"a river city skyline at night with bridges and warm lights reflecting on the water, deep navy and gold, cinematic wide, {_STYLE}",
    "airport": f"an empty airport check-in counter at dawn, soft blue light, gold accents, cinematic wide, {_STYLE}",
    "thumb": f"a dark navy desk with banknotes and a golden line on paper, a single lamp, high contrast, cinematic, {_STYLE}",
}

CHAPTERS = [
    {"id": "ch1", "title": "1막 · 31년 만의 금리, 12월 17~18일", "no_title": True, "scenes": [
        _scene("kpis", "12월 17~18일 결정", "tokyo", ["boj"], items=_kpi(("일본 기준금리", "1.25→1.50%"), ("인상 폭", "0.25%p"), ("1995년 이후", "31년 만"))),
        _scene("bars", "2026년 일본 기준금리", "diet", ["boj"], 1.3, fmt="{:.2f}%", note="출처 · 일본 재무성·연합뉴스 · 2026.12.10",
               items=_bar(("6월", 1.00), ("9월", 1.25), ("12월 (방침)", 1.50, True))),
        _scene("kpis", "올해 세 번째 인상", "boj", ["diet"], 1.2, items=_kpi(("횟수", "세 번째"), ("1989년 이후", "37년 만"), ("간격", "3개월 만"))),
        _scene("table", "전문가 설문 (32명)", "diet", ["tokyo"], 1.3, cols=["항목", "인원"],
               rows=[["12월 인상", "31명 (97%)", "hi"], ["최종 1.75%", "15명 (47%)"], ["최종 2.00%", "12명 (38%)"]]),
        _split("금리를 올리면", "tokyo", ["chart"],
               {"bg": "tokyo", "tone": "cold", "chip": "통념", "label": "통념", "text": "엔화 강세", "sub": "금리 올리면 돈이 강해진다"},
               {"bg": "chart", "tone": "down", "chip": "이번엔", "label": "이번엔", "text": "반대", "sub": "4개월 만 최약"}),
    ]},
    {"id": "ch2", "title": "2막 · 161엔, 100엔 816원", "scenes": [
        _scene("kpis", "엔·달러", "bond", ["yen"], 1.2, items=_kpi(("12월 11일 장중", "161.72엔"), ("4개월 만", "최약"), ("7월 30일", "163.315엔"))),
        _scene("table", "12월 11일의 환율", "yen", ["bond"], 1.3, cols=["구분", "값"],
               rows=[["달러당 엔", "161.72엔"], ["100엔당 원", "822.26원", "hi"], ["달러당 원", "1,320원대"]]),
        _scene("kpis", "원·엔 19년 만 최저", "bond", ["yen"], 1.2, items=_kpi(("12월 7일 장중", "816.28원"), ("2007년 12월 이후", "19년 만"), ("12월 11일", "822.26원"))),
        _scene("bars", "100엔의 값 (원)", "yen", ["bond"], 1.3, fmt="{:.2f}", note="출처 · 이데일리 · 2026.12.14",
               items=_bar(("12월 7일", 816.28, True), ("12월 11일", 822.26))),
        _split("엔화 약세의 두 얼굴", "bond", ["desk"],
               {"bg": "yen", "tone": "up", "chip": "여행·직구", "label": "여행·직구", "text": "유리", "sub": "100엔 816원"},
               {"bg": "desk", "tone": "down", "chip": "수출·물가", "label": "수출·물가", "text": "부담", "sub": "엔저는 양날"}),
    ]},
    {"id": "ch3", "title": "3막 · 나랏빚과 국채 이자", "scenes": [
        _scene("kpis", "나랏빚 (2026년 9월 말)", "boj", ["desk"], 1.3,
               items=_kpi(("국채·차입금", "1,323조 3,632억 엔"), ("1인당", "1,079만 엔"), ("6월보다", "23조 3,201억 감소"))),
        _scene("line", "일본 10년물 금리 (%)", "chart", ["boj"], 1.5, fmt="{:.3f}", note="출처 · 일본 재무성 · 2026.12.10",
               points=[{"x": "1월 8일", "y": 2.083}, {"x": "9월 2일", "y": 3.006}, {"x": "10월 7일", "y": 3.111}, {"x": "12월 10일", "y": 2.681}]),
        _scene("bars", "국채 이자 (조 엔)", "desk", ["chart"], 1.3, fmt="{:.2f}", note="출처 · 재무성 개산요구 · 2026.09.04 · 조 엔 환산",
               items=_bar(("2026년도", 13.04), ("2027년도", 16.59, True))),
        _scene("donut", "2027년도 예산 요구 중 국채비", "boj", ["desk"], 1.3, value=25.6, center="25.6%", label="국채비", rest_label="나머지 예산"),
        _scene("table", "왜 늘었나", "chart", ["boj"], 1.3, cols=["항목", "변화"],
               rows=[["상정금리", "3.0% → 3.8%", "hi"], ["국채비", "+5조 3,000억"], ["이자", "+3조 5,000억"]]),
    ]},
    {"id": "ch4", "title": "4막 · 금리차 2.50%p가 움직이는 돈", "scenes": [
        _scene("bars", "미국과 일본 기준금리", "bond", ["tokyo"], 1.3, fmt="{:.2f}%", note="출처 · 연준·일본은행 · 2026.12.11",
               items=_bar(("미국 4.00~4.25", 4.25), ("일본 (방침)", 1.50, True))),
        _scene("kpis", "미·일 금리차", "tokyo", ["bond"], 1.2, items=_kpi(("상단", "2.75%p"), ("하단", "2.50%p"), ("미국 인상", "12월 9일"))),
        _scene("table", "엔캐리 계산 (가정)", "seoul", ["tokyo"], 1.3, cols=["단계", "내용"], note="가정 · 환율 변동 제외",
               rows=[["1억 엔을 빌려", "달러로 바꾼다"], ["금리차 2.5%p", "1년 250만 엔", "hi"]]),
        _scene("kpis", "일본의 방어", "tokyo", ["seoul"], 1.3,
               items=_kpi(("엔화 방어 개입", "15조 3,993억 엔"), ("기간", "7월 30일~8월 3일"), ("10년물 10월", "3.111%"))),
        _split("버티는 쪽과 흔들리는 쪽", "bond", ["desk"],
               {"bg": "bond", "tone": "up", "chip": "은행·보험", "label": "은행·보험", "text": "이자 수익", "sub": "금리 오르면 웃는다"},
               {"bg": "desk", "tone": "down", "chip": "재정", "label": "재정", "text": "이자 부담", "sub": "국채비 사상 최대"}),
    ]},
    {"id": "ch5", "title": "5막 · 한국의 숫자, 816원이 남기는 것", "scenes": [
        _scene("table", "한국에 오는 숫자", "seoul", ["airport"], 1.5, cols=["지표", "값"],
               rows=[["100엔", "822.26원"], ["원·달러", "1,310~1,320원"], ["10월 경상수지", "503억 6,000만 달러"], ["방일 한국인", "103만 명"]]),
        _scene("kpis", "10만 엔의 값", "airport", ["seoul"], 1.2, items=_kpi(("10만 엔", "약 82만 2,260원"), ("1,000엔", "8,222원"), ("기준", "822.26원"))),
        _scene("table", "확인할 세 날짜", "desk", ["seoul"], 1.3, cols=["시점", "내용"],
               rows=[["12월 17~18일", "일본은행 결정", "hi"], ["1월", "미 연준 회의"], ["10년물 3.111%", "10월 7일 고점"]]),
        _scene("kpis", "이 영상의 기준", "seoul", ["desk"], 1.2, items=_kpi(("기준일", "2026년 12월 14일"), ("출처", "재무성·일본은행·연준"), ("성격", "투자 권유 아님"))),
        _split("숫자로 보면", "airport", ["tokyo"],
               {"bg": "airport", "tone": "up", "chip": "금리", "label": "금리", "text": "31년 만 최고", "sub": "1.25 → 1.50%"},
               {"bg": "tokyo", "tone": "down", "chip": "엔화", "label": "엔화", "text": "19년 만 최저", "sub": "100엔 816원"}),
    ]},
]

TTS_REPLACE: list[tuple[str, str]] = []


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
