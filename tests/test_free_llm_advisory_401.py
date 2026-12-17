"""#401 무료 모델 자문 수집기 계약 테스트 — 네트워크·키 없이 돈다."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scripts.free_llm_advisory as adv  # noqa: E402
from studio import gemini_text  # noqa: E402


def _run(tmp_path, monkeypatch, *, answers, keys, providers="groq,nvidia"):
    calls = []

    def fake_key(name, paths=None):
        return keys.get(name)

    def fake_chat(url, key, prompt, model, config, transport):
        calls.append((url, model))
        return answers.get(model, (None, "http 429: rate limit"))

    monkeypatch.setattr(gemini_text, "fallback_key", fake_key)
    monkeypatch.setattr(gemini_text, "_openai_chat", fake_chat)
    prompt = tmp_path / "p.md"
    prompt.write_text("질문 본문", encoding="utf-8")
    out = tmp_path / "out" / "r.md"
    code = adv.main(["--prompt", str(prompt), "--out", str(out), "--providers", providers,
                     "--no-upload"])
    return code, out, calls


def test_two_providers_both_answered(tmp_path, monkeypatch):
    keys = {"GROQ_API_KEY": "k1", "NVIDIA_API_KEY": "k2"}
    answers = {"openai/gpt-oss-120b": ("## 결론\n①", None), "qwen/qwen4-35b-a3b": ("## 결론\n②", None)}
    code, out, calls = _run(tmp_path, monkeypatch, answers=answers, keys=keys)
    assert code == 0
    md = out.read_text(encoding="utf-8")
    assert "## groq 답변" in md and "## nvidia 답변" in md
    assert "①" in md and "②" in md
    assert "응답 성공: **2/2**" in md
    data = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert data["providers"]["groq"]["status"] == "ok"
    assert data["answers"]["nvidia"] == "## 결론\n②"
    assert len(calls) == 2


def test_missing_key_is_skipped_and_first_model_falls_through(tmp_path, monkeypatch):
    keys = {"GROQ_API_KEY": "k1"}          # nvidia 키 없음
    answers = {"openai/gpt-oss-20b": ("둘째 모델 답", None)}   # 첫 모델 실패 → 둘째 성공
    code, out, _ = _run(tmp_path, monkeypatch, answers=answers, keys=keys)
    assert code == 0                        # 하나는 성공했으니 0
    md = out.read_text(encoding="utf-8")
    assert "건너뜀" in md or "skipped" in md
    assert "둘째 모델 답" in md
    data = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert data["providers"]["nvidia"]["status"] == "skipped"
    assert data["providers"]["groq"]["model"] == "openai/gpt-oss-20b"
    assert [t["ok"] for t in data["providers"]["groq"]["tried"]] == [False, True]


def test_all_failed_returns_1(tmp_path, monkeypatch):
    code, out, _ = _run(tmp_path, monkeypatch, answers={}, keys={"GROQ_API_KEY": "k1", "NVIDIA_API_KEY": "k2"})
    assert code == 1
    assert "응답 성공: **0/2**" in out.read_text(encoding="utf-8")


def test_missing_prompt_file_returns_2(tmp_path, capsys):
    code = adv.main(["--prompt", str(tmp_path / "없음.md"), "--out", str(tmp_path / "r.md"), "--no-upload"])
    assert code == 2
    assert "질문 파일 없음" in capsys.readouterr().out


def test_unknown_provider_returns_2(tmp_path, capsys):
    prompt = tmp_path / "p.md"
    prompt.write_text("질문", encoding="utf-8")
    code = adv.main(["--prompt", str(prompt), "--out", str(tmp_path / "r.md"), "--providers", "groq,chatgpt"])
    assert code == 2
    assert "모르는 제공자" in capsys.readouterr().out
