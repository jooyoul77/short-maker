"""#305 게이트 싱크 끝쪽: STT 가 마지막 어절을 일찍 끊은 오탐과 진짜 늦은 자막을 가른다 (네트워크·GPU 불필요)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ai_gateway import quality_gate as qg  # noqa: E402
from studio.pipeline.audio_kit import SR, write_wav  # noqa: E402


def _tone(sec: float, amp: float = 0.3, freq: float = 440.0) -> np.ndarray:
    t = np.arange(round(sec * SR)) / SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _types(media, words, sub_start, sub_end, text="테스트"):
    stats: list[dict] = []
    errors = qg.audit_cuts("테스트", words, [{"start": sub_start, "end": sub_end, "text": text}], stats, media=media)
    return [r["type"] for c in errors for r in c["reasons"]]


def test_cut123_measured_values_are_stt_truncation(tmp_path, monkeypatch):
    """#303 롱폼 컷 123 실측 고정: 말 486.66 · 자막 488.69 · 실제 음성 487.9 (STT 절단)."""
    seen = {}

    def fake(media, v0, v1, s1, *a, **kw):
        seen.update(media=media, v0=v0, v1=v1, s1=s1)
        return True

    monkeypatch.setattr(qg, "_voice_continues_after", fake)
    types = _types(str(tmp_path / "cut123.mp4"), [{"word": "테스트", "start": 486.0, "end": 486.66}], 486.0, 488.69)
    assert "timing" not in types
    assert (seen["v1"], seen["s1"]) == (486.66, 488.69)


def test_voice_at_speech_level_after_word_end_passes(tmp_path):
    """말은 1.00s 에 끝났다고 STT 가 봤지만 3.05s 까지 같은 크기 소리가 이어지면 오탐으로 통과."""
    wav = write_wav(tmp_path / "continues.wav", _tone(3.0))
    assert "timing" not in _types(str(wav), [{"word": "테스트", "start": 0.0, "end": 1.0}], 0.0, 3.05)


def test_silent_tail_after_word_end_still_fails(tmp_path):
    wav = write_wav(tmp_path / "silent.wav", np.concatenate([_tone(1.0), np.zeros(round(2.1 * SR), np.float32)]))
    assert "timing" in _types(str(wav), [{"word": "테스트", "start": 0.0, "end": 1.0}], 0.0, 3.05)


def test_bgm_only_tail_is_not_a_voice(tmp_path):
    """완성 영상처럼 꼬리에 BGM 만 남은 경우(-30 dB)는 통과시키지 않는다 — 우회가 아니다."""
    quiet = _tone(2.1, amp=0.03, freq=220.0)
    wav = write_wav(tmp_path / "bgm.wav", np.concatenate([_tone(1.0), quiet]))
    assert "timing" in _types(str(wav), [{"word": "테스트", "start": 0.0, "end": 1.0}], 0.0, 3.05)


def test_unreadable_media_keeps_old_behaviour(tmp_path):
    words = [{"word": "테스트", "start": 0.0, "end": 1.0}]
    assert _types("x", words, 0.0, 3.05) == _types(None, words, 0.0, 3.05) == ["timing"]
