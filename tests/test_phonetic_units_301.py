"""#301 숫자 읽기·단위 띄우기 (네트워크·GPU 불필요)."""
from stats_longform.common import tts_text
from studio import phonetic_normalizer
from studio.pipeline.number_ko import space_units

SRC = "100엔이 816원, 2007년 이후 19년 만에 최저죠."
WANT = "백 엔, 이 팔백십육 원, 이천칠년 이후 십구년 만에 최저죠."


def test_tts_text_spaces_units():
    assert tts_text(SRC, natural=True) == WANT


def test_verify_ok():
    assert phonetic_normalizer.verify(SRC, tts_text(SRC, natural=True))["ok"] is True


def test_space_units_basic_and_idempotent():
    assert "백엔이" not in tts_text(SRC, natural=True)
    assert space_units("백엔이") == "백 엔이"
    x = "팔백십육원"
    assert space_units(space_units(x)) == space_units(x)


def test_word_start_unit_untouched():
    assert space_units("엔화는 반대예요") == "엔화는 반대예요"
