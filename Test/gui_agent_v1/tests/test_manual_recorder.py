import sys
from pathlib import Path
import pytest
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import manual_recorder as mr


def dummy_calc():
    im = Image.new("RGB", (400, 300), (240, 240, 240))
    d = ImageDraw.Draw(im)
    d.rectangle((10, 10, 390, 60), fill="white"); d.text((20, 25), "0", fill="black")
    for i in range(3):
        d.rectangle((20 + i * 90, 100, 90 + i * 90, 150), fill=(200, 200, 220))
    return im


def test_refuses_without_vm_flag(tmp_path, monkeypatch):
    monkeypatch.delenv("MANUAL_RECORDER_VM", raising=False)
    with pytest.raises(mr.UnsafeEnvironment):
        mr.ManualRecorder(tmp_path)


def test_mask_text():
    t = mr.mask_text("ssh admin@corp.com 10.1.2.3 password=abc123 srv01.corp", ["admin"])
    for s in ("10.1.2.3", "abc123", "corp.com", "srv01.corp", "admin"):
        assert s not in t


def test_three_step_mock(tmp_path):
    rec = mr.ManualRecorder(tmp_path, "계산기 매뉴얼", capture=dummy_calc, vm_ok=True)
    rec.step("7 버튼 클릭", point=(55, 125), result="7 표시")
    rec.step("더하기 클릭", box=(150, 100, 220, 150))
    r3 = rec.step("접속 확인", command="ping 10.0.0.5 password=zzz", result="ok")
    assert "10.0.0.5" not in r3["command"] and "zzz" not in r3["command"] and r3["masked"]
    html_p, md_p = rec.build()
    assert len(rec.records()) == 3
    s = html_p.read_text(encoding="utf-8")
    assert s.count("<section>") == 3 and "data:image/png;base64" in s and "10.0.0.5" not in s
    assert "![단계 3]" in md_p.read_text(encoding="utf-8")
    im = Image.open(tmp_path / "shots/step01.png").convert("RGB")
    assert mr.RED in {im.getpixel((x, 125 - 24)) for x in range(20, 90)}
