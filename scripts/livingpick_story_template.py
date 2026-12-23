"""리빙픽 15초 스토리 템플릿 (이질감 0). 규격: docs/specs/livingpick_zero_seam.md

사용: python scripts/livingpick_story_template.py [--check 주문.json] [--selftest]
"""
from __future__ import annotations
import argparse, json, sys

STORY = [
    {"id": "pain", "name": "불편한 순간", "sec": 2.0},
    {"id": "product", "name": "제품 등장·간접등 ON", "sec": 5.0},
    {"id": "after", "name": "달라진 주방", "sec": 5.0},
    {"id": "cta", "name": "사야 할 1줄", "sec": 3.0},
]
TOTAL_SEC = 15.0

# 이질감 0 체크리스트 3개
SEAM_CHECKS = [
    ("ao", "바닥 접촉 그림자(AO)"),
    ("hdri_kelvin", "실내 HDRI 색온도 매칭(예: 3000K)"),
    ("real_scale", "실제 크기 비율 기준"),
]
KELVIN_TOL = 300  # 제품 조명과 실내 HDRI 색온도 허용 오차(K)


def build_timeline(fps: int = 30) -> list[dict]:
    t, out = 0.0, []
    for s in STORY:
        out.append({**s, "start": t, "end": t + s["sec"],
                    "frames": int(round(s["sec"] * fps))})
        t += s["sec"]
    return out


def check_seam(spec: dict) -> list[str]:
    """spec: {ao: bool, hdri_kelvin: int, light_kelvin: int, real_scale: {product_cm, ref_cm}}"""
    errs = []
    if not spec.get("ao"):
        errs.append("AO(바닥 접촉 그림자) 없음")
    hk, lk = spec.get("hdri_kelvin"), spec.get("light_kelvin")
    if not hk or not lk:
        errs.append("색온도(hdri_kelvin/light_kelvin) 누락")
    elif abs(hk - lk) > KELVIN_TOL:
        errs.append(f"색온도 불일치 {hk}K vs {lk}K (허용 ±{KELVIN_TOL}K)")
    rs = spec.get("real_scale") or {}
    if not rs.get("product_cm") or not rs.get("ref_cm"):
        errs.append("실제 크기 기준(product_cm/ref_cm) 누락")
    return errs


def selftest() -> int:
    tl = build_timeline()
    assert abs(tl[-1]["end"] - TOTAL_SEC) < 1e-9 and sum(x["frames"] for x in tl) == 450
    ok = {"ao": True, "hdri_kelvin": 3000, "light_kelvin": 3100,
          "real_scale": {"product_cm": 30, "ref_cm": 90}}
    assert check_seam(ok) == []
    assert len(check_seam({})) == 3
    assert any("불일치" in e for e in check_seam({**ok, "light_kelvin": 5000}))
    print("selftest OK")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.check:
        errs = check_seam(json.load(open(a.check, encoding="utf-8")))
        print("PASS" if not errs else "FAIL\n" + "\n".join(errs))
        return 1 if errs else 0
    for s in build_timeline():
        print(f"{s['start']:>4.0f}-{s['end']:<4.0f}s {s['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
