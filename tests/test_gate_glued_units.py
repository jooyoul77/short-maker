from ai_gateway.quality_gate import _canon, audit_cuts, number_items


def test_glued_age_and_month_units_are_numbers():
    assert number_items("삼십사세면", 0) == [(34.0, "")]
    assert number_items("십구세에서", 0) == [(19.0, "")]
    assert number_items("29개월을", 0) == [(29.0, "")]
    assert _canon("삼십사세면") == "34세면"


def test_plain_words_stay_words():
    assert number_items("만세", 0) == []
    assert number_items("일반형은", 0) == []


def test_stt_digit_split_is_not_mispronounced():
    script = "삼차 일반형은 소득 조건 없이 십구세에서 삼십사세면 됩니다."
    stt = "3차 일반형은 소득 조건 없이 19세에서 서34세면 됩니다."
    assert audit_cuts(script, [{"word": w} for w in stt.split()], subtitles=None) == []


def test_wrong_age_is_still_caught():
    script = "삼차 일반형은 소득 조건 없이 십구세에서 삼십사세면 됩니다."
    stt = "3차 일반형은 소득 조건 없이 19세에서 43세면 됩니다."
    errs = audit_cuts(script, [{"word": w} for w in stt.split()], subtitles=None)
    assert errs and any(r["type"] == "number_misread" for r in errs[0]["reasons"])


def test_price_units_are_not_lost_by_glue_spacing():
    # #173 회귀: 띄어쓰기를 넣으면서 '3개 9,900원' 의 원 단위가 사라지던 문제
    assert number_items("3개 9,900원", 0) == [(3.0, ""), (9900.0, "원")]
    assert number_items("3개월 15,000원", 0) == [(3.0, ""), (15000.0, "원")]
