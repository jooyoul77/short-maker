"""여러 키트 일괄 처리 (스펙 §10-3):  python -m studio.batch [--list kits/list.txt] [--dry-run] [--with-gpu]

kits/list.txt: 한 줄에 kit 이름 하나 ('#' 주석, 빈 줄 허용).
각 kit: [init] -> (GPU: image -> clip) -> tts -> align -> build -> render
 - project.json 이 이미 있으면 init 은 건너뜁니다 (덮어쓰려면 --force-init).
 - init 에는 kits/<kit>/script.json 을 씁니다 (없으면 루트 script.json).
 - GPU 단계(image/clip)는 --with-gpu 를 줄 때만 포함됩니다. 기본은 항상 제외.
 - 한 kit 이 실패해도 다음 kit 으로 넘어가고, 마지막에 성공/실패/소요 표를 출력합니다.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from studio.core.paths import ROOT, KitPaths, check_kit_name

PY = [sys.executable, "-m", "studio.cli"]


def read_list(path: Path) -> list[str]:
    kits = []
    for ln in path.read_text(encoding="utf-8-sig").splitlines():
        ln = ln.split("#", 1)[0].strip()
        if ln:
            kits.append(check_kit_name(ln))
    return kits


def plan(kit: str, a) -> list[tuple[str, list[str]]]:
    """(단계 이름, cli 인자) 목록. 실행하지 않고 계산만 한다."""
    kp = KitPaths(kit)
    pre = []
    for k, flag in (("preset_subtitle", "--preset-subtitle"), ("preset_export", "--preset-export"),
                    ("preset_bgm", "--preset-bgm")):
        if getattr(a, k, None):
            pre += [flag, getattr(a, k)]
    steps = []
    if not kp.project.exists() or a.force_init:
        script = ROOT / "kits" / kit / "script.json"
        script = script if script.exists() or not (ROOT / "script.json").exists() else ROOT / "script.json"
        init = ["init", "--kit", kit, "--from", str(script.relative_to(ROOT)), "--scenes", str(a.scenes)]
        if a.template:
            init += ["--template", a.template]
        if a.force_init:
            init.append("--force")
        steps.append(("init", init + pre))
        pre = []  # init 에서 이미 적용
    if a.with_gpu:
        steps += [("image", ["image", "--kit", kit]), ("clip", ["clip", "--kit", kit, "--all-stills"])]
    steps += [("tts", ["tts", "--kit", kit]), ("align", ["align", "--kit", kit, "--model", a.model]),
              ("build", ["build", "--kit", kit] + pre)]
    r = ["render", "--kit", kit]
    if a.cover:
        r.append("--cover")
    steps.append(("render", r))
    return steps


def fmt(cmd: list[str]) -> str:
    return " ".join(["python", "-m", "studio.cli", *cmd])


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.batch", description=__doc__.split("\n")[0])
    ap.add_argument("--list", default="kits/list.txt")
    ap.add_argument("--dry-run", action="store_true", help="실행할 명령만 출력하고 아무것도 실행하지 않음")
    ap.add_argument("--with-gpu", action="store_true", help="GPU 단계(image/clip) 포함 — 기본은 제외")
    ap.add_argument("--scenes", type=int, default=7)
    ap.add_argument("--template", default=None)
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--cover", action="store_true")
    ap.add_argument("--force-init", action="store_true")
    ap.add_argument("--preset-subtitle"); ap.add_argument("--preset-export"); ap.add_argument("--preset-bgm")
    a = ap.parse_args(argv)

    lst = Path(a.list)
    lst = lst if lst.is_absolute() else ROOT / lst
    if not lst.exists():
        print(f"[오류] 목록 파일이 없습니다: {lst}\n  한 줄에 kit 이름 하나씩 적으세요 (예: mop)")
        return 2
    kits = read_list(lst)
    if not kits:
        print("[오류] 목록이 비어 있습니다.")
        return 2
    print(f"배치 대상 {len(kits)}개: {', '.join(kits)}  |  GPU 단계: {'포함' if a.with_gpu else '제외(기본)'}"
          f"{'  |  DRY-RUN' if a.dry_run else ''}\n")

    if a.dry_run:
        for k in kits:
            print(f"[{k}]")
            for name, cmd in plan(k, a):
                print("  " + fmt(cmd))
        print("\n(dry-run: 실행하지 않았습니다)")
        return 0

    results = []
    for k in kits:
        t0 = time.time()
        status, failed = "성공", ""
        print(f"=== {k} ===", flush=True)
        for name, cmd in plan(k, a):
            print(f"-- {name}: {fmt(cmd)}", flush=True)
            r = subprocess.run([*PY, *cmd], cwd=str(ROOT))
            if r.returncode != 0:
                status, failed = "실패", f"{name}(코드 {r.returncode})"
                print(f"[실패] {k} / {name} — 다음 키트로 넘어갑니다.", flush=True)
                break
        results.append((k, status, failed, time.time() - t0))

    from studio import report
    ok = [k for k, s, _, _ in results if s == "성공"]
    if ok:
        print("리포트:", report.update(ok))
    print("\n결과")
    print(f"  {'kit':<16}{'상태':<6}{'소요':>9}  비고")
    for k, s, f, sec in results:
        print(f"  {k:<16}{s:<6}{sec:>8.1f}s  {f}")
    return 0 if all(s == "성공" for _, s, _, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
