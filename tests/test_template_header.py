"""작업 지시서 머리말 `# template: 이름` 을 읽어 실행 기록(process_events)에 template 으로 남긴다."""
from studio import worker


def test_template_of_reads_header_line():
    assert worker._template_of("# lane: code\n# template: cnn_6cut\n본문") == "cnn_6cut"
    assert worker._template_of("# template:   kinetic_a  \n") == "kinetic_a"


def test_template_of_absent_or_blank():
    assert worker._template_of("본문만 있음") == ""
    assert worker._template_of("# template:\n본문") == ""
    assert worker._template_of("") == ""


def test_template_of_ignores_body_mention():
    """머리말(앞부분 주석 줄)만 본다 — 본문 중간의 '# template:' 문구는 무시."""
    assert worker._template_of("지시 내용\n\n# template: x\n") == ""


def test_template_of_sanitizes_long_or_odd_value():
    assert worker._template_of("# template: " + "a" * 100) == "a" * 40      # 40자 상한
    assert worker._template_of("# template: a b") == "a"                    # 첫 단어만
