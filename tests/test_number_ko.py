from studio.pipeline.number_ko import normalize_tts_text as n


def test_price():
    assert n("정가 36,900원이 지금 23,800원이에요.") == "정가 삼만 육천구백 원이 지금 이만 삼천팔백 원이에요."


def test_decimal():
    assert n("3.5리터") == "삼 점 오 리터"


def test_short_numbers_untouched():
    assert n("1개") == "1개"
    assert n("2번 눌러요") == "2번 눌러요"


def test_plain_thousand_and_man():
    assert n("5000원") == "오천 원"
    assert n("10000원") == "만 원"
