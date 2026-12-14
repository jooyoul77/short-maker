"""#296 STT 환각 의심 분류 — 가짜 전사 결과만, 네트워크·GPU 0회."""
import json

from ai_gateway import stt_suspects as ss
from ai_gateway.quality_gate import _canon, audio_stt_audit
from studio import phonetic_normalizer as pn
from studio.pipeline.number_ko import apply_pronunciation


def cut(n, tts, stt, types=("mispronounced",)):
    return {"cut": n, "index": n - 1, "tts": tts, "stt": stt, "reasons": [{"type": t, "detail": ""} for t in types]}


def test_phonetic_spoken_fix_makes_gate_text_consistent(tmp_path):
    """빚으로: 모듈 B 를 거친 대본(비즈로)은 STT 가 비즈로/빚으로/비대로 어느 쪽으로 적어도 같은 표준형이 된다."""
    spoken = pn.to_spoken("빚으로 산 집", mode="full")
    assert spoken == "비즈로 산 집"
    for heard in ("비즈로 산 집", "빚으로 산 집", "비대로 산 집"):
        h = apply_pronunciation(apply_pronunciation(heard, "stt_equiv"), "stt_equiv")
        assert _canon(spoken) == _canon(h)


def test_allophone_reclassified_when_only_mispronounced():
    kept, s = ss.classify([cut(72, "빚으로 산 집", "비대로 산 집")], total_cuts=200)
    assert kept == [] and s["reclassified"] == [72] and s["allophone"] == 1


def test_number_reason_blocks_reclassify():
    c = cut(5, "빚으로 산 집", "비대로 산 집", types=("mispronounced", "number_misread"))
    kept, s = ss.classify([c], total_cuts=200)
    assert kept == [c] and s["reclassified"] == [] and s["allophone"] == 0


def test_real_mismatch_not_reclassified():
    kept, s = ss.classify([cut(3, "금리가 올랐어요", "날씨가 좋았어요")], total_cuts=200)
    assert len(kept) == 1 and s["reclassified"] == []


def test_repeat_loop_recorded_only(tmp_path):
    c = cut(9, "금리가 올랐어요", "금리가 금리가 금리가 올랐어요", types=("number_misread",))
    out = tmp_path / "stt_suspects.jsonl"
    kept, s = ss.classify([c, cut(10, "다음 줄", "구독과 좋아요 다음 줄", types=("timing",))], total_cuts=200, out_path=out)
    assert len(kept) == 2 and s["repeat"] == 2 and s["reclassified"] == []
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert {r["kind"] for r in rows} == {"repeat_loop"} and rows[0]["cut"] == 9


def test_over_limit_reclassifies_none():
    cuts = [cut(i, "빚으로 산 집", "비대로 산 집") for i in range(1, 6)]
    kept, s = ss.classify(cuts, total_cuts=400)                    # 상한 min(3, 8)=3 < 5
    assert len(kept) == 5 and s["reclassified"] == [] and s["suspects_over_limit"] is True and s["limit"] == 3


def test_limit_is_two_percent_for_small_videos():
    kept, s = ss.classify([cut(1, "빚으로 산 집", "비대로 산 집")], total_cuts=40)      # 2% = 0
    assert len(kept) == 1 and s["limit"] == 0 and s["suspects_over_limit"] is True


def test_boundary_shift_recorded_only():
    kept, s = ss.classify([cut(2, "가나다", "라마바", types=("timing",))], total_cuts=100,
                          boundaries={2: 10.0}, first_heard={2: 10.7})
    assert s["shift"] == 1 and len(kept) == 1


def test_audit_adds_suspects_key_and_keeps_existing(tmp_path):
    script = "금리가 올랐어요. 시장이 놀랐어요. 환율이 내렸어요."
    words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate(script.replace(".", "").split())]
    r = audio_stt_audit("x.wav", script, transcribe=lambda v: words, cohere_rescue=False, suspects_out=tmp_path / "s.jsonl",
                        display_script=script)
    assert "suspects" in r and r["suspects"]["reclassified"] == [] and "failed_cuts" in r and "min_cut_threshold" in r
    assert r["display_script_given"] is True
