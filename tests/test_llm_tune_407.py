"""#407 무료 LLM 체인 4종 튜닝 계약 테스트 — 네트워크·실키·실제 상태 파일 없음.

1) OpenRouter 죽은(404)·한도(429) 슬러그를 기억해 다시 부르지 않는다.
2) K-EXAONE 예산 8000(상한 12000)·타임아웃 180/240초, reasoning 만 남았을 때의 폴백.
3) 한국어 출력에 섞인 외국어 문자 감지 → 재요청 → 정리.
4) 로컬 qwen3 계열 `/no_think` 접두.
"""
import io
import json
import urllib.error

import pytest

from studio import gemini_text as gt
from studio import lang_guard as lg
from studio.shotkit_sian import pipeline

MODEL = json.loads((pipeline.ROOT / "docs" / "specs" / "392_smoke_model_rabbit.json").read_text(encoding="utf-8"))
SPEC = pipeline.ROOT / "docs" / "specs" / "392_smoke_rabbit.json"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for e in ("SHORTS_NO_LLM_FALLBACK", "OPENROUTER_MODELS", "OLLAMA_NO_THINK", "EXAONE_TIMEOUT",
              "EXAONE_RETRY_TIMEOUT", "LLM_FALLBACK_JSON", "OLLAMA_TEXT_MODELS", "NVIDIA_MODELS"):
        monkeypatch.delenv(e, raising=False)


def _http(code, body=""):
    return urllib.error.HTTPError("u", code, "e", {}, io.BytesIO(body.encode()))


def _ok(text="답"):
    return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}


# ---------------------------------------------------------------- 1) 죽은·한도 슬러그
def test_openrouter_list_drops_dead_muse_and_keeps_two_live_slugs():
    assert "meta/muse-ember-1.1:free" not in gt.OPENROUTER_MODELS      # 404(무료 종료)
    assert gt.OPENROUTER_MODELS[0] == "google/gemma-4-26b-a4b-it:free"
    assert all(m.endswith(":free") for m in gt.OPENROUTER_MODELS)


def test_404_is_recorded_as_dead_and_skipped_next_time(tmp_path):
    path = tmp_path / "h.json"
    assert gt.model_block("openrouter", "a/x:free", path=path) == ""
    assert gt.mark_model_failure("openrouter", "a/x:free", "HTTP 404: no such model", path=path) == "dead"
    assert gt.model_block("openrouter", "a/x:free", path=path) == "dead"
    assert gt.live_models("openrouter", ["a/x:free", "b/y:free"], path=path) == ["b/y:free"]
    saved = json.loads(path.read_text(encoding="utf-8"))["models"]["openrouter:a/x:free"]
    assert saved["state"] == "dead" and saved["until"] > 0


def test_429_cools_down_then_returns(tmp_path):
    path, now = tmp_path / "h.json", 1_000_000.0
    gt.mark_model_failure("openrouter", "a/x:free", "HTTP 429: rate limit", path=path, now=now)
    assert gt.model_block("openrouter", "a/x:free", path=path, now=now + 60) == "cooldown"
    later = now + gt.COOL_MINUTES * 60 + 1
    assert gt.model_block("openrouter", "a/x:free", path=path, now=later) == ""
    assert gt.live_models("openrouter", ["a/x:free"], path=path) == ["a/x:free"]


def test_other_errors_are_not_recorded_and_success_clears(tmp_path):
    path = tmp_path / "h.json"
    assert gt.mark_model_failure("groq", "m", "HTTP 500: boom", path=path) == ""
    assert path.exists() is False
    gt.mark_model_failure("openrouter", "a/x:free", "HTTP 410: gone", path=path)
    assert gt.model_block("openrouter", "a/x:free", path=path) == "dead"
    gt.mark_model_ok("openrouter", "a/x:free", path=path)
    assert gt.model_block("openrouter", "a/x:free", path=path) == ""


def test_real_chain_skips_dead_slug_without_calling_it(monkeypatch, tmp_path):
    """transport 를 주지 않은 실서비스 경로만 기억을 쓴다(테스트 주입 transport 는 그대로)."""
    monkeypatch.setenv("LLM_HEALTH_STATE", str(tmp_path / "h.json"))
    monkeypatch.setattr(gt, "_generate_gemini",
                        lambda *a, **k: {"text": None, "error": "HTTP 500", "model": "m", "calls": 0})
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: "k" if name == "OPENROUTER_API_KEY" else None)
    calls = []

    def fake_chat(url, key, prompt, model, config, transport):
        calls.append(model)
        if model == gt.OPENROUTER_MODELS[0]:
            return None, "HTTP 404: no such model"
        return "답", None

    monkeypatch.setattr(gt, "_openai_chat", fake_chat)   # 실제 HTTP 없음
    r1 = gt._generate_chain("p", api_key="AIza" + "z" * 30, models=("m1",), transport=None)
    assert r1["text"] == "답" and calls[0] == gt.OPENROUTER_MODELS[0]
    calls.clear()
    gt._generate_chain("p", api_key="AIza" + "z" * 30, models=("m1",), transport=None)
    assert gt.OPENROUTER_MODELS[0] not in calls          # 404 를 기억해 두 번 부르지 않는다
    assert calls == [gt.OPENROUTER_MODELS[1]]


# ---------------------------------------------------------------- 2) K-EXAONE 예산·타임아웃
def test_exaone_budget_and_timeouts():
    assert gt.MIN_TOKENS["exaone"] == 8000
    assert gt.EXAONE_TIMEOUT == 180 and gt.EXAONE_RETRY_TIMEOUT == 240
    assert gt.exaone_timeout(0) == 180 and gt.exaone_timeout(1) == 240


def test_exaone_timeout_env_override(monkeypatch):
    monkeypatch.setenv("EXAONE_TIMEOUT", "150")
    assert gt.exaone_timeout(0) == 150 and gt.exaone_timeout(1) == 150


def test_exaone_request_is_clamped_to_12000():
    sent = {}

    def fake(req):
        sent.update(json.loads(req.data.decode()))
        return _ok("답")

    text, err = gt._openai_chat(gt.EXAONE_API, "k", "p", "k-exaone", {"maxOutputTokens": 16000}, fake)
    assert text == "답" and sent["max_tokens"] == 12000       # 16000 은 120초 타임아웃이었다


def test_exaone_reasoning_only_without_json_is_rejected():
    truncated = {"choices": [{"message": {"content": None, "reasoning_content": "생각만 가득"},
                              "finish_reason": "stop"}], "usage": {"reasoning_tokens": 900}}

    def fake(req):
        return truncated

    text, err = gt._openai_chat(gt.EXAONE_API, "k", "p", "k-exaone", {}, fake)
    assert text == "생각만 가득" and "reasoning_content" in err          # JSON 이 아니면 쓸 수 있는 답


def test_exaone_reasoning_only_is_dropped_in_json_mode(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_JSON", "1")
    truncated = {"choices": [{"message": {"content": None, "reasoning_content": "생각만 가득"},
                              "finish_reason": "stop"}], "usage": {"reasoning_tokens": 900}}

    def fake(req):
        return truncated

    text, err = gt._openai_chat(gt.EXAONE_API, "k", "p", "k-exaone", {}, fake)
    assert text is None and "JSON" in err


def test_json_mode_reasoning_with_object_is_kept(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_JSON", "1")
    body = {"choices": [{"message": {"content": None, "reasoning_content": "{\"a\": 1}"},
                         "finish_reason": "stop"}], "usage": {"reasoning_tokens": 10}}
    text, _ = gt._openai_chat(gt.EXAONE_API, "k", "p", "k-exaone", {}, lambda req: body)
    assert text == "{\"a\": 1}"


# ---------------------------------------------------------------- 3) 한국어 아닌 문자
def test_scan_finds_russian_and_chinese_runs():
    r = lg.scan("문 앞에 토끼를 세우면 便하고 пред判 좋아요. 行动 은 빼세요.")
    assert r["ok"] is False
    assert {h["text"] for h in r["hits"]} >= {"пред判", "行动"}
    assert r["scripts"]["cyrillic"] == 5 and r["scripts"]["han"] == 3


def test_scan_passes_normal_korean_english_numbers():
    assert lg.scan("커튼봉은 따로고 아래 틈은 남아요. 100% OK, 3.5cm, #태그 27번")["ok"] is True


def test_strip_removes_only_foreign_letters():
    assert lg.strip("커튼 пред判 설치 便 끝") == "커튼 설치 끝"


def test_obj_helpers_only_touch_string_values():
    obj = {"title": "좋아요", "shots": [{"text": "커튼 行动"}, {"text": "정상"}]}
    assert lg.scan_obj(obj)["ok"] is False
    assert lg.strip_obj(obj) == {"title": "좋아요", "shots": [{"text": "커튼"}, {"text": "정상"}]}
    assert lg.scan_obj({"пред判": "정상"})["ok"] is True        # 키 이름은 보지 않는다


def test_prompt_note_mentions_the_offending_tokens():
    note = lg.prompt_note([{"script": "cyrillic", "text": "пред判", "start": 0}])
    assert "пред判" in note and "한국어" in note


def _dirty_model():
    m = json.loads(json.dumps(MODEL, ensure_ascii=False))
    first = m["shots"][0]
    first["text"] = "커튼 пред判 설치"
    return m


def test_pipeline_retries_once_then_keeps_clean_answer(tmp_path, monkeypatch):
    calls = []

    def fake_generate(prompt, config):
        calls.append(prompt)
        text = _dirty_model() if len(calls) == 1 else MODEL
        return {"text": json.dumps(text, ensure_ascii=False), "provider": "groq", "model": "fake", "error": None}

    monkeypatch.setattr(pipeline, "_default_generate", fake_generate)
    run_dir = tmp_path / "run"
    rc = pipeline.main(["--spec", str(SPEC), "--channel", "living", "--out", str(tmp_path / "x.html"),
                        "--run-dir", str(run_dir), "--attempts", "3", "--rendered-at", "2026-12-17T00:00:00Z"])
    assert rc == 0 and len(calls) == 2
    assert "한국어가 아닌 문자" in calls[1]
    text = (run_dir / "text-overlays.json").read_text(encoding="utf-8")
    assert "пред判" not in text


def test_pipeline_strips_when_last_attempt_is_dirty(tmp_path, monkeypatch, capsys):
    def fake_generate(prompt, config):
        return {"text": json.dumps(_dirty_model(), ensure_ascii=False), "provider": "groq", "model": "fake",
                "error": None}

    monkeypatch.setattr(pipeline, "_default_generate", fake_generate)
    run_dir = tmp_path / "run"
    rc = pipeline.main(["--spec", str(SPEC), "--channel", "living", "--out", str(tmp_path / "x.html"),
                        "--run-dir", str(run_dir), "--attempts", "1", "--rendered-at", "2026-12-17T00:00:00Z"])
    assert rc == 0
    res = json.loads(capsys.readouterr().out.strip().splitlines()[-1][7:])
    assert any("외국어 문자" in w for w in res["warnings"])
    assert "пред判" not in (run_dir / "text-overlays.json").read_text(encoding="utf-8")


def test_blog_check_warns_on_foreign_letters():
    from blog_auto import checks
    draft = {"title": "가습기 추천", "tags": ["a"] * 5, "table_rows": [["항목", "값"], ["무게", "1kg"]],
             "body_markdown": "가습기를 行动 설치했어요. " + "본문 " * 400}
    v = checks.run_checks(draft, "naver_1030", {"banned_phrases": [], "check_params": {}}, facts=None)
    lang = [x for x in v["violations"] if x["rule_id"] == "CHK-LANG"]
    assert lang and lang[0]["severity"] == "warn"


# ---------------------------------------------------------------- 4) qwen3 /no_think
def test_ollama_chat_prefixes_no_think_for_qwen3():
    sent = []

    def fake(req):
        sent.append(json.loads(req.data.decode()))
        return {"message": {"content": "답"}, "eval_count": 1, "eval_duration": 10 ** 9}

    gt.ollama_chat("대본을 써라", model="qwen3:14b", think=False, transport=fake)
    assert sent[0]["messages"][0]["content"].startswith("/no_think\n")


def test_ollama_chat_leaves_other_models_and_thinking_calls_alone():
    sent = []

    def fake(req):
        sent.append(json.loads(req.data.decode()))
        return {"message": {"content": "답"}, "eval_count": 1, "eval_duration": 10 ** 9}

    gt.ollama_chat("p", model="gemma4:12b", think=False, transport=fake)
    gt.ollama_chat("p", model="qwen3:14b", think=True, transport=fake)
    assert not sent[0]["messages"][0]["content"].startswith("/no_think")
    assert not sent[1]["messages"][0]["content"].startswith("/no_think")


def test_no_think_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("OLLAMA_NO_THINK", "0")
    sent = []

    def fake(req):
        sent.append(json.loads(req.data.decode()))
        return {"message": {"content": "답"}, "eval_count": 1, "eval_duration": 10 ** 9}

    gt.ollama_chat("p", model="qwen3:14b", think=False, transport=fake)
    r = gt.ollama_chat("p", model="qwen3:14b", think=False, transport=fake)
    assert not sent[0]["messages"][0]["content"].startswith("/no_think") and r["no_think"] is False


def test_no_think_prefix_is_not_doubled():
    assert gt._no_think_prompt("/no_think\n이미 붙음", "qwen3:14b", False) == ("/no_think\n이미 붙음", True)


def test_openai_chat_prefixes_local_qwen3():
    sent = []

    def fake(req):
        sent.append(json.loads(req.data.decode()))
        return _ok("답")

    gt._openai_chat(gt.OLLAMA_API, None, "p", "qwen3:14b", {}, fake)
    gt._openai_chat(gt.OLLAMA_API, None, "p", "gemma4:12b", {}, fake)
    assert sent[0]["messages"][0]["content"].startswith("/no_think")
    assert not sent[1]["messages"][0]["content"].startswith("/no_think")


def test_blog_local_review_prefixes_qwen3_only():
    from blog_auto import local_review
    bodies = []

    class _Res:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"message": {"content": "{\"verdict\": \"pass\"}"}}).encode("utf-8")

    def opener(req, timeout=300):
        bodies.append(json.loads(req.data.decode()))
        return _Res()

    local_review.chat("qwen3:14b", "sys", "user", opener=opener)
    local_review.chat("gemma4:12b", "sys", "user", opener=opener)
    assert bodies[0]["messages"][-1]["content"].startswith("/no_think")
    assert not bodies[1]["messages"][-1]["content"].startswith("/no_think")


def test_gateway_adapter_prefixes_qwen3(monkeypatch):
    from ai_gateway.adapters.base import TextRequest
    from ai_gateway.adapters.ollama_text import OllamaTextAdapter
    sent = []
    monkeypatch.setattr(OllamaTextAdapter, "_post", lambda self, path, body, timeout=900: sent.append(body) or
                        {"message": {"content": "{}"}})
    ad = OllamaTextAdapter(vram_probe=lambda: None)
    ad.generate({"id": "qwen3_14b", "ollama_name": "qwen3:14b"}, TextRequest(model="qwen3_14b", prompt="대본"))
    ad.generate({"id": "gemma4_12b", "ollama_name": "gemma4:12b"}, TextRequest(model="gemma4_12b", prompt="대본"))
    assert sent[0]["messages"][-1]["content"].startswith("/no_think")
    assert sent[1]["messages"][-1]["content"] == "대본"


def test_cut_repeated_skips_model(tmp_path):
    import studio.gemini_text as gt
    p = tmp_path / "h.json"
    prov, m = "openrouter", "nvidia/nemotron-3.5-lightning:free"
    assert gt.mark_model_failure(prov, m, gt.TRUNCATED, path=p) == ""
    assert gt.model_block(prov, m, path=p) == ""
    assert gt.mark_model_failure(prov, m, gt.TRUNCATED, path=p) == "cooldown"
    assert gt.model_block(prov, m, path=p) == "cooldown"
    assert gt.GEMINI_DEFAULT_MODELS == ("gemini-3.5-flash-lite", "gemini-3.8-flash")
