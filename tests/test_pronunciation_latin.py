from studio.pipeline import number_ko as nk
from ai_gateway.quality_gate import _canon


def test_latin_abbr_replaced():
    assert nk.apply_pronunciation("CPI 발표") == "씨피아이 발표"
    assert nk.apply_pronunciation("AI 반도체") == "에이아이 반도체"
    assert nk.apply_pronunciation("S&P 500은 2.88%") == "에스 앤 피 오백은 2.88%"


def test_latin_key_needs_word_boundary():
    assert nk.apply_pronunciation("AIRPODS") == "AIRPODS"        # AI ⊂ AIRPODS
    assert nk.apply_pronunciation("SAID") == "SAID"


def test_korean_key_still_plain_replace():
    assert nk.apply_pronunciation("KODEX200") == "코덱스200"


def test_gate_canon_unifies_display_and_spoken():
    assert _canon("CPI 3.7%") == _canon("씨피아이 삼점칠 퍼센트")


def test_snp_spacing_keeps_compat():
    assert _canon("S&P 500은 2.88%") == _canon("에스 앤 피 오백은 2.88 퍼센트")
    assert _canon("S&P") == _canon("에스앤피") == _canon("에스 앤 피")
