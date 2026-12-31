"""계약 테스트: docs/specs/dive_yt.md. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_yt as dy  # noqa: E402

OKU = '<title>제목 있음 - YouTube</title>"playabilityStatus":{"status":"OK","x":1},"isUnlisted":true'
OKP = '<title>공개 영상 - YouTube</title>"playabilityStatus":{"status":"OK"},"isUnlisted":false'
LOGIN = '"playabilityStatus":{"status":"LOGIN_REQUIRED"},"isUnlisted":false'


def test_video_id():
    assert dy.video_id("veHVulmOw4I") == "veHVulmOw4I"
    assert dy.video_id("https://youtube.com/shorts/veHVulmOw4I") == "veHVulmOw4I"
    assert dy.video_id("https://www.youtube.com/watch?v=veHVulmOw4I&t=3") == "veHVulmOw4I"
    assert dy.video_id("https://youtu.be/veHVulmOw4I?si=x") == "veHVulmOw4I"
    assert dy.video_id("짧음") is None and dy.video_id("") is None


def test_parse_status():
    assert dy.parse_status(OKU) == {"state": "unlisted", "title": "제목 있음"}
    assert dy.parse_status(OKP) == {"state": "public", "title": "공개 영상"}
    assert dy.parse_status(LOGIN)["state"] == "unavailable"
    assert dy.parse_status("아무 표시 없음") == {"state": "unknown", "title": None}


def test_check_paths():
    assert dy.check("zzz")["error"] == "bad_id"
    seen = []
    r = dy.check("https://youtube.com/shorts/veHVulmOw4I", fetch=lambda u: seen.append(u) or OKP)
    assert r == {"ok": True, "id": "veHVulmOw4I", "state": "public", "title": "공개 영상"}
    assert seen == ["https://www.youtube.com/shorts/veHVulmOw4I"]

    def boom(_u):
        raise OSError("net down " + "x" * 300)
    r2 = dy.check("veHVulmOw4I", fetch=boom)
    assert r2["ok"] is False and r2["error"] == "fetch_failed" and len(r2["detail"]) <= 200
    r3 = dy.check("veHVulmOw4I", fetch=lambda u: "빈 페이지")
    assert r3["ok"] is False and r3["error"] == "unknown_state"
