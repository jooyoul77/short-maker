import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from studio.tools.script_pronounce_guard import normalize_for_tts, verify_numbers_preserved, guard_script_lines


def test_table_cases_decimals():
    assert normalize_for_tts("4.00%") == "사 퍼센트"
    assert normalize_for_tts("4.25%") == "사점 이오 퍼센트"
    assert normalize_for_tts("3.4%") == "삼점 사 퍼센트"


def test_table_cases_integers_and_units():
    assert normalize_for_tts("10,000mAh") == "만 밀리암페어"
    assert normalize_for_tts("96,800건") == "구만 육천팔백 건"
    assert normalize_for_tts("1,234") == "천이백삼십사"
    assert normalize_for_tts("25℃") == "이십오 도"


def test_table_cases_native_units():
    assert normalize_for_tts("18명") == "열여덟 명"
    assert normalize_for_tts("3시간") == "세 시간"
    assert normalize_for_tts("2개") == "두 개"
    assert normalize_for_tts("20명") == "스무 명"


def test_table_cases_dict_words():
    assert normalize_for_tts("5G") == "파이브쥐"
    assert normalize_for_tts("USB") == "유에스비"
    assert normalize_for_tts("FOMC") == "에프오엠씨"


def test_mixed_sentence_normalization():
    res = normalize_for_tts("5G 속도로 2개 파일을 전송합니다.")
    assert "파이브쥐" in res
    assert "두 개" in res


def test_verify_numbers_preserved_matches():
    res1 = verify_numbers_preserved("4.00%", "사 퍼센트")
    assert res1["ok"] is True
    assert res1["expected_numbers"] == ["4"]
    assert res1["missing"] == []

    res2 = verify_numbers_preserved("10,000mAh", "만 밀리암페어")
    assert res2["ok"] is True

    res3 = verify_numbers_preserved("4.25%", "4.25퍼센트")
    assert res3["ok"] is True


def test_verify_numbers_preserved_missing():
    res = verify_numbers_preserved("18명", "열일곱 명")
    assert res["ok"] is False
    assert res["expected_numbers"] == ["18"]
    assert res["missing"] == ["18"]


def test_verify_no_numbers():
    res = verify_numbers_preserved("안녕하세요 반갑습니다.", "안녕하세요 반갑습니다.")
    assert res["ok"] is True
    assert res["expected_numbers"] == []
    assert res["missing"] == []


def test_guard_script_lines_behavior():
    lines = ["4.00%", "18명 참석", "오류 없음"]
    guards = guard_script_lines(lines)
    assert len(guards) == 3
    assert guards[0]["ok"] is True
    assert guards[0]["spoken"] == "사 퍼센트"
    assert guards[1]["ok"] is True
    assert guards[1]["spoken"] == "열여덟 명 참석"
    assert guards[2]["ok"] is True


def test_native_100_fallback_and_boundary():
    assert normalize_for_tts("100명") == "백 명"
    assert normalize_for_tts("45명") == "마흔다섯 명"
    v = verify_numbers_preserved("45명", "마흔다섯 명")
    assert v["ok"] is True
