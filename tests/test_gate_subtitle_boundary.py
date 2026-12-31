"""업로드 검사 오탐: 기종명(F-35A) 읽기와 컷 경계에 걸린 자막 숫자는 오류가 아니다. 진짜 다른 값은 계속 잡는다."""
from ai_gateway import quality_gate as qg

SCRIPT = "12월 28일 F-35A 4대가 정밀유도폭탄 32발을 투하했습니다. 쿠바군은 아직 대응하지 않았습니다."
SPOKEN = ("십이월 이십팔일 에프삼십오에이 네 대가 정밀유도폭탄 서른두 발을 투하했습니다 "
          "쿠바군은 아직 대응하지 않았습니다")


def _words():
    return [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.35} for i, w in enumerate(SPOKEN.split())]


def _types(errors):
    return [r["type"] for c in errors for r in c["reasons"]]


def test_designator_reading_counts_as_its_number():
    assert qg._designator_values("미국 에프삼십오에이 네 대가") == [35.0]
    assert qg._designator_values("삼성과 에스케이") == []


def test_subtitle_number_crossing_cut_boundary_is_not_reported():
    # 32 가 들어간 자막이 다음 컷 시간대에 걸려 있다(실제 v5 사례)
    subs = [{"start": 0.0, "end": 2.8, "text": "12월 28일 F-35A 4대가"},
            {"start": 2.9, "end": 4.6, "text": "정밀유도폭탄 32발을 투하했습니다"},
            {"start": 4.7, "end": 7.0, "text": "쿠바군은 아직 대응하지 않았습니다"}]
    assert "number_subtitle" not in _types(qg.audit_cuts(SCRIPT, _words(), subs))


def test_really_wrong_subtitle_number_still_fails():
    one = "원달러 환율은 1,333원까지 내려갔습니다."
    said = [{"word": w, "start": k * 0.4, "end": k * 0.4 + 0.35} for k, w in enumerate("원달러 환율은 천삼백삼십삼 원까지 내려갔습니다".split())]
    good = [{"start": 0.0, "end": 2.8, "text": "원달러 환율은 1,333원까지 내려갔습니다"}]
    bad = [{"start": 0.0, "end": 2.8, "text": "원달러 환율은 1,233원까지 내려갔습니다"}]
    assert "number_subtitle" not in _types(qg.audit_cuts(one, said, good))
    assert "number_subtitle" in _types(qg.audit_cuts(one, said, bad))      # 경계 상쇄가 진짜 다른 값까지 덮지 않는다


def test_digit_plus_native_counter_in_subtitle_and_stt_counts_like_script():
    # 실제 v5 컷2: 대본(읽기) '서른두 발' · 자막·STT '32발' + 'F-35A' → 오류가 아니다
    script = "십이월 이십팔일 에프삼십오에이 네 대가 정밀유도폭탄 서른두 발을 투하했습니다."
    said = [{"word": w, "start": k * 0.4, "end": k * 0.4 + 0.35} for k, w in enumerate(
        "12월 28일 F-35A 4대가 정밀유도폭탄 32발을 투하했습니다".split())]
    subs = [{"start": 0.0, "end": 6.0, "text": "12월 28일 F-35A 4대가 정밀유도폭탄 32발을 투하했습니다"}]
    kinds = _types(qg.audit_cuts(script, said, subs))
    assert "number_subtitle" not in kinds and "number_misread" not in kinds
    bad = [{"start": 0.0, "end": 6.0, "text": "12월 28일 F-35A 4대가 정밀유도폭탄 23발을 투하했습니다"}]
    assert "number_subtitle" in _types(qg.audit_cuts(script, said, bad))      # 진짜 다른 값은 계속 잡는다
