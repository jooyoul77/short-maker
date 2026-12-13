from blog_auto import config, publish_blogger as pb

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
    assert "<table" in h and "&lt;script&gt;" in h and "<script>" not in h
    assert h.count(config.YOUTUBE_URL) == 1 and h.count(config.ECON_DISCLAIMER) == 1
    assert "<h3>소제목</h3>" in h
    assert h.count("<img") == 3
