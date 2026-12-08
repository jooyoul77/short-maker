"""3호기 '숫자로 읽는 세상' — 비트코인 반토막 · 코스피 -5% · 엔화 816원 (작업 지시서 #96, 기준 2026-12-04~06).

사용 수치는 지시서 §2 의 확정 수치뿐이다. 이 밖의 숫자는 대본·차트·설명란에 넣지 않는다(FOMC 결과 단정 금지).
`python -m stats_longform.episodes_03` → work/stats_03/script.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_DATE = "2026-12-06"
SRC_TXT = "코인베이스·거래소·한국은행·외환시장 보도, 기준 2026-12-04~06"

FACTS = {
    "source": "코인베이스·한국거래소(코스피·코스닥)·서울 외환시장·한국은행 보도 종합, 기준 2026-12-04~06",
    "bitcoin": {"11/5": 80000, "12/5(미 동부) 저점": 40810, "12/6 16시(코인베이스)": 43575,
                "note": "2024년 8월 이후 2년 4개월 만에 5만 달러 붕괴"},
    "kospi_1204": {"kospi": 5241.55, "kospi_pct": -5.01, "kosdaq": 711.39, "kosdaq_pct": -5.92, "foreign_net_sell_eok": 9578},
    "fx_1204": {"usdkrw_intraday": 1314.60, "usdkrw_close": 1322.7, "usdkrw_note": "2년 2개월 만에 최저",
                "jpykrw_100yen_low": 816.69, "jpykrw_note": "2007년 12월 이후 약 19년 만에 최저"},
    "us_1204": {"nasdaq": 24186.78, "nasdaq_pct": -2.37, "sp500": 7297.07, "sp500_pct": -1.47, "sox_pct": -6.4,
                "openai_annualized_rev_usd_eok": 500, "openai_below_target_pct": 20,
                "nvda_pct": -7.81, "orcl_pct": -9.44, "amd_pct": -8.01, "avgo_pct": -7.82,
                "note": "12/4 미 현지 마감(한국시간 12/5 새벽) · 서울 12/4 장 마감보다 나중"},
    "btc_week": {"weekly_pct": -24.1, "big_tech_quantum_statement": 8},
    "us_jobs": {"nfp_nov_change": -6000, "nfp_nov_expected": 86000, "fomc_next": "2026-12-09"},
    "rates": {"bok_base_rate": 3.25, "fomc": "2026-12-08~09 (결과 미확정)"},
}

# 지시서 §2 의 수치 문자열 — 대본에 나와도 되는 숫자의 근거 (check_numbers 와 같은 정규식으로 쪼개 허용 집합을 만든다)
_TOKEN_SRC = ("8만 4만 810 5만 4만 3,575 2024 8 2 4 11 5 12 6 5,241.55 5.01 711.39 5.92 9,578 1,314.60 1,322.7 "
              "816.69 816 2007 19 100 3.25 9 2026 1 3 7 10 100 0 "
              "24,186.78 2.37 7,297.07 1.47 6.4 500 20 7.81 9.44 8.01 7.82 24.1 6,000 8만 8")

USED_NUMBERS = [
    {"value": "비트코인 11/5 8만 달러 → 12/5(미 동부) 4만 810달러, 2024년 8월 이후 2년 4개월 만에 5만 달러 붕괴", "src": "지시서 #96 §2 (확정 수치)"},
    {"value": "비트코인 12/6 오후 4시 코인베이스 4만 3,575달러", "src": "지시서 #96 §2 (확정 수치)"},
    {"value": "12/4 코스피 5,241.55(-5.01%) · 코스닥 711.39(-5.92%) · 외국인 유가증권시장 순매도 9,578억 원", "src": "지시서 #96 §2 (확정 수치)"},
    {"value": "12/4 원/달러 장중 1,314.60원·종가 1,322.7원(2년 2개월 만에 최저), 원/엔 한때 100엔당 816.69원(2007년 12월 이후 약 19년 만에 최저)",
     "src": "지시서 #96 §2 (확정 수치)"},
    {"value": "12/4 미 현지 마감: 나스닥 24,186.78(-2.37%)·S&P500 7,297.07(-1.47%)·필라델피아 반도체지수 -6.4%", "src": "지시서 #97 §1"},
    {"value": "WSJ 보도: 오픈AI 연환산 매출 500억 달러, 4분기 내부 목표보다 약 20% 낮음", "src": "지시서 #97 §1"},
    {"value": "엔비디아 -7.81%(청문회 질타·10-Q 12/9 연기), 오라클 -9.44%·AMD -8.01%·브로드컴 -7.82%", "src": "지시서 #97 §1"},
    {"value": "빅테크 8곳 양자보안 공동 성명, 비트코인 주간 -24.1%·5만 달러 붕괴", "src": "지시서 #97 §2"},
    {"value": "미 11월 비농업 일자리 6,000명 감소(예상 +8만 6,000명), 12/9 FOMC 주시", "src": "지시서 #97 §3"},
    {"value": "한국은행 기준금리 3.25%, 미 연준 FOMC 12/8~9 예정(결과 미확정)", "src": "지시서 #96 §2 (확정 수치)"},
]
EXCLUDED = ["미국 12/4 하락이 서울 12/4 코스피 -5.01% 의 원인이라는 단정(시간순 불가)", "FOMC 결과 예측·단정", "비트코인 목표가·전망", "하락률 직접 계산값(약 반토막 외)", "원인의 단일 확정 서술", "매수·매도 권유"]

ALLOWED_ENG = {"AI", "FOMC", "TIGER", "KODEX"}
EXTRA_BANNED = ["사세요", "파세요", "매수하", "매도하", "수익 보장", "반드시 오릅니다", "무조건", "추천", "폭락할", "대박"]
DISCLAIMER = "이 영상은 투자 권유가 아닌 정보 제공이며, 투자 판단과 책임은 본인에게 있습니다"


def allowed_numbers() -> set[str]:
    from stats_longform.script_builder import check_numbers, _norm_num  # noqa: F401
    out = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?만?", _TOKEN_SRC):
        n = _norm_num(m.group(0))
        out.add(n)
        out.add(n.lstrip("0"))
    return out


NARRATION = {
    "ch1": """한 달 사이에 비트코인이 8만 달러에서 4만 달러대로 내려왔어요.
거의 반토막이에요.
같은 주 금요일, 코스피는 하루에 5% 넘게 빠졌고요.
엔화는 100엔에 816원대까지 내려갔어요.
무려 19년 만의 가격이에요.
같은 날 미국 나스닥도 2.37% 내렸고, 엔비디아는 7.81% 빠졌어요.
지난 주말, 도대체 무슨 일이 있었던 걸까요?
오늘은 이 세 장면을 한 줄로 묶어 볼게요.
먼저 기준부터 말씀드릴게요.
기준 시점은 2026년 12월 4일부터 6일까지예요.
숫자는 시장에서 공개된 종가와 보도된 수치만 썼어요.
확인되지 않은 숫자는 일부러 뺐어요.
그리고 이유를 하나로 단정하지는 않을 거예요.
시장 참가자들이 이렇게 해석하고 있다는 정도로 들어 주세요.
순서는 이래요.
첫째, 빅테크 여덟 곳의 양자컴퓨터 경고가 비트코인을 흔들었어요.
둘째, 에이아이 거품론이 미국과 서울 증시를 함께 눌렀어요.
셋째, 일자리 쇼크와 연준 회의 앞에서 금리와 환율이 엇갈렸어요.
마지막에는 지금 내 돈에서 무엇을 점검하면 좋은지 정리할게요.
이 영상은 투자 권유가 아니라 정보 제공이에요.
투자 판단과 책임은 본인에게 있다는 점, 먼저 말씀드릴게요.
자, 비트코인부터 가 볼까요?""",
    "ch2": """비트코인 얘기부터 할게요.
11월 5일에 8만 달러였던 가격이 있어요.
12월 5일 미국 동부 시간에는 4만 810달러까지 내려갔어요.
딱 한 달 만에 거의 반토막이에요.
2024년 8월 이후 처음으로 5만 달러 아래로 내려온 거고요.
2년 4개월 만이에요.
12월 6일 오후 네 시 기준으로는 코인베이스에서 4만 3,575달러에 거래됐어요.
조금 올라왔지만 8만 달러와는 아직 멀어요.
그럼 왜 이렇게 흔들렸을까요?
시장에서 많이 꼽는 이유가 양자컴퓨터 공포예요.
양자컴퓨터는 지금 컴퓨터가 오래 걸리는 계산을 훨씬 빨리 푼다고 알려진 새 컴퓨터예요.
비트코인의 보안은 어려운 수학 문제로 만든 암호에 기대고 있어요.
그런데 양자컴퓨터가 충분히 발전하면 이 암호가 뚫릴 수 있다는 걱정이 나와요.
여기에 앤트로픽, 구글, 오픈에이아이, 애플, 마이크로소프트, 아마존, 클라우드플레어, 오라클, 이렇게 8곳이 공동 성명을 냈어요.
양자컴퓨터에 대비해 암호 표준을 바꾸자는 촉구였어요.
비트코인은 그 주에 24.1% 내렸고 5만 달러가 무너졌어요.
그러자 비트코인 암호도 위험한 거 아니냐는 불안이 퍼졌어요.
비유하자면 이래요.
튼튼한 자물쇠를 쓰던 집에 만능 열쇠가 나올지도 모른다는 소문이 돈 거예요.
아직 열쇠가 나온 건 아니지만 집주인은 불안하죠.
다만 균형 있게 봐야 해요.
당장 비트코인이 해킹됐다는 소식은 아니에요.
암호를 뚫을 만큼 강한 양자컴퓨터가 언제 나올지도 전문가마다 의견이 달라요.
신중하게 보는 쪽은 준비할 시간이 아직 있다고 말해요.
그러니 이번 하락을 양자컴퓨터 하나 때문이라고 말하기는 어려워요.
불안한 심리가 가격에 먼저 반영됐다고 보는 쪽이 더 정확해요.
정리할게요.
첫 번째 장면, 비트코인은 한 달 만에 반토막 가까이 내렸고 공포의 한 축은 양자컴퓨터였어요.""",
    "ch3": """두 번째 장면은 서울 증시예요.
12월 4일, 코스피는 5,241.55로 마감했어요.
전날보다 5.01% 내렸어요.
코스닥은 711.39로 5.92% 내렸고요.
하루 만에 이만큼 빠지는 건 흔한 일이 아니에요.
그전까지 코스피는 여섯 거래일 연속 올랐거든요.
오르던 흐름이 하루 만에 꺾인 거예요.
이날 외국인은 유가증권시장에서 9,578억 원을 순매도했어요.
순매도는 산 것보다 판 게 더 많다는 뜻이에요.
왜 팔았을까요?
시장에서는 에이아이 거품론을 이유로 꼽았어요.
오픈AI의 성장이 정체될 수 있다는 우려가 나왔어요.
엔비디아를 둘러싼 불확실성도 같이 거론됐고요.
시간 순서를 정확히 짚을게요.
서울 장이 먼저 닫혔고, 미국 장은 그 뒤에 더 크게 흔들렸어요.
12월 4일 미국 장에서 나스닥은 24,186.78로 2.37% 내렸어요.
에스앤피 오백 지수는 7,297.07로 1.47% 내렸고요.
반도체 지수는 6.4% 빠졌어요.
월스트리트저널은 오픈AI의 연간 환산 매출이 500억 달러라고 전했어요.
4분기 내부 목표보다 약 20% 낮은 수준이에요.
투자한 돈을 거둘 수 있겠느냐는 걱정이 커진 거예요.
엔비디아는 7.81% 급락했어요.
미 상원 청문회에서 질타를 받았고, 분기보고서 제출도 12월 9일로 미뤄졌어요.
오라클 9.44%, 에이엠디 8.01%, 브로드컴 7.82%도 같이 내렸어요.
같은 걱정이 서울과 뉴욕에서 이어진 장면이에요.
그래서 월요일 서울 장도 이 흐름을 지켜보고 있어요.
에이아이 회사들은 큰돈을 쓰고 있어요.
그만큼 돈을 벌 수 있느냐는 의문이 커진 거예요.
이걸 수익성 의문이라고 불러요.
비유를 하나 들게요.
식당이 가게를 계속 넓히는데 손님이 생각만큼 안 늘면 어떨까요?
사장님은 괜찮다고 말해도 돈을 빌려준 사람은 슬슬 불안해져요.
에이아이 회사들이 지금 그런 질문을 받고 있는 셈이에요.
외국인 매도가 한꺼번에 몰리면 지수는 크게 흔들려요.
이날 코스피가 딱 그런 모습이었어요.
다만 한계도 있어요.
하루 하락만으로 흐름이 바뀌었다고 말할 수는 없어요.
여섯 거래일 오른 뒤의 쉬어 가는 날일 수도 있고 더 이어질 수도 있어요.
오픈AI 우려도 확정된 사실이 아니라 우려 단계예요.
정리할게요.
두 번째 장면, 에이아이 수익성 의문이 외국인 매도로 이어지며 코스피가 하루 5% 빠졌어요.""",
    "ch4": """세 번째 장면은 돈의 가격, 금리와 환율이에요.
한국은행 기준금리는 지금 3.25%예요.
그리고 12월 8일에서 9일, 미국 연준의 FOMC 회의가 열려요.
결과는 아직 나오지 않았어요.
같은 주 미국에서는 11월 일자리가 6,000명 줄었다는 숫자도 나왔어요.
예상은 8만 6,000명 늘어난다는 거였어요.
일자리가 이렇게 꺾였는데도 시장은 연준이 금리를 어떻게 할지 지켜보고 있어요.
좋은 소식인지 나쁜 소식인지 해석이 엇갈리는 거예요.
그래서 저도 어떻게 될지는 말할 수 없어요.
다만 시장이 경계하고 있다는 건 분명해요.
금리가 높게 유지되면 돈을 빌리는 값이 비싸져요.
그러면 위험한 자산에서 돈이 빠지기 쉬운 환경이 돼요.
비트코인도 주식도 그 영향을 받을 수 있어요.
이번 주 금요일에는 환율도 눈에 띄는 모습을 보였어요.
12월 4일, 원 달러 환율은 장중 1,314.60원까지 내려갔어요.
종가는 1,322.7원이었고요.
2년 2개월 만에 가장 낮은 수준이에요.
환율이 낮아졌다는 건 원화 값이 올랐다는 뜻이에요.
반도체 수출이 잘 되는 영향으로 해석돼요.
그런데 엔화는 사정이 달랐어요.
원 엔 재정환율이 한때 100엔에 816.69원까지 내려갔어요.
2007년 12월 이후 약 19년 만에 가장 낮은 수준이에요.
엔화 값이 원화에 비해 많이 떨어졌다는 뜻이에요.
같은 날인데 통화마다 사정이 이렇게 달랐어요.
원화는 힘이 세졌고 엔화는 힘이 빠졌어요.
비유하자면 같은 반 친구인데 한 명은 키가 쑥 크고 한 명은 그대로인 거예요.
일본 여행을 준비하는 분에게는 반가운 숫자일 수 있어요.
반대로 엔화로 돈을 받는 쪽은 아쉬운 숫자고요.
다만 환율 하나로 경제 전체를 말할 수는 없어요.
금리와 환율은 늘 같이 움직이는 것도 아니에요.
그래서 숫자를 하나씩 따로 보지 말고 같이 놓고 봐야 해요.
정리할게요.
세 번째 장면, 높은 금리와 연준 회의를 앞둔 경계감 속에서 원화는 강했고 엔화는 약했어요.""",
    "ch5": """자, 정리해 볼게요.
첫째, 비트코인은 한 달 만에 8만 달러에서 4만 810달러까지 내려갔어요.
양자컴퓨터 공포가 한 축이었지만 당장 해킹이 일어난 건 아니에요.
둘째, 코스피는 하루에 5.01% 빠졌고 외국인이 9,578억 원을 팔았어요.
에이아이 수익성 의문이 배경으로 꼽혀요.
미국은 나스닥 2.37%, 엔비디아 7.81% 하락, 일자리는 6,000명 감소였어요.
셋째, 한국은행 기준금리는 3.25%고 연준 회의는 12월 8일에서 9일이에요.
원화는 1,322.7원으로 강했고 엔화는 100엔에 816.69원까지 약해졌어요.
세 장면은 모두 걱정이 크게 번진 날이었다는 점이 닮았어요.
그러면 우리는 무엇을 볼까요?
저는 두 가지만 점검하면 된다고 생각해요.
하나, 감당할 수 있는 현금흐름이에요.
빌린 돈이 있다면 이자를 어떻게 낼지 보세요.
몇 달은 버틸 현금이 있는지도 보시고요.
둘, 분산이에요.
한 바구니에 몰아 담은 게 있다면 비중을 한번 확인해 보세요.
비유하자면 비 예보가 나왔을 때 우산을 챙기는 거예요.
비가 올지는 몰라도 우산은 미리 챙길 수 있잖아요.
물론 이건 정답이 아니라 점검하는 관점일 뿐이에요.
사람마다 상황이 달라서 누구에게나 맞는 답은 없어요.
FOMC 결과는 아직 나오지 않았어요.
결과가 나오면 숫자를 다시 읽어 볼게요.
이 영상은 투자 권유가 아닌 정보 제공이에요.
출처와 기준 시점은 설명란과 고정댓글에 적어 둘게요.
숫자로 읽는 세상, 오늘은 여기까지예요.""",
}

# scene: type bg|chart|split, weight, bg(차트·스플릿 뒤/배경), cut_bgs(4초 넘는 장면의 컷어웨이 배경 순서)
def _chart(kind, title, **kw):
    return {"kind": kind, "title": title, "source": SRC_TXT, "right_pad": 360, **kw}


CHAPTERS = [
    {"id": "ch1", "title": "지난 주말, 무슨 일이?", "no_title": True,
     "scenes": [
         {"type": "split", "weight": 1.5, "bg": "hook_l", "cut_bgs": ["hook_l", "hook_r"], "split": {
             "title": "한 달 만에 달라진 비트코인",
             "left": {"bg": "hook_l", "tone": "up", "chip": "11월 5일", "label": "비트코인", "num": 80000, "fmt": "{:,.0f}", "unit": "달러", "sub": "8만 달러"},
             "right": {"bg": "hook_r", "tone": "down", "chip": "12월 5일 (미 동부)", "label": "비트코인", "num": 40810, "fmt": "{:,.0f}", "unit": "달러", "sub": "약 반토막"}}},
         {"type": "chart", "weight": 1.1, "bg": "hook_c", "cut_bgs": ["ch1_c"], "chart": _chart(
             "kpis", "지난 주말, 세 곳에서 동시에",
             items=[{"label": "비트코인 (12/5 저점)", "value": "4만 810달러"}, {"label": "코스피 (12/4)", "value": "-5.01%"},
                    {"label": "100엔당 (12/4 한때)", "value": "816.69원"}])},
         {"type": "chart", "weight": 1.0, "bg": "kospi_b", "cut_bgs": ["ai_a"], "chart": _chart(
             "bars", "같은 걱정, 두 시장 (12/4 하락률 %)", items=[{"label": "코스피(서울)", "value": 5.01, "hi": True}, {"label": "나스닥(뉴욕)", "value": 2.37},
                                                         {"label": "엔비디아", "value": 7.81, "hi": True}], fmt="-{:.2f}%")},
         {"type": "bg", "weight": 0.9, "bg": "ch1_c"},
         {"type": "chart", "weight": 1.0, "bg": "hook_c", "cut_bgs": ["hook_c"], "chart": _chart(
             "kpis", "오늘의 순서", items=[{"label": "① 비트코인", "value": "양자컴퓨터 공포"}, {"label": "② 코스피", "value": "에이아이 거품론"},
                                       {"label": "③ 금리·환율", "value": "엇갈린 통화"}])},
         {"type": "bg", "weight": 0.9, "bg": "ch1_d"}]},
    {"id": "ch2", "title": "비트코인 반토막, 양자컴퓨터 공포",
     "scenes": [
         {"type": "bg", "weight": 0.8, "bg": "btc_a"},
         {"type": "chart", "weight": 1.5, "bg": "btc_a", "cut_bgs": ["btc_b", "btc_a"], "chart": _chart(
             "line", "비트코인 가격 (달러)", points=[{"x": "11/5", "y": 80000}, {"x": "12/5 저점", "y": 40810}, {"x": "12/6 오후 4시", "y": 43575}],
             fmt="{:,.0f}")},
         {"type": "split", "weight": 1.6, "bg": "btc_q", "cut_bgs": ["btc_q", "btc_b"], "split": {
             "title": "양자컴퓨터 vs 비트코인 자물쇠",
             "left": {"bg": "btc_q", "tone": "cold", "chip": "새로운 위협?", "label": "양자컴퓨터", "text": "암호 풀이 속도 ↑", "sub": "빅테크, 양자내성암호 전환 촉구"},
             "right": {"bg": "btc_a", "tone": "up", "chip": "지금까지는", "label": "비트코인 자물쇠", "text": "수학 문제 암호", "sub": "당장 해킹은 없었다"}}},
         {"type": "chart", "weight": 1.1, "bg": "btc_b", "cut_bgs": ["btc_q"], "chart": _chart(
             "kpis", "5만 달러 아래로", items=[{"label": "마지막 5만 달러 붕괴", "value": "2024년 8월"}, {"label": "그 이후 지난 기간", "value": "2년 4개월"},
                                        {"label": "12/6 오후 4시 (코인베이스)", "value": "4만 3,575달러"}])},
         {"type": "chart", "weight": 1.2, "bg": "btc_q", "cut_bgs": ["btc_b"], "chart": _chart(
             "kpis", "빅테크 8곳 양자보안 공동 성명", items=[{"label": "성명 낸 곳", "value": "8곳"}, {"label": "비트코인 그 주", "value": "-24.1%"},
                                                    {"label": "5만 달러", "value": "붕괴"}])},
         {"type": "bg", "weight": 1.0, "bg": "btc_b"}]},
    {"id": "ch3", "title": "코스피 -5%, 에이아이 거품론",
     "scenes": [
         {"type": "bg", "weight": 0.8, "bg": "kospi_a"},
         {"type": "chart", "weight": 1.4, "bg": "kospi_a", "cut_bgs": ["kospi_b", "kospi_a"], "chart": _chart(
             "bars", "12/4 하루 하락률 (%)", items=[{"label": "코스피", "value": 5.01, "hi": True}, {"label": "코스닥", "value": 5.92, "hi": True}],
             fmt="-{:.2f}%")},
         {"type": "chart", "weight": 1.2, "bg": "kospi_b", "cut_bgs": ["kospi_a"], "chart": _chart(
             "kpis", "12/4 마감 지수", items=[{"label": "코스피", "value": "5,241.55"}, {"label": "코스닥", "value": "711.39"},
                                          {"label": "외국인 순매도 (유가증권)", "value": "9,578억 원"}])},
         {"type": "split", "weight": 1.7, "bg": "ai_a", "cut_bgs": ["ai_a", "ai_b"], "split": {
             "title": "서울 먼저, 뉴욕은 그 뒤 (12/4)",
             "left": {"bg": "kospi_a", "tone": "down", "chip": "서울 12/4 마감", "label": "코스피", "num": 5.01, "fmt": "-{:.2f}", "unit": "%", "sub": "5,241.55 마감"},
             "right": {"bg": "ai_b", "tone": "down", "chip": "뉴욕 12/4 마감", "label": "나스닥", "num": 2.37, "fmt": "-{:.2f}", "unit": "%", "sub": "24,186.78 마감"}}},
         {"type": "chart", "weight": 1.3, "bg": "ai_a", "cut_bgs": ["ai_b"], "chart": _chart(
             "bars", "12/4 미국 대형주 하락률 (%)", items=[{"label": "오라클", "value": 9.44, "hi": True}, {"label": "AMD", "value": 8.01},
                                                    {"label": "브로드컴", "value": 7.82}, {"label": "엔비디아", "value": 7.81, "hi": True},
                                                    {"label": "반도체지수", "value": 6.4}], fmt="-{:.2f}%")},
         {"type": "chart", "weight": 1.2, "bg": "ai_b", "cut_bgs": ["ai_a"], "chart": _chart(
             "kpis", "에이아이 거품론 방아쇠", items=[{"label": "오픈AI 연환산 매출 (WSJ)", "value": "500억 달러"}, {"label": "4분기 내부 목표 대비", "value": "약 20% 부족"},
                                                 {"label": "S&P 500", "value": "7,297.07 (-1.47%)"}])},
         {"type": "bg", "weight": 0.8, "bg": "ai_a"},
         {"type": "chart", "weight": 1.0, "bg": "ai_a", "cut_bgs": ["ai_b", "ai_a"], "chart": _chart(
             "kpis", "오르던 코스피, 하루 만에 꺾이다", items=[{"label": "직전", "value": "6거래일 연속 상승"}, {"label": "12/4", "value": "-5.01%"},
                                                    {"label": "배경으로 꼽힌 것", "value": "에이아이 수익성 의문"}])},
         {"type": "bg", "weight": 0.9, "bg": "ai_b"}]},
    {"id": "ch4", "title": "높은 금리, 엇갈린 환율",
     "scenes": [
         {"type": "bg", "weight": 0.8, "bg": "rate_a"},
         {"type": "chart", "weight": 1.3, "bg": "rate_a", "cut_bgs": ["fx_won"], "chart": _chart(
             "kpis", "금리 배경", items=[{"label": "한국은행 기준금리", "value": "3.25%"}, {"label": "미 연준 FOMC", "value": "12/8~9"},
                                     {"label": "결과", "value": "아직 미정"}])},
         {"type": "chart", "weight": 1.1, "bg": "rate_a", "cut_bgs": ["fx_won"], "chart": _chart(
             "kpis", "미국 11월 일자리 쇼크", items=[{"label": "비농업 일자리 변화", "value": "-6,000명"}, {"label": "시장 예상", "value": "+8만 6,000명"},
                                              {"label": "다음 시선", "value": "12/9 FOMC"}])},
         {"type": "bg", "weight": 0.8, "bg": "fx_won"},
         {"type": "split", "weight": 1.7, "bg": "fx_won", "cut_bgs": ["fx_won", "fx_yen"], "split": {
             "title": "서울 증시 vs 엔화 816원",
             "left": {"bg": "kospi_a", "tone": "down", "chip": "12/4 코스피", "label": "코스피 하락률", "num": 5.01, "fmt": "-{:.2f}", "unit": "%", "sub": "5,241.55 마감"},
             "right": {"bg": "fx_yen", "tone": "cold", "chip": "12/4 한때", "label": "100엔당 원화", "num": 816.69, "fmt": "{:,.2f}", "unit": "원", "sub": "19년 만에 최저"}}},
         {"type": "chart", "weight": 1.3, "bg": "fx_won", "cut_bgs": ["fx_yen", "fx_won"], "chart": _chart(
             "bars", "12/4 원/달러 환율 (원)", items=[{"label": "장중 저점", "value": 1314.60}, {"label": "종가", "value": 1322.7, "hi": True}],
             fmt="{:,.1f}")},
         {"type": "chart", "weight": 1.1, "bg": "fx_yen", "cut_bgs": ["fx_yen"], "chart": _chart(
             "kpis", "엇갈린 두 환율", items=[{"label": "원/달러 종가", "value": "1,322.7원"}, {"label": "원/달러", "value": "2년 2개월 최저"},
                                        {"label": "100엔당", "value": "816.69원"}])},
         {"type": "bg", "weight": 0.8, "bg": "fx_yen"}]},
    {"id": "ch5", "title": "정리 · 무엇을 점검할까",
     "scenes": [
         {"type": "bg", "weight": 0.7, "bg": "close_a"},
         {"type": "chart", "weight": 1.7, "bg": "close_a", "cut_bgs": ["hook_r", "kospi_a", "fx_yen"], "chart": _chart(
             "kpis", "세 장면 요약", items=[{"label": "비트코인 (11/5→12/5)", "value": "8만→4만 810달러"}, {"label": "코스피 (12/4)", "value": "-5.01%"},
                                        {"label": "100엔당 (12/4 한때)", "value": "816.69원"}])},
         {"type": "chart", "weight": 1.3, "bg": "close_b", "cut_bgs": ["close_b"], "chart": _chart(
             "kpis", "점검 두 가지 · 투자 권유 아님", items=[{"label": "하나", "value": "감당 가능한 현금흐름"}, {"label": "둘", "value": "분산 · 비중 확인"},
                                                      {"label": "기준 시점", "value": "2026-12-06"}])},
         {"type": "bg", "weight": 0.9, "bg": "close_b"}]},
]

_STYLE = "no text, no letters, no numbers, no logos, no people"
BG_PROMPTS = {
    "hook_l": f"a huge glowing golden coin standing at the top of a tall staircase of gold bars under bright warm sunrise light, triumphant, cinematic, {_STYLE}",
    "hook_r": f"a golden coin snapped in half lying on a dark cracked floor under cold red stormy light, dramatic shadows, cinematic, {_STYLE}",
    "hook_c": "abstract dark navy trading floor with three glowing screens showing only blank light, deep navy and gold, cinematic",
    "ch1_c": "a lonely empty city street at dawn after a storm, wet pavement reflecting gold and red lights, cinematic, calm and tense",
    "ch1_d": "a compass lying on a dark navy map table with golden light, minimal, symbolizing direction",
    "btc_a": "a massive steel bank vault door with a giant brass padlock, golden light spilling through the gap, close view, cinematic",
    "btc_q": "a futuristic quantum computer with a golden chandelier of copper tubes glowing electric blue inside a dark lab, cinematic, wide",
    "btc_b": "a glowing golden coin floating above a crack in a dark digital floor, electric blue circuit light below, cinematic",
    "kospi_a": "Seoul city skyline at night in heavy rain, red glowing reflections on wet glass towers, tense, cinematic wide",
    "kospi_b": "an empty stock exchange trading hall with rows of dark desks and glowing red monitors showing only blurred lines, cinematic",
    "ai_a": "a vast data center aisle with glowing orange server racks stretching into the distance, cinematic, deep navy",
    "ai_b": "a giant glowing circuit-board brain made of gold lines above a dark navy table, a single crack of red light, cinematic",
    "rate_a": "a heavy iron vise slowly squeezing a tall stack of coins on a dark table, golden rim light, dramatic",
    "fx_won": "a vast container port at dusk with giant cranes and stacked shipping containers, warm gold sunset on navy, cinematic wide",
    "fx_yen": "a thin pile of round coins with a hole in the center scattered on a dark desk under cold blue moonlight, minimal, melancholic",
    "close_a": "an empty desk with a closed notebook, a pen and a small umbrella leaning on it at dawn, navy and gold light, calm",
    "close_b": "calm sunrise over a quiet city skyline with golden light on navy clouds, peaceful",
    "thumb": f"split composition: left half a huge glowing golden coin on bright warm light, right half the same coin broken on a dark red stormy floor, cinematic, high contrast, {_STYLE}",
}

TTS_REPLACE = [("오픈AI", "오픈에이아이"), ("FOMC", "에프오엠씨")]


def spoken_fix(s: str) -> str:
    """tts_text 결과의 '숫자+단위' 붙여쓰기를 띄어쓰기로 바꾸고 고유어 시각을 보정한다(CLAUDE.md: 단위 띄어쓰기)."""
    s = re.sub(r"([십백천만억조영일이삼사오육칠팔구])(달러|엔당|엔|원|퍼센트|개월)", r"\1 \2", s)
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
        for sc in c["scenes"]:                      # 긴 배경 장면: 같은 챕터의 다른 그림으로 교차(같은 컷 반복 방지)
            if sc["type"] == "bg" and not sc.get("cut_bgs"):
                sc["cut_bgs"] = [k for k in pool if k != sc["bg"]]
        t = NARRATION[c["id"]].strip()
        bad = check_numbers(t, allowed)
        ban = [b for b in EXTRA_BANNED + ["링크", "을 통해", "측면에서", "제공합니다"] if b in t]
        eng = sorted(set(re.findall(r"[A-Za-z]{2,}", t)) - ALLOWED_ENG)
        if bad or ban or eng:
            problems.append(f"{c['id']}: 허용 밖 숫자 {bad} / 금지어 {ban} / 영어 {eng}")
        chs.append({"id": c["id"], "title": c["title"], "no_title": c.get("no_title", False), "narration": t,
                    "chars": len(t.replace("\n", "")), "scenes": c["scenes"], "model": "hand_written",
                    "unverified_numbers": [], "anti_ai": {}})
    if problems:
        raise SystemExit("\n".join(problems))
    return {"episode": "stats_longform_02_crash_1206", "title": "비트코인 반토막 · 코스피 -5% · 엔화 816원, 지난 주말 무슨 일? (2026.12.06 기준)",
            "facts": FACTS, "chapters": chs, "total_chars": sum(c["chars"] for c in chs)}


if __name__ == "__main__":
    w = ROOT / "work" / "stats_03"
    w.mkdir(parents=True, exist_ok=True)
    s = build()
    (w / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print("총", s["total_chars"], "자", {c["id"]: c["chars"] for c in s["chapters"]})
