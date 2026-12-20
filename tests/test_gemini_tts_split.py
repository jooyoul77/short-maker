"""작업 지시서 #148 — Gemini TTS 프롬프트(지시문 낭독 차단)와 ASR 기반 씬 분할 (네트워크·GPU 없이)."""
from __future__ import annotations

import math
import re
import struct

import pytest

from studio.pipeline import gemini_tts as g

SR = g.SAMPLE_RATE
MODELS = ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts", "gemini-3.8-flash-lite-tts"]
BANNED = ["말해 주세요", "톤으로", "친절", ":\n"]


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("style", [None, "", "밝고 친절하게", g.DEFAULT_STYLE,
                                   "친구에게 꿀템을 추천하듯 천천히 말해 주세요", "Please whisper in Korean"])
def test_build_prompt_has_no_instruction(model, style):
    p = g.build_prompt("먹다 남은 과자봉지", style, model)
    assert p.startswith("[") and p.endswith("먹다 남은 과자봉지")
    head = p[: p.index("]") + 1]
    assert not re.search(r"[가-힣]", head)                      # 태그에는 한국어가 없다
    assert not any(b in p for b in BANNED)
    assert not style or style not in p                          # 지시문 문장은 프롬프트에 안 들어간다


def test_odd_style_falls_back_to_default_tag():
    info: dict = {}
    p = g.build_prompt("대본", "친구에게 꿀템을 추천하듯 말해 주세요", "gemini-2.5-flash-preview-tts", info=info)
    assert p == f"{g.DEFAULT_TAG} 대본" and info["style_dropped"] is True
    info = {}
    g.build_prompt("대본", "", "gemini-3.8-flash-tts", info=info)
    assert info["style_dropped"] is False
    assert g.build_prompt("대본", "차분하고 정중하게") == f"{g.CALM_TAG} 대본"
    assert g.build_prompt("대본", "따뜻하게") == f"{g.WARM_TAG} 대본"


# ---------------------------------------------------------------- 합성 음성
def tone(sec, amp=9000, hz=200):
    n = int(SR * sec)
    return struct.pack(f"<{n}h", *[int(amp * math.sin(2 * math.pi * hz * i / SR)) for i in range(n)])


def quiet(sec):
    return b"\x00\x00" * int(SR * sec)


def make_words(spans):
    """spans=[(단어, 시작, 끝)] -> words dict 목록."""
    return [{"w": w, "start": s, "end": e} for w, s, e in spans]


def three_scene_audio(gap=0.25):
    """씬1 1.0초(단어 2) · 쉼 · 씬2 1.0초 · 쉼 · 씬3 1.0초. (pcm, texts, words, 경계 정답)"""
    texts = ["하늘 바다", "사과 포도", "가방 신발"]
    pcm, words, t, bounds = b"", [], 0.0, []
    for i, tx in enumerate(texts):
        a, b = tx.split()
        words += make_words([(a, t, t + 0.45), (b, t + 0.5, t + 1.0)])
        pcm += tone(1.0)
        t += 1.0
        if i < 2:
            bounds.append(t + gap / 2)
            pcm += quiet(gap)
            t += gap
    return pcm, texts, words, bounds


def test_split_by_words_cuts_in_gap_middle():
    pcm, texts, words, want = three_scene_audio(0.25)
    parts, info = g.split_by_words(pcm, texts, words)
    assert info["source"] == "asr" and info["preamble_sec"] == 0.0 and info["fallback_bounds"] == []
    assert len(parts) == 3 and sum(len(p) for p in parts) == len(pcm)
    for got, exp in zip(info["bounds"][1:-1], want):
        assert abs(got - exp) <= 0.02


def test_split_by_words_removes_preamble():
    pcm, texts, words, _ = three_scene_audio(0.25)
    pre = 2.2
    pcm2 = tone(pre, hz=330) + quiet(0.1) + pcm
    shift = pre + 0.1
    words2 = make_words([("밝고", 0.0, 0.5), ("친절하게", 0.6, 1.4)]) + [
        {"w": w["w"], "start": w["start"] + shift, "end": w["end"] + shift} for w in words]
    parts, info = g.split_by_words(pcm2, texts, words2)
    assert info["source"] == "asr" and info["preamble_sec"] == pytest.approx(pre + 0.05, abs=0.03)   # 지시문 뒤 쉼(2.2~2.3초) 안
    assert info["bounds"][0] == pytest.approx(info["preamble_sec"], abs=0.01)
    assert sum(len(p) for p in parts) == len(pcm2) - int(round(info["preamble_sec"] * SR)) * 2
    assert len(parts[0]) / 2 / SR == pytest.approx(pre + 0.1 + 1.0 + 0.125 - info["preamble_sec"], abs=0.03)   # 첫 조각은 지시문 뒤에서 시작


def test_split_by_words_low_mapping_falls_back_to_energy():
    pcm, texts, words, _ = three_scene_audio(0.3)
    junk = make_words([("가나다", 0.0, 0.4), ("라마바", 0.5, 0.9), ("사아자", 1.0, 1.5), ("차카타", 1.6, 2.0),
                       ("가방", 2.6, 3.0)])
    parts, info = g.split_by_words(pcm, texts, junk)         # 6토큰 중 1개(17%)만 매핑
    assert info["source"] == "energy" and len(parts) == 3 and "매핑률" in info["why"]
    parts, info = g.split_by_words(pcm, texts, [])
    assert info["source"] == "energy" and len(parts) == 3


def test_split_by_words_missing_scene_uses_energy_for_that_bound():
    pcm, texts, words, want = three_scene_audio(0.3)
    words = [w for w in words if w["w"] not in ("사과", "포도")]      # 씬2 단어를 못 들음 (4/6=67% 매핑)
    parts, info = g.split_by_words(pcm, texts, words)
    assert info["source"] == "asr" and info["fallback_bounds"] == [0, 1] and len(parts) == 3
    assert sum(len(p) for p in parts) == len(pcm)


def test_split_pcm_regression_even_speech():
    texts = ["가나다라마바", "사아자차카타", "파하가나다라"]
    pcm = tone(1.0) + quiet(0.3) + tone(1.0) + quiet(0.3) + tone(1.0)
    parts = g.split_pcm(pcm, texts)
    assert len(parts) == 3 and sum(len(p) for p in parts) == len(pcm)
    b1 = len(parts[0]) / 2 / SR
    b2 = (len(parts[0]) + len(parts[1])) / 2 / SR
    assert abs(b1 - 1.15) <= 0.2 and abs(b2 - 2.45) <= 0.2


def test_synth_script_filters_empty_and_reports(monkeypatch):
    pcm, texts, words, _ = three_scene_audio(0.25)
    seen = {}

    def fake_synth(full, out, voice=None, style=None, tries=2, model_list=None, info=None):
        seen["full"] = full
        g.write_pcm(out, pcm)
        info.update(model="m", prompt_mode="tag", prompt_head="[x]", chars=10, audio_sec=3.5, style_dropped=False)
        return "m"

    monkeypatch.setattr(g, "synth", fake_synth)
    parts, used, info = g.synth_script(["하늘 바다", "", "사과 포도", "가방 신발"], asr=lambda p: words)
    assert seen["full"] == "하늘 바다\n사과 포도\n가방 신발" and used == "m"
    assert info["kept"] == [0, 2, 3] and len(parts) == 3 and info["source"] == "asr"
    parts, used, info = g.synth_script(texts, asr=lambda p: None)                 # ASR 없음 -> 에너지
    assert info["source"] == "energy" and len(parts) == 3
    with pytest.raises(g.GeminiTTSError):
        g.synth_script(["", "  "])


def test_unmapped_number_tail_stays_in_its_scene():
    """2026-12-20 nasdaq: '일쩜이삼퍼센트 올랐습니다' 가 ASR '1 .23 %' 로 매핑 실패 → 다음 컷 머리로 흘렀다."""
    texts = ["하늘 바다 일쩜이삼퍼센트", "사과 포도 가방"]
    spans = [("하늘", 0.0, 0.4), ("바다", 0.4, 0.8), ("1", 0.9, 1.4), (".23", 1.4, 1.9), ("%", 1.9, 2.3),
             ("사과", 2.9, 3.3), ("포도", 3.3, 3.7), ("가방", 3.7, 4.1)]
    pcm = tone(2.3) + quiet(0.6) + tone(1.8)
    parts, info = g.split_by_words(pcm, texts, make_words(spans))
    cut = len(parts[0]) / 2 / SR
    assert 2.25 <= cut <= 2.95, cut


def test_merge_numeric_words_makes_asr_digits_match_hangul_script():
    ws = make_words([("1", 0.0, 0.3), (".46%,", 0.3, 0.9), ("다우존스는", 1.0, 1.5), ("24", 2.0, 2.3), (",888", 2.3, 2.8),
                     (".18에", 2.8, 3.2), ("마감", 3.3, 3.6)])
    out = g.merge_numeric_words(ws)
    assert [w["w"] for w in out] == ["일쩜사육퍼센트,", "다우존스는", "이만사천팔백팔십팔쩜일팔에", "마감"] or \
        [w["w"] for w in out][0].startswith("일쩜사육")
    assert out[0]["start"] == 0.0 and out[0]["end"] == 0.9


def test_number_heavy_script_maps_and_keeps_number_with_its_scene():
    texts = ["다우존스는 일쩜이삼퍼센트 올랐습니다", "주도주는 앤트로픽입니다"]
    spans = [("다우존스는", 0.0, 0.8), ("1", 0.9, 1.2), (".23", 1.2, 1.6), ("%", 1.6, 1.9), ("올랐습니다.", 1.9, 2.6),
             ("주도주는", 3.2, 3.8), ("앤트로픽입니다.", 3.8, 4.6)]
    pcm = tone(2.6) + quiet(0.6) + tone(1.4)
    parts, info = g.split_by_words(pcm, texts, make_words(spans))
    assert info["source"] == "asr" and info["mapped"] == "5/5"
    assert 2.55 <= len(parts[0]) / 2 / SR <= 3.2
