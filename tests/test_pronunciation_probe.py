"""작업 지시서 #189: 단어 발음 프로브 — 모의 speak·transcribe."""
from __future__ import annotations

import pytest

from studio.tools import pronunciation_probe as pp


@pytest.fixture(autouse=True)
def registry(monkeypatch, tmp_path):
    monkeypatch.setattr(pp, "REGISTRY", tmp_path / "reg.json")


def run(tmp_path, heard: dict, fail=()):
    said = {}

    def speak(text, out, order):
        if text in fail:
            raise RuntimeError("합성 실패")
        said[out] = text
        return {"ok": True}

    return pp.probe("엔스케일", speak=speak, transcribe=lambda p: heard[said[p]], work=tmp_path)


def test_best_variant_is_saved(tmp_path):
    v = pp.variants("엔스케일")
    assert v == ["엔스케일", "엔 스 케 일", "엔 스케일"]
    res = run(tmp_path, {v[0]: "앤 스켈", v[1]: "엔스케일", v[2]: "엔스켈"})
    assert res["best"] == v[1] and res["saved"] and pp.lookup("엔스케일")["best"] == v[1]


def test_failed_variant_is_skipped(tmp_path):
    v = pp.variants("엔스케일")
    res = run(tmp_path, {v[1]: "아무 말", v[2]: "엔스케일"}, fail=(v[0],))
    assert res["variants"][0]["cer"] is None and res["best"] == v[2]


def test_above_threshold_is_not_saved(tmp_path):
    res = run(tmp_path, {t: "전혀 다른 말" for t in pp.variants("엔스케일")})
    assert not res["saved"] and res["reason"] and pp.lookup("엔스케일") == {}


def test_broken_registry_is_empty():
    pp.REGISTRY.write_text("{", encoding="utf-8")
    assert pp.lookup("엔스케일") == {} and pp.apply_registry("엔스케일") == "엔스케일"


def test_whole_token_only():
    pp.put("다우", "다 우")
    assert pp.apply_registry("다우, 다우존스\n다우.") == "다 우, 다우존스\n다 우."


def test_dry_run_does_not_synthesize(monkeypatch, capsys):
    monkeypatch.setattr(pp, "probe", lambda *a, **k: pytest.fail("합성 호출"))
    assert pp.main(["휘발유", "--dry-run"]) == 0 and "휘 발 유" in capsys.readouterr().out
