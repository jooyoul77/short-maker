import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
from tools import publish_precheck as pp  # noqa: E402
import tg_publish_approval as t  # noqa: E402


def base_entry(tmp_path, **kw):
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    return {"id": "e1", "kind": "naver_blog", "title": "t", "mode": "live", "images": [str(img)], **kw}


def test_ok(tmp_path):
    r = pp.precheck(base_entry(tmp_path), validator=lambda e: [], base=tmp_path / "c")
    assert r == {"ok": True, "problems": []}


def test_bad_mode(tmp_path):
    r = pp.precheck(base_entry(tmp_path, mode="bogus"), validator=lambda e: [], base=tmp_path / "c")
    assert not r["ok"] and r["problems"]


def test_missing_image(tmp_path):
    e = base_entry(tmp_path)
    e["images"] = [str(tmp_path / "gone.png")]
    r = pp.precheck(e, validator=lambda e: [], base=tmp_path / "c")
    assert not r["ok"] and any("gone.png" in p for p in r["problems"])


def test_validator_problems_surface(tmp_path):
    r = pp.precheck(base_entry(tmp_path), validator=lambda e: ["본문 짧음"], base=tmp_path / "c")
    assert not r["ok"] and "본문 짧음" in " ".join(r["problems"])


def test_product_needs_link(tmp_path):
    r = pp.precheck(base_entry(tmp_path, product=True), validator=lambda e: [], link_check=lambda l: False,
                    base=tmp_path / "c")
    assert not r["ok"]


def test_send_pending_blocks_failed_precheck(tmp_path):
    e1, e2 = {"id": "bad", "kind": "naver_blog", "title": "t"}, {"id": "good", "kind": "naver_blog", "title": "t"}
    sent, texts = [], []
    pre = lambda e: {"ok": e["id"] == "good", "problems": ["이미지 없음"]}
    t.send_text = lambda s: texts.append(s) or True
    out = t.send_pending(send=lambda e: sent.append(e["id"]) or True, state_path=tmp_path / "st.json",
                         entries=[e1, e2], precheck=pre)
    assert out == ["good"] and sent == ["good"]
    assert any("전송 차단" in x and "bad" in x and "이미지 없음" in x for x in texts)
    texts.clear()  # 같은 내용 재알림 금지
    t.send_pending(send=lambda e: True, state_path=tmp_path / "st.json", entries=[e1, e2], precheck=pre)
    assert texts == []
