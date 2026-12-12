"""humanize_preserve + anti_ai_check 확장 (#233) — 네트워크·GPU 불필요."""
import pytest

from ai_gateway import anti_ai_check as aac
from ai_gateway import humanize_preserve as hp


def rules(r):
    return {i["rule"]: i["level"] for i in r["issues"]}


def test_numbers():
    ok = hp.check_preserve("대출 3억 원, 금리 1%p", "대출 3억, 금리 1%p")
    assert ok["verdict"] == "human" and not ok["issues"]
    assert rules(hp.check_preserve("대출 3억", "대출 4억"))["수치 주입"] == "error"
    assert rules(hp.check_preserve("한 달 25만 원 나가요", "한 달 나가요"))["수치 소실"] == "warn"
    assert rules(hp.check_preserve("한 달 25만 원 나가요", "한 달 나가요", strict=True))["수치 소실"] == "error"
    assert rules(hp.check_preserve("한 달 25만 원", "한 달", kind="econ_cartoon"))["수치 소실"] == "error"


def test_quotes():
    q = "한국은행은 \"기준금리를 0.25%p 내린다\"고 밝혔다."
    assert rules(hp.check_preserve(q, "한국은행이 금리를 내렸다."))["직접 인용 소실"] == "error"
    assert "직접 인용 소실" not in rules(hp.check_preserve(q, q))
    own = "나는 \"이게 정말 맞는 선택일까\" 하고 속으로 생각했다."
    assert hp.protected_quotes(own) == []
    assert not hp.check_quotes(own, "고민했다.")


def test_modality():
    b = "금리는 이번 달에 내려야 한다. 집값은 다음 해에 오를 수 있다."
    a = "금리는 이번 달에 내린다. 집값은 다음 해에 오른다."
    assert rules(hp.check_preserve(b, a))["서법 표지 소실"] == "warn"
    one = hp.check_preserve("금리는 이번 달에 내려야 한다.", "금리는 이번 달에 내린다.")
    assert "서법 표지 소실" not in rules(one)  # 1건 허용
    inj = hp.check_preserve("집값은 다음 해에 오른다.", "집값은 다음 해에 오를 수 있다.")
    assert rules(inj)["서법 표지 주입"] == "warn"


def test_antithesis():
    five = " ".join(f"{w}가 아니라 {w}예요." for w in "빚 돈 월급 금리 집".split())
    assert rules(hp.check_preserve(five, "습관이에요."))["대구 전멸"] == "error"
    three = "빚이 아니라 습관. 돈이 아니라 시간. 집이 아니라 대출."
    assert rules(hp.check_preserve(three, three))["대구 반복"] == "warn"
    two = "빚이 아니라 습관. 돈이 아니라 시간."
    assert not hp.check_preserve(two, two)["issues"]


def test_shape():
    r = hp.check_preserve("3억", "4억")
    assert {"verdict", "score", "issues", "errors", "warnings", "stats"} <= set(r)
    assert r["verdict"] == "ai_tone"


def test_selftest():
    assert hp.run_selftest()["all_pass"]


def test_anti_ai_reference():
    r = aac.check("대출 4억에 금리가 올라요.", reference="대출 3억에 금리가 올라요.")
    assert "preserve" in r
    assert any(i["principle"] == 6 for i in r["issues"])
    assert "preserve" not in aac.check("대출 3억에 금리가 올라요.")


NEW = [
    ("이건 약세로 읽힌다", "~로 읽힌다"), ("이건 본질적으로 다르다", "본질적으로"),
    ("이 구조는 방어 가능하다", "방어 가능하다"), ("이 부분은 짚고 넘어가자", "짚고 넘어가"),
    ("핵심은 금리가 오른다는 점이다", "핵심은 ~이다"), ("지금이 시작할 때입니다", "~할 때입니다"),
    ("다음 걸음은 이자 줄이기", "다음 걸음"), ("투자자이기 이전에 소비자다", "~이기 이전에"),
]


@pytest.mark.parametrize("text,rule", NEW)
def test_new_banned_hit(text, rule):
    assert rule in {i["rule"] for i in aac.check(text)["issues"]}


@pytest.mark.parametrize("text,rule", NEW)
def test_new_banned_miss(text, rule):
    assert rule not in {i["rule"] for i in aac.check("마늘 30알, 3초면 끝나요")["issues"]}


def test_repeat_warn():
    r = aac.check("결국 올라요. 결국 내려요.")
    assert rules(r)["결국 반복"] == "warn"
    assert aac.run_selftest()["accuracy"] == "6/6"
