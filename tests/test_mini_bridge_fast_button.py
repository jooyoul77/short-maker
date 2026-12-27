import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mini_bridge_api as m  # noqa: E402


def test_fast_button_defaults_dry_run_and_validates():
    seen = {}

    def fake(kind, item_id, meta, dry_run=True):
        seen.update(kind=kind, dry=dry_run)
        return {"ok": True, "elapsed_ms": 1.0}

    code, out = m.post_fast_button(json.dumps({"kind": "naver_blog", "item_id": "a"}).encode(), register=fake)
    assert code == 200 and seen["dry"] is True and "elapsed_ms" in out
    assert m.post_fast_button(b"{}")[0] == 400
    assert m.post_fast_button(b"x")[0] == 400


def test_fast_button_channel_action_maps_to_channel_ops():
    body = {"channel": "naver_clip", "action": "create", "payload": {"spec": {"title": "t", "video": "a.mp4"}}}
    code, out = m.post_fast_button(json.dumps(body).encode())
    assert code == 200 and out["ok"] is True and out["dry_run"] is True and out["state"] == "dry_run"
    code, out = m.post_fast_button(json.dumps({"channel": "x", "action": "create"}).encode())
    assert code == 200 and out["ok"] is False
