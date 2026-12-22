"""#150 Gemini issue_short 대본 생성기 — 네트워크·GPU·TTS 0회 (transport mock)."""
import copy
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import generate_issue_script as g  # noqa: E402
from studio import gemini_text as gt  # noqa: E402

FACTS = ROOT / "docs" / "issue-script-gen" / "example_facts.json"
TOPIC = "12월 연말정산 카드 공제 점검"


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(gt, "STATE", tmp_path / "state" / "gemini_text_model.json")
    monkeypatch.setattr(gt.time, "sleep", lambda s: None)
    monkeypatch.setattr(g, "WORK", tmp_path / "work")
    monkeypatch.setattr(g, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(gt, "load_env", lambda *a, **k: {})
    for n in gt.KEY_NAMES:
        monkeypatch.delenv(n, raising=False)
    monkeypatch.delenv("GEMINI_TEXT_MODEL", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFAKEKEYFAKEKEYFAKEKEY1234")


def good():
    d = g._mock_doc("issue_t")
    d["payload"]["facts"] = g.load_facts_file(FACTS)
    return d


def reply(doc, fence=False):
    t = doc if isinstance(doc, str) else json.dumps(doc, ensure_ascii=False)
    if fence:
        t = "```json\n" + t + "\n```"
    return {"candidates": [{"content": {"parts": [{"text": t}]}, "finishReason": "STOP"}]}


class T:
    """순서대로 응답/예외를 돌려주는 transport."""
    def __init__(self, *items):
        self.items, self.reqs = list(items), []

    def __call__(self, req):
        self.reqs.append(req)
        it = self.items.pop(0)
        if isinstance(it, Exception):
            raise it
        return it


def http(code, body):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(json.dumps(body).encode()))


def run(tmp_path, transport, extra=()):
    out = tmp_path / "o.json"
    rc = g.main(["--topic", TOPIC, "--facts", str(FACTS), "--out", str(out), "--name", "issue_t", *extra], transport=transport)
    return rc, out


def test_ok(tmp_path, capsys):
    t = T(reply(good()))
    rc, out = run(tmp_path, t)
    assert rc == 0 and len(t.reqs) == 1
    d = json.loads(out.read_text(encoding="utf-8"))
    assert d["schema"] == "direct_run_v1" and d["job"] == "issue_short" and set(d) == g.TOP_KEYS
    assert 6 <= len(d["payload"]["beats"]) <= 10 and len(d["payload"]["hook"]) == 2
    assert d["payload"]["facts"] == g.load_facts_file(FACTS)
    assert "x-goog-api-key" in {k.lower() for k in t.reqs[0].headers} and "AIza" not in t.reqs[0].full_url
    assert json.loads(gt.STATE.read_text())["model"] == "gemini-3.5-flash-lite"


def test_parse_direct_contract(tmp_path):
    pd = pytest.importorskip("studio.direct_run")
    p = tmp_path / "d.json"
    p.write_text(json.dumps(good(), ensure_ascii=False), encoding="utf-8")
    assert pd.parse_direct(p, tmp_path)["job"] == "issue_short"


def test_fence(tmp_path):
    rc, out = run(tmp_path, T(reply(good(), fence=True)))
    assert rc == 0 and out.exists()


def test_bad_number_exit3(tmp_path):
    d = good()
    d["payload"]["beats"][0][0] = "지난달 카드 승인액은 전년보다 7.9퍼센트 늘었습니다."
    t = T(reply(d), reply(d))
    rc, out = run(tmp_path, t)
    assert rc == 3 and not out.exists() and len(t.reqs) == 2


def test_repair_succeeds(tmp_path):
    d = good()
    bad = copy.deepcopy(d)
    bad["payload"]["beats"][0][0] = "지난달 카드 승인액은 전년보다 7.9퍼센트 늘었습니다."
    t = T(reply(bad), reply(d))
    rc, out = run(tmp_path, t)
    assert rc == 0 and out.exists()
    sent = json.loads(t.reqs[1].data)["contents"][0]["parts"][0]["text"]
    assert "7.9" in sent and "거부" in sent


def validate_bad(mut):
    d = good()
    mut(d)
    errs, _ = g.validate(d, g.load_facts_file(FACTS))
    return errs


@pytest.mark.parametrize("mut", [
    lambda d: d["payload"].update(beats=d["payload"]["beats"][:5]),
    lambda d: d["payload"].update(beats=d["payload"]["beats"] * 2),
    lambda d: d["payload"]["beats"][0].__setitem__(1, ["칩", "큰 글자"]),
    lambda d: d["payload"]["beats"][0].__setitem__(0, "가" * 301),
    lambda d: d["payload"].update(title="가" * 201),
    lambda d: d["payload"].update(command="x"),
    lambda d: d["payload"]["meta"].update(env={"A": "b"}),
    lambda d: d["payload"]["meta"].update(x={"command": "y"}),
    lambda d: d.update(name="a/b"),
    lambda d: d.update(name="../x"),
    lambda d: d.update(name="a" * 65),
    lambda d: d.update(extra=1),
    lambda d: d["options"].update(dry_run="no"),
    lambda d: d["payload"]["beats"][1].__setitem__(0, "내 계좌에 넣어 두세요."),
])
def test_rejected(mut):
    assert validate_bad(mut)


def test_ban_word_reason():
    errs = validate_bad(lambda d: d["payload"]["beats"][1].__setitem__(0, "내 계좌에 넣어 두세요."))
    assert any("계좌" in e for e in errs)


def test_length_warning_only():
    d = good()
    errs, warns = g.validate(d, g.load_facts_file(FACTS))
    assert not errs and any("길이" in w for w in warns)


def test_429_short_wait_then_ok():
    body = {"error": {"details": [{"retryDelay": "5s"}], "message": "quota"}}
    t = T(http(429, body), reply("{}"))
    r = gt.generate("p", api_key="k" * 20, models=("m1", "m2"), transport=t)
    assert r["text"] == "{}" and r["model"] == "m1" and len(t.reqs) == 2
    assert json.loads(gt.STATE.read_text())["model"] == "m1"


def test_429_perday_next_model():
    body = {"error": {"details": [{"retryDelay": "5s"}], "message": "PerDay limit"}}
    t = T(http(429, body), reply("ok"))
    r = gt.generate("p", api_key="k" * 20, models=("m1", "m2"), transport=t)
    assert r["model"] == "m2" and r["text"] == "ok" and len(t.reqs) == 2
    assert t.reqs[1].full_url.count("m2") == 1


def test_400_thinking_retry():
    t = T(http(400, {"error": {"message": "thinking is not supported"}}), reply("ok"))
    r = gt.generate("p", api_key="k" * 20, models=("m1",), transport=t)
    assert r["text"] == "ok"
    assert "thinkingConfig" in json.loads(t.reqs[0].data)["generationConfig"]
    assert "thinkingConfig" not in json.loads(t.reqs[1].data)["generationConfig"]


def test_api_failure_exit4(tmp_path):
    rc, out = run(tmp_path, T(http(500, {"error": {"message": "boom"}})))
    assert rc == 4 and not out.exists()


def test_secret_in_prompt_blocks(tmp_path, monkeypatch):
    # 입력에 키 모양이 섞이면 전송 전에 중단(호출 0회)
    f = tmp_path / "f.json"
    f.write_text(json.dumps({"facts": [{"text": "값 3% AIza" + "x" * 30, "source": "a@b.com", "as_of": "2026-01-01"}]}), encoding="utf-8")
    t = T()
    rc = g.main(["--topic", TOPIC, "--facts", str(f), "--out", str(tmp_path / "o.json")], transport=t)
    assert rc == 2 and not t.reqs
    # scrub 가 뚫려도 secret_hit 가 마지막에 막는다
    monkeypatch.setattr(gt, "scrub", lambda x: x)
    rc = g.main(["--topic", TOPIC, "--facts", str(f), "--out", str(tmp_path / "o.json")], transport=t)
    assert rc == 2 and not t.reqs


def test_no_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    t = T()
    rc, out = run(tmp_path, t)
    assert rc == 2 and not t.reqs and not out.exists()


def test_dry_run_no_network_no_file(tmp_path, capsys):
    t = T()
    rc = g.main(["--topic", TOPIC, "--facts", str(FACTS), "--dry-run"], transport=t)
    o = capsys.readouterr().out
    assert rc == 0 and not t.reqs and not (tmp_path / "out").exists()
    for mark in "①②③④⑤⑥⑦⑧":
        assert mark in o
    assert "카드 승인액" in o


@pytest.mark.parametrize("args", [["--beats", "5"], ["--beats", "11"], ["--topic", "a\nb"], ["--facts", "nope.json"]])
def test_input_errors(tmp_path, args):
    base = {"--topic": TOPIC, "--facts": str(FACTS)}
    for k, v in zip(args[::2], args[1::2]):
        base[k] = v
    argv = [x for kv in base.items() for x in kv]
    t = T()
    assert g.main(argv, transport=t) == 2 and not t.reqs


def test_empty_facts_exit2(tmp_path):
    f = tmp_path / "f.json"
    f.write_text(json.dumps({"facts": [{"text": "a", "source": "", "as_of": "x"}]}), encoding="utf-8")
    assert g.main(["--topic", TOPIC, "--facts", str(f)], transport=T()) == 2


def test_constants_match_138():
    src = (ROOT / "scripts" / "collect_raw_and_brief.py").read_text(encoding="utf-8")
    ns = {}
    for line in src.splitlines():
        for k in ("GEMINI_DEFAULT_MODELS", "GEMINI_MAX_WAIT", "GEMINI_TIMEOUT", "GEMINI_API", "GEMINI_LIST_API", "GEMINI_KEY_NAMES"):
            if line.startswith(k + " ="):
                exec(line.split("#")[0], ns)
    assert gt.GEMINI_DEFAULT_MODELS == ns["GEMINI_DEFAULT_MODELS"]
    assert gt.GEMINI_MAX_WAIT == ns["GEMINI_MAX_WAIT"] and gt.GEMINI_TIMEOUT == ns["GEMINI_TIMEOUT"]
    assert gt.GEMINI_API == ns["GEMINI_API"] and gt.GEMINI_LIST_API == ns["GEMINI_LIST_API"]
    assert gt.KEY_NAMES == ns["GEMINI_KEY_NAMES"]
    assert 'ROOT / "studio" / "state" / "gemini_text_model.json"' in src
    assert gt.STATE == ROOT / "studio" / "state" / "gemini_text_model.json" or gt.STATE.name == "gemini_text_model.json"


def test_scrub_and_mask():
    assert gt.scrub("a@b.com G:\\내 드라이브\\x AIza" + "z" * 25) == "<email> <path> <key>"
    assert gt.scrub({"api_key": "v", "n": 1}) == {"api_key": "<secret>", "n": 1}
    assert gt.mask("abcdefghij") == "abcd****ghij" and gt.mask("abc") == "****"
