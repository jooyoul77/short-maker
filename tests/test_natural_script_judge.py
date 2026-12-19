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
    assert r["verdict"] == "warn" and m["news"] == 3 and m["news_max_run"] >= 1   # 주문서 개정(2026-12-14 이후)에 맞춰 골든 갱신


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


# ---------------------------------------------------------------- test_aud_*
import io
from datetime import datetime

from studio import audio_judge_gemini as ajg

FAKE_KEY = "AIzaSyFAKEFAKEFAKEFAKEFAKE0123456789"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ajg, "STATE_PATH", tmp_path / "state" / "judge.json")
    monkeypatch.setattr(ajg, "QC_LOG", tmp_path / "qc" / "judge.jsonl")
    monkeypatch.setattr(ajg.gt, "api_key", lambda: FAKE_KEY)
    monkeypatch.delenv("SHORTS_AUDIO_JUDGE", raising=False)
    monkeypatch.delenv("GEMINI_AUDIO_DAILY_MAX", raising=False)
    monkeypatch.delenv("GEMINI_AUDIO_MODEL", raising=False)
    wav = tmp_path / "narration.wav"
    wav.write_bytes(b"RIFF" + b"\0" * 2000)
    return {"wav": wav, "work": tmp_path / "work", "tmp": tmp_path}


def _ok_resp(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class Tr:
    def __init__(self, *items):
        self.items, self.reqs = list(items), []

    def __call__(self, req):
        self.reqs.append(req)
        it = self.items.pop(0) if len(self.items) > 1 else self.items[0]
        if isinstance(it, BaseException):
            raise it
        return it


def _http(code, body=""):
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(body.encode("utf-8")))


def _judge(env, tr, **kw):
    kw.setdefault("prober", lambda p: 30.0)
    kw.setdefault("work", env["work"])
    return ajg.judge(env["wav"], transport=tr, name="t", **kw)


def test_aud_no_key(env, monkeypatch):
    monkeypatch.setattr(ajg.gt, "api_key", lambda: None)
    tr = Tr(_ok_resp("{}"))
    r = _judge(env, tr)
    assert (r["status"], r["reason"], r["calls"]) == ("skipped", "no_key", 0) and not tr.reqs


def test_aud_no_audio_and_disabled(env, monkeypatch):
    r = ajg.judge(env["tmp"] / "nope.wav", transport=Tr(_ok_resp("{}")))
    assert (r["status"], r["reason"]) == ("skipped", "no_audio")
    monkeypatch.setenv("SHORTS_AUDIO_JUDGE", "0")
    assert _judge(env, Tr(_ok_resp("{}")))["reason"] == "disabled"
    monkeypatch.delenv("SHORTS_AUDIO_JUDGE")
    assert ajg.judge(env["wav"], transport=Tr(_ok_resp("{}")), order={"audio_judge": False})["reason"] == "disabled"
    assert ajg.enforce(env["tmp"] / "nope.wav")[0] == 4


def test_aud_prepare_ffmpeg_command(env):
    cmds = []
    big = env["tmp"] / "long.wav"
    big.write_bytes(b"\0" * 100)
    out = ajg.prepare(big, env["tmp"] / "o", max_sec=60, runner=cmds.append, prober=lambda p: 600.0)
    c = cmds[0]
    assert c[c.index("-ac") + 1] == "1" and c[c.index("-ar") + 1] == "16000" and c[c.index("-t") + 1] == "60"
    assert out["sampled"] is True and out["whole"] is False and out["sec"] == 60.0 and out["mime"] == "audio/mpeg"
    cmds.clear()
    short = ajg.prepare(big, env["tmp"] / "o", prober=lambda p: 30.0, runner=cmds.append)
    assert cmds == [] and short["whole"] is True and short["sampled"] is False and short["mime"] == "audio/wav"


def test_aud_success_and_request_shape(env):
    tr = Tr(_ok_resp('{"score":7,"stiff_news_read":"없음","mumbled":[],"breath_break":"반전 구간이 처짐","one_line":"반전을 살리세요"}'))
    r = _judge(env, tr)
    assert r["status"] == "ok" and r["score"] == 7 and r["calls"] == 1 and r["verdict"] == "breath"
    assert Path(r["report_path"]).is_file()
    req = tr.reqs[0]
    body = req.data.decode("utf-8")
    d = json.loads(body)
    part = d["contents"][0]["parts"][1]["inline_data"]
    assert part["mime_type"] == "audio/wav" and part["data"]
    assert FAKE_KEY not in body and FAKE_KEY not in json.dumps(r)
    assert req.get_header("X-goog-api-key") == FAKE_KEY
    assert (env["tmp"] / "qc" / "judge.jsonl").is_file()


def test_aud_429_perday_marks_quota_no_retry(env):
    body = json.dumps({"error": {"details": [{"retryDelay": "40s"}], "message": "GenerateRequestsPerDay"}})
    tr = Tr(_http(429, body))
    r = _judge(env, tr)
    assert (r["status"], r["reason"]) == ("skipped", "quota") and len(tr.reqs) == 1
    st = json.loads(ajg.STATE_PATH.read_text(encoding="utf-8"))
    assert st["date"] == datetime.now().strftime("%Y-%m-%d") and st["quota_hit"] is True and st["per_day"] is True
    tr2 = Tr(_ok_resp("{}"))
    assert _judge(env, tr2)["reason"] == "quota" and not tr2.reqs          # 오늘은 다시 두드리지 않는다


def test_aud_404_tries_next_model_then_unavailable(env):
    tr = Tr(_http(404, "no model"))
    r = _judge(env, tr)
    assert r["status"] == "warn" and r["reason"] == "model_unavailable" and len(tr.reqs) == 3
    tr = Tr(_http(404, "no model"), _ok_resp('{"score":8,"one_line":"좋아요"}'))
    r = _judge(env, tr, work=env["tmp"] / "w2")
    assert r["status"] == "ok" and len(tr.reqs) == 2 and "gemini-3.5-flash" in tr.reqs[1].full_url


def test_aud_broken_json_is_warn(env):
    r = _judge(env, Tr(_ok_resp("그냥 텍스트")))
    assert (r["status"], r["reason"]) == ("warn", "parse")


def test_aud_cache_second_call_skipped(env):
    tr = Tr(_ok_resp('{"score":9,"one_line":"자연스럽다"}'))
    assert _judge(env, tr)["status"] == "ok"
    r2 = _judge(env, tr)
    assert (r2["status"], r2["reason"]) == ("skipped", "cached") and len(tr.reqs) == 1


def test_aud_daily_cap(env, monkeypatch):
    monkeypatch.setenv("GEMINI_AUDIO_DAILY_MAX", "1")
    ajg.STATE_PATH.parent.mkdir(parents=True)
    ajg.STATE_PATH.write_text(json.dumps({"date": datetime.now().strftime("%Y-%m-%d"), "calls": 1}), encoding="utf-8")
    tr = Tr(_ok_resp("{}"))
    r = _judge(env, tr)
    assert (r["status"], r["reason"]) == ("skipped", "daily_cap") and not tr.reqs


def test_aud_never_raises(env, monkeypatch):
    assert _judge(env, Tr(RuntimeError("boom")))["status"] == "warn"
    assert _judge(env, Tr(Exception("x")), work=env["tmp"] / "w3")["status"] in ("warn", "skipped")
    assert _judge(env, Tr(urllib.error.URLError("down")), work=env["tmp"] / "w4")["reason"] == "network"
    r = _judge(env, Tr(_ok_resp("{}")), prober=lambda p: (_ for _ in ()).throw(FileNotFoundError()), work=env["tmp"] / "w5")
    assert r["reason"] == "no_ffmpeg"
    assert _judge(env, Tr(_http(500, "oops")), work=env["tmp"] / "w6")["reason"] == "HTTP 500"
    monkeypatch.setattr(ajg, "_judge", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    assert ajg.judge(env["wav"])["status"] == "warn"


def test_nat_generator_blocks_and_flag_off():
    from scripts import generate_issue_script as g
    facts = g.load_facts_file(ROOT / "docs" / "issue-script-gen" / "example_facts.json")
    doc = g._mock_doc("issue_nat_test")
    doc["payload"]["facts"] = facts
    assert g.validate(doc, facts)[0] == []
    for b in doc["payload"]["beats"]:
        b[0] = b[0].rsplit("습니다", 1)[0].rsplit("어요", 1)[0].rsplit("거든요", 1)[0].rsplit("예요", 1)[0] + "습니다."
    errs, _ = g.validate(doc, facts)
    assert any(e.startswith("어미") for e in errs)
    assert g.validate(doc, facts, natural=False)[0] == []


def test_nat_prompt_has_new_rules():
    from scripts import generate_issue_script as g
    for mode in ("complete", "trailer"):
        p = g.build_prompt("t", [{"text": "a", "source": "b", "as_of": "c"}], "n", 7, mode=mode)
        assert "⑭" in p and "⑮" in p and "⑯" in p
