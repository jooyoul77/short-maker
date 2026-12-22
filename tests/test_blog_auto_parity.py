"""blog_auto 경제 동일 기준 개편 계약 테스트 (docs/specs/blog_auto_econ_parity.md)."""
from pathlib import Path

import pytest

from blog_auto import parity


def _g(text="환율 기준 1,300원 수수료 1%"):
    return lambda q: {"ok": True, "text": text, "urls": ["https://bok.or.kr/x"]}


def test_rss_only_is_thin():
    f = {"source": "rss", "summary": "헤드라인", "axes": {}}
    assert parity.facts_thin(f, "econ")["thin"] is True


def test_collect_axes_fills_and_passes():
    f = {"source": "grounding"}
    parity.collect_axes(f, "fx", "베트남 환율", _g())
    assert len(parity.filled_axes(f, "fx")) >= 2
    assert parity.facts_thin(f, "fx")["thin"] is False


def test_collect_axes_failures_thin():
    f = {"source": "grounding"}
    parity.collect_axes(f, "fx", "k", lambda q: {"ok": False}, fallback=None)
    assert parity.facts_thin(f, "fx")["thin"] is True


def _rss(q, limit=8):
    return {"ok": True, "text": "환율 상승\n달러 강세", "urls": ["https://n/1"]}


def test_fallback_rescues_429():
    f = {"source": "grounding"}
    fb = lambda q: parity.free_fallback_grounder(q, rss=_rss, gen=lambda p: {"text": "요약", "provider": "groq"})
    parity.collect_axes(f, "fx", "k", lambda q: {"ok": False, "error": "429"}, fallback=fb)
    assert parity.facts_thin(f, "fx")["thin"] is False
    assert f["axes"]["기준값"]["via"] == "free_fallback" and f["axes"]["기준값"]["basis"] == "assumed"


def test_fallback_none_stays_thin():
    f = {"source": "grounding"}
    fb = lambda q: parity.free_fallback_grounder(q, rss=_rss, gen=lambda p: {"text": "NONE"})
    parity.collect_axes(f, "fx", "k", lambda q: {"ok": False}, fallback=fb)
    assert parity.facts_thin(f, "fx")["thin"] is True


GOOD = """## 키워드·주제 선정\na\n## 자료 수집\nb\n## 데이터 차트\nc\n## 비교 장표\nd\n## 특장점\ne\n## 장단점\nf\n| 방법 | 수수료 |\n|---|---|\n| 앱 | 1% |\n"""


def test_structure_ok_and_missing():
    assert parity.check_structure(GOOD) == []
    assert "장단점" in parity.check_structure(GOOD.replace("## 장단점", "## 끝"))


def test_basis_check():
    ok = [{"value": "1,300", "basis": "official", "src": "https://bok.or.kr"},
          {"value": "3%", "basis": "assumed", "src": ""}]
    assert parity.check_basis(ok) == []
    assert parity.check_basis([]) != []
    assert parity.check_basis([{"value": "1", "basis": "official", "src": ""}]) != []
    assert parity.check_basis([{"value": "1", "basis": "bogus", "src": "x"}]) != []


def test_actiontable():
    assert parity.check_actiontable(GOOD) == []
    assert parity.check_actiontable("- 확인하세요\n- 하세요\n") != []
    assert parity.check_actiontable("- [ ] 앱 수수료 확인\n") == []


def test_sensitive():
    assert parity.is_sensitive("베트남 지폐 환전")
    assert parity.is_sensitive("a", "국기 이모지")
    assert not parity.is_sensitive("환율 비교표")


def test_image_plan_blocks_ai():
    p = parity.image_plan("베트남 동 지폐 환율", "t")
    assert p["allow_ai"] is False and set(p["kinds"]) <= {"compare_card", "checklist_card", "chart"}
    assert parity.image_plan("노트북 추천", "t")["allow_ai"] is True


def test_widgets():
    assert "tradingview" in parity.tradingview_widget("FX:USDKRW").lower()
    assert "youtube.com/embed/abc" in parity.youtube_embed("abc")
    assert parity.tradingview_widget("bad sym!") == ""


def test_cards_and_sheet(tmp_path):
    from blog_auto import images
    a = images.compare_card(tmp_path / "c.png", "비교", [["방법", "수수료"], ["앱", "1%"]])
    b = images.checklist_card(tmp_path / "k.png", "체크", ["a", "b"])
    s = images.contact_sheet(tmp_path / "s.png", [a, b])
    assert all(Path(x).exists() for x in (a, b, s))


def test_confirm_package_and_gate(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "manuscript.md").write_text("본문 전문", encoding="utf-8")
    from blog_auto import images
    img = images.compare_card(d / "c.png", "t", [["a", "b"], ["1", "2"]])
    assert parity.approve_gate(d)["ok"] is True          # 요구 플래그 없으면 기존 동작
    r = parity.build_confirm_package(d, "본문 전문", [img], [{"value": "1", "basis": "calc", "src": ""}], ["경고"])
    assert (d / "confirm_sheet.png").exists() and (d / "confirm_summary.md").exists()
    g = parity.approve_gate(d)
    assert g["ok"] is False and "sign" in g["reason"]    # 사인 전 발행 금지
    parity.sign(d)
    assert parity.approve_gate(d)["ok"] is True
    (d / "confirm_sheet.png").unlink()
    assert parity.approve_gate(d)["ok"] is False


def test_parity_line_forces_six_headings(monkeypatch):
    from blog_auto import draft
    for s in parity.SECTIONS:
        assert f"## {s}" in draft.PARITY_LINE
    assert "|---|" in draft.PARITY_LINE
    monkeypatch.setenv("BLOG_PARITY", "1")
    assert draft.parity_on()
