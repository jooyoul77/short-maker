"""#373 레퍼런스 3축 분석기(ref_db·ref_analyze) 계약 테스트 — 네트워크·yt-dlp·ffmpeg·LLM 0."""
from __future__ import annotations

import json
import math
import os
import sqlite3
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from studio import ref_analyze as ra
from studio import ref_db

VID = "abcDEF12345"


def _axes(title_tag="x"):
    return {
        "hook": {"sec": 1.0, "type": "number", "on_screen_text": title_tag, "why": "숫자"},
        "video_and_effects": {
            "cuts": [{"idx": 1, "start": 0.0, "dur": 2.5, "role": "hook", "chars": 12, "shot": "wide"}],
            "transitions": [{"at": 2.5, "type": "hard_cut", "intent": "전환", "psy": "리듬"}],
            "zooms": [], "sfx": [], "bgm": [], "captions": {}},
        "voice_delivery": {
            "voice": {"gender": "M"},
            "utterances": [{"idx": 1, "start": 0.4, "end": 3.2, "text": "안녕",
                            "stress": [{"word": "안녕", "at": 0.5, "level": "strong"}]}],
            "rules_extracted": [{"rule": "r", "when": "w", "apply": "a"}]},
        "borrowed_sources": [{"kind": "article_capture", "at": 1.0, "dur": 2.0, "provenance": "한국은행",
                              "credit_shown": True, "credit_text": "한국은행", "license_pattern": "보도 인용"}],
        "quality": {"confidence": "high", "analyzed_by": "groq"},
    }


def sample_record(vid=VID, title="제목", views=100):
    meta = {"title": title, "view_count": views, "like_count": 5, "comment_count": 2, "duration": 12.5,
            "channel": "채널명", "uploader_id": "@chan", "upload_date": "20261210"}
    info = {"analyzed_by": "groq", "runs": [{"model": "m", "at": "t"}]}
    return ra.build_record(video_id=vid, meta=meta, axes=_axes(), model_info=info)


def _paths(tmp_path):
    return {"db_path": tmp_path / "ref.db", "db_dir": tmp_path / "refdb"}


def _write_wav(path, segs, sr=16000):
    """segs: [(sec, freq|None)] 사인파/무음 합성."""
    frames = []
    for sec, freq in segs:
        for i in range(int(sr * sec)):
            v = 0 if freq is None else int(12000 * math.sin(2 * math.pi * freq * i / sr))
            frames.append(struct.pack("<h", v))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(frames))
    return path


def test_parse_video_id_forms():
    for t in (f"https://www.youtube.com/watch?v={VID}", f"https://youtu.be/{VID}",
              f"https://www.youtube.com/shorts/{VID}", f"https://www.youtube.com/watch?x=1&v={VID}", VID):
        assert ra.parse_video_id(t) == VID
    for bad in ("", "hello", "https://example.com/abc"):
        with pytest.raises(ValueError):
            ra.parse_video_id(bad)


def test_connect_wal_and_schema(tmp_path):
    con = ref_db.connect(tmp_path / "x" / "ref.db")
    try:
        assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"schema_version", "ref_videos", "ref_records", "ref_cuts", "voice_utterances",
                "borrowed_sources"} <= names
        assert con.execute("SELECT version FROM schema_version WHERE id=1").fetchone()[0] == "reference_db_v1"
    finally:
        con.close()


def test_save_record_writes_json_and_db(tmp_path):
    p = _paths(tmp_path)
    rec = sample_record(title="첫 영상", views=77)
    res = ref_db.save_record(rec, **p)
    assert res["saved"] and not res["duplicate"]
    f = Path(res["path"])
    assert json.loads(f.read_text(encoding="utf-8")) == rec
    assert ref_db.record_sha256(f) == res["sha256"]
    con = sqlite3.connect(str(p["db_path"]))
    con.row_factory = sqlite3.Row
    try:
        r = con.execute("SELECT * FROM ref_records WHERE video_id=?", (VID,)).fetchone()
        assert r["sha256"] == res["sha256"] and r["record_path"] == f"youtube/{VID}.json"
        v = con.execute("SELECT * FROM ref_videos WHERE video_id=?", (VID,)).fetchone()
        assert (v["title"], v["views"], v["duration_sec"]) == ("첫 영상", 77, 12.5)
        assert con.execute("SELECT COUNT(*) FROM ref_cuts WHERE video_id=?", (VID,)).fetchone()[0] == 1
        u = con.execute("SELECT * FROM voice_utterances WHERE video_id=?", (VID,)).fetchone()
        assert (u["start_ms"], u["end_ms"]) == (400, 3200)
        b = con.execute("SELECT * FROM borrowed_sources WHERE video_id=?", (VID,)).fetchone()
        assert b["kind"] == "article_capture" and len(b["asset_sha256"]) == 64
    finally:
        con.close()
    assert ref_db.load_record(VID, db_dir=p["db_dir"]) == rec
    assert ref_db.verify_record(VID, **p)
    assert ref_db.record_exists(VID, **p)


def test_duplicate_video_id_not_overwritten(tmp_path):
    p = _paths(tmp_path)
    first = ref_db.save_record(sample_record(title="A"), **p)
    second = ref_db.save_record(sample_record(title="B"), **p)
    assert second["saved"] is False and second["duplicate"] is True
    assert ref_db.load_record(VID, db_dir=p["db_dir"])["source"]["title"] == "A"
    assert ref_db.record_sha256(Path(first["path"])) == first["sha256"]


def test_overwrite_updates_sha_and_children(tmp_path):
    p = _paths(tmp_path)
    first = ref_db.save_record(sample_record(title="A"), **p)
    rec2 = sample_record(title="B")
    rec2["video_and_effects"]["cuts"].append({"idx": 2, "dur": 1.0, "role": "turn"})
    second = ref_db.save_record(rec2, overwrite=True, **p)
    assert second["saved"] and second["sha256"] != first["sha256"]
    assert ref_db.verify_record(VID, **p)
    con = sqlite3.connect(str(p["db_path"]))
    try:
        assert con.execute("SELECT COUNT(*) FROM ref_cuts WHERE video_id=?", (VID,)).fetchone()[0] == 2
        assert con.execute("SELECT title FROM ref_videos WHERE video_id=?", (VID,)).fetchone()[0] == "B"
    finally:
        con.close()


def test_verify_detects_tampered_json(tmp_path):
    p = _paths(tmp_path)
    res = ref_db.save_record(sample_record(), **p)
    f = Path(res["path"])
    f.write_bytes(f.read_bytes() + b" ")
    assert ref_db.verify_record(VID, **p) is False


def test_validate_record_rejects_missing_parts():
    good = sample_record()
    ref_db.validate_record(good)
    bad = dict(good, schema="other")
    with pytest.raises(ValueError):
        ref_db.validate_record(bad)
    bad = {k: v for k, v in good.items() if k != "voice_delivery"}
    with pytest.raises(ValueError):
        ref_db.validate_record(bad)
    with pytest.raises(ValueError):
        ref_db.validate_record(dict(good, source={}))


def test_parse_subtitles_vtt_and_srt():
    vtt = "WEBVTT\nKind: captions\n\n00:00:01.000 --> 00:00:02.000\n<c>안녕하세요</c>\n\n00:00:02.000 --> 00:00:03.000\n안녕하세요\n세상\n"
    assert ra.parse_subtitles(vtt) == "안녕하세요 세상"
    srt = "1\n00:00:01,000 --> 00:00:02,000\n첫 줄\n\n2\n00:00:02,000 --> 00:00:03,000\n둘째 줄\n"
    assert ra.parse_subtitles(srt) == "첫 줄 둘째 줄"


def test_parse_showinfo_scene_times():
    err = "[Parsed_showinfo_1] n:0 pts:0 pts_time:0 x\npts_time:1.2 a\npts_time:3.45 b\npts_time:1.2 dup\n"
    assert ra.parse_showinfo(err) == [1.2, 3.45]
    assert ra.parse_showinfo("nothing") == []


def test_parse_silencedetect_pairs():
    err = ("silence_start: 0.5\nsilence_end: 1.2 | silence_duration: 0.7\n"
           "silence_start: 3.0\nsilence_end: 3.5 | silence_duration: 0.5\nsilence_start: 9.0\n")
    out = ra.parse_silencedetect(err)
    assert out == [{"start": 0.5, "end": 1.2, "dur": 0.7}, {"start": 3.0, "end": 3.5, "dur": 0.5}]


def test_prosody_peaks_and_gaps(tmp_path):
    w = _write_wav(tmp_path / "a.wav", [(0.4, None), (0.4, 440), (0.4, None)])
    r = ra.analyze_prosody(w)
    assert r["duration_s"] == pytest.approx(1.2, abs=0.01)
    assert r["peaks"] and all(0.35 <= p["at"] <= 0.85 for p in r["peaks"])
    assert any(g["start"] < 0.1 for g in r["gaps"]) and any(g["end"] > 1.1 for g in r["gaps"])
    assert r["rms_db"]["max"] > r["rms_db"]["mean"]


def test_prosody_silent_and_empty_wav(tmp_path):
    r = ra.analyze_prosody(_write_wav(tmp_path / "s.wav", [(1.0, None)]))
    assert r["peaks"] == [] and len(r["gaps"]) == 1 and r["gaps"][0]["start"] == 0
    assert r["gaps"][0]["dur"] == pytest.approx(1.0, abs=0.01)
    r = ra.analyze_prosody(_write_wav(tmp_path / "e.wav", []))
    assert r["peaks"] == [] and r["gaps"] == []


def test_parse_llm_json_code_fence():
    assert ra.parse_llm_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert ra.parse_llm_json('설명입니다 {"a": {"b": 2}} 끝') == {"a": {"b": 2}}
    with pytest.raises(ValueError):
        ra.parse_llm_json("JSON 아님")


def test_three_axes_retry_once_on_bad_json():
    calls = []
    seq = [{"text": "깨진 응답", "provider": "groq", "model": "m1"},
           {"text": json.dumps(_axes()), "provider": "gemini", "model": "m2"}]

    def gen(prompt, task_type=None):
        calls.append((prompt, task_type))
        return seq[len(calls) - 1]

    axes, info = ra.analyze_three_axes({"video_id": VID}, generate_fn=gen)
    assert len(calls) == 2 and "복구 재시도" in calls[1][0] and "복구 재시도" not in calls[0][0]
    assert all(c[1] == "json" for c in calls)
    assert len(info["runs"]) == 2 and axes["hook"]["type"] == "number"
    assert info["analyzed_by"] == "gemini"


def test_three_axes_twice_failure_raises():
    calls = []

    def gen(prompt, task_type=None):
        calls.append(1)
        return {"text": "", "error": "down"}

    with pytest.raises(RuntimeError):
        ra.analyze_three_axes({"video_id": VID}, generate_fn=gen)
    assert len(calls) == 2


def test_build_prompt_contains_signals_and_axes():
    sig = {"video_id": VID, "transcript": "자막내용XYZ", "scene_change_sec": [1.5, 2.5],
           "silences": [{"start": 0.1, "end": 0.5, "dur": 0.4}], "prosody": {"peaks": [{"at": 0.7, "rms_db": -10}]}}
    p = ra.build_prompt(sig)
    for k in ("video_and_effects", "voice_delivery", "borrowed_sources"):
        assert k in p
    for s in ("자막내용XYZ", "scene_change_sec", "silences", "prosody"):
        assert s in p


def test_build_record_keys_and_defaults():
    rec = sample_record(title="T", views=42)
    assert set(rec) == {"schema", "id", "source", "hook", "video_and_effects", "voice_delivery",
                        "borrowed_sources", "remotion_mapping", "quality"}
    assert rec["id"] == f"yt_{VID}"
    s = rec["source"]
    assert (s["duration_sec"], s["title"], s["views"]) == (12.5, "T", 42)
    assert (s["channel"], s["channel_title"], s["uploaded"]) == ("@chan", "채널명", "2026-12-10")


def _boom(*a, **k):
    raise AssertionError("호출되면 안 된다")


def test_dry_run_no_calls(tmp_path, monkeypatch, capsys):
    for n in ("fetch_metadata", "fetch_subtitles", "download_media", "detect_scene_changes", "extract_wav",
              "detect_silences", "analyze_prosody"):
        monkeypatch.setattr(ra, n, _boom)
    monkeypatch.setattr(ra.gemini_text, "generate", _boom)
    monkeypatch.setattr(ra.tempfile, "mkdtemp", _boom)
    p = _paths(tmp_path)
    res = ra.analyze(f"https://youtu.be/{VID}", dry_run=True, **p)
    assert res == {"ok": True, "dry_run": True, "video_id": VID}
    assert not p["db_path"].exists()
    out = capsys.readouterr().out
    assert VID in out and "dry_run" in out


def _mock_pipeline(monkeypatch, tmp_path, order, gen):
    meta = {"title": "실전 제목", "view_count": 99, "duration": 12.5, "channel": "채널", "upload_date": "20261210"}
    work = tmp_path / "tmpwork"
    made = []

    def mk(prefix=""):
        work.mkdir(exist_ok=True)
        made.append(work)
        return str(work)

    def step(name, ret):
        def f(*a, **k):
            order.append(name)
            return ret
        return f

    monkeypatch.setattr(ra.tempfile, "mkdtemp", mk)
    monkeypatch.setattr(ra, "fetch_metadata", step("meta", meta))
    monkeypatch.setattr(ra, "fetch_subtitles", step("subs", "자막"))
    monkeypatch.setattr(ra, "download_media", step("media", work / "media.mp4"))
    monkeypatch.setattr(ra, "detect_scene_changes", step("scene", [1.0]))
    monkeypatch.setattr(ra, "extract_wav", step("wav", work / "audio.wav"))
    monkeypatch.setattr(ra, "detect_silences", step("silence", []))
    monkeypatch.setattr(ra, "analyze_prosody", step("prosody", {"peaks": [], "gaps": []}))
    monkeypatch.setattr(ra.gemini_text, "generate", gen)
    return work


def test_analyze_end_to_end_mocked_and_temp_deleted(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SHORTS_CLOUD_FIRST", raising=False)
    order, seen = [], {}

    def gen(prompt, task_type=None):
        order.append("generate")
        seen["env"] = os.environ.get("SHORTS_CLOUD_FIRST")
        assert (tmp_path / "tmpwork").exists()
        return {"text": json.dumps(_axes()), "provider": "groq", "model": "llama"}

    work = _mock_pipeline(monkeypatch, tmp_path, order, gen)
    p = _paths(tmp_path)
    res = ra.analyze(f"https://youtu.be/{VID}", **p)
    assert order == ["meta", "subs", "media", "scene", "wav", "silence", "prosody", "generate"]
    assert seen["env"] == "1" and "SHORTS_CLOUD_FIRST" not in os.environ
    assert not work.exists()
    rec = ref_db.load_record(VID, db_dir=p["db_dir"])
    assert rec["source"]["title"] == "실전 제목" and rec["source"]["views"] == 99
    assert rec["source"]["duration_sec"] == 12.5
    assert rec["borrowed_sources"][0]["provenance"] == "한국은행"
    assert ref_db.verify_record(VID, **p) and res["ok"]
    assert f"yt_{VID}" in capsys.readouterr().out
    order.clear()
    res2 = ra.analyze(f"https://youtu.be/{VID}", **p)
    assert res2["duplicate"] is True and order == []


def test_analyze_temp_deleted_on_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SHORTS_CLOUD_FIRST", "0")

    def gen(prompt, task_type=None):
        raise RuntimeError("체인 전멸")

    work = _mock_pipeline(monkeypatch, tmp_path, [], gen)
    p = _paths(tmp_path)
    with pytest.raises(RuntimeError):
        ra.analyze(f"https://youtu.be/{VID}", **p)
    assert not work.exists()
    assert not ref_db.record_path(VID, p["db_dir"]).exists()
    assert os.environ["SHORTS_CLOUD_FIRST"] == "0"


def test_cli_main_dry_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ra.ref_db, "record_exists", _boom)
    rc = ra.main([f"https://www.youtube.com/shorts/{VID}", "--dry-run", "--db", str(tmp_path / "r.db")])
    assert rc == 0 and VID in capsys.readouterr().out


def test_no_claude_call_cloud_free_chain_only():
    src = Path(ra.__file__).read_text(encoding="utf-8")
    assert "SHORTS_CLOUD_FIRST" in src
    assert "anthropic" not in src and "claude -p" not in src
    assert "gemini_text.generate" in src
    from studio import gemini_text
    assert hasattr(gemini_text, "generate") and hasattr(gemini_text, "cloud_first")


def _cookie_clean_env(monkeypatch, tmp_path):
    monkeypatch.delenv("YTDLP_COOKIES_FILE", raising=False)
    monkeypatch.delenv("YTDLP_COOKIES_FROM_BROWSER", raising=False)
    monkeypatch.chdir(tmp_path)


def test_ytdlp_cookie_args_precedence(tmp_path, monkeypatch):
    _cookie_clean_env(monkeypatch, tmp_path)
    assert ra._ytdlp_cookie_args() == []
    (tmp_path / "cookies.txt").write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    assert ra._ytdlp_cookie_args() == ["--cookies", "cookies.txt"]
    monkeypatch.setenv("YTDLP_COOKIES_FROM_BROWSER", "chrome")
    assert ra._ytdlp_cookie_args() == ["--cookies-from-browser", "chrome"]
    ck = tmp_path / "my_cookies.txt"
    ck.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
    monkeypatch.setenv("YTDLP_COOKIES_FILE", str(ck))
    assert ra._ytdlp_cookie_args() == ["--cookies", str(ck)]
    # 파일이 없는 경로면 무시하고 다음 우선순위로
    monkeypatch.setenv("YTDLP_COOKIES_FILE", str(tmp_path / "missing.txt"))
    assert ra._ytdlp_cookie_args() == ["--cookies-from-browser", "chrome"]


def _fake_cp(cmd, rc, out="", err=""):
    return subprocess.CompletedProcess(list(cmd), rc, out, err)


def test_run_ytdlp_cookie_fallbacks_mocked(tmp_path, monkeypatch):
    bot_err = "ERROR: [youtube] abc: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies for the authentication."
    _cookie_clean_env(monkeypatch, tmp_path)
    monkeypatch.setattr(ra, "_ytdlp_cmd", lambda: ["yt-dlp"])

    # 1) Linux: 1차 실패(봇체크) → 2차 --extractor-args 재시도로 성공 (3차는 없음)
    monkeypatch.setattr(ra.sys, "platform", "linux")
    calls = []

    def fake_run_linux(cmd, timeout=120):
        calls.append(list(cmd))
        if len(calls) == 1:
            return _fake_cp(cmd, 1, "", bot_err)
        return _fake_cp(cmd, 0, '{"title":"t"}', "")

    monkeypatch.setattr(ra, "_run", fake_run_linux)
    meta = ra.fetch_metadata(VID)
    assert meta == {"title": "t"}
    assert len(calls) == 2
    assert calls[0] == ["yt-dlp", "--no-playlist", "--skip-download", "--dump-single-json",
                        f"https://www.youtube.com/watch?v={VID}"]
    assert calls[1][1:3] == ["--extractor-args", "youtube:player_client=tv,android"]
    assert "--cookies" not in calls[0] and "--cookies-from-browser" not in calls[0]

    # 2) Windows: 1·2차 실패 → 3차 --cookies-from-browser edge 재시도
    monkeypatch.setattr(ra.sys, "platform", "win32")
    calls.clear()

    def fake_run_win(cmd, timeout=120):
        calls.append(list(cmd))
        if len(calls) < 3:
            return _fake_cp(cmd, 1, "", bot_err)
        return _fake_cp(cmd, 0, "ok", "")

    monkeypatch.setattr(ra, "_run", fake_run_win)
    p = ra._run_ytdlp(["--version"], timeout=5)
    assert p.returncode == 0 and len(calls) == 3
    assert calls[1][1:3] == ["--extractor-args", "youtube:player_client=tv,android"]
    assert calls[2][1:5] == ["--extractor-args", "youtube:player_client=tv,android",
                              "--cookies-from-browser", "edge"]

    # 3) 쿠키 옵션이 이미 있으면 자동 폴백 없음
    (tmp_path / "cookies.txt").write_text("# Netscape\n", encoding="utf-8")
    calls.clear()

    def fake_run_cookie(cmd, timeout=120):
        calls.append(list(cmd))
        return _fake_cp(cmd, 1, "", bot_err)

    monkeypatch.setattr(ra, "_run", fake_run_cookie)
    p = ra._run_ytdlp(["--version"], timeout=5)
    assert p.returncode == 1 and len(calls) == 1
    assert calls[0] == ["yt-dlp", "--cookies", "cookies.txt", "--version"]

    # 4) 봇체크가 아닌 오류는 폴백 없음
    (tmp_path / "cookies.txt").unlink()
    calls.clear()

    def fake_run_other(cmd, timeout=120):
        calls.append(list(cmd))
        return _fake_cp(cmd, 1, "", "ERROR: Video unavailable")

    monkeypatch.setattr(ra, "_run", fake_run_other)
    p = ra._run_ytdlp(["--version"], timeout=5)
    assert p.returncode == 1 and len(calls) == 1


# ── 긴 영상 JSON 복구(#373 후속): 파서 보강 + 3축 분할 폴백 ────────────────────
# 실제 실패 문구 재현용 — 콤마가 빠져 어떤 보정으로도 복구되지 않는 응답
BROKEN_UNIFIED = '{"hook": {"sec": 1.0 "type": "number"}, "video_and_effects": {"cuts": []}}'


def _split_payloads():
    """3축 분할 폴백이 기대하는 축별 응답."""
    return {
        "video_and_effects": {"video_and_effects": {
            "cuts": [{"idx": 1, "start": 0.0, "dur": 2.0, "role": "hook", "shot": "wide"}],
            "transitions": [{"at": 2.0, "type": "hard_cut", "intent": "리듬"}],
            "zooms": [], "sfx": [], "bgm": [], "captions": {"pos": "bottom_center"}}},
        "voice_delivery": {"voice_delivery": {
            "voice": {"gender": "F", "register": "news_anchor"},
            "utterances": [{"idx": 1, "start": 0.0, "end": 2.0, "text": "안녕",
                            "stress": [{"word": "안녕", "at": 0.2, "level": "strong"}]}],
            "rules_extracted": [{"rule": "r", "when": "w", "apply": "a"}]}},
        "borrowed_sources": {"hook": {"sec": 0.0, "type": "number", "why": "숫자"},
                             "borrowed_sources": [{"kind": "stats_chart", "at": 12.0, "dur": 3.0,
                                                   "provenance": "통계청", "credit_shown": True,
                                                   "license_pattern": "공공데이터"}],
                             "remotion_mapping": {"slots": []},
                             "quality": {"confidence": "mid"}},
    }


def _split_gen(calls, unified_text=BROKEN_UNIFIED, broken_axes=()):
    """통합 호출은 깨진 JSON, 축별 분할 호출은 정상 JSON 을 돌려주는 가짜 generate."""
    payloads = _split_payloads()

    def gen(prompt, task_type=None):
        calls.append(prompt)
        for ax, obj in payloads.items():
            if f"'{ax}' 한 축만" in prompt:
                if ax in broken_axes:
                    return {"text": BROKEN_UNIFIED, "provider": "groq", "model": ax}
                return {"text": json.dumps(obj, ensure_ascii=False), "provider": "groq", "model": ax}
        return {"text": unified_text, "provider": "gemini", "model": "free"}

    return gen


def test_parse_llm_json_repairs_trailing_comma_and_truncation():
    assert ra.parse_llm_json('{"a": [1, 2,], "b": {"c": 3,},}') == {"a": [1, 2], "b": {"c": 3}}
    assert ra.parse_llm_json('```json\n{"a": 1,}\n```') == {"a": 1}
    # 출력 한도로 잘린 응답: 열린 문자열·괄호를 닫아 살린다
    assert ra.parse_llm_json('{"a": {"b": "잘린 문') == {"a": {"b": "잘린 문"}}
    assert ra.parse_llm_json('{"cuts": [{"idx": 1, "dur": 2.0}, ') == {"cuts": [{"idx": 1, "dur": 2.0}]}
    # 값 없이 끊긴 마지막 키는 버린다
    assert ra.parse_llm_json('{"a": 1, "b": ') == {"a": 1}
    # 복구 불가(콤마 누락)는 그대로 실패 — 진짜 문법 오류를 삼키지 않는다
    with pytest.raises(ValueError):
        ra.parse_llm_json(BROKEN_UNIFIED)
    assert ra._extract_json('{"a": 1}') == {"a": 1}


def test_axis_split_fallback_after_two_broken_unified_calls():
    calls = []
    gen = _split_gen(calls)
    axes, info = ra.analyze_three_axes({"video_id": VID, "scene_change_sec": [1.0], "transcript": "자막"},
                                       generate_fn=gen)
    assert len(calls) == 5                      # 통합 2회(깨짐) + 축별 3회
    assert info.get("split") is True and len(info["runs"]) == 5
    assert [r["axis"] for r in info["runs"][2:]] == list(ra.AXIS_SPLIT_ORDER)
    # 분할 프롬프트는 작고(1~2KB대), 통합 프롬프트에는 분량 제한 안내가 있다
    for p in calls[2:]:
        assert len(p) < 4000
    assert ra.ITEMS_LIMIT_HINT in calls[0] and ra.ITEMS_LIMIT_HINT in calls[1]
    # 세 응답이 하나의 3축 JSON 으로 합쳐진다
    assert axes["video_and_effects"]["cuts"][0]["role"] == "hook"
    assert axes["voice_delivery"]["utterances"][0]["text"] == "안녕"
    assert axes["borrowed_sources"][0]["provenance"] == "통계청"
    assert axes["hook"]["type"] == "number" and axes["quality"]["confidence"] == "mid"
    assert any("분할 폴백" in m for m in axes["quality"]["manual_check"])
    # 실제 저장 경로와 같은 정규화·검증을 통과한다
    rec = ra.build_record(video_id=VID, meta={"title": "긴 영상", "duration": 560},
                          axes=axes, model_info=info)
    ref_db.validate_record(rec)


def test_axis_split_axis_retries_once_then_fails():
    """축 하나가 계속 깨지면 그 축에서만 1회 복구 재시도 후 RuntimeError."""
    payloads = _split_payloads()
    calls = []
    seen = {"voice_delivery": 0}

    def gen(prompt, task_type=None):
        calls.append(prompt)
        for ax, obj in payloads.items():
            if f"'{ax}' 한 축만" in prompt:
                if ax == "voice_delivery":
                    seen[ax] += 1
                    if seen[ax] == 1:
                        return {"text": BROKEN_UNIFIED, "provider": "groq", "model": ax}
                    assert "복구 재시도" in prompt      # 2차 호출에만 복구 지시가 붙는다
                return {"text": json.dumps(obj, ensure_ascii=False), "provider": "groq", "model": ax}
        return {"text": BROKEN_UNIFIED, "provider": "gemini", "model": "free"}

    axes, info = ra.analyze_three_axes({"video_id": VID}, generate_fn=gen)
    assert len(calls) == 6                          # 통합 2 + 축 3 + 재시도 1
    assert axes["voice_delivery"]["voice"]["gender"] == "F" and info["split"] is True

    def gen_all_broken(prompt, task_type=None):
        return {"text": BROKEN_UNIFIED, "provider": "gemini", "model": "free"}

    with pytest.raises(RuntimeError):
        ra.analyze_three_axes({"video_id": VID}, generate_fn=gen_all_broken)


def test_analyze_saves_record_via_axis_split_fallback(tmp_path, monkeypatch, capsys):
    calls = []
    gen = _split_gen(calls)
    work = _mock_pipeline(monkeypatch, tmp_path, [], gen)
    p = _paths(tmp_path)
    res = ra.analyze(f"https://youtu.be/{VID}", **p)
    assert res["ok"] and not work.exists() and len(calls) == 5
    rec = ref_db.load_record(VID, db_dir=p["db_dir"])
    assert rec["video_and_effects"]["cuts"][0]["role"] == "hook"
    assert rec["borrowed_sources"][0]["provenance"] == "통계청"
    assert rec["quality"]["analyzed_by"].startswith("split")
    assert ref_db.verify_record(VID, **p)
    assert f"yt_{VID}" in capsys.readouterr().out
