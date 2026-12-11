"""#207: 후보 2(seed202) 톤 강화 A/B/C 랩. TTS·faster-whisper·네트워크 없이 돈다."""
import json
import re
from pathlib import Path

from studio.tools import anchor_tone_v2_lab as lab

PROMPT_A = ("A Korean woman in her late 20s, professional news anchor, mid-low timbre, steady and authoritative, "
            "calm and trustworthy, clear pronunciation, moderate measured pace, falling sentence endings, "
            "short pause after each sentence, not breathy, not sleepy, no drawn-out vowels")
PROMPT_B = ("A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, "
            "clear pronunciation, slightly slower than conversational speed, deliberate short pauses before key "
            "words and after each sentence, falling sentence endings, not breathy, not sleepy")
PROMPT_C = ("A Korean woman in her late 20s, professional news anchor, mid-low timbre, calm and trustworthy, "
            "crisp consonants, precise enunciation, clear pronunciation of numbers and proper nouns, "
            "moderate measured pace, falling sentence endings, not breathy, not sleepy")


def test_prompts_are_instruction_doc_verbatim():
    assert [v["prompt"] for v in lab.VARIANTS] == [PROMPT_A, PROMPT_B, PROMPT_C]


def test_fixed_seed_and_filenames():
    assert [v["seed"] for v in lab.VARIANTS] == [202, 202, 202]          # seed202 고정
    assert [v["name"] for v in lab.VARIANTS] == ["candidate_3_seed202_pitch", "candidate_4_seed202_pause",
                                                 "candidate_5_seed202_clear"]
    assert [v["key"] for v in lab.VARIANTS] == ["A", "B", "C"]
    assert lab.BASELINE_NAME == "candidate_2_seed202" and lab.BASELINE_SEED == 202


def test_one_variable_only_and_no_real_names():
    assert len({v["changed"] for v in lab.VARIANTS}) == 3
    for v in lab.VARIANTS:
        low = v["prompt"].lower()
        assert not any(w in low for w in ("서연", "seoyeon", "조수빈", "김주하", "한민용"))
        assert v["prompt"].startswith("A Korean woman in her late 20s, professional news anchor")


def test_test_line_and_number_line_are_the_instruction_wording():
    assert lab.TEST_LINE == "경제 소식입니다. 오전 국내 주요지수는 안정적인 흐름으로 거래를 시작했습니다."
    assert lab.NUMBER_LINE["spoken"] == "금리는 사 퍼센트로 동결됐습니다."
    assert not re.search(r"\d", lab.NUMBER_LINE["spoken"])               # 정규화된 구어체(숫자 없음)


def test_jobs_carry_per_item_instruct(tmp_path):
    items = lab.candidate_items(tmp_path, check_seed=True)
    jobs = json.loads(lab.write_jobs(tmp_path, items).read_text(encoding="utf-8"))
    by_name = {Path(i["out"]).stem: i for i in jobs["items"]}
    assert by_name["candidate_3_seed202_pitch"]["instruct"] == PROMPT_A
    assert by_name["candidate_4_seed202_pause"]["instruct"] == PROMPT_B
    assert by_name["candidate_5_seed202_clear"]["instruct"] == PROMPT_C
    assert by_name[lab.CONTROL_NAME]["instruct"] == lab.BASELINE_PROMPT  # 대조군은 #206 프롬프트 그대로
    assert by_name["seedrepeat_candidate_3_seed202_pitch"]["seed"] == 202
    assert jobs["sampling"] == lab.SAMPLING                              # 샘플링은 #206 과 같다
    assert all(i["text"] == lab.TEST_LINE for i in jobs["items"])        # 문장도 같다


def test_number_line_passes_gate_and_catches_wrong_number():
    cut = {"orig": lab.NUMBER_LINE["orig"], "spoken": lab.NUMBER_LINE["spoken"]}
    assert lab.vd.judge(cut, "금리는 사 퍼센트로 동결됐습니다.")["pass"] is True
    assert lab.vd.judge(cut, "금리는 4%로 동결됐습니다.")["pass"] is True      # canon 이 숫자 표기를 통일
    bad = lab.vd.judge(cut, "금리는 오 퍼센트로 동결됐습니다.")
    assert bad["pass"] is False and bad["number_violations"]
    assert lab.vd.judge(cut, "")["pass"] is False


def test_rubric_scores_target_voice_higher():
    good = {"f0": {"median": 224.0, "iqr": 40.0}, "sentence_end_pause_ms": 780.0,
            "pace": {"syllables_per_min": 320.0, "pause_after_first_sentence_ms": 320.0},
            "end_fall": {"f0_drop_hz": 28.0}}
    bad = {"f0": {"median": 275.0, "iqr": 100.0}, "sentence_end_pause_ms": 1300.0,
           "pace": {"syllables_per_min": 250.0, "pause_after_first_sentence_ms": 0.0},
           "end_fall": {"f0_drop_hz": 2.0}}
    s_good, s_bad = lab.anchor_score(good, lab.target_tone(), 0.0), lab.anchor_score(bad, lab.target_tone(), 0.3)
    assert s_good["total"] > s_bad["total"] and s_good["max"] == 25 and len(s_good["items"]) == 5
    assert s_good["items"]["3_문장_끝_내리막"]["score"] > s_bad["items"]["3_문장_끝_내리막"]["score"]


def test_weak_effect_rule_needs_a_control():
    assert lab._effect_is_weak({v["name"]: {} for v in lab.VARIANTS}, {}) == (False, [])   # 대조군 없으면 판단 안 함
    same = {"f0": {"median": 231.9}, "sentence_end_pause_ms": 300.0, "pace": {"syllables_per_min": 332.0}}
    shifted = {"f0": {"median": 232.5}, "sentence_end_pause_ms": 320.0, "pace": {"syllables_per_min": 335.0}}
    assert lab._effect_is_weak({v["name"]: shifted for v in lab.VARIANTS}, same)[0] is True
    moved = {"f0": {"median": 245.0}, "sentence_end_pause_ms": 520.0, "pace": {"syllables_per_min": 300.0}}
    assert lab._effect_is_weak({v["name"]: moved for v in lab.VARIANTS}, same)[0] is False


def test_baseline_never_substituted():
    b = lab.find_baseline()
    if not b["ok"]:                                     # 없으면 '없음'이 결과여야 한다(다른 파일로 대체 금지)
        assert "error" in b and not b.get("path")
    else:
        assert Path(b["path"]).name == "candidate_2_seed202.wav"


def test_report_has_cause_on_top_and_needs_no_real_audio(tmp_path):
    base = {"f0": {"median": 231.9, "range": 192.5, "iqr": 70.1}, "sentence_end_pause_ms": 300.0,
            "pace": {"syllables_per_min": 332.4, "pause_after_first_sentence_ms": 312.0},
            "end_fall": {"f0_drop_hz": 26.3}}
    cause = lab.cause_lines(base, lab.target_tone())
    assert len(cause) >= 2 and "Hz" in cause[0] and "쉼" in cause[1]
    md = lab.report_md({"generated_at": "2026-12-12 00:40", "baseline": {"ok": False, "error": "없음"},
                        "variants": lab._variants(), "rows": {}, "prompt_effect": {}})
    assert "## 1) 결론" in md and "locked:false" in md and "## 4) 비교표" in md
    assert md.index("## 1) 결론") < md.index("## 2) 기준점") < md.index("## 4) 비교표")
