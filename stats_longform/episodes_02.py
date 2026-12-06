"""2호기 '숫자로 읽는 세상' — FOMC 전 체크 포인트 프리뷰 (기준일 2026-12-06).

사용 수치는 연준(federalreserve.gov)·FRED 에서 확인된 아래 FACTS 뿐이다. 이 밖의 숫자는 대본·차트·설명란에 넣지 않는다.
제외(영상 금지): 비트코인 가격·청산 규모·12/10 FOMC 일정·인상 확률 97%·4.375%·'12월 점도표 결과'·크립토 이야기 전부.
`python -m stats_longform.episodes_02` → work/stats_02/script.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_DATE = "2026-12-06"
SRC_TXT = "연준(federalreserve.gov)·FRED, 기준일 2026-12-06"

FACTS = {
    "source": "미 연준(federalreserve.gov)·FRED(세인트루이스 연은), 기준일 2026-12-06",
    "meeting": "2026-12-08~09 (화~수), 결정 12/9 오후 2:00 ET, 의장 기자회견 오후 2:30 ET, 경제전망요약(SEP)·점도표 동반 발표",
    "sep_dec_2026": "한국 시간 12/10(목) 새벽 4:00 (미 동부 표준시 UTC-5 → KST UTC+9, 14:00+14h)",
    "sep16": "정책금리 목표 범위 25bp 인상 → 3.75~4.00%, 표결 12-0, 2023년 이후 첫 인상",
    "oct28": "3.75~4.00% 동결, 표결 10-2 (리사 쿡 이사·베스 해맥 클리블랜드 연은 총재: 25bp 인상 주장)",
    "dots_sep": {"2026말": 4.1, "2027말": 4.1, "2028말": 3.9},
    "dots_jun": {"2026말": 3.8, "2027말": 3.6},
}

USED_NUMBERS = [  # 보고서용: 영상에 쓴 수치와 출처
    {"value": "2026-12-08~09 (화~수) 2일 회의", "src": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"},
    {"value": "12/9(수) 오후 2:00 ET 결정, 오후 2:30 ET 의장 기자회견, SEP·점도표 동시 발표",
     "src": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"},
    {"value": "한국 시간 12/10(목) 새벽 4:00 (결정) · 4:30 (기자회견) — 미 동부 표준시(UTC-5) → KST(UTC+9) 직접 환산(계산값)",
     "src": "계산(연준 발표 시각 + 14시간)"},
    {"value": "9/16: 25bp(0.25%p) 인상 → 3.75~4.00%, 12-0, 2023년 이후 첫 인상",
     "src": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm"},
    {"value": "10/28: 3.75~4.00% 동결, 10-2, 반대 2명(쿡·해맥)은 25bp 인상 희망",
     "src": "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm"},
    {"value": "9월 점도표 중간값 2026말 4.1%·2027말 4.1%·2028말 3.9%",
     "src": "https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20260916.htm · https://fred.stlouisfed.org/blog/2026/09/fomc-summary-of-economic-projections-september-2026/"},
    {"value": "6월 점도표 중간값 2026말 3.8%·2027말 3.6%", "src": "https://fred.stlouisfed.org/series/FEDTARMD"},
]
EXCLUDED = [
    "비트코인 가격(저점·반등)", "24시간 청산 규모", "12/10 FOMC 일정(실제는 12/8~9)", "인상 확률 97%",
    "4.375% (연준 값 아님, 민간 예상치)", "'12월 점도표 결과'(아직 발표 전)", "크립토 관련 이야기 전부",
]

# 대본에 나와도 되는 숫자(정규화 후). 확인된 수치 + 날짜·시각 + 순서·개수(1~3) + 25bp 의 환산(0.25) + 환산한 한국 시간(4).
ALLOWED_NUMBERS = {"3.75", "4.00", "4.0", "4.1", "3.9", "3.8", "3.6", "25", "0.25", "12", "10", "0", "2", "1", "3",
                   "2023", "2026", "2027", "2028", "8", "9", "30", "4", "6", "28", "16", "14", "5"}
# 영상에 나오면 안 되는 말
EXTRA_BANNED = ["비트코인", "크립토", "암호화폐", "청산", "97", "4.375", "12월 10일 회의", "사세요", "파세요", "매수", "매도", "수익 보장",
                "반드시 오릅니다", "무조건", "추천"]

DISCLAIMER = "이 영상은 투자 권유가 아닌 정보 제공이며, 투자 판단과 책임은 본인에게 있습니다"

NARRATION = {
    "ch1": """이번 주 수요일, 미국 연준이 올해 마지막 금리 회의의 결과를 발표해요.
회의 이름은 FOMC, 우리말로는 연방공개시장위원회라고 해요.
미국 기준금리를 정하는 모임이죠.
기준금리는 쉽게 말해 미국 돈의 가격표예요.
이 가격표가 바뀌면 대출 이자도, 환율도, 주식 시장도 그 영향을 받아요.
그래서 결과가 나오기 전에 무엇을 봐야 하는지 미리 알아 두면 좋아요.
오늘은 결과를 맞히는 영상이 아니에요.
어떻게 될지는 저도 몰라요.
대신 발표 당일, 화면을 보면서 어디를 확인하면 되는지만 정리해 드릴게요.
체크 포인트는 딱 세 가지예요.
하나, 언제 무엇이 같이 나오는가.
둘, 지금 금리는 어디에 있고, 위원들 의견은 얼마나 갈렸는가.
셋, 9월에 내놓은 점도표가 이번에 바뀌는가.
기준일은 2026년 12월 6일이고요.
숫자는 연준 공식 자료와 세인트루이스 연은의 FRED 에서 직접 확인한 것만 썼어요.
확인하지 못한 숫자는 일부러 뺐어요.
이 영상은 투자 권유가 아니라 정보 제공이에요.
투자 판단과 책임은 본인에게 있다는 점, 먼저 말씀드릴게요.
자, 첫 번째 체크 포인트부터 가 볼까요?""",
    "ch2": """첫 번째 체크 포인트는 발표 시각과 구성이에요.
이번 회의는 12월 8일 화요일부터 9일 수요일까지, 이틀 동안 열려요.
결정은 9일 수요일 오후 2시에 나와요.
미국 동부 시간 기준이에요.
그리고 30분 뒤인 오후 2시 30분에 연준 의장이 기자회견을 해요.
화면에 시각이 세 개 있죠.
그럼 우리나라 시간으로는 언제일까요?
미국은 지금 겨울 시간이라서, 한국과는 14시간 차이가 나요.
계산해 보면 12월 10일 목요일 새벽 4시예요.
기자회견은 그 30분 뒤고요.
잠들기 전에 알림을 맞춰 두는 분들이 있을 법한 시간이죠.
여기서 하나 더 기억해 두세요.
이번 회의에는 경제전망요약과 점도표가 같이 나와요.
모든 회의에서 점도표가 나오는 건 아니에요.
연준 달력에서 별표가 붙은 회의만 전망 자료를 함께 내놓는데, 12월 8일에서 9일 회의가 바로 그런 회의예요.
금리 결정이라는 한 가지 소식에, 앞으로의 전망이라는 또 하나의 소식이 한꺼번에 오는 거죠.
비유하자면 성적표와 학습 계획표를 같은 날 받는 거예요.
점수만 보고 끝내면 계획표에 적힌 내용을 놓치기 쉬워요.
물론 시간은 연준이 발표한 일정이고, 실제 발표는 이 일정대로 진행된다는 가정이에요.
그러니 당일에는 연준 홈페이지에서 한 번 더 확인해 보세요.
정리할게요.
첫 번째 체크 포인트, 결정과 새 점도표는 같은 날 같이 나온다.""",
    "ch3": """두 번째 체크 포인트는 지금 금리가 어디에 있느냐예요.
현재 정책금리 목표 범위는 3.75퍼센트에서 4.00퍼센트예요.
어떻게 여기까지 왔는지, 지난 두 번의 회의를 볼게요.
9월 16일, 연준은 금리를 0.25퍼센트포인트 올렸어요.
금융권에서는 이걸 25bp 인상이라고 부르는데, 같은 말이에요.
표결은 12 대 0, 전원 찬성이었어요.
2023년 이후 처음으로 올린 거였죠.
그리고 10월 28일에는 금리를 그대로 두는 동결을 택했어요.
범위는 3.75퍼센트에서 4.00퍼센트로 그대로였고요.
여기서 눈여겨볼 건 표결이에요.
이번에는 10 대 2였어요.
화면에서 동결에 찬성한 10명, 그리고 반대한 2명이 보이시죠.
반대한 두 사람은 리사 쿡 이사와 베스 해맥 클리블랜드 연은 총재예요.
이 두 사람은 동결이 아니라 0.25퍼센트포인트 인상을 원했어요.
9월에는 12 대 0이었는데 한 달 반 만에 10 대 2가 된 거예요.
의견이 갈렸다는 신호로 읽을 수 있어요.
다만 반대표 두 장이 곧 방향 전환이라는 뜻은 아니에요.
반대표는 늘 있을 수 있고, 다음 회의에서 줄어들 수도 있어요.
그러니 12월 회의에서 확인할 건 간단해요.
첫째, 결정이 인상인지 동결인지.
둘째, 표결이 몇 대 몇인지.
셋째, 반대한 사람이 있다면 누가, 무엇을 원했는지.
이 세 가지는 연준 성명서에 그대로 적혀 나와요.
그래서 숫자 하나만 보지 말고 표결 모양을 같이 보는 게 좋아요.
같은 동결이라도 12 대 0 동결과 10 대 2 동결은 분위기가 많이 다르니까요.
정리할게요.
두 번째 체크 포인트, 12월에도 의견이 갈리는지 본다.""",
    "ch4": """세 번째 체크 포인트는 점도표예요.
점도표는 위원 한 사람 한 사람이, 앞으로 금리가 어디에 있을 것 같은지 점으로 찍은 표예요.
이 점들의 한가운데 값을 중간값이라고 불러요.
점도표는 약속이 아니에요.
날씨 예보처럼, 지금 시점의 생각을 보여 주는 거예요.
그래서 예보가 바뀌었는지가 중요해요.
9월 점도표의 중간값을 볼게요.
2026년 말은 4.1퍼센트, 2027년 말도 4.1퍼센트, 2028년 말은 3.9퍼센트예요.
참고로 연준 표에는 소수 첫째 자리까지만 적혀 있어요.
화면의 선을 보면 2026년 말과 2027년 말이 나란히 있고, 2028년 말에 조금 내려가죠.
이게 9월 시점의 그림이에요.
그런데 이 그림은 3개월 전과 달랐어요.
6월에는 2026년 말이 3.8퍼센트, 2027년 말이 3.6퍼센트였어요.
9월에 2026년 말은 4.1퍼센트로, 2027년 말도 4.1퍼센트로 올라왔어요.
특히 2027년 말은 3.6퍼센트에서 4.1퍼센트가 됐으니, 석 달 사이에 꽤 움직인 셈이에요.
그래서 이번에 특히 볼 곳은 2027년 값이에요.
2026년 말은 연말이 코앞이라서, 새로 알려 줄 내용이 상대적으로 적어요.
반면 2027년 값은 연준이 내년을 어떻게 보는지를 가장 잘 보여 줘요.
볼 순서는 이래요.
먼저 2027년 말 중간값이 4.1퍼센트에서 올랐는지, 그대로인지, 내렸는지.
그다음 2028년 말 3.9퍼센트가 어떻게 달라졌는지.
마지막으로 2026년 말 값이 지금 금리 범위와 어떤 관계에 있는지.
다만 한 가지 주의할 점이 있어요.
중간값은 가운데 하나일 뿐이라서, 점들이 얼마나 퍼져 있는지는 중간값만으로는 알 수 없어요.
중간값이 같아도 점이 넓게 퍼져 있으면 의견이 갈린다는 뜻일 수 있어요.
그러니 중간값 숫자와 점의 분포를 함께 보세요.
정리할게요.
세 번째 체크 포인트, 9월 점도표가 12월에 바뀌는지, 특히 2027년 값을 본다.""",
    "ch5": """자, 정리해 볼게요.
화면에 체크 포인트 세 개가 있어요.
하나, 12월 9일 수요일 오후 2시, 미국 동부 시간에 결정과 새 점도표가 같이 나와요.
한국 시간으로는 12월 10일 목요일 새벽 4시예요.
둘, 지금 금리는 3.75퍼센트에서 4.00퍼센트예요.
9월에 올렸고 10월에 멈췄어요.
10월 표결은 10 대 2였고, 2명은 인상을 원했어요.
12월에도 의견이 갈리는지 보세요.
셋, 9월 점도표 중간값은 2026년 말 4.1퍼센트, 2027년 말 4.1퍼센트, 2028년 말 3.9퍼센트였어요.
이번에 바뀌는지, 특히 2027년 값을 보세요.
이게 전부예요.
결과가 어떻게 나올지는 저도, 이 영상도 단정할 수 없어요.
발표가 나오면 오늘 적어 둔 세 가지를 하나씩 비교해 보세요.
그러면 뉴스 제목만 볼 때보다 훨씬 차분하게 읽을 수 있을 거예요.
다시 한 번 말씀드릴게요.
이 영상은 투자 권유가 아닌 정보 제공이며, 책임은 본인에게 있어요.
출처는 연준 공식 페이지와 FRED 이고, 기준일은 2026년 12월 6일이에요.
자세한 출처 주소는 설명란과 고정댓글에 적어 둘게요.
숫자로 읽는 세상, 오늘은 여기까지예요.""",
}

CHAPTERS = [
    {"id": "ch1", "title": "FOMC 전 체크 포인트 3가지",
     "scenes": [{"type": "bg", "weight": 1.0, "bg": "ch1_a"},
                {"type": "chart", "weight": 1.4, "bg": "ch1_a", "chart": {"kind": "kpis", "title": "FOMC 전 체크 포인트 3가지",
                 "items": [{"label": "체크 1", "value": "발표 시각"}, {"label": "체크 2", "value": "금리 · 표결"},
                           {"label": "체크 3", "value": "점도표"}], "source": SRC_TXT, "right_pad": 360}}]},
    {"id": "ch2", "title": "체크 1 · 결정과 점도표가 같이 나온다",
     "scenes": [{"type": "bg", "weight": 0.7, "bg": "ch2_a"},
                {"type": "chart", "weight": 1.5, "bg": "ch2_a", "chart": {"kind": "kpis", "title": "12월 FOMC (12/8~9) 발표 시각",
                 "items": [{"label": "결정 · 12/9(수) 미 동부", "value": "오후 2:00"}, {"label": "의장 기자회견 · 미 동부", "value": "오후 2:30"},
                           {"label": "한국 시간 · 12/10(목)", "value": "새벽 4:00"}], "source": SRC_TXT, "right_pad": 360}},
                {"type": "bg", "weight": 0.8, "bg": "ch2_b"}]},
    {"id": "ch3", "title": "체크 2 · 의견이 또 갈리는가",
     "scenes": [{"type": "bg", "weight": 0.6, "bg": "ch3_a"},
                {"type": "chart", "weight": 1.5, "bg": "ch3_a", "chart": {"kind": "kpis", "title": "지금 정책금리와 지난 두 번의 결정",
                 "items": [{"label": "현재 목표 범위", "value": "3.75~4.00%"}, {"label": "9/16 · 25bp 인상", "value": "12-0"},
                           {"label": "10/28 · 동결", "value": "10-2"}], "source": SRC_TXT, "right_pad": 360}},
                {"type": "chart", "weight": 1.4, "bg": "ch3_a", "chart": {"kind": "bars", "title": "10월 28일 표결 (명)",
                 "items": [{"label": "동결 찬성", "value": 10}, {"label": "인상 원함 (쿡·해맥)", "value": 2, "hi": True}],
                 "fmt": "{:.0f}명", "source": SRC_TXT, "right_pad": 360}},
                {"type": "bg", "weight": 0.6, "bg": "ch3_b"}]},
    {"id": "ch4", "title": "체크 3 · 점도표가 바뀌는가",
     "scenes": [{"type": "bg", "weight": 0.6, "bg": "ch4_a"},
                {"type": "chart", "weight": 1.4, "bg": "ch4_a", "chart": {"kind": "line", "title": "9월 점도표 정책금리 중간값 (%)",
                 "points": [{"x": "2026년 말", "y": 4.1}, {"x": "2027년 말", "y": 4.1}, {"x": "2028년 말", "y": 3.9}],
                 "fmt": "{:.1f}%", "source": SRC_TXT, "right_pad": 360}},
                {"type": "chart", "weight": 1.3, "bg": "ch4_a", "chart": {"kind": "bars", "title": "2026년 말 중간값 · 6월 → 9월 (%)",
                 "items": [{"label": "6월 전망", "value": 3.8}, {"label": "9월 전망", "value": 4.1, "hi": True}],
                 "fmt": "{:.1f}%", "source": SRC_TXT, "right_pad": 360}},
                {"type": "chart", "weight": 1.3, "bg": "ch4_a", "chart": {"kind": "bars", "title": "2027년 말 중간값 · 6월 → 9월 (%)",
                 "items": [{"label": "6월 전망", "value": 3.6}, {"label": "9월 전망", "value": 4.1, "hi": True}],
                 "fmt": "{:.1f}%", "source": SRC_TXT, "right_pad": 360}},
                {"type": "bg", "weight": 0.6, "bg": "ch4_b"}]},
    {"id": "ch5", "title": "정리 · 무엇을 보면 되나",
     "scenes": [{"type": "bg", "weight": 0.7, "bg": "ch5_a"},
                {"type": "chart", "weight": 2.0, "bg": "ch5_a", "chart": {"kind": "kpis", "title": "투자 권유 아님 · 정보 제공 · 기준일 2026-12-06",
                 "items": [{"label": "체크 1 · 12/9 오후 2:00 ET", "value": "결정+점도표"}, {"label": "체크 2 · 현재 3.75~4.00%", "value": "표결 10-2"},
                           {"label": "체크 3 · 2027년 말 중간값", "value": "4.1%"}], "source": SRC_TXT, "right_pad": 360}},
                {"type": "bg", "weight": 0.7, "bg": "ch5_b"}]},
]

BG_PROMPTS = {  # 네이비/골드, 사람·손·글자 없음
    "ch1_a": "grand neoclassical central bank building facade at dusk, deep navy sky, warm golden window lights, wide cinematic",
    "ch1_b": "close view of a brass pocket watch lying on a dark navy desk, golden rim light, minimal",
    "ch2_a": "empty conference room with a long polished table and tall windows at golden hour, navy and gold tones, calm",
    "ch2_b": "a glass hourglass with golden sand on a dark navy desk, soft golden rim light, minimal, no clock face, no numbers",
    "ch3_a": "a balance scale in perfect stillness on a dark navy table, golden light, minimal, elegant",
    "ch3_b": "ten wooden chairs and two chairs slightly apart in an empty hall, navy and gold light, minimal, no people",
    "ch4_a": "abstract field of small glowing golden dots scattered across a dark navy background like a constellation, no text",
    "ch4_b": "a weather vane on a rooftop against a navy twilight sky with golden clouds, calm mood",
    "ch5_a": "empty modern desk with a closed notebook and a pen at dawn, navy and gold light through window, calm, no people",
    "ch5_b": "calm sunrise over a city skyline with golden light on navy clouds, quiet mood",
    "thumb": "grand central bank building at night with golden lights and a huge glowing golden clock face above it, deep navy, cinematic, high contrast, no text",
}


def build() -> dict:
    sys.path.insert(0, str(ROOT))
    from stats_longform.script_builder import check_numbers
    chs, problems = [], []
    for c in CHAPTERS:
        t = NARRATION[c["id"]].strip()
        bad = check_numbers(t, ALLOWED_NUMBERS)
        ban = [b for b in EXTRA_BANNED + ["링크", "을 통해", "측면에서", "제공합니다"] if b in t]
        eng = sorted(set(re.findall(r"[A-Za-z]{2,}", t)) - {"FOMC", "FRED", "bp"})
        if bad or ban or eng:
            problems.append(f"{c['id']}: 허용 밖 숫자 {bad} / 금지어 {ban} / 영어 {eng}")
        chs.append({"id": c["id"], "title": c["title"], "narration": t, "chars": len(t.replace("\n", "")),
                    "scenes": c["scenes"], "model": "hand_written", "unverified_numbers": [], "anti_ai": {}})
    if problems:
        raise SystemExit("\n".join(problems))
    return {"episode": "stats_02_fomc_preview", "title": "FOMC 전 체크 포인트 3가지 (12월 9일 결정·점도표)", "facts": FACTS,
            "chapters": chs, "total_chars": sum(c["chars"] for c in chs)}


if __name__ == "__main__":
    w = ROOT / "work" / "stats_02"
    w.mkdir(parents=True, exist_ok=True)
    s = build()
    (w / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    print("총", s["total_chars"], "자", {c["id"]: c["chars"] for c in s["chapters"]})
