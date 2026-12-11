"""#206: VoiceDesign 후보 3종 + 정규화 경제 3컷 STT 게이트 랩. TTS·faster-whisper·네트워크 없이 돈다."""
import json
import re

from studio.tools import voice_design_lab as lab


def test_three_candidates_fixed_seeds_and_prompt():
    assert [s for _n, s in lab.CANDIDATES] == [101, 202, 303]
    assert lab.MODEL_ID == "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
    assert lab.MODEL_LICENSE == "apache-2.0"
    assert lab.PROMPT_EN.startswith("A Korean woman in her late 20s, news anchor")
    assert "no long pauses" in lab.PROMPT_EN and "not breathy" in lab.PROMPT_EN
    low = lab.PROMPT_EN.lower()
    assert not any(w in low for w in ("서연", "seoyeon", "조수빈", "김주하", "한민용"))


def test_test_line_matches_instruction_doc():
    assert lab.TEST_LINE == "경제 소식입니다. 오전 국내 주요 지수는 안정적인 흐름으로 거래를 시작했습니다."


def test_jobs_json_has_seed_and_instruct(tmp_path):
    items = lab.candidate_items(tmp_path, check_seed=True)
    assert len(items) == 4 and items[-1]["seed"] == 101 and items[-1]["repeat_of"] == "candidate_1_seed101"
    jobs = json.loads(lab.write_jobs(tmp_path, items).read_text(encoding="utf-8"))
    assert jobs["instruct"] == lab.PROMPT_EN and jobs["language"] == "Korean"
    assert len(jobs["items"]) == 4 and all("seed" in i and "name" not in i for i in jobs["items"])
    assert labs(jobs) == {"candidate_1_seed101", "candidate_2_seed202", "candidate_3_seed303", "seed101_repeat"}


def labs(jobs):
    return {i["out"].rsplit("/", 1)[-1].replace(".wav", "") for i in jobs["items"]}


def test_cuts_are_colloquial_without_digits():
    assert [c["id"] for c in lab.STT_CUTS] == ["cut1", "cut2", "cut3"]
    assert all(not re.search(r"\d", c["spoken"]) for c in lab.STT_CUTS)
    sp = " ".join(c["spoken"] for c in lab.STT_CUTS)
    assert "사 퍼센트" in sp and "금융위원회" in sp and "에스 앤 피" in sp and "원 달러" in sp
    assert "4.00~4.25%" in lab.STT_CUTS[0]["orig"] and "금융위" in lab.STT_CUTS[2]["orig"] and "S&P" in lab.STT_CUTS[1]["orig"]


def test_judge_passes_identical_and_fails_wrong_number():
    cut = lab.STT_CUTS[0]
    good = lab.judge(cut, cut["spoken"])
    assert good["pass"] is True and good["cer"] == 0.0 and not good["number_violations"]
    bad = lab.judge(cut, cut["spoken"].replace("연 사 퍼센트", "연 오 퍼센트"))
    assert bad["pass"] is False and bad["number_violations"]
    assert lab.judge(cut, "")["pass"] is False


def test_judge_accepts_digit_forms_and_catches_dropped_digit():
    cut = lab.STT_CUTS[0]
    digit = "기준금리는 연 4퍼센트에서 4.25퍼센트로, 0.25퍼센트포인트 인상입니다."
    assert lab.judge(cut, digit)["pass"] is True          # canon 이 한글 수사와 숫자를 같게 본다
    dropped = "기준금리는 연 사 퍼센트에서 사 점 이 퍼센트로, 영 점 이오 퍼센트포인트 인상입니다."
    g = lab.judge(cut, dropped)
    assert g["strict_number_missing"], g                # 자릿수가 빠진 숫자는 별도 열에서 잡는다
    assert g["pass"] is False


def test_strict_number_check_and_cut_cer():
    cut = lab.STT_CUTS[1]
    assert lab.strict_number_check(cut["spoken"], cut["spoken"]) == []
    assert lab.strict_number_check(cut["spoken"], cut["spoken"].replace("영 점 영일", "영 점 일"))
    assert lab.cut_cer(cut["spoken"], cut["spoken"]) == 0.0
    assert 0 < lab.cut_cer(cut["spoken"], cut["spoken"].replace("나스닥은", "나스닥")) < 1


def test_report_markdown_has_table_rows(tmp_path):
    cut = lab.STT_CUTS[0]
    gate = lab.judge(cut, cut["spoken"])
    rep = {"generated_at": "2026-12-11 23:59", "prompt": lab.PROMPT_EN, "sampling": lab.SAMPLING,
           "stt_model": "large-v3", "cuts": [dict(c) for c in lab.STT_CUTS],
           "rule_chain": {c["id"]: "규칙" for c in lab.STT_CUTS},
           "results": [{"cut": "cut1", "label": cut["label"], "candidate": "candidate_1_seed101", "seed": 101,
                        "heard": cut["spoken"], "gate": gate, "wav": str(tmp_path / "a.wav"),
                        "metrics": {"seconds": 6.2}}],
           "summary": {"candidate_1_seed101": {"cuts": 1, "passed": 1, "mean_cer": 0.0, "stt_ok": 1}}}
    md = lab.stt_report_md(rep)
    assert "## 4) STT 결과" in md and md.count("| cut1 |") == 1
    assert "**통과**" in md and "| 1(101) |" in md
    assert "0.18" in md and "normalize_and_lock" in md


def test_seoyeon_memo_reads_measured_values():
    memo = lab.seoyeon_memo()
    assert memo["applied"]["gap_sec"] == 0.34 and memo["applied"]["rate"] == 1.16
    assert "790" in memo["note"] and "750" in memo["note"]   # 지시서 750ms vs 실측 790ms 를 둘 다 남긴다
