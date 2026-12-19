import json

from sm.cli import main as cli
from sm.engines import littly_audit as la


def B(t, price=None, key="k"):
    return {"title": t, "price": price, "key": key}


def test_clean_title_strips_prices_keeps_name():
    assert la.clean_title("[28] 🧴 무선청소기 (11,520원)") == "[28] 🧴 무선청소기"
    assert la.clean_title("[24] 샴푸 9,800원") == "[24] 샴푸"
    assert la.clean_title("[05] 휴지 (2개입) (최저 12,000원~)") == "[05] 휴지 (2개입)"
    assert la.clean_title("[01] 깔끔") == "[01] 깔끔"


def test_gate_payload_clean_and_untouched_original():
    p = {"title": "[10] 🍚 쌀 (21,900원)", "url": "u"}
    out, notes = la.gate_payload(p)
    assert out["title"] == "[10] 🍚 쌀" and notes and p["title"].endswith("원)")
    assert la.gate_payload(out)[1] == []


def test_audit_detects_and_patches():
    blocks = [B("[28] 청소기 (11,520원)", 12900, "a"), B("[24] 샴푸", 9800, "b"), B("[05] 휴지 9,000원", 9000, "c"), B("▶️ 유튜브")]
    r = la.audit(blocks, {"24": "샴푸 7,700원 꿀템"})
    by = {f["number"]: f["problems"] for f in r["findings"]}
    assert "title_vs_badge_mismatch" in by[28] and by[24] == ["youtube_vs_badge_mismatch"] and by[5] == ["title_price"]
    assert {p["number"] for p in r["patches"]} == {28, 5} and r["checked"] == 3


def test_blocks_from_html_and_load(tmp_path):
    html = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"page": {"blocks": [B("[01] a")]}}}) + "</script>"
    assert la.blocks_from_page_html(html)[0]["title"] == "[01] a"

    class H:
        warnings = []
        def get(self, u): return html
    assert la.load_blocks(None, H())
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"data": {"blocks": [B("[02] b")]}}), encoding="utf-8")
    assert la.load_blocks(str(f))[0]["title"] == "[02] b"


def test_cli_dry_run_writes_artifacts_and_apply_blocked(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"blocks": [B("[28] 청소기 (11,520원)", 12900, "a")]}), encoding="utf-8")
    assert cli.main(["littly-audit", "--src", str(f)]) == 0
    names = sorted(p.name for p in (tmp_path / "art").iterdir())
    assert any(n.endswith(".diff.txt") for n in names) and any(n.endswith(".patches.json") for n in names)
    assert cli.main(["littly-audit", "--src", str(f), "--apply"]) == 2
