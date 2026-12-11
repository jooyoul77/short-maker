"""#198 D·#204: 앵커 톤 보이스 랩. TTS·네트워크 없이(합성은 monkeypatch)."""
import array
import json
import math
import wave
from pathlib import Path

from studio.tools import anchor_voice_lab as lab

REF3 = ["ref_anchor", "ref_anchor_calm", "ref_anchor_crisp"]


def test_seven_presets_and_default_matches_pipeline():
    from stats_longform.common import ECON_TTS_SPEED
    from stats_longform.longform_render import VOICE_INSTRUCT
    assert list(lab.PRESETS) == ["anchor_default", "anchor_news_calm", "anchor_news_firm", "anchor_explain"] + REF3 + ["seoyeon_style"]
    d = lab.PRESETS["anchor_default"]
    assert (d["instruct"], d["rate"], d["gap"], d["lead"], d["tail"]) == (VOICE_INSTRUCT, ECON_TTS_SPEED, 0.28, 0.2, 0.4)
    assert ECON_TTS_SPEED == 1.17
    assert all(0.95 <= p["rate"] <= 1.2 and 0.18 <= p["gap"] <= 0.34 for p in lab.PRESETS.values())


def test_ref_presets_follow_measured_tone():
    t = {"pause_ms": 318, "syllables_per_min": 302, "f0_median_hz": 118, "end_f0_drop_hz": 14, "source": "tone.json"}
    p = lab.ref_presets(t)
    assert list(p) == REF3
    assert p["ref_anchor"]["gap"] == 0.32 and p["ref_anchor"]["rate"] == 1.0
    assert p["ref_anchor_calm"]["gap"] == 0.34 and p["ref_anchor_calm"]["rate"] < p["ref_anchor"]["rate"]
    assert p["ref_anchor_crisp"]["gap"] == 0.29 and p["ref_anchor_crisp"]["rate"] > p["ref_anchor"]["rate"]
    assert "118Hz" in p["ref_anchor"]["label"] and "302음절" in p["ref_anchor"]["label"]
    assert "단정하게" in p["ref_anchor"]["instruct"]
    fast = lab.ref_presets({"pause_ms": 90, "syllables_per_min": 420, "f0_median_hz": 210, "end_f0_drop_hz": 4})
    assert fast["ref_anchor"]["gap"] == 0.20 and fast["ref_anchor"]["rate"] == 1.03
    assert "가볍게" in fast["ref_anchor"]["instruct"]


def test_load_ref_tone_fallback_without_json(tmp_path):
    t = lab.load_ref_tone(tmp_path / "none.json")
    assert t["source"] == "fallback" and t["pause_ms"] == 300.0 and t["syllables_per_min"] == 330.0


def test_measure_ref_style_synthetic(tmp_path):
    st = lab.measure_ref_style(lab._synth_ref_wav(tmp_path / "ref.wav"))
    assert 110 <= st["f0_hz"]["median"] <= 175 and st["f0_hz"]["range"] > 0
    assert st["pause"]["sentence_end_count"] >= 2 and 300 <= st["pause"]["sentence_end_mean_ms"] <= 600
    assert st["rate"]["syllables_per_min_est"] > 80 and st["rate"]["speech_sec"] > 0
    assert st["sentence_end"]["f0_drop_hz_median"] > 0


def test_analyze_writes_numbers_only(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    lab._synth_ref_wav(src / "ref.wav")
    monkeypatch.setattr(lab, "fetch_ref_audio", lambda url=lab.REF_URL, seconds=lab.ANALYZE_SEC, offset=0.0: (src / "ref.wav", src))
    out = tmp_path / "tone.json"
    rep = lab.analyze(out_json=out)
    assert rep["schema"] == "anchor_ref_tone_v1" and out.is_file()
    d = json.loads(out.read_text(encoding="utf-8"))
    assert set(d) >= {"schema", "source", "f0_hz", "rate", "pause", "sentence_end", "presets"}
    assert d["presets"]["ref_anchor"]["gap"] >= 0.2 and "url" in d["source"]
    assert not src.exists() and not list(tmp_path.rglob("*.wav"))   # 참고 오디오는 남기지 않는다


def test_sample_jobs_schema(tmp_path):
    made = lab.sample_jobs("anchor_news_firm", tmp_path / "a")
    jobs = made["jobs"]
    assert set(jobs) == {"speaker", "language", "instruct", "items"} and (jobs["speaker"], jobs["language"]) == ("Sohee", "Korean")
    assert len(jobs["items"]) == 3 and all(set(i) == {"text", "out"} for i in jobs["items"])
    assert "3.75" not in jobs["items"][1]["text"]
    two = lab.sample_jobs("ref_anchor", tmp_path / "b", lines=lab.NEWS_SAMPLE_LINES)["jobs"]
    assert len(two["items"]) == 2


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
    assert lab.measure(tmp_path / "t.wav", 7)["chars_per_sec"] != m["chars_per_sec"]


def test_news_samples_names_two_lines(tmp_path, monkeypatch):
    seen = {}

    def fake_synth(jobs_path, force):
        jobs = json.loads(Path(jobs_path).read_text(encoding="utf-8"))
        for it in jobs["items"]:
            with wave.open(str(it["out"]), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(array.array("h", [int(6000 * math.sin(i / 4)) for i in range(48000)]).tobytes())
        seen["n"], seen["instruct"] = len(jobs["items"]), jobs["instruct"]
        return None

    monkeypatch.setattr(lab, "_synth", fake_synth)
    rep = lab.news_samples(work=tmp_path, upload=False)
    assert seen["n"] == len(lab.NEWS_SAMPLE_LINES) == 2
    assert set(rep["samples"]) == {"anchor_sample_1_calm", "anchor_sample_2_ref", "anchor_sample_3_crisp"}
    assert all(v["ok"] and v["metrics"]["seconds"] > 3 for v in rep["samples"].values())
    assert all(Path(v["wav"]).is_file() for v in rep["samples"].values())
    assert (tmp_path / "samples" / "samples_report.json").is_file()


def test_dry_run_report_has_no_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "_synth", lambda *a: (_ for _ in ()).throw(AssertionError("합성 금지")))
    rep = lab.run("all", tmp_path, dry_run=True)
    assert len(rep["presets"]) == 8 and all(p["ok"] and p["expected_sec"] > 5 for p in rep["presets"].values())
    assert not list(tmp_path.rglob("*.wav")) and all("wav" not in p for p in rep["presets"].values())


def test_cosyvoice_missing_does_not_fail(tmp_path, monkeypatch):
    assert lab.probe_cosyvoice(tmp_path)["status"] == "weights_missing"
    monkeypatch.setattr(lab, "probe_cosyvoice", lambda: {"status": "env_missing"})
    monkeypatch.setattr(lab, "_synth", lambda *a: "tts_venv 파이썬 없음")
    rep = lab.run("anchor_default", tmp_path)
    assert rep["cosyvoice"]["status"] == "env_missing" and rep["presets"]["anchor_default"]["ok"] is False
    assert (tmp_path / "anchor_voice_report.json").is_file()


def test_publish_samples_without_drive(monkeypatch, tmp_path):
    monkeypatch.setattr(lab, "_publish_samples", lambda files: {"ok": False, "error": "드라이브 없음"})
    assert lab.news_samples(work=tmp_path, upload=True)["drive"]["ok"] is False


def test_seoyeon_preset_from_json(tmp_path):
    src = tmp_path / "tone.json"
    src.write_text(json.dumps({"pause": {"sentence_end_mean_ms": 750}, "rate": {"syllables_per_min_est": 278.8},
                               "f0_hz": {"median": 216.2}, "sentence_end": {"f0_drop_hz_median": 30.3}}),
                   encoding="utf-8")
    p = lab.seoyeon_presets(lab.load_seoyeon_tone(src))["seoyeon_style"]
    assert p["gap"] == 0.34 and abs(p["rate"] - 1.17) < 0.005 and "750" in p["label"]


def test_seoyeon_preset_fallback(tmp_path):
    p = lab.seoyeon_presets(lab.load_seoyeon_tone(tmp_path / "none.json"))["seoyeon_style"]
    assert p["gap"] == 0.30 and abs(p["rate"] - 1.08) < 0.005 and "기본값" in p["label"]


def test_selftest_passes():
    assert lab.selftest()
