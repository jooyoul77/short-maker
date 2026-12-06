"""Cozy Block Lofi — 마을 타이쿤 로드맵 1~3화 연속 생산 (같은 월드, 옆 부지에 이어 짓기).

  python run_episodes.py                 # 1화 → 2화 → 3화
  python run_episodes.py --only 2 3      # 일부만
  python run_episodes.py --skip-bgm      # 이미 만든 BGM 재사용

각 화: make_lofi_bgm.py(60분) → pack_video.py session(녹화+봇 건축+합성) → output/epXX_*.mp4 + .description.txt
끝나면 파일·길이·블록 검증 결과를 리포트 JSON 으로 저장한다.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
VIEWER = "DaniClover10"
REPORT = Path(r"G:\내 드라이브\shorts-queue\rendered\cozy_lofi_ep1_3_report.json")

# mood: build_bot.js --mood (bot/lib/mood.js) — 화마다 다른 빛·날씨. 주변 조경은 build_bot 기본값(on)
EPISODES = [
    {"ep": 1, "slug": "ep01_cabin_60min", "title": "1화 정착 — 작은 나무 오두막에서 듣는 로파이", "mood": "sunset_cozy",
     "bot": f"--shot-mode orbit --mood sunset_cozy --viewer {VIEWER} --wait-for-viewer",
     "bgm": ["--seed", "101", "--rain", "1.2", "--fire", "0.8", "--vinyl", "1.0", "--bpm", "70"]},
    {"ep": 2, "slug": "ep02_cafe_60min", "title": "2화 오픈 — 숲속 노천 카페에서 듣는 로파이", "mood": "night_lantern",
     "bot": f'--shot-mode orbit --new-origin --mood night_lantern --viewer {VIEWER} --wait-for-viewer --design "cozy forest outdoor cafe with wooden counter, '
            'lantern lights, terrace tables, warm oak and spruce"',
     "bgm": ["--seed", "202", "--rain", "0.3", "--fire", "0.4", "--vinyl", "0.9", "--bpm", "76"]},
    {"ep": 3, "slug": "ep03_greenhouse_60min", "title": "3화 가꿈 — 유리 온실과 텃밭에서 듣는 로파이", "mood": "rainy_lofi",
     "bot": f'--shot-mode orbit --new-origin --mood rainy_lofi --viewer {VIEWER} --wait-for-viewer --design "cozy glass greenhouse with flower beds, '
            'garden path, hanging lanterns, spruce frame"',
     "bgm": ["--seed", "303", "--rain", "1.4", "--fire", "0.2", "--vinyl", "1.0", "--no-drums", "--bpm", "66"]},
]


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [episodes] {msg}", flush=True)


def duration(path: Path) -> float | None:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 2)
    except ValueError:
        return None


def run_episode(e: dict, minutes: float, skip_bgm: bool) -> dict:
    res: dict = {"episode": e["ep"], "slug": e["slug"], "title": e["title"], "mood": e["mood"], "errors": []}
    mp3 = HERE / "audio" / "out" / f"{e['slug']}.mp3"
    if not (skip_bgm and mp3.exists()):
        log(f"{e['ep']}화 BGM 생성 → {mp3.name}")
        r = subprocess.run([PY, str(HERE / "audio" / "make_lofi_bgm.py"), "--minutes", str(minutes), "--out", str(mp3), *e["bgm"]])
        if r.returncode:
            res["errors"].append(f"make_lofi_bgm exit {r.returncode}")
            return res
    res["audio"] = str(mp3)

    out = HERE / "output" / f"{e['slug']}.mp4"
    verify = HERE / "logs" / "last_verify.json"
    verify.unlink(missing_ok=True)
    cmd = [PY, str(HERE / "pack_video.py"), "session", "--minutes", str(minutes), "--audio", str(mp3), "--out", str(out),
           "--window-wait", "240", "--desc-title", e["title"], "--bot-args", e["bot"]]
    log(f"{e['ep']}화 세션 시작")
    t0 = time.time()
    r = subprocess.run(cmd, cwd=HERE)
    res["session_sec"] = round(time.time() - t0)
    if r.returncode:
        res["errors"].append(f"pack_video session exit {r.returncode}")
    if verify.exists():
        v = json.loads(verify.read_text(encoding="utf-8"))
        res["verify"] = {k: v.get(k) for k in ("blueprint", "origin", "ok", "total", "stats", "build_sec", "wrong")}
        if v.get("ok") != v.get("total"):
            res["errors"].append(f"verify {v.get('ok')}/{v.get('total')}")
    else:
        res["errors"].append("verify 결과 없음 (봇이 건축 전에 종료)")
    if out.exists():
        res["file"] = str(out)
        res["duration_sec"] = duration(out)
        desc = out.with_suffix(".description.txt")
        res["description"] = str(desc) if desc.exists() else None
    else:
        res["errors"].append("출력 mp4 없음")
    res["ok"] = not res["errors"]
    log(f"{e['ep']}화 끝: {'OK' if res['ok'] else res['errors']}")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", type=int, nargs="*", default=None)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--skip-bgm", action="store_true")
    ap.add_argument("--report", type=Path, default=REPORT)
    a = ap.parse_args()
    eps = [e for e in EPISODES if not a.only or e["ep"] in a.only]
    report = {"series": "Cozy Block Lofi — 마을 타이쿤", "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "episodes": []}
    if a.only and a.report.exists():  # 화별로 나눠 돌릴 때는 기존 리포트에 합친다
        report = json.loads(a.report.read_text(encoding="utf-8"))
    for e in eps:
        res = run_episode(e, a.minutes, a.skip_bgm)
        report["episodes"] = sorted([x for x in report["episodes"] if x["episode"] != e["ep"]] + [res], key=lambda x: x["episode"])
        report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        report["all_ok"] = all(x.get("ok") for x in report["episodes"])
        for p in (a.report, HERE / "output" / a.report.name):  # 진행 중에도 매 화 저장
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError as ex:
                log(f"리포트 저장 실패 {p}: {ex}")
    log(f"완료 — 리포트 {a.report}")
    sys.exit(0 if report["all_ok"] else 1)


if __name__ == "__main__":
    main()
