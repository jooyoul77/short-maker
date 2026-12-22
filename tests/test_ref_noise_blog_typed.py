"""ref_pipeline 노이즈 필터 + blog_auto typed_router 연결. 네트워크·LLM 0."""
import json
from studio import ref_noise as rn, ref_batch as rb
from blog_auto import typed_gen as tg

P = "Cool gadgets!😍Smart Appliances,New Gadgets, Kitchen Gadgets,Inventions🙏"


def test_noise_ad_dup_spam():
    assert rn.noise_reason("日経電子版 法人契約　低いハードル編15秒") == "광고"
    assert rn.noise_reason("작업용 bgm 広告なし") == "광고"
    assert rn.noise_reason("삼성 갤럭시 광고 15초") == "광고"
    assert rn.noise_reason("Заработок в интернете без вложений") == "비한국·비영어 스팸"
    assert rn.noise_reason("금리 환율 전망") is None and rn.noise_reason("lofi girl") is None
    assert rn.norm_title(P + " P-1026") == rn.norm_title(P + "P-1026")
    assert len(rn.drop_duplicate_titles([{"title": P + " P-1026"}] * 3 + [{"title": "다른 글"}])) == 2


def test_pick_filters_noise():
    row = lambda v, t: {"video_id": v, "views": 99999, "title": t, "duration": 30.0}
    items = [row("a", P + " P-1026"), row("b", P + " P-1026"), row("c", P + "P-1026"), row("d", "금리 3분 정리"),
             row("e", "日経 低いハードル編15秒"), row("f", "Заработок в интернете")]
    got = rb.pick(items, exists=lambda v: False, limit=10)
    assert [g["video_id"] for g in got] == ["a", "d"]


def _draft(n_chars=1400, heads=6, rows=3):
    body = "\n".join(f"## 소제목{i}\n" + "가" * (n_chars // max(heads, 1)) for i in range(heads))
    return json.dumps({"title": "t", "body_markdown": body, "table_rows": [["a", "b"]] * rows, "tags": ["x"]}, ensure_ascii=False)


def test_validators():
    ok = _draft()
    assert [v(ok) for v in tg.VALIDATORS] == [None, None, None]
    assert tg.v_chars(_draft(300)) and tg.v_headings(_draft(heads=3)) and tg.v_table(_draft(rows=2))


def test_switch_off_and_on(monkeypatch):
    fb = lambda p, config=None: {"text": "fb"}
    monkeypatch.delenv("USE_TYPED_ROUTER", raising=False)
    assert tg.make_gen(fb) is fb
    monkeypatch.setenv("USE_TYPED_ROUTER", "1")
    calls = []

    def router(tt, prompt, vals, cfg=None):
        calls.append(tt)
        return {"text": _draft(), "provider": "gemini", "model": "m", "validated": True, "retries": 1, "violations": []}
    g = tg.make_gen(fb, router=router)
    assert g("p")["text"] == _draft() and g.last["table_ok"] and calls == ["table_draft"]
    g2 = tg.make_gen(fb, router=lambda *a, **k: {"text": None})
    assert g2("p")["text"] == "fb"
