import json
from datetime import datetime

from sm.cli import main as cli
from sm.collectors.web_fetch import Http
from sm.engines import blog_audit as ba

NOW = datetime(2026, 12, 20, 10, 0)
U = "https://www.coupang.com/vp/products/"


def page(price, extra=""):
    return f'<meta property="product:price:amount" content="{price}"><script>{{"price":"{price}"}}</script>{extra}'


def mk_http(table):
    """table: url→(status, html). 간격 0·sleep 없음. 상태는 probe 가 쓰는 _seen 에 기록."""
    seen = {}

    def op(u, t):
        s, b = table[u]
        seen["status"] = s
        return s, b
    h = Http(opener=op, min_interval=0, sleep=lambda s: None)
    h._seen = seen
    return h


def post(body, products=None):
    return {"id": "p1", "title": "청소기 후기", "body": body, "products": products or []}


def test_ok_no_findings():
    h = mk_http({U + "1": (200, page(12900))})
    r = ba.audit_post(post(f"청소기 12,900원 {U}1"), h, NOW)
    assert r["findings"] == [] and r["patches"] == [] and r["checked"] == 1


def test_price_change_patch_with_timestamp():
    h = mk_http({U + "1": (200, page(15900))})
    r = ba.audit_post(post(f"## 가격\n| 청소기 | 12,900원 |\n링크 {U}1 12,900원"), h, NOW)
    assert r["findings"][0]["problems"] == ["price_mismatch"]
    pt = r["patches"][0]
    assert pt["field"] == "price" and "15,900원(확인 2026-12-20 10:00)" in pt["new"] and "12,900" not in pt["new"]


def test_small_change_within_threshold_ignored():
    h = mk_http({U + "1": (200, page(12900))})
    assert ba.audit_post(post(f"{U}1 13,000원"), h, NOW)["findings"] == []   # 0.8%·100원
    assert ba.mismatch(100000, 100999) is False and ba.mismatch(100000, 101000) is True  # 1,000원
    assert ba.mismatch(5000, 5200) is False and ba.mismatch(5000, 5300) is True  # 5%


def test_soldout_badge_and_alternative():
    alt = U + "2"
    h = mk_http({U + "1": (200, page(12900, "<div>일시품절</div>")), alt: (200, page(13500)), U + "3": (404, "")})
    p = post(f"본문\n구매 {U}1", [{"name": "청소기", "url": U + "1", "alternatives": [{"name": "B청소기", "url": alt}, {"name": "죽은", "url": U + "3"}]}])
    r = ba.audit_post(p, h, NOW)
    f = r["findings"][0]
    assert f["problems"] == ["soldout"] and [a["name"] for a in f["alternatives"]] == ["B청소기"]
    fields = {x["field"]: x for x in r["patches"]}
    assert fields["title"]["new"].startswith(ba.BADGE) and ba.BADGE in fields["link"]["new"] and "B청소기" in fields["top"]["new"]


def test_deleted_404():
    h = mk_http({U + "9": (404, "")})
    r = ba.audit_post(post(f"링크 {U}9"), h, NOW)
    assert r["findings"][0]["problems"] == ["deleted"]
    assert any(p["field"] == "title" for p in r["patches"])
    assert h.warnings


def test_network_error_is_warning_not_exception():
    def boom(u, t):
        raise OSError("dns")
    h = Http(opener=boom, min_interval=0, sleep=lambda s: None)
    r = ba.audit_post(post(f"{U}1 1,000원"), h, NOW)
    assert r["findings"][0]["problems"] == ["unknown"] and h.warnings


def test_interval_respected():
    waits = []
    t = [0.0]
    h = Http(opener=lambda u, _t: (200, page(1)), sleep=lambda s: waits.append(s), clock=lambda: t[0])
    h.get(U + "1")
    h.get(U + "2")
    assert waits and waits[0] == 1.5


def test_cli_dry_run_and_apply_blocked(tmp_path, monkeypatch, capsys):
    root = tmp_path / "art"
    d = root / "post1"
    d.mkdir(parents=True)
    (d / "draft.md").write_text(f"가격 12,900원 {U}1", encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"title": "T"}), encoding="utf-8")
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(root))
    monkeypatch.setattr(ba, "probe", lambda u, http=None: ba.parse_product(200, page(20000)))
    assert cli.main(["blog-audit", "--src", str(root)]) == 0
    names = [p.name for p in root.iterdir() if p.is_file()]
    assert any(n.endswith(".diff.txt") for n in names) and any(n.endswith(".patches.json") for n in names)
    patches = json.loads(next(p for p in root.iterdir() if p.name.endswith(".patches.json")).read_text(encoding="utf-8"))
    assert patches["patches"][0]["field"] == "price"
    assert cli.main(["blog-audit", "--apply"]) == 2
