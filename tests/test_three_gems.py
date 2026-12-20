"""Test 환경 3종: 컷 30ms 오디오 페이드 / outlier 배수 / 훅 한국어 경고."""
import sqlite3

import pytest

from ai_gateway.quality_gate import check_hook_warnings, check_shorts_order
from studio.pipeline import ffmpeg as ff
from studio import radar, radar_db


def test_cut_fade_known_play():
    s = ff.cut_fade(2.0)
    assert "afade=t=in:d=0.03" in s and "afade=t=out:st=1.97:d=0.03" in s


def test_cut_fade_unknown_play_uses_reverse():
    assert ff.cut_fade(None).count("afade=t=in:d=0.03") == 2 and "areverse" in ff.cut_fade(None)


def test_cut_fade_tiny_clip_no_out():
    assert "afade=t=out" not in ff.cut_fade(0.05)


def test_narration_mix_has_fade_and_no_xfade():
    a = ff.narration_mix_args([("a.wav", 0.0), ("b.wav", 1.5, 0.0, 1.0)], 3.0, "n.wav")
    fc = a[a.index("-filter_complex") + 1]
    assert fc.count("afade=t=in:d=0.03") >= 2 and "xfade" not in fc and "acrossfade" not in fc


def test_outlier_multiple():
    assert radar_db.outlier_multiple(1000, [100, 100, 200, 100]) == 10.0
    assert radar_db.outlier_multiple(1000, [100, 200]) is None       # 표본 부족
    assert radar_db.outlier_multiple(1000, [0, 0, 0]) is None        # 중앙값 0
    assert radar_db.outlier_multiple(1000, list(range(100, 1500, 100))) == round(1000 / 650, 2)  # 앞 12개(100~1200)만


def test_outlier_stored_alongside_viral_score(tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "r.db"))
    # 옛 스키마(outlier_score 없음) 마이그레이션
    con = sqlite3.connect(str(tmp_path / "r.db"))
    con.execute("CREATE TABLE videos(video_id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, views INTEGER, "
                "subscribers INTEGER, viral_score REAL, duration INTEGER, published_at TEXT, transcript TEXT, "
                "hook_text TEXT, cut_tempo_json TEXT, ai_summary TEXT, raw_json TEXT, collected_at TEXT)")
    con.commit(); con.close()
    res = [{"video_id": "v1", "channel_id": "UCx", "title": "t", "views": 1000, "subscribers": 100, "viral_score": 10.0}]
    radar.apply_outlier_scores(res, {"UCx": [100, 100, 100]})
    radar_db.upsert_video(res[0])
    row = radar_db.get_video("v1")
    assert row["viral_score"] == 10.0 and row["outlier_score"] == 10.0
    radar_db.upsert_video({"video_id": "v1", "views": 1, "subscribers": 1, "viral_score": 1.0})  # None 이면 기존 값 유지
    assert radar_db.get_video("v1")["outlier_score"] == 10.0


def test_hook_specificity_warn():
    w = check_hook_warnings({"hook_text": "이거 진짜 좋아요"})
    assert any("구체성" in x for x in w)
    assert not any("구체성" in x for x in check_hook_warnings({"hook_text": "3초 만에 끝나요"}))
    assert not any("구체성" in x for x in check_hook_warnings({"hook_text": "다이슨 청소기 후기", "brand": "다이슨"}))


def test_hook_keyword_front():
    o = {"hook_text": "여러분 오늘은 정말 놀라운 3가지 청소기", "keyword": "청소기"}
    assert any("핵심어" in x for x in check_hook_warnings(o))
    o["hook_text"] = "청소기 3가지만 보세요"
    assert not any("핵심어" in x for x in check_hook_warnings(o))


def test_loop_ending():
    bad = {"script": ["이거 모르면 손해예요.", "중간 내용이에요.", "그래서 끝입니다."]}
    assert any("루프엔딩" in x for x in check_hook_warnings(bad))
    ok = {"script": ["이거 모르면 손해예요.", "중간 내용이에요.", "이거 꼭 다시 보세요."]}
    assert not any("루프엔딩" in x for x in check_hook_warnings(ok))


def test_warnings_do_not_fail_gate():
    r = check_shorts_order({"hook_text": "정말 좋아요?", "script": ["정말 좋아요?", "끝."]})
    assert any("[루프엔딩]" in x for x in r["warnings"])
    assert not any("[훅-" in x or "[루프" in x for x in r["reasons"])
