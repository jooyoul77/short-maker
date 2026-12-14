"""작업 지시서 #189: 공용 자모 CER·핵심어 검사 — 네트워크·GPU 불필요."""
from __future__ import annotations

import pytest

from studio.pipeline import number_ko as nk
from studio.tools import voice_metrics as vm


@pytest.fixture
def no_dict(monkeypatch, tmp_path):
    monkeypatch.setattr(nk, "PRON_PATH", tmp_path / "none.json")


def cer(term, heard):
    return round(vm.best_match_cer(vm.canon(term), vm.jamo(vm.canon(heard)))[0], 2)


@pytest.mark.parametrize("term,heard,want,ok", [
    ("휘발유", "피발류 8.6%, 에너지 4.6% 덕분입니다.", 0.43, False),
    ("나스닥", "그런데 다우 3.14%, 낯선 딱 지수는 3.03% 빠졌습니다.", 0.71, False),
    ("기름값", "피발류 8.6%, 에너지 4.6% 덕분입니다.", 0.75, False),
    ("다우", "그런데 다오 3.14%, 나스닥", 0.25, False),
])
def test_table_failures(no_dict, term, heard, want, ok):     # 사전 없이(휘발유→기름값 치환 전) 잰 값
    assert cer(term, heard) == want
    assert (cer(term, heard) <= vm.term_threshold(term)) is ok


@pytest.mark.parametrize("term,heard", [("S&P 500", "에스앤피 500은 2.88%"), ("S&P 500", "에스 앤 피 오백은 2.88%"),
                                        ("엔스케일", "엔 스케일 투자"), ("엔스케일", "엔스케일 투자")])
def test_table_passes(term, heard):
    assert cer(term, heard) == 0.0


def test_basics():
    assert vm.jamo_cer("휘발유", "휘발유") == 0.0
    assert vm.best_match_cer("휘발유", "휘발유가 올랐다")[0] == 0.0
    assert vm.term_threshold("97%") == 0.0
    assert vm.term_threshold("다우") == 0.15 and vm.term_threshold("나스닥") == 0.25


def test_idiom_is_not_critical():
    assert vm.critical_terms("물기 하나 뿐인데 한 번 보세요.", "물기 하나 뿐인데 한 번 보세요.") == []


def test_sources_context_and_dedupe():
    terms = vm.critical_terms("S&P 500은 2.88%", "에스 앤 피 오백은 2.88%", extra=["없는말"])
    assert "2.88%" in terms and "에스 앤 피 오백" in terms and "S&P 500" not in terms and "없는말" not in terms
    assert vm.critical_violations("나스닥", "나스닥", "낯선 딱")
    assert vm.critical_violations("나스닥", "나스닥", "낯선 딱", context=vm.canon("나스닥 지수")) == []
    v = vm.critical_violations("97%", "97%", "아무 말")
    assert v and vm.without_reported(v, [97.0]) == []


def test_dict_value_with_comma_not_phantom_violation(monkeypatch, tmp_path):
    """#305: 사전 값 '100엔, 이' — 쉼표 뒤 조사가 핵심어에 붙어 '100엔 816원'이 헛걸림으로 탈락하던 것(#303 후보 1)."""
    import json
    p = tmp_path / "pron.json"
    p.write_text(json.dumps({"replace": {"100엔이": "100엔, 이"}}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(nk, "PRON_PATH", p)
    display = "100엔이 816원, 2007년 이후 19년 만에 최저죠."
    spoken = "100엔, 이 팔백십육 원, 천칠년 이후 십구년 만에 최저죠."
    assert vm._term_head("100엔, 이") == "100엔"
    assert vm._term_head("29만 7,000 원") == "29만 7,000 원"      # 숫자 사이 쉼표는 자르지 않는다
    assert vm._term_head("105.76원") == "105.76원"                # 소수점
    assert vm._term_head("미·일 격차") == "미·일 격차"            # 숫자가 없으면 그대로
    assert "100엔, 이" not in vm.critical_terms(display, spoken)
    assert vm.critical_violations(display, spoken, "백엔 이 816원 2007년 이후 19년 만에 최저죠.") == []
    assert vm.critical_violations(display, spoken, "816원 2007년 이후 19년 만에 최저죠.")   # 100 이 사라지면 여전히 잡는다
