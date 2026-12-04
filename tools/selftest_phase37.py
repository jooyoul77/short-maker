"""Phase 37 셀프테스트 (네트워크·GPU 불필요): 0원 효과음·BGM 합성 + product_short 실사용 효과음(sfx_profile).

  studio\\.venv\\Scripts\\python.exe tools\\selftest_phase37.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  OK   " if cond else "  FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def t_synth() -> None:
    print("[1] 효과음 합성 (길이·클리핑 없음·앞뒤 무음)")
    from studio.pipeline import audio_kit as AK
    want = {"whoosh": 0.25, "pop": 0.12, "ding": 0.35, "alert_low": 0.2, "spray": 0.45, "wipe": 0.5, "boil": 1.2, "chop": 0.15}
    for k, sec in want.items():
        x = AK.SFX[k]()
        pk = float(np.abs(x).max())
        check(f"{k}: {sec}s 스테레오", x.shape == (int(round(sec * AK.SR)), 2), str(x.shape))
        check(f"{k}: 피크 -3 dBFS 이하·무음 아님", 0.2 < pk <= AK.PEAK + 1e-6, f"{AK.db(pk):.1f}")
        check(f"{k}: 끝이 0 (클릭 없음)", float(np.abs(x[-1]).max()) < 1e-3 and float(np.abs(x[0]).max()) < 0.05)
    print("[2] BGM 루프 (피크 -6 dBFS, 이음매)")
    b = AK.make_bgm(bars=4)
    check("BGM 피크 -6 dBFS", abs(AK.db(np.abs(b).max()) + 6) < 0.05)
    jump = float(np.abs(b[0] - b[-1]).max())
    step = float(np.percentile(np.abs(np.diff(b, axis=0)), 99.9))
    check("루프 이음매가 평소 샘플 변화 수준", jump <= step * 3 + 1e-4, f"{jump:.4f} vs {step:.4f}")
    print("[3] 덕킹·반복 도우미")
    sr = AK.SR
    v = np.zeros((sr * 4, 2))
    v[sr:2 * sr] = 0.3 * np.sin(2 * np.pi * 220 * np.arange(sr) / sr)[:, None]
    g = AK.duck_gain(v, len(v), 0.1, 0.2)
    check("말할 때 낮고 쉴 때 높음", g[int(1.5 * sr)] < 0.11 and g[int(3.8 * sr)] > 0.18, f"{g[int(1.5 * sr)]:.3f} {g[int(3.8 * sr)]:.3f}")
    lp = AK.loop_to(np.ones((sr, 2)) * 0.5, int(2.5 * sr))
    check("loop_to 길이·값", len(lp) == int(2.5 * sr) and abs(float(lp.mean()) - 0.5) < 1e-3)


def t_profile() -> None:
    print("[4] product_short sfx_profile (훅·비포애프터·시연 컷)")
    import shutil
    from selftest_phase24 import TMP_REL, fake_project
    from studio.pipeline import sfx
    tmp = ROOT / TMP_REL
    tmp.mkdir(parents=True, exist_ok=True)
    for n in ("s03.png", "s03_after.png"):
        (tmp / n).write_bytes(b"\x89PNG\r\n")
    p = fake_project()
    p["export"]["sfx"]["profile"] = "chop"
    pl = sfx.plan(p, None, None)
    ev = pl["events"]
    check("훅 = chop", any(e["why"] == "hook" and e["kind"] == "chop" for e in ev), str(ev))
    ba = [e for e in ev if e["why"] == "before_after"]
    check("비포->애프터 전환 = chop", ba and all(e["kind"] == "chop" for e in ba), str(ba))
    check("profile 기록", pl.get("profile") == "chop")
    check("볼륨 -14~-12dB", all(-14 <= e["gain_db"] <= -12 for e in ev))
    check("chop.wav 준비", all(Path(ROOT / e["src"]).exists() for e in ev))
    p = fake_project(with_files=False)                  # 비포애프터 컷 없음 → 시연 씬(solution) 시작 1회
    p["export"]["sfx"]["profile"] = "spray"
    ev = sfx.plan(p, None, None)["events"]
    us = [e for e in ev if e["why"] == "usage"]
    check("시연 씬 시작 spray 1회", len(us) == 1 and us[0]["kind"] == "spray" and abs(us[0]["t"] - 4.6) < 0.02, str(ev))
    p["export"]["sfx"]["profile"] = "none"
    ev = sfx.plan(p, None, None)["events"]
    check("none 이면 기존 pop·실사용 없음", not any(e["why"] == "usage" for e in ev)
          and any(e["why"] == "hook" and e["kind"] == "pop" for e in ev))
    shutil.rmtree(tmp, ignore_errors=True)
    print("[5] 주문서 키 sfx_profile / 가드")
    from studio import guards
    from studio.worker import apply_order_export
    pj = {"export": {}}
    ch = apply_order_export(pj, {"sfx_profile": "boil"})
    check("sfx_profile → export.sfx.profile + 켜짐", "sfx_profile" in ch and pj["export"]["sfx"] == {"profile": "boil", "enabled": True})
    pj = {"export": {}}
    apply_order_export(pj, {"sfx_profile": "boil", "sfx": False})
    check("sfx:false 가 우선", pj["export"]["sfx"]["enabled"] is False)
    pj = {"export": {}}
    apply_order_export(pj, {"sfx_profile": "laser"})
    check("모르는 값 → none", pj["export"]["sfx"]["profile"] == "none")
    o = guards.apply_order_guards({"kit": "k", "sfx_profile": "laser"})
    check("모르는 값 경고", any("sfx_profile" in w for w in o["_warnings"]))
    o = guards.apply_order_guards({"kit": "k", "sfx_profile": "wipe"})
    check("정상 값은 경고 없음", not any("sfx_profile" in w for w in o["_warnings"]))


if __name__ == "__main__":
    t_synth()
    t_profile()
    print("ALL PASS" if not FAILS else f"{len(FAILS)} FAIL: {FAILS}")
    sys.exit(1 if FAILS else 0)
