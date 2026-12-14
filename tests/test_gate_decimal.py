"""#197 A: 소수 자릿수 잘림은 오탐이 아니고, 값이 다르면 계속 잡는다."""
import wave
from collections import Counter

from ai_gateway import quality_gate as qg
from studio.tools import voice_metrics as vm
from studio.tools import voice_plan as vp
from studio.tools import voice_precheck as pre

SCRIPT = "원달러 환율은 105.76원까지 내려갔습니다."


def words(text):
    return [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate(text.split())]


def said(num):
    return words(f"원달러 환율은 {num}원까지 내려갔습니다")


def types(errors):
    return [r["type"] for c in errors for r in c["reasons"]]


def test_numbers_match_prefix_rules():
    for a, b in ((105.76, 105.7), (105.76, 105), (1.12, 1.1), (5.0, 5), (0.633, 0.63), (3.75, 3.7)):
        assert vm.numbers_match(a, b) and vm.numbers_match(b, a), (a, b)


def test_numbers_match_rejects_other_digits():
    for a, b in ((105.76, 105.2), (1.12, 1.2), (97, 91), (105.76, 10), (0.5, 0.05)):
        assert not vm.numbers_match(a, b), (a, b)


def test_missing_values_exact_first_then_tolerant():
    assert vm.missing_values([105.76, 105], Counter({105: 1, 105.7: 1})) == []
    assert vm.missing_values([105.76], Counter({105.7: 1}), tol=False) == [105.76]


def test_missing_values_counts_once():
    assert len(vm.missing_values([105.76, 105.76], Counter({105.7: 1}))) == 1


def test_stt_tail_drop_is_not_number_misread():
    assert "number_misread" not in types(qg.audit_cuts(SCRIPT, said("105.7")))
    assert "number_misread" not in types(qg.audit_cuts("물가는 1.12배 올랐습니다.", words("물가는 1.1배 올랐습니다")))


def test_stt_whole_decimal_drop_is_not_number_misread():
    assert "number_misread" not in types(qg.audit_cuts(SCRIPT, said("105")))


def test_wrong_decimal_digit_still_fails():
    assert "number_misread" in types(qg.audit_cuts(SCRIPT, said("105.2")))


def test_subtitle_decimal_truncation_not_reported():
    for shown, expect in (("105.7", False), ("105", False), ("105.2", True)):
        subs = [{"start": 0.0, "end": 2.0, "text": f"원달러 환율은 {shown}원까지 내려갔습니다"}]
        assert ("number_subtitle" in types(qg.audit_cuts(SCRIPT, said("105.76"), subs))) is expect, shown


def _violations(heard):
    plan = vp.build_plan(SCRIPT, llm=False)["cuts"][0]
    return vm.critical_violations("105.76원", plan["spoken"], vm.canon(heard))


def test_decimal_critical_term_not_violated():
    assert _violations("백오 점 칠 원") == [] and _violations("105원") == []
    assert _violations("105.2원") and _violations("12배")


def test_integer_term_stays_strict():
    assert vm.critical_violations("97%", "구십칠 퍼센트", "91%")


def test_voice_precheck_decimal_cut_passes(tmp_path):
    raw = tmp_path / "v.wav"
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x20" * 32000)
    rep = pre.precheck_voice(raw, vp.build_plan(SCRIPT, llm=False), transcribe=lambda *a, **k: said("105.7"))
    cut = rep["cuts"][0]
    assert cut["cer"] < pre.CER_MAX and cut["missing_numbers"] == [] and cut["status"] == "pass"
    assert cut["rounded_numbers"] == ["105.76→105.7"]


def test_stats_carry_number_rounding():
    stats = []
    assert qg.audit_cuts(SCRIPT, said("105.7"), stats=stats) == []
    assert stats[0]["number_rounding"] == [{"want": 105.76, "heard": 105.7}]


def test_gate_reads_jjeom_as_decimal():
    assert qg.number_values("십구쩜사 퍼센트") == [19.4]
    assert qg.number_values("사쩜이오 퍼센트") == [4.25]
    assert qg.number_values("이쩜칠") == [2.7]
    assert qg.number_values("십구점사 퍼센트") == [19.4]      # STT 는 '점' 으로 적어도 같은 값
    assert "number_misread" not in types(qg.audit_cuts("한국은행이 기준금리를 4.25퍼센트로 올렸어요.",
                                                       words("한국은행이 기준금리를 사쩜이오 퍼센트로 올렸어요")))
