import sys, pathlib
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from studio.tools.script_pronounce_guard import (guard_cut, guard_script_lines, normalize_for_tts,
                                                read_clock_hours, verify_dates_preserved,
                                                verify_numbers_preserved)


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


# ---------------------------------------------------------------- 작업 지시서 #184
def test_184_latin_boundary():
    assert normalize_for_tts("5GB") == "오 기가바이트"
    assert normalize_for_tts("5GB 저장") == "오 기가바이트 저장"
    assert normalize_for_tts("5G") == "파이브쥐"


def test_184_longest_unit_first():
    assert normalize_for_tts("3개월") == "삼 개월"
    assert normalize_for_tts("12개월") == "십이 개월"
    assert normalize_for_tts("2개") == "두 개"
    assert normalize_for_tts("3시간") == "세 시간"


@pytest.mark.parametrize("display,spoken,ok", [
    ("3개월", "세월", False), ("2명", "이용", False), ("18명", "열여덟", False),
    ("18명", "열여덟 명", True), ("4.00%", "사 퍼센트", True), ("5GB", "파이브쥐B", False),
])
def test_184_verify_boundaries(display, spoken, ok):
    assert verify_numbers_preserved(display, spoken)["ok"] is ok


def test_184_decimals_and_abbreviations():
    assert normalize_for_tts("4.00%") == "사 퍼센트"
    assert normalize_for_tts("7.10%") == "칠점 일 퍼센트"
    assert normalize_for_tts("3.40%") == "삼점 사 퍼센트"
    assert normalize_for_tts("금융위 발표") == "금융위원회 발표"
    assert normalize_for_tts("한은") == "한국은행"
    assert normalize_for_tts("AI ETF") == "에이아이 이티에프"
    assert normalize_for_tts("verify") == "verify"
    assert guard_cut("verify", normalize_for_tts("verify"))["latin_left"] is True


def test_184_abbreviation_false_friends():
    for s in ["금융위기 때", "금융위원회", "제한은 없어요", "권한은 큽니다", "국민연금 수령액"]:
        assert normalize_for_tts(s) == s


def test_184_natural_readings():
    assert normalize_for_tts("6월") == "유월"
    assert normalize_for_tts("10월") == "시월"
    assert normalize_for_tts("4시") == "네 시"
    assert normalize_for_tts("3번째") == "세 번째"
    assert normalize_for_tts("20대") == "이십 대"
    assert normalize_for_tts("B2B") == "B2B"
    assert normalize_for_tts("3.75퍼센트") == "삼점 칠오 퍼센트"
    assert normalize_for_tts("2026-12-11") == "이천이십육 년 십이 월 십일 일"


@pytest.mark.parametrize("display,spoken,ok", [
    ("2026년 12월 11일", "이천이십육년 십이월 십일일", True),
    ("2026년 12월 11일", "이공이육년 십이 월 십일 일", True),
    ("2026년 12월 11일", "이천이십육년 십이월 십이일", False),
    ("2026년 12월 11일", "이천이십오년 십이월 십일일", False),
    ("12/11", "십이월 십일일", True),
    ("12/11", "12/11", True),
    ("12/11", "십일월 십일일", False),
    ("12/11", "십이월 십일", False),
    ("2026.12.11", normalize_for_tts("2026.12.11"), True),
    ("2026.12.11", "이천이십육년 십이월 십일일", True),
    ("2026.12.11", "이천이십육년 십일월 십일일", False),
    ("2026.12.11", "이천이십육점 일이", False),
])
def test_184_dates(display, spoken, ok):
    assert verify_dates_preserved(display, spoken)["ok"] is ok


# ---------------------------------------------------------------- 작업 지시서 #195 (시각 읽기)
@pytest.mark.parametrize("display,spoken", [
    ("1시", "한 시"), ("2시", "두 시"), ("3시", "세 시"), ("4시", "네 시"),
    ("5시", "다섯 시"), ("9시", "아홉 시"), ("10시", "열 시"),
    ("11시", "열한 시"), ("12시", "열두 시"),
    ("오후 2시", "오후 두 시"), ("오전 11시", "오전 열한 시"),
    ("2시 30분", "두 시 30분"), ("12시 정각", "열두 시 정각"),
    ("2시에 시작", "두 시에 시작"), ("2시부터", "두 시부터"), ("2시까지", "두 시까지"),
])
def test_195_clock_hours_use_native_numbers(display, spoken):
    assert read_clock_hours(display) == spoken


@pytest.mark.parametrize("text", [
    "24시간", "2시간", "2시리즈", "2시장", "2시점", "2시설", "2시대", "2시기", "2시험",
    "12시작", "13시", "112시", "정시", "시간",
])
def test_195_clock_hours_leave_other_words_alone(text):
    assert read_clock_hours(text) == text


def test_195_clock_hours_in_normalize_and_tts_text():
    assert normalize_for_tts("2시") == "두 시"
    assert normalize_for_tts("24시간") == "스물네 시간"
    assert verify_numbers_preserved("내일 오후 2시", "내일 오후 두 시")["ok"] is True
    from stats_longform.common import tts_text          # 실제 TTS 로 들어가는 경로
    assert tts_text("그리고 내일 오후 2시, 미국 셧다운 예산 시한입니다.") == \
        "그리고 내일 오후 두 시, 미국 셧다운 예산 시한입니다."
    assert tts_text("2시 30분 도착") == "두 시 삼십분 도착"
    assert tts_text("12시") == "열두 시"
    assert tts_text("2시간") == "이시간"          # 시각으로 바꾸지 않는다(기존 동작 유지)
    assert "두 시" not in tts_text("2시간")
