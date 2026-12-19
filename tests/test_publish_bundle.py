"""#405 통합 퍼블리셔(리빙픽 쇼츠 유튜브+리틀리) — 계획·가드·단계 오케스트레이션. 네트워크·브라우저·유튜브 0."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import littly_sync as lts  # noqa: E402
import publish_bundle as pb  # noqa: E402
import youtube_uploader as yu  # noqa: E402

MIB = 1024 * 1024
META = {
    "title": "현관문 열면 방이 다 보인다? 까르데코 가림막 커튼 11,520원",
    "description": "짧은 소개\n\n👉 채널 프로필(litt.ly/livingpick26) → [28번]",
    "pinned_comment": "👉 [28번] 테스트 상품 · 11,520원",
    "product_number": "28",
    "coupang_link": "https://link.coupang.com/a/test28",
    "tags": ["현관가림막"], "hashtags": "#현관가림막", "language": "",
}


@pytest.fixture(autouse=True)
def _isolate(tmp_path, monkeypatch):
    """리포트·원장·리틀리 리포트가 실제 저장소를 건드리지 않게 임시 폴더로 돌린다."""
    rep = tmp_path / "rendered"
    rep.mkdir()
    monkeypatch.setattr(yu, "REPORT_DIR", rep)
    monkeypatch.setattr(lts, "REPORT_PATH", rep / "littly_sync_report.json")
    monkeypatch.setattr(pb, "LEDGER_PATH", tmp_path / "state" / "ledger.json")
    return tmp_path


def plan(**kw):
    base = dict(episode="demo_v1", number=28, card_name="까르데코 현관문 가림막 커튼", url="https://link.coupang.com/a/x",
                price="11520", video=Path("/tmp/demo_v1_final.mp4"), video_bytes=5 * MIB, meta=META,
                meta_errors=[], existing_numbers=[], upload_report={}, ledger={"items": {}}, only="youtube,littly,studio")
    base.update(kw)
    return pb.build_plan(**base)


# ------------------------------------------------------------------ 값 규칙
def test_needs_encode_boundary():
    assert pb.needs_encode(20 * MIB - 1) is False
    assert pb.needs_encode(20 * MIB) is True
    assert pb.needs_encode(28 * MIB) is True


def test_clamp_crf_keeps_23_25():
    assert pb.clamp_crf(20) == 23
    assert pb.clamp_crf(24) == 24
    assert pb.clamp_crf(30) == 25


def test_ffmpeg_cmd_has_upload_settings():
    cmd = pb.ffmpeg_cmd(Path("a.mp4"), Path("out/a_upload.mp4"), 24)
    assert cmd[0] == "ffmpeg" and "a.mp4" in cmd and str(Path("out/a_upload.mp4")) in cmd
    assert cmd[cmd.index("-crf") + 1] == "24"
    assert "libx264" in cmd and "faststart" in cmd[cmd.index("-movflags") + 1]
    assert cmd[cmd.index("-b:a") + 1] == "96k"


def test_card_title_variants():
    """카드 제목은 `[NN] 이모지 이름` — 가격은 넣지 않는다(2026-12-18 확정, 배지가 보여 준다)."""
    assert pb.card_title(27, "까르데코 커튼", 11520, "🚪") == "[27] 🚪 까르데코 커튼"
    assert pb.card_title(7, "상품", "9900") == "[07] 상품"
    assert pb.card_title(7, "상품") == "[07] 상품"
    assert pb.card_title(7, "상품 (9,900원)", 9900) == "[07] 상품"          # 이름에 붙어 와도 뗀다
    assert pb.card_title(7, "물티슈 (2개입)") == "[07] 물티슈 (2개입)"      # 이름 자체 괄호는 보존
    with pytest.raises(ValueError):
        pb.card_title(7, "   ")


def test_subid_url_rules():
    assert pb.subid_url("https://link.coupang.com/a/x", 28) == "https://link.coupang.com/a/x?subId=lp28"
    assert pb.subid_url("https://link.coupang.com/a/x?subId=lp01", 28).endswith("subId=lp01")
    assert pb.subid_url("https://smartstore.naver.com/x", 28) == "https://smartstore.naver.com/x"


def test_published_url_ignores_dry_run():
    assert pb.published_url({"url": "https://youtube.com/shorts/x"}) == "https://youtube.com/shorts/x"
    assert pb.published_url({"url": "https://youtube.com/shorts/x", "dry_run": True}) is None
    assert pb.published_url({}) is None


def test_ledger_hit_episode_and_number():
    led = {"items": {"demo_v1": {"number": 27, "url": "u", "status": "done"}}}
    assert pb.ledger_hit(led, "demo_v1", None)["key"] == "demo_v1"
    assert pb.ledger_hit(led, "other", 27)["key"] == "demo_v1"
    assert pb.ledger_hit(led, "other", 28) is None
    assert pb.ledger_hit({"items": {"x": {"number": 5, "status": "failed"}}}, "x", None) is None


def test_record_ledger_roundtrip(tmp_path):
    led = pb.load_ledger()
    pb.record_ledger(led, {"episode": "demo_v1", "number": 28, "status": "done"})
    again = pb.load_ledger()
    assert again["items"]["demo_v1"]["number"] == 28
    assert json.loads((tmp_path / "state" / "ledger.json").read_text(encoding="utf-8"))["schema"]


# ------------------------------------------------------------------ 계획
def test_plan_happy_path_steps_order():
    p = plan()
    assert p["blockers"] == []
    assert [s["name"] for s in p["steps"]] == ["encode", "youtube", "littly", "studio_check"]
    assert p["steps"][0]["state"] == "skip"                     # 5MiB 는 재인코딩 없음
    yt = p["steps"][1]
    assert yt["playlist"] == "오늘의 리빙픽 제품 쇼츠" and yt["ai_label"] == "yes" and yt["visibility"] == "public"
    lt = p["steps"][2]
    assert lt["title"] == "[28] 까르데코 현관문 가림막 커튼"          # 가격 없음
    assert lt["price"] == "11520"                                    # 가격은 배지용으로 남는다
    assert lt["url"] == "https://link.coupang.com/a/x?subId=lp28"


def test_plan_encode_when_big():
    p = plan(video_bytes=28 * MIB)
    assert p["steps"][0]["name"] == "encode" and p["steps"][0]["state"] == "planned"
    assert p["steps"][0]["out"].endswith("_upload.mp4")
    assert any("재인코딩" in w for w in p["warnings"])


def test_plan_blocks_on_meta_errors():
    p = plan(meta_errors=["[제목] 섹션이 비어 있음"])
    assert any("메타" in b for b in p["blockers"])


def test_plan_blocks_without_video():
    assert any("--video" in b for b in plan(video=None)["blockers"])


def test_plan_blocks_already_uploaded_unless_force():
    rep = {"url": "https://youtube.com/shorts/abcdEFGHijk", "status": "published"}
    p = plan(upload_report=rep)
    assert any("이미 업로드" in b for b in p["blockers"])
    assert plan(upload_report=rep, force=True)["blockers"] == []


def test_plan_blocks_ledger_hit_unless_force():
    led = {"items": {"demo_v1": {"number": 28, "url": "u", "status": "done"}}}
    assert any("발행 기록" in b for b in plan(ledger=led)["blockers"])
    assert plan(ledger=led, force=True)["blockers"] == []


def test_plan_ledger_hit_does_not_block_littly_repair():
    """유튜브는 이미 나갔고 리틀리만 다시 할 때는 원장이 막지 않는다(번호 중복 검사는 따로)."""
    led = {"items": {"demo_v1": {"number": 28, "url": "u", "status": "partial"}}}
    p = plan(ledger=led, only="littly")
    assert p["blockers"] == []
    assert [s["name"] for s in p["steps"]] == ["littly"]


def test_plan_blocks_existing_littly_number():
    p = plan(existing_numbers=[27, 28], only="littly")
    assert any("리틀리 [28]" in b for b in p["blockers"])


def test_plan_studio_only_needs_url():
    assert any("--video-url" in b or "영상 주소" in b for b in plan(only="studio")["blockers"])
    p = plan(only="studio", video_url="https://youtube.com/shorts/abcdEFGHijk", number=None, card_name="")
    assert p["blockers"] == []
    assert [s["name"] for s in p["steps"]] == ["studio_check"]


def test_plan_only_alias_and_unknown():
    assert plan(only="studio")["only"] == ["studio_check"]
    assert any("모르는 단계" in b for b in plan(only="bogus")["blockers"])


def test_plan_number_missing_blocks_littly():
    assert any("--number" in b for b in plan(number=None, only="littly")["blockers"])


def test_plan_title_duplicate_warning():
    led = {"items": {"old_v1": {"number": 3, "title": META["title"], "status": "done"}}}
    p = plan(ledger=led)
    assert any("같은 제목" in w for w in p["warnings"])


# ------------------------------------------------------------------ 실행(가짜 러너)
class FakeRun:
    """argv 를 보고 유튜브 리포트 파일을 만들거나 littly·클립 리포트를 흉내 낸다."""

    def __init__(self, ep, upload=(0, "published", "https://youtube.com/shorts/abcdEFGHijk"),
                 littly_code=0, studio_code=0, extras_missing=None,
                 clip_code=0, clip_status="published", clip_published=True, clip_video=None):
        self.calls = []
        self.ep = ep
        self.upload = upload
        self.littly_code = littly_code
        self.studio_code = studio_code
        self.extras_missing = extras_missing or []
        self.clip_code = clip_code
        self.clip_status = clip_status
        self.clip_published = clip_published
        self.clip_video = clip_video

    def __call__(self, argv, timeout=None):
        self.calls.append(argv)
        joined = " ".join(argv)
        if argv and argv[0] == "ffmpeg":
            Path(argv[-1]).parent.mkdir(parents=True, exist_ok=True)
            Path(argv[-1]).write_bytes(b"x" * (3 * MIB))
            return 0, ""
        if pb.CLIP_MODULE in joined:
            video = self.clip_video
            if video is None and "--spec" in argv:
                try:
                    video = json.loads(Path(argv[argv.index("--spec") + 1]).read_text(encoding="utf-8"))["video"]
                except (OSError, ValueError, KeyError):
                    video = None
            rep = {"ok": self.clip_code == 0, "status": self.clip_status, "mode": "login_check" if "--login-check" in argv else "publish",
                   "published": bool(self.clip_published), "public_url": "https://naver.me/ABCdef123" if self.clip_published else None,
                   "payload": {"video": Path(video).name if video else ""}}
            (yu.REPORT_DIR / pb.CLIP_REPORT_NAME).write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
            return self.clip_code, json.dumps(rep, ensure_ascii=False)
        if "youtube_uploader.py" in joined and "--fix-extras" in argv:
            vid = yu.video_id_of(argv[argv.index("--fix-extras") + 1]) or "studio"
            (yu.REPORT_DIR / f"{vid}_upload_report.json").write_text(json.dumps(
                {"ok": self.studio_code == 0, "status": "extras_ok" if self.studio_code == 0 else "extras_unverified",
                 "state": {"playlist": "오늘의 리빙픽 제품 쇼츠", "ai_label": True}}, ensure_ascii=False), encoding="utf-8")
            return self.studio_code, "{}"
        if "youtube_uploader.py" in joined:
            code, status, url = self.upload
            rep = {"ok": code == 0, "status": status, "url": url, "dry_run": False,
                   "extras": {"playlist": True, "ai_label": True, "paid_promo": True},
                   "extras_missing": self.extras_missing, "pinned_comment": True}
            (yu.REPORT_DIR / f"{self.ep}_upload_report.json").write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
            return code, json.dumps(rep, ensure_ascii=False)
        if "littly_sync.py" in joined:
            (lts.REPORT_PATH).write_text(json.dumps({"image": "https://cdn.litt.ly/images/abc"}, ensure_ascii=False),
                                         encoding="utf-8")
            return self.littly_code, "저장 완료"
        raise AssertionError(f"예상 밖 호출: {argv}")


def args(*extra):
    return pb.build_parser().parse_args(["--video", "/tmp/demo_v1_final.mp4", "--card-title", "까르데코 커튼",
                                         "--price", "11520", "--url", "https://link.coupang.com/a/x", *extra])


def test_plan_only_never_calls_runner(monkeypatch, tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    fake = FakeRun("demo_v1")
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(tmp_path / "m.txt"), "--card-title", "커튼"])
    (tmp_path / "m.txt").write_text("[제목]\nT\n\n[설명]\nD\n\n[상품번호]\n28\n", encoding="utf-8")
    code = pb.run(a, runner=fake)
    assert code == pb.EXIT_OK and fake.calls == []


def test_approve_runs_all_steps(monkeypatch, tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT 제목\n\n[설명]\nD\n\n[고정댓글]\nC\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1")
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                      "--card-title", "까르데코 커튼", "--price", "11520",
                                      "--url", "https://link.coupang.com/a/x", "--approve"])
    code = pb.run(a, runner=fake)
    assert code == pb.EXIT_OK
    yt = next(c for c in fake.calls if "youtube_uploader.py" in " ".join(c) and "--fix-extras" not in c)
    assert "--playlist" in yt and yt[yt.index("--playlist") + 1] == pb.PLAYLIST
    assert yt[yt.index("--ai-label") + 1] == "yes" and yt[yt.index("--paid-promo") + 1] == "no"
    assert yt[yt.index("--visibility") + 1] == "public"
    lt = next(c for c in fake.calls if "littly_sync.py" in " ".join(c))
    assert lt[lt.index("--number") + 1] == "28"
    assert lt[lt.index("--url") + 1] == "https://link.coupang.com/a/x?subId=lp28"
    assert lt[lt.index("--title") + 1] == "[28] 까르데코 커튼"       # 제목에 가격 없음
    assert lt[lt.index("--price") + 1] == "11520"                    # 가격은 블록 price 로만
    assert any("--fix-extras" in c for c in fake.calls)
    led = pb.load_ledger()
    assert led["items"]["demo_v1"]["status"] == "done"


def test_approve_encodes_big_video_first(tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * (28 * MIB))
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT\n\n[설명]\nD\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1")
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                      "--card-title", "커튼", "--url", "https://link.coupang.com/a/x", "--approve"])
    assert pb.run(a, runner=fake) == pb.EXIT_OK
    assert fake.calls[0][0] == "ffmpeg"
    yt = next(c for c in fake.calls if "youtube_uploader.py" in " ".join(c) and "--fix-extras" not in c)
    assert yt[yt.index("--video") + 1].endswith("_upload.mp4")


def test_approve_duplicate_upload_is_skipped(tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT\n\n[설명]\nD\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1", upload=(3, "published", "https://youtube.com/shorts/abcdEFGHijk"))
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                      "--card-title", "커튼", "--url", "https://link.coupang.com/a/x",
                                      "--approve", "--force"])
    assert pb.run(a, runner=fake) == pb.EXIT_OK
    assert any("littly_sync.py" in " ".join(c) for c in fake.calls)


def test_approve_littly_failure_is_partial(tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT\n\n[설명]\nD\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1", littly_code=1)
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                      "--card-title", "커튼", "--url", "https://link.coupang.com/a/x", "--approve"])
    assert pb.run(a, runner=fake) == pb.EXIT_PARTIAL


def test_approve_needs_login_stops_after_youtube(tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT\n\n[설명]\nD\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1", upload=(2, "needs_login", None))
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                      "--card-title", "커튼", "--url", "https://link.coupang.com/a/x", "--approve"])
    assert pb.run(a, runner=fake) == pb.EXIT_LOGIN
    assert not any("littly_sync.py" in " ".join(c) for c in fake.calls)


def test_blocked_plan_exits_3_without_running(tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    (yu.REPORT_DIR / "demo_v1_upload_report.json").write_text(
        json.dumps({"url": "https://youtube.com/shorts/abcdEFGHijk", "status": "published"}), encoding="utf-8")
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT\n\n[설명]\nD\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1")
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                      "--card-title", "커튼", "--url", "https://link.coupang.com/a/x", "--approve"])
    assert pb.run(a, runner=fake) == pb.EXIT_BLOCKED
    assert fake.calls == []


def test_check_only_is_read_only_and_skips_publish(tmp_path):
    fake = FakeRun("demo_v1")
    a = pb.build_parser().parse_args(["--only", "studio", "--video-url", "https://youtube.com/shorts/abcdEFGHijk",
                                      "--check-only"])
    assert pb.run(a, runner=fake) == pb.EXIT_OK
    assert len(fake.calls) == 1 and "--fix-extras" in fake.calls[0] and "--read-only" in fake.calls[0]
    assert not any("littly_sync.py" in " ".join(c) for c in fake.calls)
    assert pb.load_ledger()["items"] == {}          # 읽기 확인은 원장에 안 남긴다


def test_summarize_table():
    assert pb.summarize([{"name": "youtube", "state": "done"}]) == ("done", pb.EXIT_OK)
    assert pb.summarize([{"state": "needs_login"}, {"state": "done"}]) == ("needs_login", pb.EXIT_LOGIN)
    assert pb.summarize([{"state": "failed"}]) == ("failed", pb.EXIT_FAIL)
    assert pb.summarize([{"state": "done"}, {"state": "failed"}]) == ("partial", pb.EXIT_PARTIAL)
    assert pb.summarize([{"state": "partial"}]) == ("partial", pb.EXIT_PARTIAL)


def test_main_rejects_bad_number(tmp_path):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x")
    assert pb.main(["--video", str(video), "--number", "0"]) == pb.EXIT_BLOCKED


# ------------------------------------------------------------------ 유튜브 업로더 연결부
def test_uploader_parses_extras_flags():
    a = yu.build_parser().parse_args(["--video", "a.mp4", "--channel", "오늘의 리빙픽",
                                      "--playlist", pb.PLAYLIST, "--ai-label", "yes", "--paid-promo", "no"])
    assert a.playlist == "오늘의 리빙픽 제품 쇼츠" and a.ai_label == "yes" and a.paid_promo == "no"
    assert yu.build_parser().parse_args(["--video", "a.mp4", "--channel", "오늘의 리빙픽"]).ai_label == "skip"


def test_uploader_video_id_and_fix_extras_guard():
    assert yu.video_id_of("https://youtube.com/shorts/abcdEFGHijk") == "abcdEFGHijk"
    a = yu.build_parser().parse_args(["--fix-extras", "https://youtube.com/shorts/abcdEFGHijk",
                                      "--channel", "오늘의 리빙픽", "--playlist", pb.PLAYLIST])
    assert yu.video_id_of(a.fix_extras) == "abcdEFGHijk"


def test_littly_subid_and_card_helpers():
    assert lts.plan_subid("https://link.coupang.com/a/x", 5) == "https://link.coupang.com/a/x?subId=lp05"
    assert lts.plan_subid("https://link.coupang.com/a/x?a=1", 5).endswith("&subId=lp05")
    assert lts.plan_subid("https://example.com/x", 5) == "https://example.com/x"


def test_direct_lane_allows_publish_bundle():
    from studio import direct_lane as dl
    spec = dl.ALLOWED_SCRIPTS.get("scripts/publish_bundle.py")
    assert spec is not None, "직행 레인 허용 목록에 scripts/publish_bundle.py 가 있어야 한다"
    for flag in ("--video", "--meta", "--number", "--card-title", "--url", "--price", "--image-file",
                 "--approve", "--force", "--only", "--video-url", "--crf", "--json-out",
                 "--clip", "--clip-spec", "--clip-product", "--clip-narration", "--clip-order",
                 "--clip-category1", "--clip-category2", "--clip-cover-index", "--clip-login-check"):
        assert flag in spec["flags"], flag


def test_littly_media_type_matches_app_bundle():
    """app.litt.ly 번들의 uploadMedia("image", …) 와 같은 타입이어야 /media 가 받는다."""
    assert lts.MEDIA_TYPE == "image"
    assert lts.subid_label(7) == "lp07" and lts.subid_label(27) == "lp27"


# ------------------------------------------------------------------ 제목-가격 분리 (2026-12-18 확정)
def test_littly_title_never_carries_price():
    """`--price` 를 줘도 리틀리 카드 제목은 `[NN] 이모지 이름` 뿐이다."""
    assert lts.strip_price_suffix("커튼 (11,520원)") == "커튼"
    assert lts.strip_price_suffix("커튼 (9,900 원)") == "커튼"
    assert lts.strip_price_suffix("커튼 [11520원]") == "커튼"
    assert lts.strip_price_suffix("커튼 (2개입)") == "커튼 (2개입)"
    assert lts.numbered_title("[28] 커튼 (11,520원)", 28) == "[28] 커튼"
    lt = plan(only="littly")["steps"][0]
    assert lt["title"] == "[28] 까르데코 현관문 가림막 커튼"
    assert "원)" not in lt["title"] and "(" not in lt["title"]


def test_approve_littly_keeps_block_price_field():
    """리틀리 블록의 price(실시간 가격 배지)는 그대로 보낸다 — 계획에도 남는다."""
    lt = plan(only="littly", price="17860")["steps"][0]
    assert lt["price"] == "17860" and lt["title"] == "[28] 까르데코 현관문 가림막 커튼"
    assert plan(only="littly", price="")["steps"][0]["title"] == "[28] 까르데코 현관문 가림막 커튼"


# ------------------------------------------------------------------ 네이버 클립 + 쇼핑커넥트 (#416)
def cspec(video=Path("/tmp/demo_v1_final.mp4"), product="까르데코 가림막 커튼",
          narration="현관문 열면 방이 다 보인다? 가림막 커튼이면 가려져요.", **kw):
    spec, _ = pb.clip_spec_from_meta(META, video, product=product, narration=narration, **kw)
    return spec


def test_clip_description_drops_youtube_only_bits():
    """클립 설명에는 리틀리 [NN] 번호·채널 프로필 줄·채널 시리즈명이 남으면 안 된다(업로더가 거부)."""
    spec = cspec()
    desc = spec["description"]
    assert desc.startswith("현관문 열면 방이 다 보인다?")
    assert "litt.ly" not in desc and "[28" not in desc and "28번" not in desc
    assert desc.rstrip().endswith("#현관가림막")          # 메타 [태그]에서 채워 넣는다
    assert pb.clip_spec_problems(spec) == []


def test_clip_spec_passes_uploader_validation(tmp_path):
    """메타 → 스펙이 업로더 `validate_spec` 과 `build_payload` 를 그대로 통과해야 한다."""
    video = tmp_path / "wrap_cutter_v1_real_final.mp4"
    video.write_bytes(b"x")
    m = yu.parse_meta((ROOT / "docs" / "orders" / "wrap_cutter_v1_real_meta.txt").read_text(encoding="utf-8-sig"))
    spec, warnings = pb.clip_spec_from_meta(m, video, product="자석 슬라이딩 랩 커터기")
    from studio.uploaders import naver_clip_uploader as clip
    assert clip.validate_spec(spec, strict=True) == []
    assert warnings == [] and "#주방꿀템" in spec["description"]
    assert len(clip.build_payload(video, None, description=spec["description"])["clip_text"]) <= 3000


def test_clip_tags_fill_and_cap():
    spec, warns = pb.clip_spec_from_meta({"title": "제목 #하나 #하나", "description": "본문"}, Path("a.mp4"))
    assert spec["description"].count("#하나") == 1 and not warns
    many = " ".join(f"#t{i}" for i in range(40))
    tags = pb.clip_tags(many)
    assert len(tags) == pb.CLIP_TAG_MAX and all(len(t) <= pb.CLIP_TAG_LEN for t in tags)


def test_plan_clip_is_opt_in_and_sits_before_studio_check():
    base = plan()
    assert "clip" not in [s["name"] for s in base["steps"]] and "clip" not in base["only"]
    p = plan(clip=True, clip_spec=cspec(), clip_spec_path=Path("/tmp/demo_v1_clip_spec.json"))
    assert [s["name"] for s in p["steps"]] == ["encode", "youtube", "littly", "clip", "studio_check"]
    assert p["blockers"] == []
    c = p["steps"][3]
    assert c["channel"] == "네이버 클립" and c["category"] == "리빙, 홈/리빙"
    assert c["product"] == "까르데코 가림막 커튼" and c["narration"] is True and c["hashtags"] >= 1
    assert plan(only="all", clip_spec=cspec())["only"] == ["youtube", "littly", "clip", "studio_check"]


def test_plan_clip_only():
    p = plan(clip=False, only="clip", clip_spec=cspec(), clip_spec_path=Path("/tmp/demo_v1_clip_spec.json"))
    assert [s["name"] for s in p["steps"]] == ["clip"] and p["blockers"] == []


def test_plan_clip_needs_spec():
    p = plan(clip=True, clip_spec=None)
    assert any("클립" in b and "스펙" in b for b in p["blockers"])


def test_plan_clip_duplicate_upload_blocks_unless_force():
    rep = {"status": "published", "published": True, "public_url": "https://naver.me/abc123",
           "payload": {"video": "demo_v1_final.mp4"}}
    assert any("이미 네이버 클립" in b for b in plan(clip=True, clip_spec=cspec(), clip_report=rep)["blockers"])
    assert plan(clip=True, clip_spec=cspec(), clip_report=rep, force=True)["blockers"] == []
    other = {**rep, "payload": {"video": "other_v1_final.mp4"}}
    assert plan(clip=True, clip_spec=cspec(), clip_report=other)["blockers"] == []
    led = {"items": {"demo_v1": {"number": 28, "url": "u", "status": "done",
                                 "clip": {"state": "done", "url": "https://naver.me/xyz"}}}}
    assert any("이미 네이버 클립" in b for b in plan(clip=True, clip_spec=cspec(), ledger=led, only="clip")["blockers"])


def test_plan_clip_warns_without_narration_or_product():
    p = plan(clip=True, clip_spec=cspec(product="", narration=""))
    assert any("클립" in w and "검수" in w for w in p["warnings"])
    assert any("쇼핑커넥트" in w for w in p["warnings"])


def test_clip_published_url_only_for_same_video():
    rep = {"published": True, "public_url": "https://naver.me/abc", "payload": {"video": "demo_v1_final.mp4"}}
    assert pb.clip_published_url(rep, Path("/x/demo_v1_final.mp4")) == "https://naver.me/abc"
    assert pb.clip_published_url(rep, Path("/x/other_final.mp4")) is None
    assert pb.clip_published_url({**rep, "published": False}) is None


def _clip_argv(video, meta, tmp_path, *extra):
    return pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--number", "28",
                                         "--card-title", "커튼", "--url", "https://link.coupang.com/a/x", *extra])


def _write_inputs(tmp_path, order=True):
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * MIB)
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT 제목\n\n[설명]\nD #테스트\n\n[고정댓글]\nC\n\n[상품번호]\n28\n", encoding="utf-8")
    if order:
        (tmp_path / "demo_v1_order.json").write_text(
            json.dumps({"product_name": "까르데코 가림막 커튼", "narration": "현관문 열면 방이 다 보인다?"},
                       ensure_ascii=False), encoding="utf-8")
    return video, meta


def _last_json(capsys):
    for line in reversed(capsys.readouterr().out.strip().splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    return {}


def test_approve_runs_clip_publish_with_order_spec(tmp_path, capsys):
    video, meta = _write_inputs(tmp_path)
    fake = FakeRun("demo_v1")
    assert pb.run(_clip_argv(video, meta, tmp_path, "--clip", "--approve"), runner=fake) == pb.EXIT_OK
    call = next(c for c in fake.calls if pb.CLIP_MODULE in " ".join(c))
    assert "--publish" in call and call[1] == "-m"
    spec_path = Path(call[call.index("--spec") + 1])
    assert spec_path.name == "demo_v1_clip_spec.json" and spec_path.is_file()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    assert (spec["product_name"], spec["category1"], spec["category2"]) == ("까르데코 가림막 커튼", "리빙, 홈", "리빙")
    assert spec["narration"].startswith("현관문") and "[28" not in spec["description"]
    assert pb.load_ledger()["items"]["demo_v1"]["clip"]["url"] == "https://naver.me/ABCdef123"
    res = _last_json(capsys)
    assert res["status"] == "done"
    clip = next(r for r in res["results"] if r["name"] == "clip")
    assert clip["state"] == "done" and clip["url"] == "https://naver.me/ABCdef123"


def test_approve_clip_needs_login_stops_cleanly(tmp_path, capsys):
    video, meta = _write_inputs(tmp_path)
    fake = FakeRun("demo_v1", clip_code=2, clip_status="clip_upload_blocked", clip_published=False)
    assert pb.run(_clip_argv(video, meta, tmp_path, "--clip", "--approve"), runner=fake) == pb.EXIT_LOGIN
    clip = next(r for r in _last_json(capsys)["results"] if r["name"] == "clip")
    assert clip["state"] == "needs_login" and "집 PC" in clip["detail"]
    assert not any("--fix-extras" in c for c in fake.calls)          # 로그인 풀리면 세부정보 확인도 안 한다


def test_approve_clip_gate_closed_is_partial(tmp_path, capsys):
    video, meta = _write_inputs(tmp_path)
    fake = FakeRun("demo_v1", clip_code=1, clip_status="publish_blocked_selectors", clip_published=False)
    assert pb.run(_clip_argv(video, meta, tmp_path, "--clip", "--approve"), runner=fake) == pb.EXIT_PARTIAL
    clip = next(r for r in _last_json(capsys)["results"] if r["name"] == "clip")
    assert clip["state"] == "partial" and "게이트" in clip["detail"]


def test_approve_clip_limit_reached_is_skip(tmp_path, capsys):
    video, meta = _write_inputs(tmp_path)
    fake = FakeRun("demo_v1", clip_code=1, clip_status="limit_reached", clip_published=False)
    assert pb.run(_clip_argv(video, meta, tmp_path, "--clip", "--approve"), runner=fake) == pb.EXIT_OK
    clip = next(r for r in _last_json(capsys)["results"] if r["name"] == "clip")
    assert clip["state"] == "skip"


def test_clip_login_check_mode(monkeypatch, tmp_path):
    fake = FakeRun("x", clip_status="login_ok", clip_published=False)
    monkeypatch.setattr(pb, "default_runner", fake)
    assert pb.main(["--only", "clip", "--clip-login-check"]) == pb.EXIT_OK
    assert fake.calls[0][1:3] == ["-m", pb.CLIP_MODULE] and "--login-check" in fake.calls[0]


def test_summarize_needs_verification():
    assert pb.summarize([{"state": "needs_verification"}]) == ("needs_verification", pb.EXIT_VERIFY)


def test_record_ledger_keeps_previous_values_on_partial_rerun(tmp_path):
    """`--only clip` 재실행은 앞선 유튜브 URL·리틀리 상태를 지우지 않는다."""
    led = {"items": {"demo_v1": {"number": 28, "url": "https://youtube.com/shorts/abcdEFGHijk",
                                 "littly": "done", "status": "partial"}}}
    pb.record_ledger(led, {"episode": "demo_v1", "number": 28, "url": None, "littly": None,
                           "clip": {"state": "done", "url": "https://naver.me/x"}, "status": "done"})
    it = led["items"]["demo_v1"]
    assert it["url"].startswith("https://youtube.com") and it["littly"] == "done"
    assert it["clip"]["url"] == "https://naver.me/x" and it["status"] == "done"


def test_approve_clip_uses_encoded_upload_file(tmp_path):
    """20MiB 이상이면 유튜브와 같은 업로드용 파일(_upload.mp4)을 클립에도 쓴다."""
    video = tmp_path / "demo_v1_final.mp4"
    video.write_bytes(b"x" * (28 * MIB))
    meta = tmp_path / "demo_v1_meta.txt"
    meta.write_text("[제목]\nT\n\n[설명]\nD #테스트\n\n[상품번호]\n28\n", encoding="utf-8")
    fake = FakeRun("demo_v1")
    a = _clip_argv(video, meta, tmp_path, "--clip", "--approve")
    assert pb.run(a, runner=fake) == pb.EXIT_OK
    call = next(c for c in fake.calls if pb.CLIP_MODULE in " ".join(c))
    spec = json.loads(Path(call[call.index("--spec") + 1]).read_text(encoding="utf-8"))
    assert spec["video"].endswith("demo_v1_final_upload.mp4")


def test_clip_duplicate_matches_reencoded_name():
    rep = {"published": True, "public_url": "https://naver.me/abc", "payload": {"video": "demo_v1_final_upload.mp4"}}
    assert pb.clip_published_url(rep, Path("/x/demo_v1_final.mp4")) == "https://naver.me/abc"


def test_approve_only_clip_retry_keeps_youtube_url(tmp_path, capsys):
    """게이트가 닫혀 부분 실패한 뒤에는 `--only clip` 로 클립만 다시 돌린다(유튜브 재업로드 없음)."""
    video, meta = _write_inputs(tmp_path)
    (yu.REPORT_DIR / "demo_v1_upload_report.json").write_text(
        json.dumps({"ok": True, "status": "published", "url": "https://youtube.com/shorts/abcdEFGHijk"},
                   ensure_ascii=False), encoding="utf-8")
    fake = FakeRun("demo_v1")
    a = pb.build_parser().parse_args(["--video", str(video), "--meta", str(meta), "--only", "clip",
                                      "--clip-product", "까르데코 커튼", "--clip-narration", "대본", "--approve"])
    assert pb.run(a, runner=fake) == pb.EXIT_OK
    assert [c for c in fake.calls if "youtube_uploader.py" in " ".join(c)] == []
    assert [c for c in fake.calls if "littly_sync.py" in " ".join(c)] == []
    it = pb.load_ledger()["items"]["demo_v1"]
    assert it["url"] == "https://youtube.com/shorts/abcdEFGHijk" and it["clip"]["url"] == "https://naver.me/ABCdef123"
