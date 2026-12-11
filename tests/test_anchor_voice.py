import json

import pytest

from studio.tools import anchor_voice as av


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("ANCHOR_V2_TTS", raising=False)
    (tmp_path / "docs/reviews").mkdir(parents=True)
    (tmp_path / "voices").mkdir()
    wav = tmp_path / "voices" / "a.wav"
    wav.write_bytes(b"x" * 100)
    monkeypatch.setattr(av, "LOCK_SHA16", av._sha16(wav))

    def put(locked=True, **kw):
        (tmp_path / av.CONFIG_REL).write_text(json.dumps({"locked": locked, "anchor_v2": {
            "ref_audio_path": "voices/a.wav", "ref_text": "t", "seed": 202, "sampling": {}, **kw}}), encoding="utf-8")
    return tmp_path, put, wav


def test_no_config(tmp_path):
    assert av.locked(tmp_path) is None


def test_not_locked(env):
    root, put, _ = env
    put(locked=False)
    assert av.locked(root) is None


def test_sha_mismatch(env, monkeypatch):
    root, put, _ = env
    put()
    monkeypatch.setattr(av, "LOCK_SHA16", "0" * 16)
    assert av.locked(root) is None


def test_ok_and_available(env, monkeypatch):
    root, put, _ = env
    put()
    assert set(av.locked(root)) == {"ref_audio", "ref_text", "seed", "sampling"}
    assert av.available(root) is False
    (root / "tts_venv/Scripts").mkdir(parents=True)
    (root / av.PY_REL).write_bytes(b"")
    (root / av.MODEL_REL).mkdir(parents=True)
    assert av.available(root) is True
    monkeypatch.setenv("ANCHOR_V2_TTS", "0")
    assert av.available(root) is False


def test_fallback_called_once(env, monkeypatch):
    root, put, _ = env
    put()
    monkeypatch.setenv("ANCHOR_V2_TTS", "0")
    calls = []
    r = av.batch([{"text": "a", "out": "o.wav"}], fallback=lambda it: calls.append(it) or "x", log=lambda m: None, root=root)
    assert len(calls) == 1 and r["engine"] == "fallback"
    r2 = av.batch([{"text": "a", "out": "o.wav"}], log=lambda m: None, root=root)
    assert r2["ok"] is False and r2["engine"] == "none"


def test_jobs_shape(env):
    root, put, _ = env
    put()
    j = av.build_jobs([{"text": "a", "out": "o.wav"}], av.locked(root))
    assert set(j) == {"language", "ref_audio", "ref_text", "x_vector_only_mode", "sampling", "items"}
    assert j["items"][0]["seed"] == 202 and j["x_vector_only_mode"] is False


def test_selftest():
    assert av.selftest()
