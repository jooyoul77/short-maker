"""#134 게이트 싱크: 문장 앞 무음 보정 + timing-only 컷 재합성 차단 (네트워크·GPU 불필요)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_gateway.quality_gate import audit_cuts, plan_fixes  # noqa: E402
from studio.pipeline.audio_kit import SR, write_wav  # noqa: E402


def _tone(sec: float) -> np.ndarray:
    t = np.arange(round(sec * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)


def _run(media, sub_start: float):
    stats: list[dict] = []
    errors = audit_cuts("테스트", [{"word": "테스트", "start": 0.0, "end": 2.4}],
                        [{"start": sub_start, "end": 2.4, "text": "테스트"}], stats, media=media)
    return [r["type"] for c in errors for r in c["reasons"]], stats[0]


def test_leading_silence_is_trimmed(tmp_path):
    wav = write_wav(tmp_path / "gap.wav", np.concatenate([np.zeros(round(1.2 * SR), np.float32), _tone(1.2)]))
    types, st = _run(str(wav), 1.2)
    assert "timing" not in types
    assert abs(st["voice_start"] - 1.2) <= 0.05 and st["voice_start_raw"] == 0.0


def test_real_offset_still_fails(tmp_path):
    wav = write_wav(tmp_path / "tone.wav", _tone(2.4))
    types, st = _run(str(wav), 1.5)
    assert "timing" in types and "voice_start_raw" not in st


def test_timing_only_cut_is_not_resynthesized():
    stt = {"error_cuts": [{"index": 0, "reasons": [{"type": "timing"}]}]}
    assert plan_fixes("테스트", stt, 1) == []


def test_unreadable_media_keeps_old_behaviour():
    assert _run("x", 1.2)[0] == _run(None, 1.2)[0] == ["timing"]


def _run_words(media, words, sub_start, sub_end):
    stats: list[dict] = []
    errors = audit_cuts("테스트", words, [{"start": sub_start, "end": sub_end, "text": "테스트"}], stats, media=media)
    return [r["type"] for c in errors for r in c["reasons"]], stats[0]


def test_absorbed_gap_after_prev_tail_is_recovered(tmp_path):
    """#152 93번 재현: 앞 문장 끝소리 0.5s + 무음 1.0s + 말 1.5s, 첫 단어가 무음을 흡수."""
    wav = write_wav(tmp_path / "absorb.wav", np.concatenate(
        [_tone(0.5), np.zeros(round(1.0 * SR), np.float32), _tone(1.5)]))
    types, st = _run_words(str(wav), [{"word": "테스트", "start": 0.0, "end": 2.6}], 1.5, 2.6)
    assert "timing" not in types
    assert abs(st["voice_start"] - 1.5) <= 0.05 and st["voice_start_raw"] == 0.0 and "onset_adjust" in st


def test_truly_late_subtitle_still_fails(tmp_path):
    wav = write_wav(tmp_path / "late.wav", np.concatenate([_tone(0.5), np.zeros(round(2.0 * SR), np.float32)]))
    types, st = _run_words(str(wav), [{"word": "테스트", "start": 0.0, "end": 1.2}], 2.0, 2.6)
    assert "timing" in types and "voice_start_raw" not in st


def test_low_prob_normal_cut_is_untouched(tmp_path):
    wav = write_wav(tmp_path / "ok.wav", _tone(2.4))
    types, st = _run_words(str(wav), [{"word": "테스트", "start": 0.0, "end": 2.4, "prob": 0.1}], 0.0, 2.4)
    assert "timing" not in types and "voice_start_raw" not in st
