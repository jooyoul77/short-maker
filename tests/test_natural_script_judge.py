"""#298 — 대본 자연스러움 검수(test_nat_*)·제미나이 음성 감수(test_aud_*). 네트워크·GPU·ffmpeg·TTS 0회."""
from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

from studio import script_naturalness as sn

ROOT = Path(__file__).resolve().parent.parent
YEN = ROOT / "docs" / "orders" / "issue_20261213_yen_boj_part2_v4.json"
TRAILER = ROOT / "docs" / "orders" / "issue_20261214_japan_rates_trailer.json"


def _load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def _codes(res, level=None):
    return {i["code"] for i in res["issues"] if level is None or i["level"] == level}


NI = "값이 올랐습니다"
YO = "값이 올랐어요"


# ---------------------------------------------------------------- test_nat_*
def test_nat_split_sentences():
    assert sn.split_sentences("하나입니다. 둘입니까? 셋이다!") == ["하나입니다.", "둘입니까?", "셋이다!"]
    assert sn.split_sentences("값이 올랐습니다 다음은 내렸어요 그리고 끝이죠") == ["값이 올랐습니다", "다음은 내렸어요", "그리고 끝이죠"]
    assert sn._extract(["가 나", "다 라", "마 바"])[0] == ["가 나", "다 라", "마 바"]


def test_nat_golden_yen():
    r = sn.analyze(_load(YEN))
    assert r["verdict"] == "fail" and r["schema"] == "script_natural_v1"
    m = r["metrics"]
    assert (m["sentences"], m["news"], m["questions"]) == (14, 13, 0)
    assert m["news_max_run"] >= 12 and m["news_ratio"] > 0.5


def test_nat_golden_trailer():
    r = sn.analyze(_load(TRAILER))
    m = r["metrics"]
    assert r["verdict"] == "fail" and m["news"] == 5 and m["news_max_run"] >= 4


def test_nat_boundaries():
    mix = [NI, YO, NI, YO, NI, YO, YO]                     # 3/7, 연속 0
    r = sn.analyze(mix)
    assert "news_max_run" not in _codes(r) and "news_ratio" not in _codes(r) and r["verdict"] != "fail"
    r = sn.analyze([NI, YO, NI, YO, NI, YO, NI])           # 4/7 = 57%
    assert "news_ratio" in _codes(r, "fail")
    r = sn.analyze([NI, YO] * 4)                           # 4/8 = 0.5 정확히
    assert r["verdict"] != "fail" and r["metrics"]["news_ratio"] == 0.5


def test_nat_consecutive_two():
    r = sn.analyze([NI, NI, YO, YO, YO])
    it = [i for i in r["issues"] if i["code"] == "news_max_run"][0]
    assert it["level"] == "fail" and it["sentences"] == [1, 2]


def test_nat_all_nida_family_counted():
    r = sn.analyze(["합니다", "입니다", "올립니다", "봅니다", "그렇죠", "맞아요", "네요", "그래요"])
    assert r["metrics"]["news"] == 4


def test_nat_question_without_mark():
    r = sn.analyze(["왜 이럴까요", "그건 모릅니다"])
    assert r["metrics"]["questions"] >= 1


def test_nat_plain_da_is_warn_only():
    r = sn.analyze(["값이 오른다.", "그래서 샀어요.", "맞죠", "좋아요"])
    assert "plain_da" in _codes(r, "warn") and r["verdict"] != "fail"


def test_nat_warn_combo():
    r = sn.analyze(["가나다라마바", "사아자차카타", "하하하하하하", "파파파파파파"])
    assert r["verdict"] == "warn"
    assert {"no_question", "no_turn", "monotone"} <= _codes(r, "warn")


def test_nat_natural_errors():
    errs = sn.natural_errors(_load(YEN))
    assert len(errs) >= 2 and any("1~12번" in e for e in errs) and any("13문장" in e for e in errs)
    assert sn.natural_errors([NI, YO, "그런데 왜일까요?", YO]) == []


def test_nat_dict_inputs_never_raise():
    d = {"payload": {"beats": [["왜 올랐을까요?", ["a", "b", "c"]], ["그런데 오히려 내렸어요", ["a", "b", "c"]],
                              ["내 지갑은 이렇게 달라지죠", ["a", "b", "c"]], [NI, ["a", "b", "c"]]]}}
    assert sn.analyze(d)["metrics"]["sentences"] == 4
    assert sn.analyze({"narration": "첫 문장입니다. 둘째 문장이에요."})["metrics"]["sentences"] == 2
    for bad in (None, 123, {}, {"x": 1}, [], [[]], object()):
        r = sn.analyze(bad)
        assert r["verdict"] == "warn" and r["metrics"]["sentences"] == 0 and _codes(r) == {"unreadable"}


def test_nat_enforce_codes(capsys):
    assert sn.enforce([NI, YO, "그런데 왜일까요?", YO])[0] == 0
    assert sn.enforce([NI, NI, NI])[0] == 6
    assert sn.enforce(None)[0] == 5
    assert sn.main(["--script", str(ROOT / "nope.json")]) == 4
    assert sn.main(["--text", "값이 올랐습니다. 값이 내렸습니다."]) == 6


def test_nat_llm_connection_refused_skips():
    def tr(method, url, body, timeout):
        raise ConnectionRefusedError()
    r = sn.check([NI, YO], llm=True, transport=tr)
    assert r["llm"]["status"] == "skipped" and r["llm"]["reason"] == "ConnectionRefusedError"


def _fake(resp_text, models=("gemma4:12b",)):
    def tr(method, url, body, timeout):
        if url.endswith("/api/tags"):
            return {"models": [{"name": m} for m in models]}
        return {"response": resp_text}
    return tr


def test_nat_llm_ok():
    r = sn.check([NI, YO], llm=True, transport=_fake('{"score":6,"weak":["반전 약함"],"one_line":"반전을 살리세요"}'))
    assert r["llm"]["status"] == "ok" and r["llm"]["score"] == 6 and r["llm"]["one_line"] == "반전을 살리세요"


def test_nat_llm_garbage_and_missing_model():
    assert sn.check([NI, YO], llm=True, transport=_fake("그냥 텍스트"))["llm"]["status"] == "error"
    r = sn.check([NI, YO], llm=True, transport=_fake("{}", models=("other:1b",)))
    assert r["llm"]["status"] == "skipped" and r["llm"]["reason"] == "model_not_installed"
