"""IT 글에는 경제 꼬리표(유튜브 숫자로 읽는 세상·투자 면책)를 붙이지 않는다. 기본 호출(경제 글)은 그대로 붙는다."""
from blog_auto import publish_blogger

D = {"title": "t", "body_markdown": "## 소제목\n본문이에요", "table_rows": [["a", "b"], ["1", "2"], ["3", "4"]],
     "tags": ["a", "b", "c", "d", "e"], "faq": [{"q": "질문", "a": "답"}, {"q": "질문2", "a": "답2"}], "hook": "h", "keyword": "k"}


def test_default_keeps_econ_footer():
    h = publish_blogger.build_html(dict(D), [])
    assert "숫자로 읽는 세상" in h and "매수·매도" in h


def test_it_footer_off():
    import re
    h = publish_blogger.build_html(dict(D), [], econ_footer=False, prev_links=[])
    h = re.sub(r"<script.*?</script>", "", h, flags=re.S)   # 보이는 꼬리표만 본다(JSON-LD 의 발행처 이름은 별도 과제)
    assert "숫자로 읽는 세상" not in h and "매수·매도" not in h and "지난 브리핑" not in h
