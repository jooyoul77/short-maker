"""네이버 1건(시뮬) + 구글 1건(mock) 전체 흐름 통합 테스트. 외부 사이트·텔레그램 접속 0회."""
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blogger_ops_adapter as g  # noqa: E402
import naver_post_verify as nv  # noqa: E402
from Test.parallel_orch import fast_approval as fa  # noqa: E402

NOW = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)
RSS = """<rss><channel><item><title>테스트 글</title>
<link>https://blog.naver.com/u/223999999999</link>
<pubDate>Sun, 27 Dec 2026 11:58:00 +0000</pubDate></item></channel></rss>"""


def test_naver_lifecycle(tmp_path):
    t0 = time.perf_counter()
    sent = []
    entry = {"id": "naver_blog_e2e", "kind": "naver_blog", "qa": {"qa_pass": True, "problems": []}}
    enq = lambda kind, queue_dir=None, **kw: (entry, [])
    # 1) 작성 → 버튼 등록(dry_run: 큐·전송 0)
    r = fa.register_and_send("naver_blog", "e2e", {}, dry_run=True, queue_dir=tmp_path,
                             enqueue=enq, send=lambda e: sent.append(e) or True)
    assert r["ok"] and r["reason"] == "dry_run" and not sent and not list(tmp_path.iterdir())
    # 2) url:null 장애 차단
    bad = nv.verify_post_result({"url": None, "title": "테스트 글", "rc": 0})
    assert bad == {"ok": False, "reason": "missing_url"}
    # 3) 재시도: RSS logNo 매칭
    res = nv.resolve_url(RSS, "테스트 글", now=NOW)
    assert res["ok"] and res["logNo"] == "223999999999"
    assert nv.verify_post_result({"url": res["url"], "rc": 0})["ok"]
    # 4) 수정 → 5) 삭제 (인메모리 시뮬레이션)
    store = {res["logNo"]: "v1"}
    store[res["logNo"]] = "v2"
    assert store[res["logNo"]] == "v2"
    del store[res["logNo"]]
    assert not store
    assert (time.perf_counter() - t0) * 1000 < 1000


def test_google_lifecycle(tmp_path):
    t0 = time.perf_counter()
    pid = "987654321012"
    draft = tmp_path / "draft_e2e.html"
    draft.write_text("<p>본문</p>", encoding="utf-8")
    c = MagicMock()
    c.insert.return_value = {"id": pid}
    assert g.create_post(str(draft), "draft_e2e", dry_run=False, client=c)["result"] == {"id": pid}
    g.update(pid, "<p>수정</p>", pid, dry_run=False, client=c)
    c.update.assert_called_once_with(pid, "<p>수정</p>")
    with pytest.raises(ValueError):
        g.update(pid, "<p>x</p>", "000000000000", dry_run=False, client=c)
    assert c.update.call_count == 1
    g.delete(pid, pid, dry_run=False, client=c)
    c.delete.assert_called_once_with(pid)
    assert (time.perf_counter() - t0) * 1000 < 1000
