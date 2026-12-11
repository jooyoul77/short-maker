"""#197 B: 선검증이 통과시킨 컷을 게이트가 발음·숫자로 뒤집지 않는다."""
import wave

import pytest

from ai_gateway import quality_gate as qg
from studio.tools import voice_metrics as vm
from studio.tools import voice_plan as vp
from studio.tools import voice_precheck as pre

CASES = [("원달러 환율은 105.76원까지 내려갔습니다.", "원달러 환율은 105.7원까지 내려갔습니다"),
         ("6월 물가는 3.75퍼센트 올랐습니다.", "6월 물가는 3.7% 올랐습니다"),
         ("올해 매출은 97퍼센트 늘었습니다.", "올해 매출은 97% 늘었습니다")]


def words(text):
    return [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate(text.split())]


def both(tmp_path, script, heard):
    raw = tmp_path / "v.wav"
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x20" * 32000)
    rep = pre.precheck_voice(raw, vp.build_plan(script, llm=False), transcribe=lambda *a, **k: words(heard))
    types = [r["type"] for c in qg.audit_cuts(script, words(heard)) for r in c["reasons"]]
    return rep["cuts"][0], types


def test_gate_uses_same_cer_threshold():
    r = qg.audio_stt_audit("x.wav", CASES[0][0], transcribe=lambda _: words(CASES[0][1]), cohere_rescue=False)
    assert r["min_cut_threshold"] == vm.CUT_CER_MAX == pre.CER_MAX
    assert r["min_cut_cer"] <= vm.CUT_CER_MAX and r["min_cut_similarity"] is not None


@pytest.mark.parametrize("script,heard", CASES)
def test_precheck_pass_implies_gate_not_mispronounced(tmp_path, script, heard):
    cut, types = both(tmp_path, script, heard)
    assert cut["status"] == "pass" and "mispronounced" not in types


@pytest.mark.parametrize("script,heard", CASES)
def test_precheck_pass_implies_gate_not_number_misread(tmp_path, script, heard):
    cut, types = both(tmp_path, script, heard)
    assert cut["status"] == "pass" and "number_misread" not in types


def test_word_count_mismatch_is_unknown_not_fail(tmp_path):
    script, heard = "오늘 밤 비가 와요.", "오늘 밤 비가 와요 그리고 또 눈도 옴"
    stats = []
    assert qg.audit_cuts(script, words(heard), stats=stats) == []
    assert stats[0]["pronunciation"] == "unknown" and stats[0]["cer"] > vm.CUT_CER_MAX
    assert both(tmp_path, script, heard)[0]["status"] == "unknown"


def test_word_check_still_detects_mispronunciation():
    errors = qg.audit_cuts("스테인리스 냄비를 샀어요.", words("버팔로 냄비를 샀어요"))
    assert [r["type"] for c in errors for r in c["reasons"]] == ["mispronounced"]


def test_decimal_tolerance_shared_by_both(tmp_path):
    cut, types = both(tmp_path, CASES[0][0], "원달러 환율은 105.2원까지 내려갔습니다")
    assert cut["status"] == "fail" and "number_misread" in types
