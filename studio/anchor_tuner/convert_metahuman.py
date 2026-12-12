"""얼굴 슬라이더 → 메타휴먼 리그/아이덴티티 파라미터. 표준 라이브러리만.
python -m studio.anchor_tuner.convert_metahuman --config <json> --out metahuman_face.json | --selftest
mode: direct(1:1) / approx(근사) / unsupported"""
import argparse
import json
import sys
from pathlib import Path

# (슬라이더, 메타휴먼 대상, mode, 단위, 비고)
FACE_MAP = [
    ("eye_size", "eye_size", "direct", "scale", "눈 세로 높이 배율"),
    ("eye_spacing_px", "eye_separation", "direct", "px", "사진 픽셀 기준. 메타휴먼 단위(cm/정규화)로의 환산은 확인 필요"),
    ("nose_height_px", "nose_length", "approx", "px", "2D 사진의 '높이'는 콧대 길이(코밑점 세로)로 근사"),
    ("mouth_size", "mouth_width", "direct", "scale", "입 폭 배율만 전달(입 높이는 메타휴먼 별도 항목, 이 스크립트는 미전달)"),
    ("face_width", ("jaw_width", "cheek_width"), "approx", "scale", "광대~턱 가로 배율을 두 항목에 같은 값으로 전달"),
    ("skin_tone", "skin_tone_warmth", "direct", "norm(-1~1)", "정수 -2~2 를 /2 로 정규화"),
    ("hair_style", "groom_style", "direct", "name", "그룸 이름만 전달(에셋 매칭은 언리얼 쪽)"),
    ("outfit_color_hue", "material_basecolor_hue", "direct", "deg", "네이비 기준 색상 회전 각도"),
]
MOTION_KEYS = ["blink_interval_s", "eyelid_speed", "pupil_motion", "gaze_target", "nod_strength", "tilt_strength", "gesture"]


def convert(cfg: dict) -> dict:
    face, params = cfg["face"], []
    for slider, target, mode, unit, note in FACE_MAP:
        v = face[slider]
        nv = v / 2 if slider == "skin_tone" else v
        for t in (target if isinstance(target, tuple) else (target,)):
            params.append({"slider": slider, "target": t, "mode": mode, "value": nv, "slider_value": v, "unit": unit, "note": note})
    uns = [{"slider": k, "mode": "unsupported", "reason": "움직임은 이 스크립트 담당이 아님(애니메이션은 LivePortrait 변환 또는 언리얼 라이브링크 쪽)"} for k in MOTION_KEYS]
    uns.append({"slider": "mouth_height", "mode": "unsupported", "reason": "mouth_size 한 값을 폭에만 매핑, 높이 별도 매핑 없음"})
    return {"schema": "metahuman_face_v1", "source_config": cfg["name"], "tool": "metahuman", "params": params, "unsupported": uns,
            "warnings": cfg.get("warnings", [])}


def selftest() -> int:
    from studio.anchor_tuner import schema
    out = convert(schema.default_config())
    t = {p["target"]: p for p in out["params"]}
    assert t["eye_size"]["mode"] == "direct" and t["nose_length"]["mode"] == "approx"
    assert {"jaw_width", "cheek_width", "groom_style", "material_basecolor_hue", "skin_tone_warmth", "eye_separation", "mouth_width"} <= set(t)
    assert len(out["unsupported"]) >= 7
    print("convert_metahuman selftest OK", len(out["params"]), "params")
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
