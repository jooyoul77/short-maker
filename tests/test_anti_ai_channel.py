"""#238 채널별 예외 — 오탐 0, econ_short 엄격 유지, default 불변."""
import pytest

from ai_gateway.anti_ai_check import SAMPLES, check

HOOKS = ["월급날 통장, 사흘 만에 반 토막.", "3억 대출, 이자만 40만 원."]
MEMOS = [
    "써봤는데 생각보다 튼튼해요. 물 300ml 넣고 3분 돌렸더니 국물이 금방 데워졌어요. 세척도 쉬워요. 다만 뚜껑이 뻑뻑해요.",
    "주방에서 한 달 써봤어요. 마늘 30알도 금방 다져져요. 소리는 좀 커요. 가격 대비 괜찮아요.",
]


@pytest.mark.parametrize("t", HOOKS)
def test_shorts_hook_pass(t):
    r = check(t, channel="shorts_hook")
    assert r["verdict"] == "human" and r["errors"] == 0


def test_shorts_hook_first_sentence_length_excluded():
    t = "월급날 통장에 찍힌 숫자를 보고 사흘 만에 반 토막이 났다는 걸 알았어요. 지갑이 얇아요."
    assert any(i["rule"] == "긴 문장" for i in check(t)["issues"])
    assert not any(i["rule"] == "긴 문장" for i in check(t, channel="shorts_hook")["issues"])


@pytest.mark.parametrize("t", MEMOS)
def test_product_review_memo_pass(t):
    r = check(t, channel="product_review")
    assert r["verdict"] == "human" and r["errors"] == 0, r["issues"]


@pytest.mark.parametrize("before,after", [
    ("한 달 25만 원이 더 나가요.", "한 달 돈이 더 나가요."),
    ("대출 3억에 금리 1%p예요.", "대출이 있고 금리가 올라요."),
])
def test_econ_short_strict_numbers(before, after):
    rules = {i["rule"]: i["level"] for i in check(after, reference=before, channel="econ_short")["issues"]}
    assert rules.get("수치 소실") == "error"
    assert {i["rule"]: i["level"] for i in check(after, reference=before)["issues"]}.get("수치 소실") == "warn"


def test_banned_kept_in_all_channels():
    for ch in ("shorts_hook", "product_review", "blog", "econ_short"):
        assert check("결론적으로 다양한 방법이 있습니다.", channel=ch)["errors"] >= 2


def test_default_unchanged():
    t = next(s["text"] for s in SAMPLES if s["id"] == "ai_econ")
    a, b = check(t), check(t, channel="default")
    assert a == b and a["verdict"] == "ai_tone"
