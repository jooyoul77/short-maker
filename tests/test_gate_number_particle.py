"""#145 게이트 '숫자+조사' 표준화 회귀 (네트워크·GPU·모델 없이)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ai_gateway.quality_gate as qg  # noqa: E402
from studio.pipeline.number_ko import normalize_tts_text  # noqa: E402

SCRIPT = "알에스아이가 삼십보다 낮을 때, 볼린저밴드 하단에 다시 들어온 뒤에 나눠서 대응합니다."
HEARD = "알에스아이가 30보다 낮을 때 볼린저밴드 하단에 다시 들어온 뒤에 나눠서 대응합니다."


def _audit(heard: str):
    stats: list[dict] = []
    errs = qg.audit_cuts(SCRIPT, [{"word": w} for w in heard.split()], None, stats)
    return errs, stats


def test_number_with_particle_is_canonical():
    both = {"보다": "30보다", "이하일": "30이하일", "이상": "30이상", "부터": "30부터",
            "까지": "30까지", "이나": "30이나", "은": "30은", "으로": "30으로"}
    for tail, want in both.items():
        assert qg._canon("삼십" + tail) == qg._canon("30" + tail) == want, tail
    for tail in ("을", "를", "에", "의", "도", "가"):
        assert qg._canon("삼십" + tail) == "30" + tail, tail
    assert qg._canon("삼십만") == "300000"
    assert qg._canon("백오십만") == "1500000"
    assert qg.number_values("삼십보다", 0) == [30.0]
    assert qg.number_values("30보다", 0) == [30.0]


def test_existing_values_unchanged():
    canon = {"삼십": "30", "삼십만": "300000", "삼십만원": "300000원", "오십 명": "50명",
             "이십일": "21", "삼십이": "32", "1,234원": "1234원", "30%": "30프로"}
    for text, want in canon.items():
        assert qg._canon(text) == want, text
    assert qg.number_values("사천이백삼십사만 원") == qg.number_values("4,234만 원") == [42340000.0]
    assert qg.number_values("육십사만 구천 대") == qg.number_values("64만 9천 대") == [649000.0]
    assert qg.number_values("이십일 점 육 퍼센트") == qg.number_values("-21.6%") == [21.6]
    assert qg.number_values("이 사업은 일본 삼성") == []
    assert len(qg.number_spans(normalize_tts_text("정가 36,900원이 지금 23,800원이에요."))) == 2


def test_dates_and_plain_words_are_not_swallowed():
    """조사 경계가 날짜의 '일'을 수사로 먹거나 낱말을 숫자로 만들면 안 된다."""
    values = {"30일까지": [30.0], "8일에서": [8.0], "20일을": [20.0], "삼십일까지": [30.0],
              "9일이에요": [9.0], "30이에요": [30.0], "삼점칠오에서": [3.75]}
    for text, want in values.items():
        assert qg.number_values(text, 0) == want, text
    for word in ("사이에", "구조가", "조사를", "이사를", "오이를", "만이에요"):
        assert qg.number_values(word, 0) == [], word


def test_cut_audit_no_false_positive():
    errs, stats = _audit(HEARD)
    assert errs == [], errs
    assert stats[0]["similarity"] == 1.0
    assert stats[0]["number_match"] == 1.0


def test_cut_audit_still_detects_mispronunciation():
    errs, _ = _audit("알에스아이가 삼십보다 낮을 때 볼린저밴드 하단에 다시 들어온 뒤에 그냥 넘어갑니다.")
    assert any(r["type"] == "mispronounced" for e in errs for r in e["reasons"]), errs


def test_cut_audit_wrong_particle_is_number_misread():
    """조사가 틀리면 숫자가 안 들린 것으로 처리된다."""
    errs, _ = _audit(HEARD.replace("30보다", "삼십보고"))
    misread = [r for e in errs for r in e["reasons"] if r["type"] == "number_misread"]
    assert misread and misread[0]["numbers"] == ["30"], errs


def test_arabic_day_il_not_misparsed():
    """아라비아 숫자 뒤 '일'(23일·27일·12일)은 수사 '일'(1)로 오파싱되지 않는다."""
    for text, want in {"23일": [23.0], "27일에": [27.0], "12일까지": [12.0]}.items():
        assert qg.number_values(text, 0) == want, text
    assert qg.number_values("이십일 점 육 퍼센트") == [21.6]
    assert qg.number_values("-3.21%") == [3.21] or qg.number_values("-3.21%") == [-3.21]
