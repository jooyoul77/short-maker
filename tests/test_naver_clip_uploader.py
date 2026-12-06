from datetime import date

from studio.uploaders import naver_clip_uploader as nc


def good():
    return {"video": __file__, "description": "주방 꿀템 #살림템", "category1": "라이프", "category2": "리빙",
            "product_name": "실링기"}


def test_validate_ok_and_number_rejected():
    assert nc.validate_spec(good()) == []
    s = good(); s["description"] = "오늘의 리빙픽 [08] #a"
    assert any("번호" in e for e in nc.validate_spec(s))
    s = good(); s["product_number"] = "08"
    assert any("product_number" in e for e in nc.validate_spec(s))


def test_daily_limit(tmp_path):
    st = tmp_path / "s.json"
    d = date(2026, 12, 7)
    assert nc.uploads_today(st, d) == 0
    nc.record_upload("https://naver.me/abc", st, d)
    assert nc.uploads_today(st, d) == 1 >= nc.DAILY_LIMIT
    assert nc.uploads_today(st, date(2026, 12, 8)) == 0


def test_stt_check_uses_hangul_numbers():
    spec = {"narration": "이 제품은 23800원입니다"}
    from studio.pipeline.number_ko import normalize_tts_text
    exp = normalize_tts_text(spec["narration"])
    r = nc.whisper_check(__file__, spec, transcribe=lambda v: exp)
    assert r["ok"] and r["ratio"] == 1.0
    r = nc.whisper_check(__file__, spec, transcribe=lambda v: "전혀 다른 말입니다 그렇습니다")
    assert not r["ok"]


def test_exit_codes():
    assert nc.exit_code({"ok": True}) == 0
    assert nc.exit_code({"status": "clip_upload_blocked"}) == 2
    assert nc.exit_code({"status": "limit_reached"}) == 3
