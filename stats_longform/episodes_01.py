"""1호기 고정 시드 — 국가데이터처 2026-12-03 발표 수치. 여기 없는 숫자는 대본·차트에 쓰지 않는다(임의 조작 금지)."""
FACTS = {
    "source": "국가데이터처 2026-12-03 발표",
    "avg_asset_eok": 5.94,        # 가구당 평균 자산 5억 9,400만 원
    "net_asset_eok": 4.97,        # 순자산 4억 9,700만 원
    "net_asset_growth": 5.6,      # 전년 대비 %
    "fin_asset_growth": 8.8,      # 금융자산 증가율 %
    "income_growth": 2.1,         # 가구 소득 증가율 % (2019년 이후 6년 만에 최저)
    "labor_income_growth": 0.7,   # 근로소득 증가율 %
    "quintile_ratio": 5.8,        # 소득 5분위 배율
    "quintile_delta": 0.02,       # 전년 대비 악화
    "gini": 0.633,                # 순자산 지니계수 (통계 작성 이후 역대 최고)
    "top10_share": 47,            # 상위 10% 순자산 점유율 % (2012년 통계 작성 이후 최대)
}
# 대본·자막에 나와도 되는 숫자(표기 정규화 전). 이 밖의 숫자가 나오면 검수에서 걸린다.
ALLOWED_NUMBERS = {"5.94", "5억9400만", "4.97", "4억9700만", "5.6", "8.8", "2.1", "0.7", "5.8", "0.02", "0.633",
                   "47", "10", "2012", "2019", "6", "5", "1", "2", "3", "4", "100", "53", "9700만", "0.97",
                   "0", "2026", "12", "9400만", "1억", "5억", "50", "70", "30", "20", "40", "60", "80", "90"}

CHAPTERS = [
    {"id": "ch1", "title": "순자산 5억 시대",
     "brief": "가구당 평균 자산 5억 9,400만 원, 부채를 빼면 순자산 4억 9,700만 원(전년 대비 5.6% 증가). 평균 5억이라는 숫자가 내 통장과 얼마나 다른지 질문을 던진다. 평균의 함정(예: 한 명이 큰 부자면 평균이 올라감) 비유.",
     "scenes": [{"type": "bg", "weight": 1.0, "bg": "ch1_a"},
                {"type": "chart", "weight": 1.6, "chart": {"kind": "bars", "title": "가구당 자산 구성 (단위: 억 원)",
                  "items": [{"label": "평균 자산", "value": 5.94}, {"label": "부채", "value": 0.97}, {"label": "순자산", "value": 4.97, "hi": True}],
                  "fmt": "{:.2f}억", "source": "국가데이터처 2026.12.03"}},
                {"type": "bg", "weight": 0.8, "bg": "ch1_b"}]},
    {"id": "ch2", "title": "돈이 돈을 번 해",
     "brief": "순자산 +5.6%, 금융자산 +8.8%(주가 상승 영향으로 실물자산 증가폭 상회). 반면 가구 소득 +2.1%(2019년 이후 6년 만에 최저), 근로소득은 +0.7%. 자산은 뛰고 월급은 제자리인 한 해. 월급 0.7%와 주가 8.8%를 비교.",
     "scenes": [{"type": "bg", "weight": 0.8, "bg": "ch2_a"},
                {"type": "chart", "weight": 2.0, "chart": {"kind": "bars", "title": "증가율 비교 (전년 대비, %)",
                  "items": [{"label": "금융자산", "value": 8.8, "hi": True}, {"label": "순자산", "value": 5.6},
                            {"label": "가구 소득", "value": 2.1}, {"label": "근로소득", "value": 0.7}],
                  "fmt": "+{:.1f}%", "source": "국가데이터처 2026.12.03"}},
                {"type": "bg", "weight": 0.8, "bg": "ch2_b"}]},
    {"id": "ch3", "title": "소득 격차는 더 벌어졌다",
     "brief": "소득 5분위 배율 5.8배, 전년보다 0.02배 악화. 상위 20% 가구가 하위 20% 가구보다 5.8배 번다는 뜻. 0.02배는 작아 보여도 방향이 문제. 생활 비유 1개.",
     "scenes": [{"type": "bg", "weight": 0.8, "bg": "ch3_a"},
                {"type": "chart", "weight": 1.8, "chart": {"kind": "bars", "title": "소득 5분위 배율 (하위 20% = 1)",
                  "items": [{"label": "하위 20%", "value": 1.0}, {"label": "상위 20%", "value": 5.8, "hi": True}],
                  "fmt": "{:.1f}배", "source": "국가데이터처 2026.12.03"}}]},
    {"id": "ch4", "title": "상위 10%가 쥔 47%",
     "brief": "순자산 지니계수 0.633은 통계 작성 이후 역대 최고. 상위 10% 순자산 점유율 47%는 2012년 통계 작성 이후 최대. 나머지 90%가 나머지 53%를 나눈다. 피자 비유 가능.",
     "scenes": [{"type": "bg", "weight": 0.7, "bg": "ch4_a"},
                {"type": "chart", "weight": 1.6, "chart": {"kind": "donut", "title": "순자산 점유율",
                  "value": 47, "label": "상위 10%", "rest_label": "나머지 90%", "source": "국가데이터처 2026.12.03"}},
                {"type": "chart", "weight": 1.3, "chart": {"kind": "gauge", "title": "순자산 지니계수",
                  "value": 0.633, "max": 1.0, "note": "통계 작성 이후 역대 최고", "source": "국가데이터처 2026.12.03"}}]},
    {"id": "ch5", "title": "그래서 우리는 무엇을 봐야 하나",
     "brief": "정리: 평균 순자산 4억 9,700만 원, 금융자산 +8.8% vs 근로소득 +0.7%, 5분위 배율 5.8배, 지니 0.633, 상위 10% 47%. 겁주지 말고 '내 소득과 자산 구성을 점검'하라는 차분한 마무리. 단점·예외 1개(평균은 가구 사정과 다름). 시그니처 마무리 한 줄, 구독 유도는 설명란·고정댓글 표현.",
     "scenes": [{"type": "bg", "weight": 0.8, "bg": "ch5_a"},
                {"type": "chart", "weight": 2.0, "chart": {"kind": "kpis", "title": "2026 한국 가구 자산 한눈에",
                  "items": [{"label": "순자산", "value": "4.97억"}, {"label": "금융자산 증가", "value": "+8.8%"},
                            {"label": "근로소득 증가", "value": "+0.7%"}, {"label": "소득 5분위 배율", "value": "5.8배"},
                            {"label": "순자산 지니", "value": "0.633"}, {"label": "상위 10% 점유", "value": "47%"}],
                  "source": "국가데이터처 2026.12.03"}},
                {"type": "bg", "weight": 0.8, "bg": "ch5_b"}]},
]

BG_PROMPTS = {  # 네이비/골드 인포그래픽 분위기, 사람·손·글자 없음
    "ch1_a": "wide cinematic view of a Korean apartment complex skyline at blue hour, deep navy sky, warm golden window lights",
    "ch1_b": "stacks of gold coins on a dark navy table, soft golden rim light, shallow depth, elegant financial mood",
    "ch2_a": "abstract glowing golden stock chart lines rising over a deep navy background, bokeh city lights, no text",
    "ch2_b": "a single small paper envelope next to a tall golden bar tower, dark navy studio background, minimal",
    "ch3_a": "two staircases of different heights side by side, navy and gold tones, dramatic soft light, minimal architecture",
    "ch3_b": "balance scale tilted heavily to one side, gold on dark navy, studio lighting, minimal",
    "ch4_a": "a round pizza on a dark navy table with a large golden-lit slice pulled away, top-down, no hands",
    "ch4_b": "aerial view of dense city lights at night, navy and gold glow, abstract data network lines",
    "ch5_a": "empty modern desk with a closed notebook and a pen at dawn, navy and gold light through window, calm, no people",
    "ch5_b": "calm sunrise over a city skyline with golden light on navy clouds, hopeful quiet mood",
    "thumb": "dramatic golden tower of coins towering over a small navy blue stack, dark navy background, high contrast, cinematic, no text",
}
