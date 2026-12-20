from ai_gateway.tts_numbers import to_spoken


def test_frac_sep_spaces_digits():
    assert to_spoken("1.46퍼센트", frac_sep=True) == "일쩜 사 육 퍼센트"
    assert to_spoken("7.7퍼센트", frac_sep=True) == "칠쩜칠퍼센트"      # 한 자리 소수는 그대로
    assert to_spoken("1.46퍼센트") == "일쩜사육퍼센트"                    # 기본 출력 불변


def test_day_unit_after_ending_il_is_spaced():
    assert to_spoken("21일 나스닥") == "이십일 일 나스닥"
    assert to_spoken("18일") == "십팔일"
    assert to_spoken("11일") == "십일 일"


def test_brand_number_spaced_only_with_frac_sep():
    assert to_spoken("나스닥100에", frac_sep=True) == "나스닥 백에"
    assert to_spoken("나스닥100에") == "나스닥백에"
    assert to_spoken("S&P500은", frac_sep=True) == "S&P 오백은"
