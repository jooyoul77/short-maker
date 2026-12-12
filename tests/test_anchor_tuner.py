"""앵커 튜닝 도구 테스트 — GPU·네트워크 불필요."""
import copy
import json
import threading
import urllib.request

import pytest

from studio.anchor_tuner import schema, voice_timeline, motion as M
from studio.anchor_tuner import convert_metahuman, convert_liveportrait_musetalk


def test_default_valid_and_ranges():
    c = schema.default_config(); schema.validate(c)
    for k, bad in (("eye_size", 1.31), ("face_width", 0.95), ("eye_spacing_px", 9)):
        d = copy.deepcopy(c); d["face"][k] = bad
        with pytest.raises(schema.ConfigError):
            schema.validate(d)
    d = copy.deepcopy(c); d["motion"]["blink_interval_s"] = 2.9
    with pytest.raises(schema.ConfigError):
        schema.validate(d)


def test_abs_path_rejected():
    c = schema.default_config(); c["base"]["source"] = "C:/Users/x/a.png"
    with pytest.raises(schema.ConfigError):
        schema.validate(c)


def test_warnings():
    c = schema.default_config(); assert schema.compute_warnings(c) == []
    c["face"].update(eye_size=0.9, mouth_size=0.9)
    assert "주의" in schema.compute_warnings(c)[0]
    c["face"]["skin_tone"] = -1
    assert "강한 경고" in schema.compute_warnings(c)[0]
    c["motion"]["pupil_motion"] = True; c["motion"]["blink_interval_s"] = None
    w = " ".join(schema.compute_warnings(c)); assert "무섭게" in w and "정지 사진" in w


def test_save_lock_flow(tmp_path):
    c = schema.default_config()
    p = schema.save_config(c, tmp_path)
    assert json.loads(p.read_text(encoding="utf-8"))["history"][0]["content_sha256_16"]
    with pytest.raises(schema.ConfigExistsError):
        schema.save_config(c, tmp_path)
    schema.lock_config(p)
    with pytest.raises(schema.ConfigLockedError):      # 잠근 뒤 같은 이름 저장 거부
        schema.save_config(c, tmp_path)
    with pytest.raises(schema.ConfigLockedError):
        schema.update_config(p, {"eye_size": 1.1})
    q = schema.unlock_copy(p, "copy_v2")
    assert schema.load_config(q)["locked"] is False and schema.load_config(p)["locked"] is True
    schema.update_config(q, {"eye_size": 1.1}); assert schema.load_config(q)["face"]["eye_size"] == 1.1
    with pytest.raises(schema.ConfigExistsError):
        schema.unlock_copy(p, "copy_v2")


def test_unsupported_items():
    c = schema.default_config(); c["motion"]["gesture"]["enabled"] = True
    items = {u["item"] for u in schema.compute_unsupported(c)}
    assert {"lip_sync", "brow_expression", "head_yaw_3d", "hair_motion", "weight_shift", "hair_style"} <= items


def _an():
    # 0~1.7 발화, 1.7~2.2 쉼, 2.2~4.0 발화, 4.0~4.5 쉼, 4.5~7.0 발화, 7.0~11.05 쉼(끝)
    wt = [i * 0.1 for i in range(110)]
    wr = [0.05 + (0.2 if i in (5, 27, 52) else 0.0) for i in range(110)]
    return {"silences": [(1.7, 2.2), (4.0, 4.5), (7.0, 11.05)], "win_t": wt, "win_rms": wr, "duration": 11.05}


def test_voice_timeline_rules():
    m = schema.default_config()["motion"]
    ev = voice_timeline.build_timeline(_an(), m)
    gaze = [e for e in ev if e["kind"] == "gaze"]
    assert gaze[0]["value"] == "front" and gaze[1]["value"] == "graph" and gaze[1]["t"] == 2.2   # 두 번째 문장
    assert gaze[-1]["value"] == "front" and gaze[-1]["t"] == 7.0                                  # 마지막 문장 끝 복귀
    assert [e["t"] for e in ev if e["kind"] == "blink" and e["value"] == "pause"] == [1.78, 4.08, 7.08]
    assert sum(e["kind"] == "nod" for e in ev) == 3
    assert not any(e["kind"] == "blink" and abs(e["t"] - 1.78) < 1.0 and e["value"] == "interval" for e in ev)
    m2 = dict(m, blink_interval_s=None, nod_strength=0.0)
    ev2 = voice_timeline.build_timeline(_an(), m2)
    assert not any(e["kind"] in ("blink", "nod") for e in ev2)
    assert voice_timeline.build_timeline(_an(), m, graph_sentence=3)[2]["kind"] in ("gaze", "nod", "pupil", "blink")


def test_blink_curve_and_state():
    assert M.eyelid_c(0.0, [1.0], 0.16) == 0.0
    assert M.eyelid_c(1.16, [1.0], 0.16) == 1.0           # 닫힘 0.16초(slow)
    assert M.eyelid_c(2.0, [1.0], 0.16) == 0.0
    m = schema.default_config()["motion"]
    ev = [{"t": 1.0, "kind": "nod", "value": "light", "reason": ""}]
    s = M.state(1.25, dict(m, nod_strength=1.0, tilt_strength=0.0), ev)
    assert abs(s["dy"] - 6.0) < 1e-6 and abs(s["rot"] - 0.5) < 1e-6          # 최대 6px·0.5도
    s0 = M.state(0.0, dict(m, nod_strength=0.0, tilt_strength=0.0), [])
    assert s0 == {"c": 0.0, "dx": 0.0, "dy": 0.0, "rot": 0.0, "iris": 0.0}


def test_converters_selftest():
    assert convert_metahuman.selftest() == 0
    assert convert_liveportrait_musetalk.selftest() == 0


def test_identity_render_pixel_equal():
    pytest.importorskip("cv2"); pytest.importorskip("skimage")
    from studio.anchor_tuner import render
    if not (schema.ROOT / schema.BASE_SOURCE).is_file():
        pytest.skip("base image 없음")
    g = render.gate_identity()
    assert g["pixel_identical"] and g["ssim"] >= 0.999


def test_face_warp_changes_only_near_features():
    cv2 = pytest.importorskip("cv2"); import numpy as np
    from studio.anchor_tuner import face, landmarks as L
    if not (schema.ROOT / schema.BASE_SOURCE).is_file():
        pytest.skip("base image 없음")
    f = schema.default_config()["face"]; f["mouth_size"] = 1.1
    base = L.load_base_rgb(); out, _, ds = face.apply_face(f, base)
    ch = np.abs(out.astype(int) - base.astype(int)).sum(2) > 0
    assert ch.sum() > 0 and ch[:, :300].sum() == 0 and ch[:600].sum() == 0


def test_app_server_state():
    from studio.anchor_tuner import app
    srv = app.make_server(0); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        d = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5).read())
        assert "eye_size" in d["face"] and d["default"]["schema"] == schema.SCHEMA
        assert b"cdn" not in urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).read().lower()
    finally:
        srv.shutdown()
