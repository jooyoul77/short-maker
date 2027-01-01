"""네이버 클립 실제 공개(live): spec.real_live=True 명시 + 승인 큐 1탭일 때만. 미명시 실제 제목은 계속 거부."""
from scripts import approved_publish as ap
from tools import channel_ops as co


def _video(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    return v


def test_real_live_enqueue_needs_flag(tmp_path):
    v = _video(tmp_path)
    e, pr = ap.enqueue("naver_clip_upload", video=str(v), title="식탁 푸드워머", mode="live",
                       spec={"description": "설명 #푸드워머"}, queue_dir=tmp_path / "q")
    assert e is None and pr
    e, pr = ap.enqueue("naver_clip_upload", video=str(v), title="식탁 푸드워머", mode="live",
                       spec={"description": "설명 #푸드워머", "real_live": True}, queue_dir=tmp_path / "q")
    assert e and e["mode"] == "live" and e["title"] == "식탁 푸드워머" and not pr


def test_real_live_needs_description(tmp_path):
    v = _video(tmp_path)
    e, pr = ap.enqueue("naver_clip_upload", video=str(v), title="식탁 푸드워머", mode="live",
                       spec={"real_live": True}, queue_dir=tmp_path / "q")
    assert e is None and pr


def test_real_live_entry_is_not_auto_test(tmp_path):
    v = _video(tmp_path)
    e, _ = ap.enqueue("naver_clip_upload", video=str(v), title="식탁 푸드워머", mode="live",
                      spec={"description": "설명 #a", "real_live": True}, queue_dir=tmp_path / "q")
    assert not ap.is_safe_auto_test(e)   # 자동 승인 경로 금지 — 1탭만


def test_channel_ops_real_live_guard():
    assert co._clip_live_ok("create", {"title": "실제", "description": "설명", "real_live": True}, "") is None
    assert co._clip_live_ok("create", {"title": "실제", "description": "", "real_live": True}, "") is not None
    assert co._clip_live_ok("create", {"title": "실제", "description": "설명"}, "") is not None
    assert co._clip_live_ok("delete", {"real_live": True}, "실제 클립") is not None   # 수정·삭제는 여전히 [TEST]만
