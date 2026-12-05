"""Phase 67: 실사용 쇼츠 분석기 — 네트워크·GPU 없이 도는 부분만 검사."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_real_short as ars  # noqa: E402
from ai_gateway.adapters.base import TextRequest  # noqa: E402
from ai_gateway.adapters.ollama_text import OllamaTextAdapter  # noqa: E402


def test_vid_of():
    assert ars.vid_of("https://www.youtube.com/shorts/2ZaF-6SZj00") == "2ZaF-6SZj00"
    assert ars.vid_of("https://www.youtube.com/watch?v=WEe2lEzxyA0") == "WEe2lEzxyA0"


def test_pick_and_bool():
    assert ars._pick("Top-Down view", ars.ANGLES, "x") == "top-down"
    assert ars._pick("", ars.OVERLAY_POS, "none") == "none"
    assert ars._bool("true") and ars._bool(True) and not ars._bool("false")


def test_text_request_images_sent_as_base64(tmp_path, monkeypatch):
    img = tmp_path / "f.jpg"
    img.write_bytes(b"\xff\xd8abc")
    sent = {}

    def fake_post(self, path, body, timeout=900):
        sent.update(body)
        return {"message": {"content": json.dumps({"camera_angle": "top-down"})}}

    monkeypatch.setattr(OllamaTextAdapter, "_post", fake_post)
    r = OllamaTextAdapter(vram_probe=lambda: None).generate(
        {"id": "gemma4_12b", "ollama_name": "gemma4:12b"},
        TextRequest(model="gemma4_12b", prompt="p", images=[str(img)], json_mode=True))
    assert r.ok
    assert sent["messages"][-1]["images"] == ["/9hhYmM="]
    assert TextRequest.from_dict({"prompt": "x"}).images == []
