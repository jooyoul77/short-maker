"""#316 음성 수정 4건 — 네트워크·GPU·TTS 0회."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from ai_gateway import audio_mastering as am
from stats_longform.common import tts_text
from studio.pipeline.number_ko import space_units

TTS_CASES = [
    ("지난달 소비는 전년보다 19.4퍼센트 늘었습니다.", "십구쩜사 퍼센트"),
    ("한국은행이 기준금리를 4.25퍼센트로 올렸어요.", "사쩜이오 퍼센트로"),
    ("0.25퍼센트포인트 올려 4.25퍼센트가 됐어요.", "영쩜이오 퍼센트포인트 올려 사쩜이오 퍼센트가"),
    ("원·달러 환율은 1,327.7원이에요.", "천삼백이십칠쩜칠 원이에요"),
    ("3.5리터짜리예요.", "삼쩜오 리터짜리"),
    ("금리는 3.11퍼센트였어요.", "삼쩜일일 퍼센트"),
    ("환전하는 날의 환율을 꼭 확인하세요.", "환유를"),
    ("이번이 석 달 만입니다.", "석딸"),
    ("거세질까 봐 손을 썼어요.", "거세질까봐"),
    ("왜 약할까요?", "야칼까요"),
    ("이 이익은 순식간에 사라지거든요.", "이이근"),
]


@pytest.mark.parametrize("src,expect", TTS_CASES)
def test_tts_text(src, expect):
    assert expect in tts_text(src, natural=True)


@pytest.mark.parametrize("src,expect", [
    ("영원하지 않아요.", "영원하지 않아요."),
    ("영원히", "영원히"),
    ("영원한 사랑", "영원한 사랑"),
    ("팔백십육원이에요", "팔백십육 원이에요"),
    ("천삼백이십원대입니다", "천삼백이십 원대입니다"),
    ("백엔이", "백 엔이"),
    ("엔화는 반대예요", "엔화는 반대예요"),
])
def test_space_units(src, expect):
    assert space_units(src) == expect
    assert space_units(space_units(src)) == space_units(src)


def test_econ_filter_eq_reduced():
    f = am.ECON_ANCHOR_FILTER
    assert "f=3200:t=q:w=1.4:g=1.5" in f and "f=5200:t=q:w=1.6:g=0.5" in f
    assert "w=1.4:g=3.0" not in f and "w=1.6:g=2.0" not in f


@pytest.mark.parametrize("src,expect", [
    ("4.25%", "사쩜이오 퍼센트"),
    ("5.36%", "오쩜삼육 퍼센트"),
    ("13.75%", "십삼쩜칠오 퍼센트"),
    ("0.25%", "영쩜이오 퍼센트"),
    ("-5.36%", "마이너스 오쩜삼육 퍼센트"),
    ("3.11%", "삼쩜일일 퍼센트"),
    ("2.7%", "이쩜칠 퍼센트"),
    ("4.00%", "사 퍼센트"),
])
def test_decimal_attached_with_percent(src, expect):
    """% 가 붙은 소수도 자리 안에서 쪼개지지 않는다(#316 2차 — 두 자리 소수에서 '쩜삼 육' 으로 갈라지던 버그)."""
    import re
    from ai_gateway.tts_numbers import to_spoken
    out = to_spoken(src, natural=True)
    assert out == expect
    assert not re.search(r"쩜[영일이삼사오육칠팔구] [영일이삼사오육칠팔구]", out)


@pytest.mark.parametrize("src", [TTS_CASES[0][0], TTS_CASES[1][0], TTS_CASES[6][0]])
def test_verify_ok(src):
    from studio import phonetic_normalizer as pn
    assert pn.verify(src, tts_text(src, natural=True))["ok"] is True
