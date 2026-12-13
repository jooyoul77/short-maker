"""네이버 클립 업로더 순수 함수 테스트 (네트워크·브라우저·playwright 불필요)."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import naver_clip_uploader as u  # noqa: E402
import youtube_uploader as yu  # noqa: E402

META = ROOT / "docs" / "orders" / "wrap_cutter_v1_real_meta.txt"


def _meta():
    return yu.parse_meta(META.read_text(encoding="utf-8-sig"))


def test_payload_from_meta():
    m = _meta()
    p = u.build_payload(Path("a.mp4"), m)
    assert p["title"] == m["title"].strip() and p["title"].startswith("랩 뜯다")
    assert "자석 슬라이딩 랩 커터기예요" in p["description"]
    assert "고정댓글 미사용" in p["warnings"]
    assert "#주방꿀템" in p["hashtags"] and "#살림템" in p["hashtags"]
    assert p["clip_text"].startswith("랩 뜯다") and "#" not in p["clip_text"].splitlines()[0]


def test_tags_limit_dedup_truncate():
    p = u.build_payload(Path("a.mp4"), None, title="t", description="d",
                        tags=",".join(f"#t{i}" for i in range(35)))
    assert len(p["hashtags"]) == 30 and any("30개" in w for w in p["warnings"])
    p = u.build_payload(Path("a.mp4"), None, title="t", description="d", tags="#가나,#가나, 가나")
    assert p["hashtags"] == ["#가나"]
    p = u.build_payload(Path("a.mp4"), None, title="t", description="d", tags="#" + "가" * 20)
    assert len(p["hashtags"][0]) == 20 and any("절단" in w for w in p["warnings"])


def test_title_cut():
    p = u.build_payload(Path("a.mp4"), None, title="가" * 120, description="d")
    assert len(p["title"]) == 100 and any("120" in w for w in p["warnings"])


def test_payload_passthrough():
    p = u.build_payload(Path("a.mp4"), None, title="t", description="d", product="실링기",
                        product_link="https://x.y/z", cover_index=3, ai_use=False)
    assert (p["product"], p["product_link"], p["cover_index"], p["ai_use"]) == ("실링기", "https://x.y/z", 3, False)


def test_clip_text_limit():
    p = u.build_payload(Path("a.mp4"), None, title="t", description="가" * 3500)
    assert len(p["clip_text"]) == 3000 and any("3000" in w for w in p["warnings"])


def test_classify_page():
    c = u.classify_page
    assert c("https://nid.naver.com/nidlogin.login?mode=form", "") == "needs_login"
    assert c("https://clipcreators.naver.com/x", "2단계 인증이 필요합니다") == "needs_verification"
    assert c("https://clipcreators.naver.com/x", "자동 입력 방지 문자를 입력하세요") == "needs_verification"
    assert c("https://clipcreators.naver.com/x", "접근이 제한되었습니다") == "blocked"
    assert c("https://clipcreators.naver.com/web/upload", "업로드") == "ok"


def test_video_ok():
    assert u.video_ok({"w": 1080, "h": 1920})[0]
    ok, why = u.video_ok({"w": 1920, "h": 1080})
    assert not ok and why
    ok, why = u.video_ok({"w": 1080, "h": 1920, "bytes": 2000}, max_bytes=1000)
    assert not ok and "용량" in why[0]


def test_plan_steps_fixed():
    assert u.plan_steps({}) == ["login_check", "open_upload", "attach_video", "wait_upload",
                                "fill_fields", "pick_cover", "attach_product", "review_or_publish"]


def test_no_toplevel_playwright_import():
    src = (ROOT / "tools" / "naver_clip_uploader.py").read_text(encoding="utf-8")
    assert not re.search(r"^(import|from)\s+playwright", src, re.M)


def test_cli_modes_exclusive():
    import pytest
    ap = u.build_parser()
    a = ap.parse_args(["--video", "x.mp4", "--dry-run"])
    assert a.dry_run and not a.publish and not a.login_check
    assert ap.parse_args(["--login-check"]).login_check
    assert ap.parse_args(["--video", "x.mp4", "--publish"]).publish
    assert not ap.parse_args(["--video", "x.mp4"]).publish          # 기본은 게시 꺼짐
    with pytest.raises(SystemExit):
        ap.parse_args(["--dry-run", "--publish"])
