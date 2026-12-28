import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from scripts import approved_publish as ap

OK_J = lambda v: {"ok": True}                 # noqa: E731
BAD_J = lambda v: {"ok": False}               # noqa: E731
OK_A = lambda v: {"issues": []}               # noqa: E731
BAD_A = lambda v: {"issues": ["클리핑"]}      # noqa: E731

META = """[제목]
미국 칩 통제법 3가지

[설명]
0:00 시작
0:20 핵심
0:50 정리
AI 사용

[고정댓글]
출처는 설명란

[해시태그]
#경제
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "QUEUE", tmp_path / "q")
    monkeypatch.setattr(ap, "APPROVALS", tmp_path / "a")
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    v = tmp_path / "x.mp4"
    v.write_bytes(b"video")
    (tmp_path / "x_report.json").write_text('{"episode": "x"}', encoding="utf-8")
    m = tmp_path / "x_meta.txt"
    m.write_text(META, encoding="utf-8")
    monkeypatch.setattr(ap, "video_seconds", lambda v: 300.0)       # 기본 롱폼
    return tmp_path, v, m


def test_shorts_need_no_chapters(env, monkeypatch):
    _, v, m = env
    m.write_text(META.replace("0:00 시작\n0:20 핵심\n0:50 정리\n", ""), encoding="utf-8")
    monkeypatch.setattr(ap, "video_seconds", lambda v: 55.0)
    e, p = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e and not p


def mk(env, j=OK_J, a=OK_A):
    _, v, m = env
    return ap.enqueue("econ_youtube", video=v, meta=m, jitter=j, audio=a)


def test_enqueue_rejects_missing_or_bad_report(env):
    tmp, v, m = env
    rp = tmp / "x_report.json"
    rp.unlink()
    e, pr = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e is None and any("missing_report_json" in p for p in pr)
    rp.write_text("{깨짐", encoding="utf-8")
    e, pr = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e is None and any("missing_report_json" in p for p in pr)
    rp.write_text("{}", encoding="utf-8")
    e, pr = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e is None and any("missing_report_json" in p for p in pr)


def test_enqueue_rejects_jitter_and_audio(env):
    e, p = mk(env, j=BAD_J)
    assert e is None and p
    e, p = mk(env, a=BAD_A)
    assert e is None and any("audio" in x for x in p)
    assert not list(ap.QUEUE.glob("*.json")) if ap.QUEUE.exists() else True


def test_enqueue_ok_and_no_approval_denied(env):
    e, p = mk(env)
    assert e and not p
    assert ap.verify(e, jitter=OK_J, audio=OK_A) == ["승인 파일 없음(owner 승인 필요)"]


def test_approved_passes_then_ttl_expires(env):
    e, _ = mk(env)
    ap.write_approval(e, "ohjooyoul")
    assert ap.verify(e, jitter=OK_J, audio=OK_A) == []
    late = datetime.now() + timedelta(hours=25)
    assert any("TTL" in x for x in ap.verify(e, at=late, jitter=OK_J, audio=OK_A))


def test_bad_owner_and_tampered_hash(env):
    e, _ = mk(env)
    with pytest.raises(PermissionError):
        ap.write_approval(e, "mallory")
    ap.write_approval(e, "ohjooyoul")
    p = ap.approval_path(e["id"])
    rec = json.loads(p.read_text(encoding="utf-8"))
    rec["approval_sha256"] = "0" * 64
    p.write_text(json.dumps(rec), encoding="utf-8")
    assert any("SHA256" in x for x in ap.verify(e, jitter=OK_J, audio=OK_A))


def test_file_swap_and_entry_change_denied(env):
    _, v, _ = env
    e, _ = mk(env)
    ap.write_approval(e, "ohjooyoul")
    v.write_bytes(b"other")
    assert any("변경" in x for x in ap.verify(e, jitter=OK_J, audio=OK_A))
    e2 = {**e, "playlist": "다른"}
    assert any("다이제스트" in x for x in ap.verify(e2, jitter=OK_J, audio=OK_A))


def test_qa_recheck_at_run(env):
    e, _ = mk(env)
    ap.write_approval(e, "ohjooyoul")
    assert any("재검증" in x for x in ap.verify(e, jitter=BAD_J, audio=OK_A))


def test_meta_needs_chapters(env):
    _, v, m = env
    m.write_text(META.replace("0:00 시작\n0:20 핵심\n0:50 정리\n", ""), encoding="utf-8")
    e, p = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e is None and any("챕터" in x for x in p)


def test_livingpick_kind_pins_channel_and_blocks_price_model(env, monkeypatch):
    _, v, m = env
    monkeypatch.setattr(ap, "video_seconds", lambda v: 55.0)
    e, p = ap.enqueue("livingpick_youtube", video=v, meta=m, playlist="다른 재생목록", jitter=OK_J, audio=OK_A)
    assert e and not p
    assert e["channel"] == "오늘의 리빙픽" and e["playlist"] == ap.LIVINGPICK_PLAYLIST
    assert ap.verify(e, jitter=OK_J, audio=OK_A) == ["승인 파일 없음(owner 승인 필요)"]   # 승인 없이는 거부
    ap.write_approval(e, "ohjooyoul")
    assert ap.verify(e, jitter=OK_J, audio=OK_A) == []
    bad = {**e, "channel": "숫자로 읽는 세상"}
    assert any("리빙픽" in x for x in ap.verify(bad, jitter=OK_J, audio=OK_A, recheck_qa=False))
    m.write_text(META.replace("미국 칩 통제법 3가지", "위닉스 HS4E400 28만 원"), encoding="utf-8")
    e2, p2 = ap.enqueue("livingpick_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e2 is None and any("가격" in x for x in p2) and any("모델명" in x for x in p2)
    e3, _ = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A)
    assert e3["channel"] == "숫자로 읽는 세상"


def test_econ_flow_unlisted_then_public(env):
    e, _ = mk(env)
    calls = []

    class R:
        returncode = 0

    def runner(cmd, **kw):
        calls.append(cmd)
        return R()

    rec = ap.exec_econ(e, runner=runner, url_of=lambda i: "https://youtu.be/abcdefghijk")
    assert rec["stage"] == "unlisted_done"
    c = calls[0]
    assert "unlisted" in c and "--ai-label" in c and "yes" in c and "--playlist" in c
    assert ap.exec_econ(e, runner=runner)["note"].startswith("이미")      # 중복 업로드 없음
    assert len(calls) == 1
    early = ap.exec_econ_public(e, runner=runner)
    assert early["note"] == "아직 1시간 전" and len(calls) == 1
    done = ap.exec_econ_public(e, runner=runner, at=datetime.now() + timedelta(hours=1, minutes=1))
    assert done["stage"] == "public_done" and "--make-public" in calls[1]


def test_blogger_flow_syncs_ledger(env, tmp_path):
    d = tmp_path / "20261223_blogger_s6088"
    d.mkdir()
    (d / "manuscript.md").write_text("# 제목입니다\n\n본문", encoding="utf-8")
    (d / "manuscript.html").write_text("<h2>소제목</h2><p>" + "가" * 900 + "</p>", encoding="utf-8")
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "manuscript.md").write_text("# t", encoding="utf-8")
    (bad / "manuscript.html").write_text("<p>짧다</p>", encoding="utf-8")
    assert ap.enqueue("blogger", manuscript_dir=bad)[0] is None
    e, p = ap.enqueue("blogger", manuscript_dir=d)
    assert e and not p and e["slot"] == "blogger_s6088" and e["day"] == "2026-12-23"
    ap.write_approval(e, "ohjooyoul")
    assert ap.verify(e) == []
    led = tmp_path / "ledger.jsonl"
    rec = ap.exec_blogger(e, publisher=lambda t, h: {"state": "published", "url": "https://x/p"}, ledger_path=led)
    assert rec["stage"] == "published"
    row = json.loads(led.read_text(encoding="utf-8").splitlines()[0])
    assert row["slot"] == "blogger_s6088" and row["state"] == "published"


def test_approve_refuses_without_tty(env, capsys, monkeypatch):
    mk(env)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert ap.main(["approve"]) == ap.EXIT_DENIED


def test_littly_edit_bundle_and_dry_run(env, tmp_path, monkeypatch):
    img = tmp_path / "t.jpg"
    img.write_bytes(b"jpg")
    assert "littly_edit" in ap.KINDS
    for bad in (dict(number=None, price=1, image_file=img), dict(number=35, price=0, image_file=img),
                dict(number=35, price=1, image_file=tmp_path / "no.jpg")):
        e, why = ap.enqueue("littly_edit", **bad)
        assert e is None and why
    e, why = ap.enqueue("littly_edit", number=35, price=12900, image_file=img, source="coupang 8090724268")
    assert not why and e["require_image"] and e["number"] == 35
    cmd = ap.littly_cmd(e)
    assert "--require-image" in cmd and cmd[cmd.index("--edit") + 1] == "35" and "--price" in cmd
    assert ap.verify(e)  # 승인 없음 → 거부
    ap.write_approval(e, "ohjooyoul")
    assert ap.verify(e) == []
    img.write_bytes(b"swapped")
    assert any("변경" in w for w in ap.verify(e))
    img.write_bytes(b"jpg")


def test_littly_exec_sets_verify_pending(env, tmp_path):
    img = tmp_path / "t.jpg"
    img.write_bytes(b"jpg")
    e, _ = ap.enqueue("littly_edit", number=35, price=12900, image_file=img)

    class R:
        returncode = 0

    rec = ap.exec_littly(e, runner=lambda *a, **k: R(), runs_dir=tmp_path / "r")
    assert rec["stage"] == "synced" and rec["verify_pending"]


def test_run_dry_run_makes_no_calls(env, monkeypatch):
    e, _ = mk(env)
    ap.write_approval(e, "ohjooyoul")
    monkeypatch.setattr(ap, "qa_video", lambda v, **k: {"qa_pass": True, "problems": []})
    monkeypatch.setattr(ap.subprocess, "run", lambda *a, **k: pytest.fail("발행 호출 금지"))
    assert ap.main(["run", "--dry-run"]) == ap.EXIT_OK
    assert ap.main(["run"]) == ap.EXIT_OK


def _naver_draft(tmp_path, body="가나다라마바사 " * 150, mode="safe", extra=""):
    p = tmp_path / "naver_d.md"
    p.write_text(f"---\nchannel: naver_blog\nmode: {mode}   # c\ncoupang_direct_links: 0\n---\n# 제목 테스트\n\n{body}\n{extra}\n"
                 "#태그1 #태그2\n", encoding="utf-8")
    return p


def test_naver_blog_safe_gate(env, tmp_path):
    assert "naver_blog" in ap.KINDS
    d = _naver_draft(tmp_path)
    e, why = ap.enqueue("naver_blog", draft=d)
    assert not why and e["mode"] == "safe" and e["title"] == "제목 테스트" and 1000 <= e["qa"]["chars"] <= 1500
    assert ap.verify(e)                                  # 승인 없음 → 거부
    ap.write_approval(e, "ohjooyoul")
    assert ap.verify(e) == []
    d.write_text(d.read_text(encoding="utf-8") + "변조", encoding="utf-8")
    assert any("변경" in w for w in ap.verify(e))


@pytest.mark.parametrize("kw,key", [
    (dict(mode="normal"), "단축링크"),
    (dict(mode="bogus"), "mode"),
    (dict(extra="https://www.coupang.com/vp/products/1"), "쿠팡"),
    (dict(extra="[실상품 확인 대기]"), "플레이스홀더"),
    (dict(body="짧다"), "자"),
    (dict(body="가나다라마 " * 400), "자"),
])
def test_naver_blog_rejects(env, tmp_path, kw, key):
    e, why = ap.enqueue("naver_blog", draft=_naver_draft(tmp_path, **kw))
    assert e is None and any(key in w for w in why)


def test_naver_exec_runs_poster_once(env, tmp_path):
    e, _ = ap.enqueue("naver_blog", draft=_naver_draft(tmp_path))
    calls = []

    class R:
        returncode = 0
        stdout = '{"ok": true, "url": "https://blog.naver.com/x/224526309794"}'

    rec = ap.exec_naver(e, runner=lambda c, **k: calls.append(c) or R(), runs_dir=tmp_path / "rr")
    assert rec["stage"] == "published" and "naver_blog_poster.py" in calls[0][1]
    ap.exec_naver(e, runner=lambda *a, **k: pytest.fail("중복 실행"), runs_dir=tmp_path / "rr")


def test_naver_blog_delete_gate_and_exec(env, tmp_path):
    assert "naver_blog_delete" in ap.KINDS
    for kw in (dict(), dict(post_id="224526309794"), dict(expected_title="x"), dict(post_id="abc", expected_title="x")):
        e, why = ap.enqueue("naver_blog_delete", **kw)
        assert e is None and why
    e, why = ap.enqueue("naver_blog_delete", post_id="224526309794", expected_title="베트남환율전망")
    assert not why
    assert ap.verify(e)                                   # 승인 없음 → 거부
    ap.write_approval(e, "ohjooyoul")
    assert ap.verify(e) == []
    assert ap.verify(e, at=ap.now() + timedelta(hours=25))  # TTL 초과 거부
    calls = []

    class R:
        returncode = 0

    rec = ap.exec_naver_delete(e, runner=lambda c, **k: calls.append(c) or R(), runs_dir=tmp_path / "rr")
    assert rec["stage"] == "deleted" and "--delete" in calls[0] and "--expect-title" in calls[0]
    ap.exec_naver_delete(e, runner=lambda *a, **k: pytest.fail("중복 실행"), runs_dir=tmp_path / "rr")


def test_naver_delete_retries_once_and_keeps_error_tail(env, tmp_path):
    e, _ = ap.enqueue("naver_blog_delete", post_id="224531936749", expected_title="제목", queue_dir=tmp_path / "q")
    rcs = iter([1, 0])

    class R:
        def __init__(self):
            self.returncode, self.stdout, self.stderr = next(rcs), "", "lock"

    rec = ap.exec_naver_delete(e, runner=lambda c, **k: R(), runs_dir=tmp_path / "a", sleep=lambda s: None)
    assert rec["stage"] == "deleted" and rec["rc"] == 0

    class F:
        returncode, stdout, stderr = 1, "", "ProcessSingleton"

    rec = ap.exec_naver_delete(e, runner=lambda c, **k: F(), runs_dir=tmp_path / "b", sleep=lambda s: None)
    assert rec["stage"] == "failed" and "ProcessSingleton" in rec["error_tail"]


def _normal_draft(tmp_path, body_extra="", make_img=True, link=True, disclosure=True):
    if make_img:
        (tmp_path / "a.png").write_bytes(b"x")
    lk = "{{link:https://link.coupang.com/a/abc}}\n" if link else ""
    dc = "쿠팡 파트너스 활동의 일환으로 수수료를 제공받습니다.\n" if disclosure else ""
    p = tmp_path / "naver_n.md"
    p.write_text("---\nchannel: naver_blog\nmode: normal\ncoupang_direct_links: 1\nimages:\n  - a.png  # c\n---\n"
                 f"# 제목 N\n\n{'가나다라마바사 ' * 150}\n{dc}{lk}{body_extra}\n", encoding="utf-8")
    return p


def test_naver_normal_allows_link_disclosure_img(env, tmp_path):
    e, why = ap.enqueue("naver_blog", draft=_normal_draft(tmp_path, "{{img:0}}"))
    assert not why and e["mode"] == "normal"


@pytest.mark.parametrize("kw,key", [
    (dict(body_extra="{{img:0}}", make_img=False), "이미지 파일 없음"),
    (dict(body_extra="{{img:3}}"), "해당하는 images"),
    (dict(link=False), "단축링크"),
    (dict(disclosure=False), "대가성"),
    (dict(body_extra="REPLACE_ME"), "플레이스홀더"),
    (dict(body_extra="[1]"), "플레이스홀더"),
    (dict(body_extra="https://www.coupang.com/vp/products/1"), "직링크"),
])
def test_naver_normal_rejects(env, tmp_path, kw, key):
    e, why = ap.enqueue("naver_blog", draft=_normal_draft(tmp_path, **kw))
    assert e is None and any(key in w for w in why)


def test_run_hidden_no_window_and_logs(tmp_path, monkeypatch):
    import sys
    from scripts import approved_publish as ap
    monkeypatch.setattr(ap, "LOGS", tmp_path)
    seen = {}

    def fake(cmd, **kw):
        seen.update(kw)
        kw["stdout"].write(b"hello\n")
        return type("R", (), {"returncode": 0})()

    monkeypatch.setattr(ap.subprocess, "run", fake)
    ap.run_hidden([sys.executable, "x_up.py"])
    assert seen["creationflags"] == (0x08000000 if sys.platform == "win32" else 0)
    assert any("hello" in f.read_text() for f in tmp_path.glob("*_x_up.log"))


def test_naver_exec_url_null_is_failed(env, tmp_path):
    e, _ = ap.enqueue("naver_blog", draft=_naver_draft(tmp_path))

    class R:
        returncode = 0
        stdout = '{"ok": true, "url": null}'

    rec = ap.exec_naver(e, runner=lambda c, **k: R(), runs_dir=tmp_path / "rr")
    assert rec["stage"] == "failed" and rec["reason"] == "missing_url"


def test_head_tail_keeps_both_ends():
    from scripts.approved_publish import head_tail
    s = "HEAD" + "x" * 5000 + "TAIL"
    out = head_tail(s)
    assert out.startswith("HEAD") and out.endswith("TAIL") and len(out) < 1100
    assert head_tail("short") == "short"


def test_auto_diag_once_and_not_on_success(env, tmp_path):
    od = tmp_path / "orders"
    e = {"id": "item1", "kind": "blogger"}
    assert ap.auto_diag(e, {"stage": "published", "rc": 0}, orders_dir=od) is None
    assert not od.exists()
    out = {"stage": "failed", "rc": 1, "error_tail": "x" * 1500}
    f = ap.auto_diag(e, out, orders_dir=od)
    assert f and "# lane: side" in f.read_text(encoding="utf-8") and "# route: claude" in f.read_text(encoding="utf-8")
    assert ap.auto_diag(e, out, orders_dir=od) is None          # 항목당 1회
    assert len(list(od.glob("*.txt"))) == 1


def test_auto_diag_skips_human_cases(env, tmp_path):
    od = tmp_path / "orders"
    assert ap.auto_diag({"id": "i2", "kind": "naver_blog"}, {"stage": "failed", "rc": 2, "error_tail": "needs_login"},
                        orders_dir=od) is None


@pytest.mark.skipif(not ap.TEST_DUMMY_VIDEO.is_file(), reason="더미 영상 없음")
def test_dummy_private_reaches_uploader_cmd_and_gate_exemption(tmp_path):
    """r2 실패(qc_failed) 회귀: 더미 큐 항목 → 업로더 인자가 private → 업로더 면제 조건 통과."""
    import youtube_uploader as yu
    meta = ap.TEST_DUMMY_VIDEO.with_name("dummy_e2e_20261228_meta.txt")
    entry, probs = ap.enqueue("econ_youtube", video=str(ap.TEST_DUMMY_VIDEO), meta=str(meta),
                              visibility="private", queue_dir=tmp_path)
    assert not probs and entry["test_dummy"] and entry["visibility_first"] == "private"
    cmd = ap.econ_upload_cmd(entry)
    assert cmd[cmd.index("--visibility") + 1] == "private"
    assert yu.is_test_dummy_private(Path(cmd[cmd.index("--video") + 1]), entry["title"], "private")
    e2, _ = ap.enqueue("econ_youtube", video=str(ap.TEST_DUMMY_VIDEO), meta=str(meta),
                       visibility="unlisted", queue_dir=tmp_path)
    assert not (e2 or {}).get("test_dummy")


def test_naver_draft_mode_uses_draft_flag_only(env, tmp_path):
    e, why = ap.enqueue("naver_blog", draft=_naver_draft(tmp_path), mode="draft", id_suffix="r4")
    assert not why and e["mode"] == "draft" and e["id"].endswith("_r4")
    cmd = ap.naver_cmd(e)
    assert cmd[-1] == "--draft" and "--publish" not in cmd
    live, _ = ap.enqueue("naver_blog", draft=_naver_draft(tmp_path))
    assert ap.naver_cmd(live)[-1] == "--publish"          # 미지정은 기존 동작 유지

    class R:
        returncode = 0
        stdout = '{"status": "draft_saved"}'

    rec = ap.exec_naver(e, runner=lambda c, **k: R(), runs_dir=tmp_path / "rr")
    assert rec["stage"] == "draft_saved" and "url" not in rec


def test_blogger_draft_mode_never_publishes(env, tmp_path):
    d = tmp_path / "20261229_blogger_t"
    d.mkdir()
    (d / "manuscript.md").write_text("# 제목입니다\n\n본문", encoding="utf-8")
    (d / "manuscript.html").write_text("<h2>소제목</h2><p>" + "가" * 900 + "</p>", encoding="utf-8")
    e, why = ap.enqueue("blogger", manuscript_dir=d, mode="draft")
    assert not why and e["mode"] == "draft"
    led = tmp_path / "ledger.jsonl"
    rec = ap.exec_blogger(e, publisher=lambda t, h: {"state": "preflight_ok", "url": "https://x/edit"},
                          runs_dir=tmp_path / "rr", ledger_path=led)
    assert rec["stage"] == "draft_saved" and not led.exists()


def test_id_suffix_applies_to_youtube(env):
    tmp, v, m = env
    e, why = ap.enqueue("econ_youtube", video=v, meta=m, jitter=OK_J, audio=OK_A, id_suffix="r4")
    assert e and e["id"].endswith("_r4")
