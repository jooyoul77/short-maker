"""상품 글 6단 스토리 + 경쟁사 비교표. 네트워크·LLM 0."""
import json
from blog_auto import sectioned

P = "안 사면 매일 불편했어요. 그래서 기준을 정해 차근차근 비교해 봤어요. 확인해 보면 차이가 보여요. "
ROWS = [["항목", "추천 A", "경쟁 B"], ["가격대", "1", "2"], ["핵심 스펙", "x", "y"], ["장점", "a", "b"], ["단점", "c", "d"], ["추천 대상", "e", "f"]]


def make(flag=True, rows=ROWS):
    def g(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps({"title": "T", "hook": "h", "tags": list("abcde"), "faq": [{"q": "q", "a": "a"}] * 2})}
        if "경쟁사 비교표만" in prompt:
            return {"text": json.dumps({"competitors_in_facts": flag, "table_rows": rows})}
        return {"text": json.dumps({"paragraphs": [P + P[:35]] * 3}, ensure_ascii=False)}
    return g


def test_product_six_steps_and_preview():
    d = sectioned.build_product(make(), "sys", "{}", "k")
    assert d["body_markdown"].count("## ") == 6 and d["_assembled"] == "sectioned_product"
    md = sectioned.product_preview_md(d)
    assert "왜 이 단락을 넣나?" in md and "경쟁 제품과 비교" in md and "http" not in md
    assert md.index("| 가격대") < md.index("## 우리 집에 두면") and md.index("| 가격대") > md.index("## 경쟁 제품과 비교")


def test_no_verified_competitor_falls_back():
    assert sectioned.build_product(make(flag=False), "s", "{}", "k") is None


def test_missing_compare_row_rejected():
    assert sectioned.build_product(make(rows=ROWS[:4]), "s", "{}", "k") is None
