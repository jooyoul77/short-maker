"""#361 속도 최적화 테스트 계약 — 네트워크·GPU·키 0. HTTP·LLM 은 전부 주입."""
import io
import json
import subprocess
import sys
import threading
import time
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio import gemini_text as gt
from studio import fallback_coder as fc
from studio import mini_assistant as ma

ROOT = Path(__file__).resolve().parents[1]
GKEY = "AIza" + "z" * 30
GEM_OK = {"candidates": [{"content": {"parts": [{"text": "gemini-ans"}]}, "finishReason": "STOP"}]}
CHAT_OK = {"choices": [{"message": {"content": "yo"}, "finish_reason": "stop"}]}


def tags(*names):
    return {"models": [{"name": n} for n in names]}


def chat(text="print(1)"):
    return {"message": {"content": text}, "eval_count": 10, "eval_duration": 10 ** 9}


def http(code, body=""):
    return urllib.error.HTTPError("u", code, "e", {}, io.BytesIO(body.encode()))


class Fake:
    """url 경로별 큐. 마지막 응답은 소진 후에도 반복하지 않는다(부족하면 IndexError)."""

    def __init__(self, **q):
        self.q = {k: list(v) for k, v in q.items()}
        self.reqs = []

    @staticmethod
    def key(u):
        for k, s in (("tags", "/api/tags"), ("chat", "/api/chat"), ("ps", "/api/ps"), ("gen", "/api/generate"),
                     ("v1", "/v1/chat/completions")):
            if "11434" in u and s in u:
                return k
        return "gemini" if "generativelanguage" in u else "other"

    def __call__(self, req):
        k = self.key(req.full_url)
        self.reqs.append((k, req))
        r = self.q[k].pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def keys(self):
        return [k for k, _ in self.reqs]

    def bodies(self, k):
        return [json.loads(r.data.decode()) for kk, r in self.reqs if kk == k]

    def non_tags(self):
        return [k for k in self.keys() if k != "tags"]


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    for e in ("SHORTS_NO_LLM_FALLBACK", "SHORTS_LOCAL_FIRST", "OLLAMA_TEXT_MODELS", "OLLAMA_THINK", "OLLAMA_NUM_CTX",
              "REMOTION_GL", "REMOTION_CONCURRENCY", "SHORTS_NVENC", "GEMINI_TTS_PARALLEL", "LLM_FALLBACK_JSON",
              "FALLBACK_CODER_LOCAL_ONLY"):
        monkeypatch.delenv(e, raising=False)
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: None)
    monkeypatch.setattr(gt, "remember_model", lambda m: None)
    monkeypatch.setattr(gt, "STATE", tmp_path / "gt_state.json")


# ------------------------------------------------------------------ gemini_text 1~11
def test_01_pick_prefers_my_coder():
    assert gt.pick_ollama_model(["qwen3:14b", "my-coder"], prefer_coding=True) == "my-coder"


def test_02_pick_fallbacks():
    assert gt.pick_ollama_model(["qwen3:14b", "qwen2.5-coder:14b"], prefer_coding=True) == "qwen2.5-coder:14b"
    assert gt.pick_ollama_model(["qwen3:14b"], prefer_coding=True) == "qwen3:14b"
    assert gt.pick_ollama_model([], prefer_coding=True) is None

    def boom(req):
        raise urllib.error.URLError("down")
    assert gt.pick_ollama_model(None, prefer_coding=True, transport=boom) is None


def test_03_ollama_models():
    assert gt.ollama_models(transport=Fake(tags=[tags("a", "b")])) == ["a", "b"]

    def boom(req):
        raise urllib.error.URLError("down")
    assert gt.ollama_models(transport=boom) == []


def test_04_code_goes_local_first(monkeypatch):
    monkeypatch.setenv("SHORTS_NO_LLM_FALLBACK", "1")     # 로컬 우선은 이 스위치와 별개
    f = Fake(tags=[tags("qwen3:14b")], chat=[chat("print(1)")])
    r = gt.generate("코드 짜줘", transport=f, task_type="code", api_key=GKEY)
    assert f.non_tags()[0] == "chat"
    b = f.bodies("chat")[0]
    assert b["think"] is False and b["options"]["num_ctx"] == 8192 and b["options"]["temperature"] == 0.1
    assert r["provider"] == "ollama" and r["local_first"] is True and r["text"] == "print(1)"


def test_05_writing_order_unchanged():
    f = Fake(gemini=[GEM_OK])
    r = gt.generate("글 써줘", transport=f, api_key=GKEY, models=("m1",))
    assert f.non_tags()[0] == "gemini" and r["provider"] == "gemini"
    assert "chat" not in f.keys()


def test_06_local_failure_continues_chain():
    f = Fake(tags=[tags("qwen3:14b")], chat=[urllib.error.URLError("x")], gemini=[GEM_OK])
    r = gt.generate("p", transport=f, task_type="code", api_key=GKEY, models=("m1",))
    assert r["text"] == "gemini-ans" and r["local_first_attempted"] is True and r["local_first"] is False
    assert len(r["fallbacks"]) >= 1 and "ollama" in str(r["fallbacks"][0]).lower()


def test_07_think_switch():
    f = Fake(tags=[tags("qwen3:14b")] * 2, chat=[chat(), chat()])
    gt.generate("p", transport=f, task_type="code", think=True, api_key=GKEY)
    gt.generate("p", transport=f, task_type="json", think=None, api_key=GKEY)
    a, b = f.bodies("chat")
    assert a["think"] is True and b["think"] is False
    g = Fake(chat=[chat()])
    gt.ollama_chat("p", model="m", think=None, transport=g)
    assert "think" not in g.bodies("chat")[0]


def test_08_think_400_retry_without_think():
    f = Fake(chat=[http(400, '{"error":"model does not support think"}'), chat("ok")])
    r = gt.ollama_chat("p", model="my-coder", think=False, transport=f)
    assert r["text"] == "ok" and r["think_applied"] is False and len(f.bodies("chat")) == 2
    assert "think" not in f.bodies("chat")[1]


def test_09_free_vram():
    f = Fake(ps=[tags("a", "b")], gen=[{}, {}])
    r = gt.free_vram(transport=f)
    assert r["ok"] is True and sorted(r["unloaded"]) == ["a", "b"]
    assert [b["keep_alive"] for b in f.bodies("gen")] == [0, 0]

    def boom(req):
        raise urllib.error.URLError("down")
    assert gt.free_vram(transport=boom)["ok"] is False


def test_10_two_pass():
    seen = []

    def g(prompt, **kw):
        seen.append(prompt)
        return {"text": "DRAFT" if len(seen) == 1 else "FINAL", "error": None}
    r = gt.two_pass("make fn", generate=g)
    assert "DRAFT" in seen[1] and r["text"] == "FINAL" and r["passes"] == 2 and r["draft"] == "DRAFT"

    n = []

    def g2(prompt, **kw):
        n.append(1)
        if len(n) == 2:
            raise RuntimeError("boom")
        return {"text": "DRAFT", "error": None}
    r = gt.two_pass("make fn", generate=g2)
    assert r["text"] == "DRAFT" and r["passes"] == 1 and r["review_error"]


def test_11_think_applied_key_always():
    r = gt.generate("글", transport=Fake(gemini=[GEM_OK]), api_key=GKEY, models=("m1",))
    assert "think_applied" in r and r["think_applied"] is None


# ------------------------------------------------------------------ fallback_coder 12~18
def test_12_prompt_has_fewshot(tmp_path):
    p = fc.build_prompt("TASKBODY123", tmp_path, [])
    assert "TASKBODY123" in p and "예:" in p
    ex = [ln for ln in p.splitlines() if ln.startswith("예:")][0]
    assert '"tool":"edit"' in ex or '"tool":"write"' in ex
    for t in fc.TOOLS:
        assert t in p


def test_13_default_generate_params(monkeypatch):
    got = {}

    def spy(prompt, **kw):
        got.update(kw)
        return {"text": "x"}
    monkeypatch.setattr(gt, "generate", spy)
    fc._default_generate("p")
    assert got["task_type"] == "code" and got["prefer_local"] is True and got["think"] is False


def _gen_seq(*texts):
    it = iter(texts)
    return lambda prompt: {"text": next(it), "provider": "t", "model": "m"}


W = json.dumps({"tool": "write", "args": {"path": "a.py", "content": "x = 1\n"}})
DONE = json.dumps({"tool": "done", "args": {"summary": "ok"}})


def test_14_critique_edit_applied(tmp_path):
    ed = json.dumps({"tool": "edit", "args": {"path": "a.py", "old": "x = 1", "new": "x = 2"}})
    res = fc.run("t", root=tmp_path, generate=_gen_seq(W, DONE), self_critique=True,
                 critique_generate=lambda p: {"text": ed})
    assert (tmp_path / "a.py").read_text(encoding="utf-8").strip() == "x = 2"
    assert res["critiques"] == 1 and any(s.get("tool") == "critique" for s in res["steps"]) and res["ok"]


@pytest.mark.parametrize("crit", ["not json at all",
                                  json.dumps({"tool": "edit", "args": {"path": "a.py", "old": "zzz", "new": "q"}}),
                                  json.dumps({"tool": "write", "args": {"path": "a.py", "content": "BOOM"}})])
def test_15_bad_critique_ignored(tmp_path, crit):
    res = fc.run("t", root=tmp_path, generate=_gen_seq(W, DONE), self_critique=True,
                 critique_generate=lambda p: {"text": crit})
    assert (tmp_path / "a.py").read_text(encoding="utf-8") == "x = 1\n" and res["ok"]


def test_15b_old_two_places_ignored(tmp_path):
    w2 = json.dumps({"tool": "write", "args": {"path": "a.py", "content": "x = 1\nx = 1\n"}})
    ed = json.dumps({"tool": "edit", "args": {"path": "a.py", "old": "x = 1", "new": "x = 9"}})
    fc.run("t", root=tmp_path, generate=_gen_seq(w2, DONE), self_critique=True, critique_generate=lambda p: {"text": ed})
    assert (tmp_path / "a.py").read_text(encoding="utf-8") == "x = 1\nx = 1\n"


def test_16_pytest_traceback_trimmed(tmp_path, monkeypatch):
    noise = "\n".join(f"NOISE{i:04d} " + "N" * 60 for i in range(60))
    obs = noise + "\nFAILED tests/x.py::t - assert 1 == 2\nE   assert 1 == 2\nrc=1"
    assert len(fc._trim_pytest(obs)) <= 1200 and "FAILED tests/x.py::t - assert 1 == 2" in fc._trim_pytest(obs)
    monkeypatch.setattr(fc, "run_tool", lambda root, tool, a: obs)
    prompts = []
    it = iter([json.dumps({"tool": "run", "args": {"cmd": "pytest"}}), DONE])

    def g(prompt):
        prompts.append(prompt)
        return {"text": next(it), "provider": "t", "model": "m"}
    fc.run("t", root=tmp_path, generate=g)
    p2 = prompts[1]
    assert "FAILED tests/x.py::t - assert 1 == 2" in p2 and fc._CRITIQUE_HINT in p2
    assert "NOISE0000" not in p2 and "NOISE0059" not in p2 or "NOISE0030" not in p2


def test_17_local_only(monkeypatch, tmp_path):
    monkeypatch.setenv("FALLBACK_CODER_LOCAL_ONLY", "1")
    monkeypatch.setattr(gt, "generate", lambda *a, **k: (_ for _ in ()).throw(AssertionError("remote chain used")))
    monkeypatch.setattr(gt, "_local_first", lambda *a, **k: {"text": "ok", "provider": "ollama", "model": "m", "error": None})
    assert fc._default_generate("p")["text"] == "ok"
    task = tmp_path / "t.txt"
    task.write_text("x", encoding="utf-8")
    seen = {}
    monkeypatch.delenv("FALLBACK_CODER_LOCAL_ONLY")
    monkeypatch.setattr(fc, "run", lambda t, **kw: seen.update(kw) or {
        "ok": True, "provider": "", "model": "", "turns": 0, "seconds": 0.0, "label": "", "steps": [],
        "error": "", "diff": "", "critiques": 0})
    fc.main(["--task", str(task), "--local-only", "--think", "--self-critique"])
    assert seen.get("think") is True and seen.get("self_critique") is True
    import os
    assert os.environ.get("FALLBACK_CODER_LOCAL_ONLY") == "1"
    monkeypatch.delenv("FALLBACK_CODER_LOCAL_ONLY", raising=False)


def test_18_think_passthrough(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(fc, "_default_generate", lambda prompt, think=False, prefer_local=True:
                        calls.append(think) or {"text": DONE})
    fc.run("t", root=tmp_path, think=True)
    assert calls == [True]


# ------------------------------------------------------------------ fusion 19~22
from studio.fusion import gpu  # noqa: E402
from studio.fusion import render as rd  # noqa: E402


def _runner(stdout="", rc=0, exc=None):
    def r(cmd, **kw):
        if exc:
            raise exc
        return SimpleNamespace(returncode=rc, stdout=stdout, stderr="")
    return r


def test_19_nvenc_available():
    assert gpu.nvenc_available("ffmpeg-t1", runner=_runner(" V....D h264_nvenc  NVIDIA NVENC H.264")) is True
    assert gpu.nvenc_available("ffmpeg-t2", runner=_runner(" V....D libx264")) is False
    assert gpu.nvenc_available("ffmpeg-t3", runner=_runner(exc=FileNotFoundError())) is False


BASE_TAIL = ["-pix_fmt", "yuv420p", "-g", "60", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
             "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "1", "-af", "apad=whole_dur=18.9667",
             "-movflags", "+faststart"]


def test_20_video_args():
    n = gpu.video_args(True)
    j = " ".join(n)
    assert "h264_nvenc" in n and "libx264" not in n and "-preset p4" in j and "-cq 20" in j
    old = ["-c:v", "libx264", "-preset", "slow", "-b:v", "2.2M", "-maxrate", "2.5M", "-bufsize", "5M"] + BASE_TAIL
    assert gpu.video_args(False) == old


def test_21_gl_and_concurrency():
    assert gpu.pick_gl({}) == ["--gl=angle"]
    assert gpu.pick_gl({"REMOTION_GL": "swangle"}) == ["--gl=swangle"]
    assert gpu.pick_gl({"REMOTION_GL": "off"}) == []
    assert gpu.gl_retry_order({}) == [["--gl=angle"], ["--gl=swangle"], []]
    assert gpu.gl_retry_order({"REMOTION_GL": "bogus"})[0] == ["--gl=bogus"] and len(gpu.gl_retry_order({"REMOTION_GL": "bogus"})) >= 2
    assert 1 <= gpu.auto_concurrency(cpu=16, env={}) <= 4 and gpu.auto_concurrency(cpu=2, env={}) == 1
    assert gpu.auto_concurrency(cpu=16, env={"REMOTION_CONCURRENCY": "2"}) == 2


def test_22_fallbacks(tmp_path):
    calls = []

    def rn(cmd, **kw):
        s = " ".join(map(str, cmd))
        calls.append(s)
        if "remotion" in s and "--gl=angle" in s:
            return SimpleNamespace(returncode=1, stdout="GL context error", stderr="")
        if "h264_nvenc" in s:
            return SimpleNamespace(returncode=1, stdout="nvenc fail", stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    r = rd.render_with_fallback(tmp_path / "raw.mp4", tmp_path / "p.json", tmp_path / "v.mp3", tmp_path / "o.mp4",
                                "2.2M", 2, True, runner=rn, env={})
    rem = [c for c in calls if "remotion" in c]
    assert r["rc"] == 0 and len(rem) == 2 and "--gl=angle" not in rem[1]
    assert r["codec_used"] == "libx264(fallback)"
    assert sum("h264_nvenc" in c for c in calls) == 1 and any("libx264" in c for c in calls)
    # H1 게이트 실패 = rc 3
    sb = tmp_path / "sb.json"
    sb.write_text("{}", encoding="utf-8")
    assert rd.main(["--sb", str(sb), "--props", str(sb), "--audio", str(sb), "--ack", str(tmp_path / "none.json"),
                    "--out", str(tmp_path / "o.mp4")]) == 3


# ------------------------------------------------------------------ TTS 23~25
from studio.pipeline import gemini_tts as gtts  # noqa: E402


def _tracker(delay=0.08, fail_at=None):
    state = {"cur": 0, "peak": 0, "calls": 0}
    lock = threading.Lock()

    def synth(text, out, voice=None, style=None, **kw):
        with lock:
            state["cur"] += 1
            state["calls"] += 1
            state["peak"] = max(state["peak"], state["cur"])
        try:
            time.sleep(delay)
            if fail_at is not None and text == fail_at:
                raise gtts.GeminiQuotaError("daily", per_day=True)
            Path(out).write_bytes(b"x")
            return "m1"
        finally:
            with lock:
                state["cur"] -= 1
    return synth, state


def test_23_synth_many_order_and_limit(tmp_path):
    texts = list("abcdef")
    outs = [tmp_path / f"{t}.wav" for t in texts]
    s, st = _tracker()
    r = gtts.synth_many(texts, outs, synth_fn=s, max_workers=3)
    assert [x["i"] for x in r["results"]] == list(range(6)) and r["ok"] == 6 and r["aborted"] is False
    assert [x["path"] for x in r["results"]] == [str(o) for o in outs]
    assert 2 <= st["peak"] <= 3
    s1, st1 = _tracker(delay=0.02)
    gtts.synth_many(texts[:3], outs[:3], synth_fn=s1, max_workers=1)
    assert st1["peak"] == 1


def test_24_quota_aborts(tmp_path):
    texts = list("abcde")
    outs = [tmp_path / f"{t}.wav" for t in texts]
    s, st = _tracker(delay=0.02, fail_at="b")
    r = gtts.synth_many(texts, outs, synth_fn=s, max_workers=1)
    assert r["aborted"] is True and r["ok"] == 1 and st["calls"] == 2 and r["failed"] >= 1
    assert len(r["results"]) == 5 and r["results"][0]["ok"] is True and r["results"][4]["ok"] is False


def test_25_parallel_limit(monkeypatch):
    assert gtts.parallel_limit() == 3
    monkeypatch.setenv("GEMINI_TTS_PARALLEL", "1")
    assert gtts.parallel_limit() == 1
    monkeypatch.setenv("GEMINI_TTS_PARALLEL", "99")
    assert gtts.parallel_limit() == 4


# ------------------------------------------------------------------ my-coder·미니비서 26~29
def test_26_engine_labels():
    la = ma.engine_labels(["my-coder", "qwen3:14b"])
    assert list(la)[0] == ma.ENGINE_MYCODER == "my-coder" and len(la) == 3
    for inst in (["qwen3:14b"], []):
        assert list(ma.engine_labels(inst)) == [ma.ENGINE_AUTO, ma.ENGINE_LOCAL]

    def boom(req):
        raise urllib.error.URLError("down")
    assert list(ma.engine_labels(None, transport=boom)) == [ma.ENGINE_AUTO, ma.ENGINE_LOCAL]
    assert ma.engine_values(["my-coder"])[0] == la["my-coder"]
    assert ma.engine_values([])[0] == ma.ENGINE_LABELS[ma.ENGINE_AUTO]


def test_27_local_generate_prefers_my_coder():
    f = Fake(tags=[tags("my-coder", "qwen3:14b")], v1=[CHAT_OK])
    ma.local_generate("p", transport=f)
    assert f.bodies("v1")[0]["model"] == "my-coder"
    f = Fake(tags=[tags("qwen3:14b")], v1=[CHAT_OK])
    ma.local_generate("p", transport=f)
    assert f.bodies("v1")[0]["model"] == gt.OLLAMA_MODELS[0]


def test_28_modelfile():
    t = (ROOT / "docs" / "specs" / "Modelfile.my-coder").read_text(encoding="utf-8")
    for s in ("FROM {{BASE}}", "PARAMETER temperature 0.1", "PARAMETER num_ctx 8192", "SYSTEM", "한국어", "Python",
              "PowerShell", "장황"):
        assert s in t


def test_29_regression():
    files = ["tests/test_fallback_coder_334.py", "tests/test_gemini_fallback_330.py", "tests/test_gemini_fallback_332.py",
             "tests/test_gemini_tts_split.py", "tests/test_vram_guard.py", "tests/test_mini_assistant_mvp_335.py"]
    p = subprocess.run([sys.executable, "-m", "pytest", *files, "-q", "-p", "no:cacheprovider"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0, p.stdout[-1500:]
