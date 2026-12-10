"""작업 지시서 #184 3단: 컷별 음성 선검증·잠금 — 모의 transcribe, 네트워크·GPU 불필요."""
from __future__ import annotations

import wave

import pytest

from studio.tools import voice_plan as vp
from studio.tools import voice_precheck as vc
from tests.voice_mocks import tone, words

SCRIPT = "오늘은 새 소식을 전해 드립니다. 모집. 금리는 4.00%입니다."
HEARD = ["오늘은 새 소식을 전해 드립니다.", "모집.", "금리는 4.00%입니다."]


def run(tmp_path, heard, script=SCRIPT, **kw):
    plan = vp.build_plan(script, llm=False)
    raw = tone(tmp_path / "voice_raw.wav")
    return plan, raw, vc.precheck_voice(raw, plan, transcribe=lambda p: words(*heard), work=tmp_path, **kw)


def test_all_pass(tmp_path):
    _, _, rep = run(tmp_path, HEARD)
    assert rep["ok"] and rep["status"] == "pass" and [c["status"] for c in rep["cuts"]] == ["pass"] * 3
    assert (tmp_path / "voice_precheck_report.json").exists()


def test_only_mangled_cut_fails(tmp_path):
    _, _, rep = run(tmp_path, [HEARD[0], "무집.", HEARD[2]])
    assert not rep["ok"] and rep["failed"] == [2]
    assert [c["status"] for c in rep["cuts"]] == ["pass", "fail", "pass"]


@pytest.mark.parametrize("heard", ["금리는 사점영영 퍼센트입니다.", "금리는 4.00 퍼센트입니다.", "금리는 사 퍼센트입니다."])
def test_number_spelling_difference_is_not_an_error(tmp_path, heard):
    _, _, rep = run(tmp_path, [HEARD[0], HEARD[1], heard])
    assert rep["ok"], rep["cuts"][2]


def test_wrong_number_fails(tmp_path):
    _, _, rep = run(tmp_path, [HEARD[0], HEARD[1], "금리는 5%입니다."])
    assert rep["failed"] == [3] and rep["cuts"][2]["missing_numbers"] == ["4"]


def test_word_count_mismatch_is_unknown(tmp_path):
    _, _, rep = run(tmp_path, ["오늘은 전해.", HEARD[1], HEARD[2]])
    assert rep["cuts"][0]["status"] == "unknown" and rep["ok"] and rep["failed"] == []


def test_stt_unavailable_is_skipped(tmp_path):
    plan = vp.build_plan(SCRIPT, llm=False)
    raw = tone(tmp_path / "voice_raw.wav")

    def boom(p):
        raise RuntimeError("CUDA 없음")

    for fn in (boom, lambda p: None):
        rep = vc.precheck_voice(raw, plan, transcribe=fn)
        assert rep["status"] == "skipped" and rep["ok"] and rep["reason"]


def test_prompt_is_hint_not_script(tmp_path):
    seen = {}

    def fn(raw, prompt=None):
        seen["prompt"] = prompt
        return words(*HEARD)

    vc.precheck_voice(tone(tmp_path / "a.wav"), vp.build_plan(SCRIPT, llm=False), transcribe=fn)
    assert seen["prompt"].startswith("경제 뉴스 아나운서") and "모집" not in seen["prompt"]


def test_lock_cached_and_partial_assembly(tmp_path):
    plan, raw, rep = run(tmp_path, HEARD)
    vc.lock_and_save(tmp_path, rep, plan)
    assert len(list((tmp_path / "voice_cuts").glob("*.wav"))) == 3
    hit = vc.locked_report(tmp_path, raw, plan, {})
    assert hit["cached"] and hit["status"] == "pass"
    new = vp.build_plan(SCRIPT.replace("모집.", "마감."), llm=False)
    assert vc.locked_report(tmp_path, raw, new, {}) is None
    said = []

    def speak(text, out, order):
        said.append(text)
        tone(out, 0.5)
        return {"ok": True}

    assert vc.assemble_from_lock(raw, new, {}, tmp_path, speak=speak)
    assert said == ["마감."]
    with wave.open(str(raw)) as w:
        assert w.getnframes() > 0


@pytest.mark.parametrize("kw,bad", [
    (dict(sec=0.1), "길이"), (dict(sec=1.0, lead=2.0), "앞 무음"), (dict(sec=1.0, amp=60000), "클리핑"),
])
def test_audio_health(tmp_path, kw, bad):
    h = vc.audio_health(tone(tmp_path / "x.wav", **kw))
    assert h["ok"] is False and any(bad in r for r in h["reasons"])
    assert vc.audio_health(tone(tmp_path / "ok.wav"))["ok"] is True


def test_idiomatic_native_number_is_not_a_quantity(tmp_path):
    _, _, rep = run(tmp_path, ["물기 하나뿐인데 샐러드가 달라집니다."], script="물기 하나 뿐인데 샐러드가 달라집니다.")
    assert rep["ok"], rep["cuts"]
    _, _, rep = run(tmp_path, ["물겨나 뿐인데 샐러드가 달라집니다."], script="물기 하나 뿐인데 샐러드가 달라집니다.")
    assert rep["cuts"][0]["missing_numbers"] == []


def test_mangled_dict_term_fails(tmp_path, monkeypatch):
    from studio.pipeline import number_ko as nk
    d = nk.load_pronunciation()
    d["replace"]["휘발유"] = "기름값"
    monkeypatch.setattr(nk, "load_pronunciation", lambda: d)
    _, _, rep = run(tmp_path, ["피발류 8.6% 덕분입니다."], script="휘발유 8.6% 덕분입니다.")
    assert rep["cuts"][0]["status"] == "fail" and rep["failed"] == [1]
    assert "기름값" in [v["term"] for v in rep["cuts"][0]["critical"]]


@pytest.mark.parametrize("heard,ok", [("그런데 낯선 딱 지수는 3.03% 빠졌습니다.", False),
                                      ("그런데 나스닥 지수는 3.03% 빠졌습니다.", True)])
def test_nasdaq_term(tmp_path, heard, ok):
    _, _, rep = run(tmp_path, [heard], script="그런데 나스닥 지수는 3.03% 빠졌습니다.")
    assert rep["ok"] is ok, rep["cuts"]


# #187 이 실제로 받아쓴 줄들 (대본, STT) — None 은 대본 그대로
REAL_187 = [
    ("물가는 예상대로, 증시는 무너졌습니다.", "물가는 예상대로 증시는 무너졌습니다."),
    ("11월 물가는 한 달 전보다 0.1% 내렸습니다.", None),
    ("1년 전보다는 3.7% 예상과 똑같았습니다.", None),
    ("휘발유 8.6%, 에너지 4.6% 덕분입니다.", "피발류 8.6%, 에너지 4.6% 덕분입니다."),
    ("근원 물가는 0.2%, 1년으로 2.9% 올랐습니다.", None),
    ("그런데 다우 3.14%, 나스닥 지수는 3.03% 빠졌습니다.", "그런데 다오 3.14% 나스닥 지수는 3.03% 빠졌습니다."),
    ("S&P 500은 2.88%, 종목 97%가 하락했습니다.", "에스앤피 500은 2.88% 종목 97%가 하락했습니다."),
    ("10년 물금리는 장종 4.99%까지 마감은 4.91%였습니다.", None),
    ("왜일까요? 물가가 연준 목표의 2배에 가까웠습니다.", "왜일까요? 물가가 연준 목표에 2배에 가까웠습니다."),
    ("시장은 1월 금리 인상 확률을 75.8%로 봅니다.", None),
    ("엔비디아가 투자한 데이터센터 업체가 공사를 멈췄습니다.", "엔비디아가 투자한 데이터 센터 업체가 공사를 멈췄습니다."),
    ("연말 손절 매도까지 겹쳤습니다.", None),
    ("어제 버티던 시장이 하루만에 뒤집혔습니다. 다음은 환율입니다.", "어제 버티던 시장에 하루만에 뒤집혔습니다. 다음은 환율입니다."),
]


def test_real_187_only_gasoline_and_dow_fail(tmp_path):
    script = " ".join(s for s, _ in REAL_187)
    _, _, rep = run(tmp_path, [h or s for s, h in REAL_187], script=script)
    bad = [c["display"] for c in rep["cuts"] if c["status"] == "fail"]
    assert len(bad) == 2 and "휘발유" in bad[0] and "다우" in bad[1], [
        (c["cut"], c["display"], c["cer"], c["missing_numbers"], c["critical"]) for c in rep["cuts"] if c["status"] == "fail"]
