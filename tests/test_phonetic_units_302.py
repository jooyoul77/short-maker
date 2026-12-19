"""#302 숫자 읽기·단위 띄어 읽기(space_units) — 네트워크·GPU·TTS 0회."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SRC = "100엔이 816원, 2007년 이후 19년 만에 최저죠."
EXPECT = "백 엔, 이 팔백십육 원, 이천칠년 이후 십구년 만에 최저죠."


def test_tts_text_spaces_units():
    from stats_longform.common import tts_text
    out = tts_text(SRC, natural=True)
    assert out == EXPECT
    assert "백엔이" not in out


def test_verify_ok():
    from stats_longform.common import tts_text
    from studio import phonetic_normalizer as pn
    assert pn.verify(SRC, tts_text(SRC, natural=True))["ok"] is True


def test_space_units_idempotent():
    from studio.pipeline.number_ko import space_units
    assert space_units("백엔이") == "백 엔이"
    assert space_units(space_units("백엔이")) == "백 엔이"
    assert space_units("엔화는 반대예요") == "엔화는 반대예요"
