"""Phase 70: 1차 필터(quality_gate) 시험 — 통과 1건 + 차단 3건(+ 실제 주문서) 을 돌려 리포트를 만든다.

    studio\\.venv\\Scripts\\python.exe tools\\quality_gate_report.py [--publish] [주문서.json ...]

결과: output/quality_gate/quality_gate_report.json (+ --publish 시 드라이브 shorts-queue/rendered/).
네트워크·GPU 불필요.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from ai_gateway.quality_gate import check_shorts_order  # noqa: E402

OUT = ROOT / "output" / "quality_gate" / "quality_gate_report.json"
DRIVE_CANDS = [Path(r"G:\내 드라이브\shorts-queue"), Path(r"G:\My Drive\shorts-queue")]

_BASE = {
    "kit": "gate_demo", "output_name": "gate_demo", "template": "product_short",
    "title": "랩 3초 만에 자르는 자석 커터기",
    "hook_text": "랩 뜯다 3초 만에 말린 적 있죠?",
    "product_en": "white magnetic cling wrap cutter on a warm wooden kitchen countertop, no hands",
    "script": ["랩 뜯다 3초 만에 말린 적 있죠?", "쓱 밀면 칼같이 잘려요.",
               "자석이라 냉장고에 붙어요.", "단, 업소용 큰 랩은 안 돼요."],
    "cut_durations": [0.9, 1.1, 1.3, 1.2, 1.4, 1.0, 1.5, 1.3],
}

CASES = [
    {"name": "pass_good_order", "expect": True, "order": dict(_BASE)},
    {"name": "fail_slow_rhythm", "expect": False, "rule": "[리듬]",
     "order": {**_BASE, "cut_durations": [2.4, 2.2, 2.6, 2.0, 2.3]}},
    {"name": "fail_hand_prompt", "expect": False, "rule": "[손]",
     "order": {**_BASE, "product_en": "first-person close-up of hands sliding a wrap cutter, fingers pressing"}},
    {"name": "fail_two_concepts", "expect": False, "rule": "[1편 1개념]",
     "order": {**_BASE, "title": "볼린저밴드랑 RSI 같이 보는 법", "hook_text": "RSI 30이면 사도 될까?",
               "script": ["RSI 30이면 사도 될까?", "볼린저밴드 하단도 같이 봐야 해요."]}},
]


def run_cases(extra: list[Path] | None = None) -> dict:
    rows, ok_all = [], True
    for c in CASES:
        r = check_shorts_order(c["order"])
        ok = r["passes"] == c["expect"] and (c["expect"] or any(x.startswith(c["rule"]) for x in r["reasons"]))
        ok_all &= ok
        rows.append({"case": c["name"], "expected_pass": c["expect"], "passes": r["passes"],
                     "as_expected": ok, "reasons": r["reasons"], "metrics": r["metrics"]})
    real = []
    for p in extra or []:
        try:
            r = check_shorts_order(json.loads(p.read_text(encoding="utf-8-sig")))
            real.append({"file": p.name, "passes": r["passes"], "reasons": r["reasons"]})
        except (OSError, ValueError) as e:
            real.append({"file": p.name, "error": str(e)})
    return {"schema": "quality_gate_report_v1", "phase": 70,
            "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
            "standards": "STANDARDS.md v1",
            "limits": {"max_avg_cut_sec": 1.8, "max_first_cut_sec": 1.5, "hook_window_sec": 3.0},
            "all_as_expected": ok_all, "cases": rows, "existing_orders": real}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("orders", nargs="*", type=Path, help="함께 점검할 실제 주문서(선택)")
    ap.add_argument("--publish", action="store_true", help="드라이브 shorts-queue/rendered/ 로 복사")
    a = ap.parse_args(argv)
    rep = run_cases(a.orders)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in rep["cases"]:
        print(f"{'OK ' if row['as_expected'] else 'BAD'} {row['case']}: {'PASS' if row['passes'] else 'FAIL'}"
              + (f" {row['reasons'][0]}" if row["reasons"] else ""))
    for row in rep["existing_orders"]:
        print(f"    [실주문] {row['file']}: {'PASS' if row.get('passes') else 'FAIL'}")
    print(f"리포트: {OUT}")
    if a.publish:
        q = next((d for d in DRIVE_CANDS if d.is_dir()), None)
        if q is None:
            print("드라이브 shorts-queue 를 못 찾아 업로드 생략")
        else:
            (q / "rendered").mkdir(exist_ok=True)
            shutil.copy2(OUT, q / "rendered" / OUT.name)
            print(f"업로드: {q / 'rendered' / OUT.name}")
    return 0 if rep["all_as_expected"] else 1


if __name__ == "__main__":
    sys.exit(main())
