"""#236 B안 강조 후처리 — 모델·GPU 없이 ffmpeg 합성 톤만."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from studio.tools import anchor_emphasis as ae
from studio.tools import anchor_voice as av
from studio.tools.anchor_power_lab import SR, read_wav, write_wav

_REAL_RUN = subprocess.run


@pytest.fixture
def tone(tmp_path):
    t = np.arange(int(0.5 * SR)) / SR
    x = np.concatenate([np.zeros(int(.3 * SR)), 0.3 * np.sin(2 * np.pi * 220 * t), np.zeros(int(.3 * SR))])
    return write_wav(tmp_path / "a.wav", x)


@pytest.fixture
def fixed(monkeypatch):
    monkeypatch.setattr(ae, "words_of", lambda *a, **k: {"words": [{"word": "점도표", "start": .3, "end": .8}]})
    monkeypatch.setattr(ae, "span_of", lambda w, ph: (.3, .8) if ph == "점도표" else None)


def test_apply(tone, fixed, tmp_path):
    r = ae.apply_cut(tone, tmp_path / "o.wav", "점도표")
    m = r["measure"]
    assert r["applied"] and abs(m["ratio"] - 1.10) <= .02
    assert abs(m["gain_db"] - 1.5) <= .5 and abs(m["semitones"]) <= .3
    a, b = read_wav(tone), read_wav(tmp_path / "o.wav")
    assert np.abs(a[int(.05 * SR):int(.25 * SR)] - b[int(.05 * SR):int(.25 * SR)]).max() <= 1e-3
    n = len(a[int(.85 * SR):])
    assert np.abs(a[int(.85 * SR):] - b[-n:]).max() <= 1e-3
    r2 = ae.apply_cut(tone, tmp_path / "o2.wav", "점도표")           # 멱등
    assert np.abs(read_wav(tmp_path / "o2.wav") - b).max() <= 1e-3


def test_no_change_paths(tone, fixed, tmp_path):
    raw = tone.read_bytes()
    for w in (None, "", "없는말"):
        d = tmp_path / f"x{w}.wav"
        r = ae.apply_cut(tone, d, w)
        assert not r["applied"] and d.read_bytes() == raw
    bad = tmp_path / "bad.wav"                     # 오디오가 아닌 파일
    bad.write_bytes(b"not audio")
    r = ae.apply_cut(bad, tmp_path / "bo.wav", "점도표")
    assert not r["applied"] and r["why"] == "형식 불일치" and (tmp_path / "bo.wav").read_bytes() == bad.read_bytes()


def test_worker_format_float_and_other_rates(tone, fixed, tmp_path):
    """클론 워커는 float wav 를 쓴다 — s16 만 받으면 운영에서 강조가 한 컷도 안 걸린다."""
    flt = tmp_path / "flt.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tone), "-c:a", "pcm_f32le", str(flt)], check=True)
    r = ae.apply_cut(flt, tmp_path / "flt_o.wav", "점도표")
    assert r["applied"] and abs(r["measure"]["ratio"] - 1.10) <= .02
    assert r["measure"]["src_format"]["sample_fmt"] == "flt"
    fmt = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_fmt",
                          "-of", "csv=p=0", str(tmp_path / "flt_o.wav")], capture_output=True, text=True).stdout.strip()
    assert fmt == "flt"                            # 원본 형식을 유지한다
    st16 = tmp_path / "16k.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tone), "-ar", "16000", str(st16)], check=True)
    r = ae.apply_cut(st16, tmp_path / "16k_o.wav", "점도표")
    assert r["applied"] and r["measure"]["src_format"]["sample_rate"] == 16000


def test_items_idempotent(tone, fixed, tmp_path):
    out = tmp_path / "c.wav"
    shutil.copyfile(tone, out)
    it = [{"text": "점도표", "out": str(out), "emphasis_word": "점도표"}, {"text": "x", "out": "none.wav"}]
    r = ae.emphasize_items(it, log=lambda m: None)
    assert len(r) == 1 and r[0]["cut"] == 1
    n1 = len(read_wav(out))
    ae.emphasize_items(it, log=lambda m: None)
    assert len(read_wav(out)) == n1


def test_lock_values():
    v = ae.lock_values()
    assert v["time"] == 1.10 and v["gain_db"] == 1.5
    assert (v["pauses"]["base"], v["pauses"]["sentence"], v["pauses"]["topic"]) == (0.35, 0.6, 0.8)
    assert (v["stt_gate"]["jamo_cer_max"], v["stt_gate"]["number_omission_max"]) == (0.18, 0.0)


def test_locked_regression():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    cfg = json.loads((root / av.CONFIG_REL).read_text(encoding="utf-8"))
    lock = cfg["anchor_v2"]["emphasis_lock"]                       # #236 이 기존 잠금을 안 깼다
    assert cfg["locked"] is True and cfg["anchor_v2"]["ref_audio_path"]
    assert lock["method"]["time_ratio"] == 1.10 and lock["method"]["gain_db"] == 1.5
    assert lock["pauses_sec"] == {"base": 0.35, "sentence": 0.6, "topic": 0.8}
    ref = root / "studio/assets/voices/anchor_v2_seed202_pause.wav"
    lk = av.locked()
    if not ref.is_file():                                          # 참조 wav 는 집 PC 산출물 — 리포에 없다
        assert lk is None
        return
    assert lk is not None and set(lk) == {"ref_audio", "ref_text", "seed", "sampling"}


def test_set_emphasis():
    from stats_longform import shorts_02 as s2
    beats = [("셧다운 우려", ("a", "b", "c")), ("점도표 공개", ("a", "b", "c")), ("끝", ("a", "b", "c"))]
    assert s2.set_emphasis(None, beats) is None and s2.set_emphasis([], beats) is None
    assert s2.set_emphasis(["셧다운"], beats) == ["셧다운", None, None]
    assert s2.set_emphasis(["셧다운", "점도표", "끝", "넘침"], beats) == ["셧다운", "점도표", "끝"]
    assert s2.set_emphasis(["셧다운", "없음", None], beats) == ["셧다운", None, None]


def test_batch_fallback_skips(tmp_path, monkeypatch):
    monkeypatch.setenv("ANCHOR_V2_TTS", "0")
    f = tmp_path / "o.wav"
    f.write_bytes(b"abc")
    r = av.batch([{"text": "a", "out": str(f), "emphasis_word": "a"}], fallback=lambda it: "edge", log=lambda m: None)
    assert r["emphasis"] == "skipped:fallback" and f.read_bytes() == b"abc"


def test_batch_applies_emphasis_on_clone_success(tmp_path, monkeypatch, fixed):
    """운영 경로: 클론 성공 → emphasis_word 컷이 후처리되고 원음은 .raw.wav 로 남는다(합성은 흔내만)."""
    monkeypatch.delenv("ANCHOR_V2_TTS", raising=False)
    (tmp_path / "docs/reviews").mkdir(parents=True)
    (tmp_path / "voices").mkdir()
    ref = tmp_path / "voices/a.wav"
    ref.write_bytes(b"x" * 100)
    monkeypatch.setattr(av, "LOCK_SHA16", av._sha16(ref))
    (tmp_path / av.CONFIG_REL).write_text(json.dumps({"locked": True, "anchor_v2": {
        "ref_audio_path": "voices/a.wav", "ref_text": "t", "seed": 202, "sampling": {}}}), encoding="utf-8")
    (tmp_path / "tts_venv/Scripts").mkdir(parents=True)
    (tmp_path / av.PY_REL).write_bytes(b"")
    (tmp_path / av.MODEL_REL).mkdir(parents=True)
    out = tmp_path / "cut.wav"

    def fake_run(cmd, *a, **k):
        jobs = json.loads(Path(cmd[cmd.index("--jobs") + 1]).read_text(encoding="utf-8"))
        dst = Path(jobs["items"][0]["out"])
        t = np.arange(int(.5 * SR)) / SR
        x = np.concatenate([np.zeros(int(.3 * SR)), .3 * np.sin(2 * np.pi * 220 * t), np.zeros(int(.3 * SR))])
        s16 = tmp_path / "synth16.wav"
        write_wav(s16, x)
        _REAL_RUN(["ffmpeg", "-v", "error", "-y", "-i", str(s16), "-c:a", "pcm_f32le", str(dst)], check=True)
        return subprocess.CompletedProcess(cmd, 0, 'RESULT {"ok": true, "done": 1, "failed": 0}\n', "")
    class _Shim:                                   # anchor_voice.subprocess 만 속인다(ffprobe·ffmpeg 는 진짜)
        def __init__(self, run):
            self.run = run

        def __getattr__(self, k):
            return getattr(subprocess, k)
    monkeypatch.setattr(av, "subprocess", _Shim(fake_run))
    r = av.batch([{"text": "점도포 공개", "out": str(out), "emphasis_word": "점도표"}], log=lambda m: None, root=tmp_path)
    assert r["engine"] == "qwen3_tts_clone"
    assert r["emphasis"][0]["applied"] and r["emphasis"][0]["cut"] == 1
    assert (tmp_path / "cut.raw.wav").is_file()
    fmt = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_fmt",
                          "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    assert fmt == "flt"                            # 워커가 쓴 float 형식을 그대로 유지


def test_make_voice_passes_emphasis_word(monkeypatch, tmp_path):
    """운영 조립 전에 emphasis_word 가 컷 항목에 실린다(합성은 멈추고 항목만 본다)."""
    from stats_longform import shorts_02 as s2
    seen = {}
    monkeypatch.setattr(s2, "WORK", tmp_path)
    monkeypatch.setattr(s2, "BEATS", [("셧다운 우려가 커졌다", ("a", "b", "c")), ("점도포가 변수다", ("a", "b", "c"))])
    monkeypatch.setattr(s2, "EMPHASIS", ["셧다운", None])
    monkeypatch.setattr(s2, "ECON_ENGINE", "anchor_v2")        # #267: 강조는 anchor_v2 에서만 적용
    monkeypatch.setattr(s2.av, "available", lambda: True)

    def fake_tts(items, state=None):
        seen["items"] = items
        raise RuntimeError("stop")
    monkeypatch.setattr(s2, "_tts", fake_tts)
    with pytest.raises(RuntimeError, match="stop"):
        s2.make_voice(False)
    words = [i.get("emphasis_word") for i in seen["items"]]
    assert words == ["셧다운", None]


def test_check_issue_emphasis():
    from pathlib import Path
    from studio.direct_run import check_issue
    p = {"title": "t", "hook": ["a", "b"], "beats": [["문장 하나", ["c", "d", "e"]]] * 8,
         "facts": [{"text": "f", "source": "s", "as_of": "2026-12-12"}]}
    assert check_issue({**p, "emphasis": ["문장", None]}, Path("."))["emphasis"] == ["문장", None]
    assert "emphasis" not in check_issue(dict(p), Path("."))
    for bad in ("문장", ["a"] * 9):
        with pytest.raises(ValueError, match="emphasis"):
            check_issue({**p, "emphasis": bad}, Path("."))
