import json
import time

from Test.parallel_orch import express_api
from Test.parallel_orch.free_chain import FreeChain, build_chain, key_status


# ---------- free_chain
def test_empty_keys_skipped():
    env = {"GEMINI_API_KEY": "x", "GROQ_API_KEY": "  ", "NVIDIA_API_KEY": ""}
    assert build_chain(env) == ["gemini", "ollama", "claude"]
    assert build_chain({"NIM_API_KEY": "k", "OPENROUTER_API_KEY": "k"}, ollama_up=False) == ["nim", "openrouter", "claude"]
    assert set(key_status(env).values()) == {"SET", "EMPTY"} and "x" not in str(key_status(env))


def test_two_failures_fall_to_next():
    calls = []

    def bad(p):
        calls.append("gemini")
        raise RuntimeError("quota")

    fc = FreeChain({"gemini": bad, "groq": lambda p: "ok"}, env={"GEMINI_API_KEY": "a", "GROQ_API_KEY": "b"})
    assert fc.run("q") == ("groq", "ok")
    assert calls == ["gemini", "gemini"]


def test_promote_to_claude_last():
    fc = FreeChain({"gemini": lambda p: "", "ollama": lambda p: "  ", "claude": lambda p: "C"},
                   env={"GEMINI_API_KEY": "a"})
    assert fc.run("q") == ("claude", "C")
    assert [s for s, _ in fc.trace][-1] == "claude"


# ---------- express_api
def _post(req, runner=lambda r: "ok"):
    return express_api.post_express(json.dumps(req), runner)


def test_express_ok():
    assert _post({"kind": "url_check", "target": "https://a.b"}) == (200, {"result": "ok"})


def test_express_rejects():
    for req in ({"kind": "write"}, {"kind": "publish"}, {"kind": "file_stat", "needs": ["gpu"]},
                {"kind": "status_check", "needs": ["phone_lock"]}, {"kind": "file_stat", "target": "rm -rf x"},
                {"kind": "url_check", "readonly": False}, {"kind": "unknown"}):
        assert _post(req)[0] == 400, req
    assert express_api.post_express("{bad", lambda r: 1)[0] == 400


def test_express_timeout_and_slot_release():
    code, _ = _post({"kind": "fact_check", "timeout": 0.1}, lambda r: time.sleep(0.5))
    assert code == 504
    assert _post({"kind": "fact_check"})[0] == 200  # 슬롯 반환 확인
    assert _post({"kind": "fact_check", "timeout": 999}, lambda r: "x")[0] == 200  # 상한 60 으로 절삭


# ---------- 블로그 실화면 버그 2건 회귀
def test_blog_md_link_becomes_plain_url():
    from naver_blog_poster import clean_text
    out = clean_text("관련 글\n[연말정산 총정리](https://blog.naver.com/x/1)\n![사진](a.png)")
    assert "[연말정산 총정리]" not in out and "연말정산 총정리: https://blog.naver.com/x/1" in out
    assert "![사진](a.png)" in out  # 이미지 문법은 건드리지 않음


def test_blog_hashtag_line_removed_from_body():
    from naver_blog_poster import build_blocks, clean_text, is_hashtag_line
    line = "연말정산 #12월31일마감 #연말정산 #소득공제"
    assert is_hashtag_line(line) and is_hashtag_line("#a #b #c")
    assert not is_hashtag_line("오늘 #1 팁") and not is_hashtag_line("## 제목")
    assert clean_text("본문 문장\n\n" + line) == "본문 문장"
    post = {"body": "본문입니다\n\n" + line, "images": [], "base_dir": "."}
    texts = "\n".join(t for k, t in build_blocks(post) if k == "text")
    assert "#12월31일마감" not in texts and "본문입니다" in texts
