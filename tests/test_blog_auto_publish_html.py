from blog_auto import config, publish_blogger as pb


import pytest


@pytest.fixture(autouse=True)
def _isolated_publish_lock(monkeypatch, tmp_path):
    """발행 중복 잠금(blogger_publish_lock.json)을 실제 파일 대신 임시 파일로 — 성공 테스트가 남긴 제목 "t" 잠금이 다른 테스트를 막던 문제."""
    monkeypatch.setattr(pb, "LOCK_FILE", tmp_path / "blogger_publish_lock.json")

D = {"title": "t", "body_markdown": "첫 문단 <b>\n\n둘째 문단", "table_rows": [["지표", "값"], ["환율", "1,300원"]]}


def test_html_parts():
    h = pb.build_html(D, [("https://raw.githubusercontent.com/x/a.png", "그래프")])
    assert '<img src="https://raw.githubusercontent.com/x/a.png"' in h
    assert f'<a href="{config.YOUTUBE_URL}" target="_blank"' in h
    assert config.ECON_DISCLAIMER in h
    assert "&lt;b&gt;" in h and "<table" in h and "<th" in h
    assert "link.coupang.com" not in h


def test_label_constant():
    assert pb.LABEL == "글로벌 경제·시장"


def test_login_screen_detect():
    assert pb.is_login_screen("https://accounts.google.com/signin", "")
    assert pb.is_login_screen("https://www.blogger.com/x", "로그인 하세요")
    assert not pb.is_login_screen("https://www.blogger.com/blog/post/edit/1/new", "새 글")


def test_blogger_login_zero_retry():
    n = []
    def drv(t, h, p):
        n.append(1)
        return {"state": "needs_login", "url": ""}
    r = pb.publish("t", "h", do_publish=True, driver=drv, feed=lambda t: False)
    assert r["error_code"] == "blogger_needs_login" and len(n) == 1


def test_blogger_fail_retries_once_then_publish_failed():
    n = []
    def drv(t, h, p):
        n.append(1)
        return {"state": "failed", "url": "", "error": "x"}
    r = pb.publish("t", "h", do_publish=True, driver=drv, feed=lambda t: False)
    assert r["error_code"] == "publish_failed" and len(n) == 2


def test_blogger_success_and_preflight():
    ok = lambda t, h, p: {"state": "ok" if p else "preflight_ok", "url": "u"}
    assert pb.publish("t", "h", do_publish=True, driver=ok, feed=lambda t: True)["state"] == "published"
    assert pb.publish("t", "h", do_publish=False, driver=ok)["state"] == "preflight_ok"


def test_html_guard_290():
    d = {"title": "t", "body_markdown": "# 소제목\n\n본문", "table_rows": [["<script>", "v"]]}
    imgs = [(f"https://x/{i}.png", "a") for i in range(5)]
    h = pb.build_html(d, imgs)
    assert "<table" in h and "&lt;script&gt;" in h
    assert h.count('type="application/ld+json"') == 1
    assert "<script>" not in h.replace('<script type="application/ld+json">', '')
    assert h.count(config.YOUTUBE_URL) == 1 and h.count(config.ECON_DISCLAIMER) == 1
    assert "<h3>소제목</h3>" in h
    assert h.count("<img") == 3


def test_h2_h3_levels():
    d = {"title": "t", "body_markdown": "## 큰 소제목\n\n본문\n\n### 작은\n\n본문", "table_rows": []}
    h = pb.build_html(d, [])
    assert "<h2>큰 소제목</h2>" in h and "<h3>작은</h3>" in h and "<h2>자주 묻는 질문</h2>" in h


def test_prev_links_inserted():
    d = {"title": "t", "body_markdown": "본문", "table_rows": []}
    h = pb.build_html(d, [], prev_links=[{"url": "https://infra-tech-kr.blogspot.com/a.html", "title": "지난 글"}])
    assert "지난 브리핑" in h and h.index("지난 브리핑") < h.index(config.YOUTUBE_URL)
    assert "지난 브리핑" not in pb.build_html(d, [])


def test_heading_line_split_from_body():
    d = {"title": "t", "body_markdown": "## 소제목\n이어지는 본문", "table_rows": []}
    h = pb.build_html(d, [])
    assert "<h2>소제목</h2>" in h and "<p>이어지는 본문</p>" in h
