"""#196 B: Ollama VRAM 언로드 — 가짜 opener 만 (네트워크·GPU 없음)."""
from __future__ import annotations

import json
import sys
import types
import urllib.error
from pathlib import Path

import pytest

from ai_gateway import vram_guard as vg
from ai_gateway.adapters.base import ImageRequest, TTSRequest


def fake(models, calls):
    def opener(req, timeout=None):
        calls.append((req.get_method(), req.full_url, json.loads(req.data) if req.data else None))
        return vg._Resp({"models": [{"name": m} for m in models]} if req.get_method() == "GET" else {})
    return opener


def refused(req, timeout=None):
    raise urllib.error.URLError(ConnectionRefusedError())


@pytest.fixture
def live(monkeypatch):
    monkeypatch.delenv(vg.SKIP_ENV, raising=False)


@pytest.fixture
def order(monkeypatch):
    log = []
    monkeypatch.setattr(vg, "free_gpu", lambda **kw: log.append("free") or {"ok": True})
    return log


def test_unloads_each_running_model_with_keep_alive_zero():
    calls = []
    r = vg.unload(opener=fake(["qwen3:14b", "gemma4:12b"], calls))
    posts = [(u, d) for m, u, d in calls if m == "POST"]
    assert r["ok"] and r["unloaded"] == ["qwen3:14b", "gemma4:12b"] and not r["skipped"]
    assert [d for _, d in posts] == [{"model": "qwen3:14b", "keep_alive": 0}, {"model": "gemma4:12b", "keep_alive": 0}]
    assert all(u.endswith("/api/generate") for u, _ in posts)
    assert vg.running(opener=fake(["a"], [])) == ["a"]


def test_no_running_model_makes_no_post():
    calls = []
    r = vg.unload(opener=fake([], calls))
    assert r["ok"] and r["skipped"] and [m for m, _, _ in calls] == ["GET"]


def test_ollama_down_is_silent_skip():
    r = vg.unload(opener=refused)
    assert r["skipped"] and r["error"] is None and r["unloaded"] == []
    assert vg.running(opener=refused) == []


def test_free_gpu_never_raises(live, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(vg.urllib.request, "urlopen", boom)
    lines = []
    r = vg.free_gpu(comfy=False, log=lines.append)
    assert r["ok"] is False and "RuntimeError" in r["error"] and len(lines) == 1
    monkeypatch.setattr(vg.urllib.request, "urlopen", refused)
    lines.clear()
    assert vg.free_gpu(comfy=False, log=lines.append)["skipped"]
    assert lines == ["VRAM unload: Ollama 미실행(통과)"]
    assert vg.free_gpu(comfy=False, log=boom)["skipped"] is True


def test_env_escape_hatch_skips(monkeypatch):
    calls = []
    monkeypatch.setenv(vg.SKIP_ENV, "1")
    monkeypatch.setattr(vg.urllib.request, "urlopen", fake(["a"], calls))
    assert vg.free_gpu() == {"skipped": True, "reason": "env"} and calls == []


def test_tts_adapter_frees_before_worker_runs(order, tmp_path):
    from ai_gateway.adapters.tts import Qwen3TTSAdapter

    def runner(cmd, **kw):
        order.append("worker")
        return types.SimpleNamespace(stdout='RESULT {"ok": true}', stderr="", returncode=0)

    m = {"id": "qwen3_tts", "commercial_ok": True, "license": "x", "venv_python": "py"}
    r = Qwen3TTSAdapter(runner=runner).generate(m, TTSRequest(model="qwen3_tts", text="안녕",
                                                              out_path=str(tmp_path / "a.wav")))
    assert order == ["free", "worker"] and r.ok and r.extra["vram_unload"] == {"ok": True}


def test_batch_worker_frees_before_model_load(order, tmp_path, monkeypatch):
    from tools import qwen3_tts_batch_worker as w

    class Model:
        @classmethod
        def from_pretrained(cls, *a, **k):
            order.append("load")
            return cls()

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(bfloat16=None))
    monkeypatch.setitem(sys.modules, "qwen_tts", types.SimpleNamespace(Qwen3TTSModel=Model))
    monkeypatch.setitem(sys.modules, "soundfile", types.SimpleNamespace(write=None))
    jobs = tmp_path / "jobs.json"
    jobs.write_text(json.dumps({"items": []}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["w", "--jobs", str(jobs)])
    assert w.main() == 0 and order == ["free", "load"]


def test_comfy_image_unloads_ollama_before_prompt(order, monkeypatch, tmp_path):
    from ai_gateway.adapters import comfyui_image as ci

    class Fake(ci.ComfyImageAdapter):
        def _http_json(self, path, data=None, timeout=30):
            order.append(path)
            raise RuntimeError("stop")

    monkeypatch.setattr(ci, "build_workflow", lambda m, r: {})
    res = Fake(vram_probe=lambda: 0).generate({"id": "m"}, ImageRequest(model="m", prompt="p",
                                                                        out_path=str(tmp_path / "a.png")))
    assert not res.ok and order == ["free", "/prompt"]


def test_comfy_video_unloads_ollama_before_run(order, monkeypatch, tmp_path):
    from ai_gateway.adapters import comfyui_video as cv

    img = Path(tmp_path / "s.png")
    img.write_bytes(b"x")

    class Fake(cv.ComfyVideoAdapter):
        def _upload_image(self, path):
            return "s.png"

        def _run_once(self, model, req, name, out, res):
            order.append("run")
            return res

    Fake().generate({"id": "m", "installed": True}, cv.VideoRequest(model="m", start_image=str(img)))
    assert order == ["free", "run"]


def test_longform_batch_frees_before_popen(order, monkeypatch, tmp_path):
    from stats_longform import longform_render as lr

    class Proc:
        returncode = 0
        stdout: list = []

        def wait(self):
            pass

    (tmp_path / "tts_venv" / "Scripts").mkdir(parents=True)
    (tmp_path / "tts_venv" / "Scripts" / "python.exe").write_bytes(b"")
    monkeypatch.setattr(lr, "ROOT", tmp_path)
    monkeypatch.setattr(lr, "WORK", tmp_path)
    monkeypatch.setattr(lr, "log", lambda m: None)
    monkeypatch.setattr(lr.subprocess, "Popen", lambda *a, **k: order.append("popen") or Proc())
    assert lr._tts_batch([], "qwen") == "qwen3_tts" and order == ["free", "popen"]


def test_selftest_passes(capsys):
    assert vg.selftest() == 0 and "SELFTEST 통과" in capsys.readouterr().out
