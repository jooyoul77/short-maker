"""#299: --take-down 인자 파싱 (브라우저 실행 0회)."""
import youtube_uploader as yu


def test_take_down_parses_url_to_id():
    a = yu.build_parser().parse_args(["--take-down", "https://youtu.be/4mU0pkq1Fz0"])
    assert yu.video_id_of(a.take_down) == "4mU0pkq1Fz0"


def test_take_down_bare_id_kept():
    a = yu.build_parser().parse_args(["--take-down", "YkypqyrvMf4", "--channel", "숫자로 읽는 세상"])
    assert a.take_down == "YkypqyrvMf4"
