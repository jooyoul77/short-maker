"""#286 네이버 클립 업로더 단일화·셀렉터·게이트 테스트 (브라우저·네트워크 없음)."""
import json
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from studio.uploaders import naver_clip_uploader as u  # noqa: E402

REQUIRED = ["popup_close", "entry", "entry_menu", "file_input", "description", "ai_use", "draft", "publish"]
PLACEHOLDER = re.compile(r"TODO|xxx|셀렉터|FIXME", re.I)


def test_sel_required_keys_and_shape():
    for k in REQUIRED:
        assert k in u.SEL, k
    for k, v in {**u.SEL, **u.CANDIDATES}.items():
        assert isinstance(v, list) and v and len(v) <= 3, k
        for s in v:
            assert isinstance(s, str) and s.strip() == s and s, (k, s)


def _balanced(s: str) -> bool:
    return (s.count("[") == s.count("]") and s.count("(") == s.count(")")
            and s.count("'") % 2 == 0 and s.count('"') % 2 == 0)


def test_selector_syntax():
    for k, v in {**u.SEL, **u.CANDIDATES}.items():
        for s in v:
            assert _balanced(s), (k, s)
            assert not PLACEHOLDER.search(s), (k, s)
            for m in re.finditer(r"\[class\*=([^\]]*)\]", s):
                assert m.group(1).strip(), (k, s)
            assert s.count(":has-text(") == s.count(":has-text(") and (":has-text(" not in s or s.count(")") >= 1)


def test_sel_candidates_disjoint():
    assert not set(u.SEL) & set(u.CANDIDATES)


def test_resolve_mode_mapping():
    ns = lambda **k: types.SimpleNamespace(**k)  # noqa: E731
    assert u.resolve_mode(ns(login_check=True)) == "login_check"
    assert u.resolve_mode(ns(dry_run=True)) == "dry_run"
    assert u.resolve_mode(ns(dump_form=True, video="a.mp4")) == "dump_form"
    assert u.resolve_mode(ns(spec="s.json")) == "review"
    assert u.resolve_mode(ns(spec="s.json", publish=False)) == "review"
    assert u.resolve_mode(ns(spec="s.json", publish=True)) == "publish"
    assert u.resolve_mode(ns(qa_only=True, spec="s.json")) == "qa"
    assert u.resolve_mode(ns(dump=True)) == "login_check"
    ap = u.build_parser()
    for argv, want in ((["--spec", "x"], "review"), (["--spec", "x", "--publish"], "publish"),
                       (["--dump-form", "--video", "a.mp4"], "dump_form")):
        assert u.resolve_mode(ap.parse_args(argv)) == want
    with pytest.raises(SystemExit):
        ap.parse_args(["--dump-form", "--publish"])


def test_publish_gate_needs_all_keys():
    full = {k: ["button.x"] for k in ("category1", "category2", "cover", "cover_item", "publish")}
    assert u.publish_allowed(full, skipped=[])[0]
    for k in u.PUBLISH_KEYS:
        part = {x: v for x, v in full.items() if x != k}
        ok, why = u.publish_allowed(part)
        assert not ok and why, k
    assert not u.publish_allowed(full, skipped=["category"])[0]
    assert not u.publish_allowed(full, skipped=["cover"])[0]


def test_current_sel_publish_state_matches_skipped():
    ok, _ = u.publish_allowed()
    sk = u.skip_fields()
    assert ok == ("category" not in sk and "cover" not in sk and all(u.SEL.get(k) for k in u.PUBLISH_KEYS))


def test_forbidden_clicks():
    for t in ("등록", "임시저장", "임시 저장", "발행", "게시", "다시 보지 않기", "오늘 하루 보지 않기"):
        assert u.is_forbidden_click(t), t
    for t in ("취소", "닫기", "동영상 업로드", "업로드", "1차 카테고리", "AI 활용 설정", "쇼핑커넥트"):
        assert not u.is_forbidden_click(t), t


def test_report_path_single_source():
    assert u.REPORT_NAME == "naver_clip_upload_report.json"
    src = (ROOT / "studio" / "uploaders" / "naver_clip_uploader.py").read_text(encoding="utf-8")
    assert "naver_clip_uploader_report.json" not in src
    import youtube_uploader as yu
    assert yu.REPORT_DIR == ROOT / "rendered"


def test_report_normalized_published_false():
    r = u.normalize_report({"mode": "review", "status": "review_ready", "ok": True})
    for k in u.REPORT_KEYS:
        assert k in r
    assert r["published"] is False and r["public_url"] is None and r["steps"] == []


def test_exit_codes():
    assert u.exit_code({"ok": True}) == 0
    assert u.exit_code({"status": "needs_login"}) == 2 and u.exit_code({"status": "clip_upload_blocked"}) == 2
    assert u.exit_code({"status": "needs_verification"}) == 3
    assert u.exit_code({"status": "blocked"}) == 4 and u.exit_code({"status": "timeout"}) == 5
    assert u.exit_code({"status": "publish_blocked_selectors"}) == 1 and u.exit_code({"status": "limit_reached"}) == 1


def test_tools_wrapper_is_thin():
    src = (ROOT / "tools" / "naver_clip_uploader.py").read_text(encoding="utf-8")
    assert "sync_playwright" not in src and "playwright" not in src and "page." not in src
    assert "studio.uploaders" in src and "naver_clip_uploader" in src
    assert len(src.splitlines()) <= 80


def test_build_payload_regressions():
    p = u.build_payload(Path("a.mp4"), None, title="가" * 120, description="d")
    assert len(p["title"]) == 100
    p = u.build_payload(Path("a.mp4"), None, title="t", description="d", tags=",".join(f"#t{i}" for i in range(35)))
    assert len(p["hashtags"]) == 30
    p = u.build_payload(Path("a.mp4"), None, title="t", description="d", tags="#" + "가" * 25)
    assert len(p["hashtags"][0]) == 20
    p = u.build_payload(Path("a.mp4"), None, title="t", description="가" * 3500)
    assert len(p["clip_text"]) == 3000


def test_validate_spec_review_vs_strict(tmp_path):
    v = tmp_path / "a.mp4"
    v.write_bytes(b"x")
    s = {"video": str(v), "description": "설명 #태그", "category1": "리빙, 홈", "category2": "x"}
    assert u.validate_spec(dict(s), strict=False) == []
    assert any("product_name" in e for e in u.validate_spec(dict(s), strict=True))


# ---- C-3: 리빙픽 연동(실행 없이)
def test_make_clip_spec(tmp_path):
    from studio.pipeline import focus_short
    f = tmp_path / "x_final.mp4"
    f.write_bytes(b"v")
    spec = focus_short.make_clip_spec({"narration": "n", "title": "제목", "product_name": "실링기"}, f, None, tmp_path)
    d = json.loads(spec.read_text(encoding="utf-8"))
    assert spec.name == "x_clip_spec.json" and d["product_name"] == "실링기" and d["video"] == str(f)
    spec2 = focus_short.make_clip_spec({"narration": "n", "title": "제목"}, f, None, tmp_path)
    assert json.loads(spec2.read_text(encoding="utf-8"))["product_name"] == ""


def test_clip_publish_flag_locked(capsys):
    from studio.pipeline import focus_short
    assert focus_short.main(["no.json", "--clip-publish"]) == 2
    assert "clip_publish_locked" in capsys.readouterr().out


def test_worker_auto_clip_gates(tmp_path, monkeypatch):
    from studio import worker
    q = tmp_path / "q"
    (q / "rendered").mkdir(parents=True)
    calls = []
    monkeypatch.setattr(worker.subprocess, "run", lambda *a, **k: calls.append(a) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    assert worker.auto_clip_after_render(q, {"output_name": "x"}, {}, None)["status"] == "skipped"
    r = worker.auto_clip_after_render(q, {"output_name": "x", "auto_upload_clip": True, "clip_publish": True}, {}, None)
    assert r["status"] == "locked" and r["reason"] == "clip_publish_locked" and calls == []
    assert json.loads((q / "rendered" / "x_auto_clip.json").read_text(encoding="utf-8"))["status"] == "locked"


def test_publish_gate_needs_product_when_spec_has_one():
    """상품명이 있는 스펙은 쇼핑커넥트 상품 선택 셀렉터까지 검증된 뒤에만 등록한다(상품 링크 누락 방지)."""
    full = {k: ["button.x"] for k in ("category1", "category2", "cover", "cover_item", "publish")}
    ok, why = u.publish_allowed(full, skipped=[], need_product=True)
    assert not ok and any("product" in w for w in why)
    full.update({"product_tag": ["button.tag"], "product_pick": ["button.pick"]})
    assert u.publish_allowed(full, skipped=[], need_product=True)[0]
    assert u.publish_allowed(full, skipped=[])                 # 상품 미지정이면 예전과 같다


def test_current_sel_publish_with_product_matches_product_keys():
    ok, _ = u.publish_allowed(need_product=True)
    assert ok == (all(u.SEL.get(k) for k in u.PUBLISH_KEYS) and bool(u.SEL.get("product_tag") and u.SEL.get("product_pick")))
