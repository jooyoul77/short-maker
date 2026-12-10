"""작업 지시서 #184 1·2단: 컷 분리·화면/음성 매핑·LLM 검증 — 네트워크·GPU 불필요."""
from __future__ import annotations

from ai_gateway.quality_gate import split_cuts
from studio.tools import voice_plan as vp

SCRIPT = "금리는 4.00%예요. 참석자는 18명입니다!\n10월에 다시 봅니다 verify 하세요? 끝"


def test_cuts_match_gate_and_display_unchanged(tmp_path):
    p = vp.build_plan(SCRIPT, llm=False)
    assert [c["display"] for c in p["cuts"]] == split_cuts(SCRIPT)
    assert p["tts_text"] == " ".join(c["spoken"] for c in p["cuts"])
    assert p["schema"] == "voice_plan_v1" and p["llm_calls"] == 0
    assert p["cuts"][1]["spoken"] == "참석자는 열여덟 명입니다!"
    # 게이트용은 숫자 표기를 예전대로 둔다
    assert p["cuts"][1]["gate"] == "참석자는 18명입니다!"


def test_join_keeps_cut_count_for_lines_without_punctuation():
    assert vp.join_cuts(["첫 줄", "둘째 줄"]) == "첫 줄\n둘째 줄"
    assert vp.join_cuts(["하나.", "둘."]) == "하나. 둘."


def test_llm_called_once_per_hash(tmp_path):
    calls = []

    def llm(prompt):
        calls.append(prompt)
        return "신규 서비스를 베리파이 하세요."

    for _ in range(2):
        p = vp.build_plan("신규 서비스를 verify 하세요.", llm=llm, cache_dir=tmp_path)
        assert p["cuts"][0]["source"] == "llm"
        assert p["cuts"][0]["spoken"] == "신규 서비스를 베리파이 하세요."
        assert p["cuts"][0]["display"] == "신규 서비스를 verify 하세요."
    assert len(calls) == 1


def test_llm_changing_numbers_is_rejected(tmp_path):
    rule = vp.rule_spoken("verify 대상은 18명입니다.")
    for bad in ("베리파이 대상은 열아홉 명입니다.", "베리파이 대상은 열여덟 명입니다. 덧붙입니다.", "verify 대상은 열여덟 명입니다."):
        p = vp.build_plan("verify 대상은 18명입니다.", llm=lambda _: bad, cache_dir=tmp_path / str(len(bad)))
        assert p["cuts"][0]["spoken"] == rule and p["cuts"][0]["source"] == "fallback"


def test_llm_failure_keeps_rule_and_is_not_cached(tmp_path):
    def boom(_):
        raise TimeoutError

    p = vp.build_plan("verify 하세요.", llm=boom, cache_dir=tmp_path)
    assert p["cuts"][0]["source"] == "fallback" and p["llm_calls"] == 1
    assert not list(tmp_path.glob("*.json"))


def test_rule_path_decimals_and_dates():
    assert vp.rule_spoken("4.00%") == "사 퍼센트"
    assert vp.rule_spoken("7.10%") == "칠점 일 퍼센트"
    assert vp.rule_spoken("3.40%") == "삼점 사 퍼센트"
    assert "점" not in vp.rule_spoken("2026.12.11")


def test_registry_applies_whole_token(tmp_path, monkeypatch):
    from studio.pipeline import number_ko as nk
    from studio.tools import pronunciation_probe as pp
    monkeypatch.setattr(nk, "PRON_PATH", tmp_path / "none.json")     # 사전 효과와 분리
    monkeypatch.setattr(pp, "REGISTRY", tmp_path / "reg.json")
    before = vp.rule_spoken("엔스케일 투자")
    pp.put("엔스케일", "엔 스케일")
    assert "엔 스케일" in vp.rule_spoken("엔스케일 투자")
    pp.REGISTRY.unlink()
    assert vp.rule_spoken("엔스케일 투자") == before == "엔스케일 투자"
