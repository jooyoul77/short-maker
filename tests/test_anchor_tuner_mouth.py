"""#253 입 모듈 테스트 — GPU·네트워크 불필요."""
import json
import numpy as np
import pytest

from studio.anchor_tuner import eyelid_curve as EC, landmarks as L, mouth_musetalk as MM, schema


def test_schema_mouth_optional_backcompat(tmp_path):
    cfg = schema.default_config()
    assert "mouth" not in cfg and schema.validate(cfg)           # #252 설정은 그대로
    cfg["mouth"] = dict(schema.MOUTH_DEFAULT); assert schema.validate(cfg)
    cfg["mouth"]["bbox_shift"] = 99
    with pytest.raises(schema.ConfigError):
        schema.validate(cfg)
    old = schema.CONFIG_DIR / "anchor_tuning_config.json"
    if old.is_file():
        assert schema.load_config(old)["name"]
    new = schema.CONFIG_DIR / "anchor_studio_stage1_v1.json"
    assert schema.load_config(new)["mouth"]["version"] == "v15"


def test_blink_schedule():
    assert EC.blink_a(0.0, 5.0) == 0.0 and EC.blink_a(5.3, 5.0) == 1.0
    closed = [i for i in range(300) if EC.blink_a(i / 25, 5.0) == 1.0]
    assert len(closed) in (4, 5)                                  # 닫힘 유지 ≈4프레임(0.16초)
    assert EC.blink_a(7.0, 5.0) == 0.0
    assert EC.pick_blink_start([]) == 5.0
    t = EC.pick_blink_start([(2.0, 2.4), (6.0, 7.5)]); assert 6.0 <= t <= 7.5


def test_eyelid_curve_local_and_no_iris_shift():
    base, P = L.load_base_rgb(), L.load()
    assert EC.IRIS_SHIFT_PX == 0 and EC.LOW_K == 0.5
    assert np.array_equal(EC.frame_for(base, P, 0.0), base)
    out = EC.frame_for(base, P, 1.0)
    diff = np.abs(out.astype(int) - base.astype(int)).sum(2) > 0
    ys, xs = np.nonzero(diff)
    assert diff.any() and ys.min() > 450 and ys.max() < 700      # 눈 주변 밖은 변화 없음


def test_commands_and_discover(tmp_path):
    with pytest.raises(FileNotFoundError) as e:
        MM.discover(tmp_path / "없음")
    assert "찾아본 후보" in str(e.value)
    d = {"python": "py", "inference_config": "t.yaml", "unet": "u.pth", "unet_config": "m.json", "ffmpeg_dir": "ff"}
    c = MM.musetalk_cmd(d, "out", -2)
    assert c[1:3] == ["-m", "scripts.inference"] and "--version" in c and c[c.index("--bbox_shift") + 1] == "-2"
    a = MM.assemble_cmd("v.mp4", "a.mp3", "o.mp4")
    s = " ".join(a)
    assert "-crf 18" in s and "+faststart" in s and "192k" in s and "-t 12.0" in s and "fade=t=out:st=11.75:d=0.25" in s
    assert "-t 11.05" in " ".join(MM.make_wav("a.mp3", "a.wav")) and "insightface" not in s.lower()
