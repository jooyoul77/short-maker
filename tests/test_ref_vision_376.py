"""#376 로컬 qwen3-vl 키프레임 Vision 연동 계약 테스트 — 네트워크·실제 Ollama·ffmpeg·DB 0."""
from __future__ import annotations

import base64
import json
import re
import subprocess
import urllib.error
from pathlib import Path

import pytest

from studio import ref_analyze as ra
from studio import ref_db
from studio import ref_vision as rv

VID = "abcDEF12345"
JPG = b"\xff\xd8\xff\xe0fakejpegdata"


def _boom(*a, **k):
    raise AssertionError("호출되면 안 된다")


def _axes():
    return {
        "hook": {"sec": 1.0, "type": "number", "on_screen_text": "x", "why": "숫자"},
        "video_and_effects": {
            "cuts": [{"idx": 1, "start": 0.0, "dur": 2.5, "role": "hook", "chars": 12, "shot": "wide"}],
            "transitions": [], "zooms": [], "sfx": [], "bgm": [], "captions": {}},
        "voice_delivery": {"voice": {"gender": "M"}, "utterances": [], "rules_extracted": []},
        "borrowed_sources": [{"kind": "article_capture", "at": 1.0, "dur": 2.0, "provenance": "한국은행",
                              "credit_shown": True, "credit_text": "한국은행", "license_pattern": "보도 인용"}],
        "quality": {"confidence": "high", "analyzed_by": "groq"},
    }


def _vc(t=1.2, **kw):
    d = {"t": t, "layout": "분할", "caption_style": "노랑 하단", "technique": "줌인",
         "borrowed_visual": "환율 차트", "why_used": "급락 강조"}
    d.update(kw)
    return d


class _R:
    def __init__(self, rc=0):
        self.returncode, self.stdout, self.stderr = rc, "", ""


def _fake_run(calls, rc=0):
    def run(cmd, *a, **k):
        calls.append(list(cmd))
        if rc == 0:
            Path(cmd[-1]).write_bytes(JPG)
        return _R(rc)
    return run


def _media(tmp_path):
    m = tmp_path / "media.mp4"
    m.write_bytes(b"x")
    return m


def _frame(tmp_path, name="f.jpg", t=1.0):
    p = tmp_path / name
    p.write_bytes(JPG)
    return {"t": t, "path": str(p)}


def _resp(content):
    return {"message": {"content": content}}


class _Tr:
    def __init__(self, resp):
        self.resp, self.reqs = resp, []

    def __call__(self, req, timeout=None):
        self.reqs.append(req)
        r = self.resp(len(self.reqs)) if callable(self.resp) else self.resp
        if isinstance(r, Exception):
            raise r
        return r


# 1
def test_extract_command(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(rv.subprocess, "run", _fake_run(calls))
    out = rv.extract_keyframes(_media(tmp_path), [0.0, 2.5], tmp_path / "kf", max_frames=8, size=448)
    assert len(out) == 2 and all(isinstance(o["t"], float) and Path(o["path"]).exists() for o in out)
    c = calls[0]
    assert "-ss" in c and c[c.index("-ss") + 1] == "0.000"
    assert calls[1][calls[1].index("-ss") + 1] == "2.500"
    assert "-i" in c and "-frames:v" in c and c[c.index("-frames:v") + 1] == "1"
    assert "448" in c[c.index("-vf") + 1] and c[-1].endswith(".jpg")


# 2
def test_extract_sort_dedupe_max(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(rv.subprocess, "run", _fake_run(calls))
    ts = [float(i % 14) + 0.5 for i in range(20, 0, -1)] + [3.5, 3.5]
    out = rv.extract_keyframes(_media(tmp_path), ts, tmp_path / "kf")
    assert len(out) <= 8 and len(calls) <= 8
    t = [o["t"] for o in out]
    assert t == sorted(set(t))
    calls.clear()
    assert len(rv.extract_keyframes(_media(tmp_path), ts, tmp_path / "kf2", max_frames=3)) == 3
    assert len(calls) == 3
    calls.clear()
    assert rv.extract_keyframes(_media(tmp_path), [], tmp_path / "kf3") == [] and calls == []


# 3
def test_extract_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(rv.subprocess, "run", _boom)
    assert rv.extract_keyframes(tmp_path / "none.mp4", [1.0], tmp_path / "kf") == []
    m = _media(tmp_path)
    calls = []
    monkeypatch.setattr(rv.subprocess, "run", _fake_run(calls, rc=1))
    assert rv.extract_keyframes(m, [1.0, 2.0], tmp_path / "kf") == [] and len(calls) == 2
    for exc in (subprocess.TimeoutExpired("ffmpeg", 30), FileNotFoundError("ffmpeg")):
        def raiser(*a, _e=exc, **k):
            raise _e
        monkeypatch.setattr(rv.subprocess, "run", raiser)
        assert rv.extract_keyframes(m, [1.0], tmp_path / "kf") == []


# 4
def test_analyze_parse_and_request(tmp_path):
    fr = _frame(tmp_path)
    content = "```json\n" + json.dumps({"t": 999, "layout": "좌우 분할", "caption_style": "노랑 하단 강조",
                                         "technique": "줌인", "borrowed_visual": "환율 차트",
                                         "why_used": "급락을 한눈에 보여주려고"}, ensure_ascii=False) + "\n```"
    tr = _Tr(_resp(content))
    out = rv.analyze_keyframes([fr], {1.0: "자막"}, transport=tr)
    assert len(out) == 1 and out[0]["t"] == 1.0
    assert out[0]["layout"] == "좌우 분할" and out[0]["caption_style"] == "노랑 하단 강조"
    assert out[0]["technique"] == "줌인" and out[0]["borrowed_visual"] == "환율 차트"
    assert out[0]["why_used"] == "급락을 한눈에 보여주려고"
    req = tr.reqs[0]
    assert req.full_url.endswith("/api/chat")
    body = json.loads(req.data.decode("utf-8"))
    assert body["model"] == "qwen3-vl:8b" and body["stream"] is False and body["format"] == "json"
    assert body["messages"][0]["images"][0] == base64.b64encode(JPG).decode("ascii")
    assert "자막" in body["messages"][0]["content"]


# 5
def test_subtitle_mapping(tmp_path):
    frs = [_frame(tmp_path, "a.jpg", 2.5), _frame(tmp_path, "b.jpg", 5.0), _frame(tmp_path, "c.jpg", 9.0)]
    tr = _Tr(_resp("{}"))
    out = rv.analyze_keyframes(frs, {2.5: "자막A", "5.0": "자막B"}, transport=tr)
    assert len(out) == 3
    prompts = [json.loads(r.data.decode("utf-8"))["messages"][0]["content"] for r in tr.reqs]
    assert "자막A" in prompts[0] and "자막B" in prompts[1]
    assert "자막A" not in prompts[2] and "자막B" not in prompts[2]


# 6
def test_offline_fallback(tmp_path):
    fr = _frame(tmp_path)
    assert rv.analyze_keyframes([fr], {}, transport=_Tr(ConnectionRefusedError("x"))) == []
    assert rv.analyze_keyframes([fr], {}, transport=_Tr(urllib.error.URLError("down"))) == []
    tr = _Tr(_resp("{}"))
    assert rv.analyze_keyframes([], {}, transport=tr) == [] and tr.reqs == []


# 7
def test_missing_model_and_bad_json(tmp_path):
    fr = _frame(tmp_path)
    assert rv.analyze_keyframes([fr], {}, transport=_Tr({"error": "model 'qwen3-vl:8b' not found"})) == []
    assert rv.analyze_keyframes([fr], {}, transport=_Tr(_resp("not json"))) == []
    f2 = _frame(tmp_path, "g.jpg", 3.0)
    tr = _Tr(lambda n: _resp("not json") if n == 1 else _resp(json.dumps({"layout": "앵커"}, ensure_ascii=False)))
    out = rv.analyze_keyframes([fr, f2], {}, transport=tr)
    assert len(out) == 1 and out[0]["t"] == 3.0 and out[0]["layout"] == "앵커"


# 8
def test_keyframe_times_and_subs():
    assert ra.keyframe_times([2, 5, 9], 12, 8) == [2.0, 5.0, 9.0]
    ts = ra.keyframe_times([], 40)
    assert len(ts) == 8 and ts == sorted(ts) and all(0 < t < 40 for t in ts)
    assert len(ra.keyframe_times(list(range(1, 30)), 60)) == 8
    assert ra.keyframe_times([1, 50, 70], 60) == [1.0, 50.0]
    subs = ra.subtitles_by_ts("가나다라마바사아자차", 10.0, [5.0])
    assert list(subs) == [5.0] and isinstance(subs[5.0], str) and subs[5.0]
    assert ra.subtitles_by_ts("", 10.0, [1.0])[1.0] == ""


# 9
def test_build_prompt_vision_block():
    base = {"title": "t", "transcript": "자막"}
    p = ra.build_prompt({**base, "vision_cuts": [_vc(layout="좌우분할X", why_used="급락강조Y")]})
    assert "[Vision 키프레임 분석]" in p and "좌우분할X" in p and "급락강조Y" in p
    assert "[Vision 키프레임 분석]" not in ra.build_prompt(base)


# 10
def test_merge_vision():
    axes = _axes()
    axes["video_and_effects"]["cuts"] = [{"idx": 1, "start": 0.0, "dur": 3.0, "caption": {}}]
    axes["borrowed_sources"] = [{"kind": "article_capture", "at": 1.0, "dur": 2.0}]
    ra.merge_vision(axes, [_vc()])
    ved = axes["video_and_effects"]
    cut = ved["cuts"][0]
    assert "분할" in cut["intent"] and "줌인" in cut["intent"]
    assert cut["caption"]["emphasis_color"] == "노랑 하단"
    note = axes["borrowed_sources"][0]["note"]
    assert "급락 강조" in note and "환율 차트" in note
    assert "노랑 하단" in ved["captions"]["vision_emphasis"]
    assert axes["quality"]["vision"] == {"model": "qwen3-vl:8b", "frames": 1}
    assert ra.normalize_axes(axes)["quality"]["vision"]["frames"] == 1


# 11
def test_merge_empty_noop():
    for empty in ([], None):
        axes = _axes()
        before = json.dumps(axes, sort_keys=True)
        ra.merge_vision(axes, empty)
        assert json.dumps(axes, sort_keys=True) == before and "vision" not in axes["quality"]


# 12
def test_merge_creates_cut_and_borrow():
    axes = _axes()
    axes["video_and_effects"]["cuts"] = []
    axes["borrowed_sources"] = []
    ra.merge_vision(axes, [_vc(t=4.0)])
    cuts = axes["video_and_effects"]["cuts"]
    assert len(cuts) == 1 and abs(cuts[0]["start"] - 4.0) < 0.01 and cuts[0]["intent"]
    b = axes["borrowed_sources"]
    assert len(b) == 1 and b[0]["kind"] == "screen_capture" and abs(b[0]["at"] - 4.0) < 0.01
    assert "급락 강조" in b[0]["note"]


def _pipeline(monkeypatch, tmp_path, rec):
    work = tmp_path / "tmpwork"
    meta = {"title": "제목", "view_count": 9, "duration": 12.5, "channel": "채널", "upload_date": "20261210"}

    def mk(prefix=""):
        work.mkdir(exist_ok=True)
        return str(work)

    def media(*a, **k):
        (work / "media.mp4").write_bytes(b"x")
        return work / "media.mp4"

    monkeypatch.setattr(ra.tempfile, "mkdtemp", mk)
    monkeypatch.setattr(ra, "fetch_metadata", lambda *a, **k: meta)
    monkeypatch.setattr(ra, "fetch_subtitles", lambda *a, **k: "자막 텍스트")
    monkeypatch.setattr(ra, "download_media", media)
    monkeypatch.setattr(ra, "detect_scene_changes", lambda *a, **k: [1.0])
    monkeypatch.setattr(ra, "extract_wav", lambda *a, **k: work / "audio.wav")
    monkeypatch.setattr(ra, "detect_silences", lambda *a, **k: [])
    monkeypatch.setattr(ra, "analyze_prosody", lambda *a, **k: {"peaks": [], "gaps": []})

    def three(signals, **k):
        rec["signals"] = signals
        return _axes(), {"analyzed_by": "groq", "runs": [{"model": "m", "at": "t"}]}

    monkeypatch.setattr(ra, "analyze_three_axes", three)
    return work


def _paths(tmp_path):
    return {"db_path": tmp_path / "ref.db", "db_dir": tmp_path / "refdb"}


# 13
def test_analyze_integration_and_cleanup(tmp_path, monkeypatch):
    rec, made = {}, []
    work = _pipeline(monkeypatch, tmp_path, rec)

    def kf(media, times, out_dir, max_frames=8, size=448):
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        p = out_dir / "kf_00.jpg"
        p.write_bytes(JPG)
        made.append(p)
        return [{"t": 1.0, "path": str(p)}]

    def an(frames, subs, **k):
        rec["subs"] = subs
        return [_vc(t=1.0)]

    monkeypatch.setattr(rv, "extract_keyframes", kf)
    monkeypatch.setattr(rv, "analyze_keyframes", an)
    p = _paths(tmp_path)
    res = ra.analyze(f"https://youtu.be/{VID}", **p)
    assert res["ok"] and rec["signals"]["vision_cuts"] and made
    r = ref_db.load_record(VID, db_dir=p["db_dir"])
    cuts = r.get("cuts") or r["video_and_effects"]["cuts"]
    assert "분할" in cuts[0]["intent"]
    assert "급락 강조" in r["borrowed_sources"][0]["note"]
    assert r["quality"]["vision"]["frames"] == 1
    assert not made[0].exists() and not made[0].parent.exists() and not work.exists()


# 14
def test_no_vision(tmp_path, monkeypatch, capsys):
    rec = {}
    _pipeline(monkeypatch, tmp_path, rec)
    monkeypatch.setattr(rv, "extract_keyframes", _boom)
    monkeypatch.setattr(rv, "analyze_keyframes", _boom)
    res = ra.analyze(f"https://youtu.be/{VID}", use_vision=False, **_paths(tmp_path))
    assert res["ok"] and not rec["signals"].get("vision_cuts")
    capsys.readouterr()
    assert ra.main([VID, "--dry-run", "--no-vision", "--db", str(tmp_path / "r.db")]) == 0
    off = capsys.readouterr().out
    assert re.search(r'"vision":\s*false', off) and "qwen3-vl" not in off
    assert ra.main([VID, "--dry-run", "--db", str(tmp_path / "r.db")]) == 0
    on = capsys.readouterr().out
    assert re.search(r'"vision":\s*true', on) and "qwen3-vl" in on


# 15
@pytest.mark.parametrize("which", ["extract", "analyze"])
def test_vision_failure_fallback(tmp_path, monkeypatch, which):
    rec = {}
    _pipeline(monkeypatch, tmp_path, rec)

    def bad(*a, **k):
        raise RuntimeError("vision 장애")

    if which == "extract":
        monkeypatch.setattr(rv, "extract_keyframes", bad)
    else:
        monkeypatch.setattr(rv, "extract_keyframes", lambda *a, **k: [{"t": 1.0, "path": "x"}])
        monkeypatch.setattr(rv, "analyze_keyframes", bad)
    p = _paths(tmp_path)
    assert ra.analyze(f"https://youtu.be/{VID}", **p)["ok"]
    assert "vision" not in ref_db.load_record(VID, db_dir=p["db_dir"])["quality"]
