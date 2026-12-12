"""움직임 슬라이더 → LivePortrait 모션 파라미터. 표준 라이브러리만.
얼굴 형태 슬라이더와 입 모양은 두 엔진 모두 unsupported(MuseTalk=립싱크 전용, LivePortrait=아이덴티티 고정).
python -m studio.anchor_tuner.convert_liveportrait_musetalk --config <json> --out liveportrait_musetalk_motion.json | --selftest"""
import argparse
import json
import sys
from pathlib import Path

EYELID_SEC = {"slow": 0.16, "normal": 0.10, "fast": 0.06}
GAZE_DIR = {"front": [0.0, 0.0], "graph": [-0.7, -0.7], "script": [0.7, 0.7]}  # 화면 x(오른쪽+), y(아래+)
FACE_KEYS = ["eye_size", "eye_spacing_px", "nose_height_px", "mouth_size", "face_width", "skin_tone", "hair_style", "outfit_color_hue"]


def convert(cfg: dict) -> dict:
    m = cfg["motion"]
    b = m["blink_interval_s"]
    params = {
        "eye_blink_interval": {"slider": "blink_interval_s", "slider_value": b, "value": None if b is None else round((b - 3.0) / 2.0, 3), "enabled": b is not None, "mode": "direct", "unit": "norm(3~5초→0~1)"},
        "eye_lifetime": {"slider": "eyelid_speed", "slider_value": m["eyelid_speed"], "value": round(EYELID_SEC[m["eyelid_speed"]] / 0.16, 3), "seconds": EYELID_SEC[m["eyelid_speed"]], "mode": "approx", "unit": "norm(닫힘 0.16초=1)"},
        "flag_eye": {"slider": "pupil_motion", "slider_value": m["pupil_motion"], "value": 1.0 if m["pupil_motion"] else 0.0, "mode": "direct", "unit": "bool→0/1"},
        "gaze_direction": {"slider": "gaze_target", "slider_value": m["gaze_target"], "value": GAZE_DIR[m["gaze_target"]], "mode": "approx", "unit": "화면 방향 벡터(-1~1)"},
        "pose_amplitude": {"slider": "nod_strength,tilt_strength", "slider_value": {"nod": m["nod_strength"], "tilt": m["tilt_strength"]},
                           "value": {"pitch": m["nod_strength"], "roll": m["tilt_strength"]}, "mode": "approx", "unit": "0~1"},
    }
    uns = [{"slider": k, "mode": "unsupported", "engine": "liveportrait+musetalk",
            "reason": "얼굴 형태 변경 불가: LivePortrait 는 원본 아이덴티티 고정, MuseTalk 는 입 모양(립싱크) 전용. 형태는 메타휴먼 변환 쪽"} for k in FACE_KEYS]
    uns.append({"slider": "mouth_shape", "mode": "unsupported", "engine": "liveportrait+musetalk", "reason": "입 모양 슬라이더 없음 — 립싱크 엔진이 음성에서 직접 생성"})
    uns.append({"slider": "gesture", "mode": "unsupported", "engine": "liveportrait+musetalk", "reason": "손 동작은 두 엔진 모두 담당 아님"})
    return {"schema": "liveportrait_musetalk_motion_v1", "source_config": cfg["name"], "params": params, "unsupported": uns,
            "timeline_events": len(cfg["timeline"]["auto"]), "warnings": cfg.get("warnings", [])}


def selftest() -> int:
    from studio.anchor_tuner import schema
    c = schema.default_config(); c["motion"]["blink_interval_s"] = 5.0
    o = convert(c)
    assert o["params"]["eye_blink_interval"]["value"] == 1.0 and o["params"]["eye_lifetime"]["value"] == 1.0
    assert all(f in [u["slider"] for u in o["unsupported"]] for f in FACE_KEYS)
    c["motion"]["blink_interval_s"] = None
    assert convert(c)["params"]["eye_blink_interval"]["enabled"] is False
    print("convert_liveportrait_musetalk selftest OK")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--config"); ap.add_argument("--out"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    cfg = json.loads(Path(a.config).read_text(encoding="utf-8"))
    Path(a.out).write_text(json.dumps(convert(cfg), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("저장:", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
