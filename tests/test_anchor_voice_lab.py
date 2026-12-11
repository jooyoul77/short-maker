"""#198 D: 앵커 톤 보이스 랩. TTS·ffmpeg 없이."""
import array
import math
import wave

from studio.tools import anchor_voice_lab as lab


def test_four_presets_and_default_matches_pipeline():
    from stats_longform.common import ECON_TTS_SPEED
    from stats_longform.longform_render import VOICE_INSTRUCT
    assert list(lab.PRESETS) == ["anchor_default", "anchor_news_calm", "anchor_news_firm", "anchor_explain"]
    d = lab.PRESETS["anchor_default"]
    assert (d["instruct"], d["rate"], d["gap"], d["lead"], d["tail"]) == (VOICE_INSTRUCT, ECON_TTS_SPEED, 0.28, 0.2, 0.4)
    assert ECON_TTS_SPEED == 1.17
    assert all(1.0 <= p["rate"] <= 1.2 and 0.18 <= p["gap"] <= 0.34 for p in lab.PRESETS.values())


def test_sample_jobs_schema(tmp_path):
    made = lab.sample_jobs("anchor_news_firm", tmp_path / "a")
    jobs = made["jobs"]
    assert set(jobs) == {"speaker", "language", "instruct", "items"} and (jobs["speaker"], jobs["language"]) == ("Sohee", "Korean")
    assert len(jobs["items"]) == 3 and all(set(i) == {"text", "out"} for i in jobs["items"])
    assert "3.75" not in jobs["items"][1]["text"]


def test_compose_skips_without_tts(tmp_path):
    res = lab.compose([tmp_path / "none.wav"], 0.2, 1.1, 0.2, 0.4, tmp_path / "o.wav")
    assert res["ok"] is False and res["error"] and not (tmp_path / "o.wav").exists()


def test_measure_finds_pauses(tmp_path):
    tone = array.array("h", (int(8000 * math.sin(i / 5)) for i in range(16000))).tobytes()
    with wave.open(str(tmp_path / "t.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(tone + b"\x00\x00" * 8000 + tone)
    m = lab.measure(tmp_path / "t.wav")
    assert m["seconds"] == 2.5 and len(m["pauses"]) == 1 and abs(m["pause_sec"] - 0.5) < 0.03
    assert abs(m["silence_ratio"] - 0.2) < 0.02 and -13 < m["peak_dbfs"] < -12 and m["chars_per_sec"] > 0


def test_dry_run_report_has_no_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_synth", lambda *a: (_ for _ in ()).throw(AssertionError("합성 금지")))
    rep = lab.run("all", tmp_path, dry_run=True)
    assert len(rep["presets"]) == 4 and all(p["ok"] and p["expected_sec"] > 5 for p in rep["presets"].values())
    assert not list(tmp_path.rglob("*.wav")) and all("wav" not in p for p in rep["presets"].values())


def test_cosyvoice_missing_does_not_fail(tmp_path, monkeypatch):
    assert lab.probe_cosyvoice(tmp_path)["status"] == "weights_missing"
    monkeypatch.setattr(lab, "probe_cosyvoice", lambda: {"status": "env_missing"})
    monkeypatch.setattr(lab, "_synth", lambda *a: "tts_venv 파이썬 없음")
    rep = lab.run("anchor_default", tmp_path)
    assert rep["cosyvoice"]["status"] == "env_missing" and rep["presets"]["anchor_default"]["ok"] is False
    assert (tmp_path / "anchor_voice_report.json").is_file()


def test_selftest_passes():
    assert lab.selftest()
