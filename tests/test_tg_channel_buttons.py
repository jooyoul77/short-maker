import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import approved_publish as ap  # noqa: E402

MAP = {"naver_blog_update": ("naver_blog", "update"), "blogger_update": ("blogger", "update"),
       "blogger_delete": ("blogger", "delete"), "naver_clip_delete": ("naver_clip", "delete"),
       "youtube_takedown": ("youtube", "delete")}


def test_r2_done_stages_and_selector_order():
    sys.path.insert(0, str(ROOT / "tools"))
    import tg_publish_approval as tg
    for kind, (_, _, done) in ap.CH_KINDS.items():
        assert done in tg.DONE_STAGES, kind  # 완료 stage 누락 시 완료 항목이 대기로 재발송된다
    import youtube_uploader as yu
    # '공개' 부분일치 폴백이 '비공개'·'일부 공개' 라디오를 잡으면 안 된다
    assert not any(s.endswith(":has-text('공개')") for s in yu.TD_PUBLIC)
    for sels in (yu.UM_TITLE, yu.UM_DESC, yu.DV_MENU, yu.DV_ITEM, yu.DV_CHECK, yu.DV_CONFIRM):
        assert len(sels) >= 3


def _enq(kind, tmp_path, title="제목"):
    return ap.enqueue(kind, post_id="123456", expected_title=title, spec={"title": "n"}, queue_dir=tmp_path)


@pytest.mark.parametrize("kind", list(MAP))
def test_kind_maps_to_channel_ops_with_confirm_title(kind, tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    e, problems = _enq(kind, tmp_path)
    assert not problems and kind in ap.KINDS
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen.update(ch=ch, act=act, ct=ct, dry=dry_run, pl=pl)
        return {"ok": True, "state": "done"}
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    assert (seen["ch"], seen["act"]) == MAP[kind] and seen["ct"] == "제목" and seen["dry"] is False
    assert rec["stage"] in ("updated", "deleted", "taken_down")
    assert ("spec" in seen["pl"]) == (MAP[kind][1] == "update")


def test_youtube_visibility_button_kind(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    assert _enq("youtube_visibility", tmp_path)[0] is None  # spec.visibility 없으면 거부
    e, p = ap.enqueue("youtube_visibility", post_id="abcdefghijk", expected_title="제목",
                      spec={"visibility": "public"}, queue_dir=tmp_path)
    assert not p and "youtube_visibility" in ap.KINDS
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen.update(ch=ch, act=act, ct=ct, pl=pl)
        return {"ok": True, "state": "done"}
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    assert (seen["ch"], seen["act"], seen["ct"]) == ("youtube", "visibility", "제목")
    assert seen["pl"]["spec"] == {"visibility": "public"} and rec["stage"] == "visibility_set"
    bad = ap.enqueue("youtube_visibility", post_id="abcdefghijk", expected_title="제목",
                     spec={"visibility": "everyone"}, queue_dir=tmp_path)
    assert bad[0] is None


def test_confirm_title_required_and_blank_rejected(tmp_path):
    for kind in MAP:
        assert _enq(kind, tmp_path, title="  ")[0] is None
    from tools import channel_ops
    out = channel_ops.dispatch("blogger", "delete", {"post_id": "1"}, " 앞공백", dry_run=True)
    assert out["state"] == "blocked"
    assert channel_ops.dispatch("youtube", "delete", {"post_id": "x"}, "", dry_run=True)["state"] == "blocked"


def test_clip_delete_title_mismatch_fails_not_done(tmp_path, monkeypatch):
    e, _ = _enq("naver_clip_delete", tmp_path)
    from studio.uploaders import naver_clip_uploader as ncu
    from tools import channel_ops
    monkeypatch.setattr(ncu, "run_with_page", lambda fn, **k: {"ok": False, "status": "title_mismatch"})
    rec = ap.exec_channel(e, dispatch=channel_ops.dispatch, runs_dir=tmp_path / "r")
    assert rec["stage"] == "failed"


def test_youtube_delete_button_kind(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    assert "youtube_delete" in ap.KINDS
    assert _enq("youtube_delete", tmp_path, title="  ")[0] is None  # 제목 없으면 거부
    e, p = ap.enqueue("youtube_delete", post_id="abcdefghijk", expected_title="제목", queue_dir=tmp_path)
    assert not p and ap.plan_lines(e)[0].startswith("[계획] youtube purge abcdefghijk")
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen.update(ch=ch, act=act, ct=ct, dry=dry_run, pl=pl)
        return {"ok": True, "state": "done"}
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    assert (seen["ch"], seen["act"], seen["ct"], seen["dry"]) == ("youtube", "purge", "제목", False)
    assert "spec" not in seen["pl"] and rec["stage"] == "purged"
    # 가드가 막으면(공개 영상·제목 불일치 등) done 이 아니라 failed
    bad = ap.exec_channel(e, dispatch=lambda *a, **k: {"ok": False, "state": "failed", "error": "공개 상태"},
                          runs_dir=tmp_path / "r2")
    assert bad["stage"] == "failed"


def test_legacy_naver_delete_unchanged(tmp_path):
    e, p = ap.enqueue("naver_blog_delete", post_id="123456", expected_title="t", queue_dir=tmp_path)
    assert not p and e["kind"] == "naver_blog_delete"
    assert ap.plan_lines(e)[0].startswith("[계획] 네이버 블로그 글 삭제")


def test_describe_state_labels_test_vs_draft():
    from tools import tg_publish_approval as tg
    base = {"kind": "naver_blog_update", "post_id": "1", "expected_title": "[TEST] 글"}
    assert tg.describe(base)["state"] == "테스트 글 수정"
    assert tg.describe({**base, "expected_title": "글", "mode": "draft"})["state"] == "초안 수정(공개 아님)"
    assert tg.describe({"kind": "youtube_delete", "post_id": "x", "expected_title": "[TEST] a"})["state"].startswith("영구삭제")


def test_naver_clip_update_button_kind(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    assert "naver_clip_update" in ap.KINDS
    assert _enq("naver_clip_update", tmp_path, title="  ")[0] is None
    e, p = ap.enqueue("naver_clip_update", post_id="123456", expected_title="제목", spec={"title": "새 제목"}, queue_dir=tmp_path)
    assert not p
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen.update(ch=ch, act=act, ct=ct, dry=dry_run, pl=pl)
        return {"ok": True, "state": "done"}
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    assert (seen["ch"], seen["act"], seen["ct"], seen["dry"]) == ("naver_clip", "update", "제목", False)
    assert seen["pl"]["spec"] == {"title": "새 제목"} and "draft" not in seen["pl"] and rec["stage"] == "updated"
    bad = ap.exec_channel(e, dispatch=lambda *a, **k: {"ok": False, "state": "failed"}, runs_dir=tmp_path / "r2")
    assert bad["stage"] == "failed"


def test_naver_blog_draft_flag_passed(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    e, p = ap.enqueue("naver_blog_update", post_id="111111", expected_title="[TEST] 초안", spec={"draft": True, "title": "[TEST] 새"}, queue_dir=tmp_path)
    assert not p
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen.update(pl=pl)
        return {"ok": True, "state": "done", "no_url_ok": True}
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    assert seen["pl"]["draft"] is True and "draft" not in seen["pl"]["spec"] and rec["stage"] == "updated"


def test_naver_blog_draft_guards(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    called = []
    fake = lambda *a, **k: called.append(1) or {"ok": True}  # noqa: E731
    for pid, title in (("224532948963", "[TEST] x"), ("111111", "일반 제목")):
        e, _ = ap.enqueue("naver_blog_update", post_id=pid, expected_title=title, spec={"draft": True, "title": "[TEST] n"}, queue_dir=tmp_path)
        rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
        assert rec["stage"] == "failed"
    assert not called


def test_dump_form_is_read_only_and_writes_file(tmp_path, monkeypatch):
    from tools import naver_blog_ops as nbo

    class Loc:
        def __init__(s, n): s.n = n
        def count(s): return s.n
        @property
        def first(s): return s
        def evaluate(s, js): return "<div/>"

    class Fr:
        def locator(s, sel): return Loc(1)

    monkeypatch.setattr(nbo, "_draft_go_write", lambda page, blog_id: Fr())
    monkeypatch.setattr(nbo, "_open_draft_panel", lambda page, fr: None)
    out = tmp_path / "d.json"
    res = nbo.dump_form(out, page_fn=lambda fn: fn(object()))
    assert res["ok"] and out.is_file() and "count_btn" in out.read_text(encoding="utf-8")


# ---- [TEST] 더미 private 업로드 면제 (주열님 컨펌 2026-12-28) ----
def _dummy_meta(tmp_path, title):
    m = tmp_path / "meta.txt"
    m.write_text(f"[제목]\n{title}\n\n[설명]\n테스트 더미\n\n[고정댓글]\n테스트\n", encoding="utf-8")
    return m


def _boom(*a, **k):
    raise AssertionError("QA must not run for dummy")


def test_dummy_private_exempt_and_forced_private(tmp_path):
    vid = ap.TEST_DUMMY_VIDEO
    if not vid.is_file():
        pytest.skip("dummy mp4 없음")
    m = _dummy_meta(tmp_path, ap.TEST_DUMMY_TITLE + " 비공개")
    e, probs = ap.enqueue("econ_youtube", video=vid, meta=m, visibility="private", queue_dir=tmp_path,
                          jitter=_boom, audio=_boom)
    assert not probs and e["test_dummy"] and e["visibility_first"] == "private"
    assert ap.entry_is_test_dummy(e)
    cmd = ap.econ_upload_cmd(e)
    assert cmd[cmd.index("--visibility") + 1] == "private"
    from tools import tg_publish_approval as tg
    assert "공개 안 됨" in tg.describe(e)["state"]
    ap.write_json(ap.run_path(e["id"], tmp_path), {"id": e["id"], "stage": "unlisted_done", "public_at": "2000-01-01T00:00:00"})
    assert ap.exec_econ_public(e, runs_dir=tmp_path, runner=_boom)["stage"] == "unlisted_done"


@pytest.mark.parametrize("title,vis", [("[TEST] 20261228 FULL E2E x", "unlisted"), ("[TEST] 20261228 FULL E2E x", "public"),
                                       ("[TEST] 다른 제목", "private"), ("일반 제목", "private"), ("[TEST] 20261228 FULL E2E x", None)])
def test_dummy_exemption_denied_otherwise(tmp_path, title, vis):
    vid = ap.TEST_DUMMY_VIDEO
    if not vid.is_file():
        pytest.skip("dummy mp4 없음")
    assert not ap.is_test_dummy(vid, title, vis)
    m = _dummy_meta(tmp_path, title)
    called = []
    ap.enqueue("econ_youtube", video=vid, meta=m, visibility=vis, queue_dir=tmp_path,
               jitter=lambda v: called.append(1) or {"ok": True}, audio=lambda v: called.append(1) or {"issues": []})
    assert called  # 일반 경로는 QA 가 그대로 돈다


def test_other_video_never_exempt(tmp_path):
    v = tmp_path / "other.mp4"
    v.write_bytes(b"x")
    assert not ap.is_test_dummy(v, ap.TEST_DUMMY_TITLE, "private")
    assert not ap.entry_is_test_dummy({"kind": "econ_youtube", "test_dummy": True, "video": str(v),
                                       "title": ap.TEST_DUMMY_TITLE, "visibility_first": "private"})


def test_uploader_gate_exemption_conditions():
    import youtube_uploader as yu
    t = yu.TEST_DUMMY_VIDEO
    title = yu.TEST_DUMMY_TITLE
    assert yu.is_test_dummy_private(t, title + "a", "private")
    assert not yu.is_test_dummy_private(t, title, "public")
    assert not yu.is_test_dummy_private(t, title, "unlisted")
    assert not yu.is_test_dummy_private(t, "일반", "private")
    assert not yu.is_test_dummy_private(Path("other.mp4"), title, "private")


def test_dv_item_text_variant_fallback_and_menu_dump():
    import youtube_uploader as yu
    assert any("text-matches" in s for s in yu.DV_ITEM)  # 메뉴 문구 변형 폴백
    assert "innerText" in yu.DV_MENU_DUMP_JS  # 실패 시 읽기 전용 메뉴 덤프


def test_dv_item_exact_delete_menu_item():
    import youtube_uploader as yu
    exact = [s for s in yu.DV_ITEM if "/^\\s*삭제\\s*$/" in s]
    assert any(s.startswith("tp-yt-paper-item") for s in exact)
    assert any(s.startswith("[role=menuitem]") for s in exact)
    # 정확 일치 정규식은 '삭제'만 통과, 실측 menu_dump 의 다른 항목은 통과 못 한다
    import re
    rx = re.compile(r"^\s*삭제\s*$")
    assert rx.match(" 삭제\n")
    assert not any(rx.match(t) for t in ["오프라인 저장", "광고", "동영상 아이디어 브레인스토밍"])


@pytest.mark.parametrize("kind", ["blogger_update", "blogger_delete"])
def test_blogger_buttons_accept_real_looking_post_id(kind, tmp_path, monkeypatch):
    """실제 postId(숫자 18자리형)로 enqueue→exec_channel 이 정상 실행(가짜 ID 아님)."""
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    pid = "4821937465019283746"
    e, problems = ap.enqueue(kind, post_id=pid, expected_title="[TEST] 20261228 FINAL E2E",
                             spec={"title": "[TEST] 20261228 FINAL E2E", "html": "<p>x</p>"}, queue_dir=tmp_path)
    assert not problems
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen.update(pl=pl, ct=ct, dry=dry_run)
        return {"ok": True, "state": "done"}
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    assert seen["ct"] == "[TEST] 20261228 FINAL E2E" and seen["dry"] is False
    assert pid in str(seen["pl"]) and rec["stage"] in ("updated", "deleted")


def _mode_seen(tmp_path, monkeypatch, **kw):
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    e, p = ap.enqueue("naver_blog_update", post_id="123456", expected_title="제목", spec={"title": "n"},
                      queue_dir=tmp_path, **kw)
    assert not p
    seen = {}

    def fake(ch, act, pl, ct, dry_run=True, mode="draft"):
        seen["mode"] = mode
        return {"ok": True, "state": "done"}
    ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path / "r")
    return e, seen["mode"]


def test_naver_blog_update_default_stays_draft(tmp_path, monkeypatch):
    e, mode = _mode_seen(tmp_path, monkeypatch)
    assert mode == "draft" and "mode" not in e


def test_naver_blog_update_explicit_live(tmp_path, monkeypatch):
    e, mode = _mode_seen(tmp_path, monkeypatch, mode="live", id_suffix="r2")
    assert mode == "live" and e["id"].endswith("_r2")
