"""Cozy Block Lofi 2화(실내 고정 창가·모닥불) — 30초 미리보기 + 60분 본편 파이프라인 (Phase 85, 작업 지시서 #90).

  (모두 studio\.venv\Scripts\python.exe 로 실행 — numpy 필요)
  python indoor_episode.py preflight          # 서버·마인크래프트 창·도구 점검 + 리포트 (녹화 없음)
  python indoor_episode.py preview            # 방 건축 → 고정 카메라 → 30초 미리보기 cozy_ep02_preview_30s.mp4 → 드라이브
  python indoor_episode.py full               # 10분 심리스 루프 녹화 → 60분 본편 ep02_cozy_cabin_indoor_60min.mp4
  python indoor_episode.py full --loop-clip logs/x.mkv   # 이미 녹화한 루프 클립(호흡 주기 정수배)로 본편만 조립

촬영: 슈퍼맨 비행 건축 장면 없음. 다 지은 방 안에 카메라 고정(숨 쉬듯 ±0.7°) — 북쪽 벽의 비 오는 창 + 벽난로 + 앉은 늑대.
60분: 루프 클립을 한 번만 인코딩하고 -stream_loop 로 복사 이어붙임(재인코딩 없음) + 로파이 BGM·빗소리·장작 소리 믹스(make_lofi_bgm).
"""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
OUT = HERE / "output"
RENDERED = Path(r"G:\내 드라이브\shorts-queue\rendered")
REPORT = RENDERED / "cozy_ep02_report.json"
SLUG = "ep02_cozy_cabin_indoor_60min"
TITLE = "2화 — 비 오는 밤, 창가와 모닥불 앞에서 듣는 로파이"
BGM = ["--rain", "1.4", "--fire", "1.1", "--vinyl", "0.9", "--bpm", "68"]  # 로파이 + 빗소리 + 장작 소리
BOT_ARGS = "--mood indoor_rain_night --viewer DaniClover10 --wait-for-viewer"


def log(m: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [indoor_ep] {m}", flush=True)


def duration(p: Path) -> float | None:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 2)
    except ValueError:
        return None


def load_report() -> dict:
    for p in (REPORT, OUT / REPORT.name):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {"episode": "cozy_ep02", "slug": SLUG, "title": TITLE, "shot_mode": "indoor_fixed", "mood": "indoor_rain_night",
            "composition": ["벽난로(모닥불) 북쪽 벽 동쪽", "비 오는 큰 창 북쪽 벽 서쪽 (/time 18000 midnight + /weather rain 고정)", "랜턴·책장·카펫·앉은 늑대"],
            "steps": {}}


def save_report(rep: dict) -> None:
    rep["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    for p in (REPORT, OUT / REPORT.name):
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as e:
            log(f"리포트 저장 실패 {p}: {e}")


def port_open(port: int = 25565) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.5):
            return True
    except OSError:
        return False


def mc_window() -> str | None:
    sys.path.insert(0, str(HERE))
    import pack_video
    return pack_video.find_minecraft_window()


def preflight(rep: dict) -> dict:
    st = subprocess.run(["node", "selftest.js"], cwd=HERE / "bot", capture_output=True, text=True, encoding="utf-8", errors="replace")
    pf = {"selftest_ok": st.returncode == 0, "selftest_tail": st.stdout.strip().splitlines()[-1:] or st.stderr.strip().splitlines()[-1:],
          "ffmpeg": bool(shutil.which("ffmpeg")), "node": bool(shutil.which("node")), "server_25565": port_open(),
          "minecraft_window": mc_window(), "drive_ok": RENDERED.exists(), "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    pf["ready_to_record"] = all([pf["selftest_ok"], pf["ffmpeg"], pf["node"], pf["server_25565"], pf["minecraft_window"]])
    rep["preflight"] = pf
    return pf


def session(idle: float, minutes: float, audio: Path, out: Path, fade: float) -> None:
    cmd = [PY, str(HERE / "pack_video.py"), "session", "--indoor-fixed", "--idle", str(idle), "--minutes", str(minutes),
           "--audio", str(audio), "--out", str(out), "--fade", str(fade), "--window-wait", "240", "--desc-title", TITLE,
           "--bot-args", BOT_ARGS]
    log("세션: " + " ".join(cmd[2:]))
    r = subprocess.run(cmd, cwd=HERE)
    if r.returncode:
        raise RuntimeError(f"pack_video session exit {r.returncode}")


def bgm(minutes: float, out: Path, seed: int) -> Path:
    if not out.exists():
        subprocess.run([PY, str(HERE / "audio" / "make_lofi_bgm.py"), "--minutes", f"{minutes:.2f}", "--out", str(out), "--seed", str(seed), *BGM], check=True)
    return out


def cmd_preview(a, rep: dict) -> None:
    pf = preflight(rep)
    step = {"started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    rep["steps"]["preview"] = step
    save_report(rep)
    if not pf["ready_to_record"]:
        step.update(status="blocked", reason="서버(25565)·마인크래프트 창·셀프테스트 중 하나가 준비되지 않음 — preflight 참고")
        save_report(rep)
        sys.exit("녹화 준비 안 됨: " + json.dumps({k: v for k, v in pf.items() if k != "selftest_tail"}, ensure_ascii=False))
    out = OUT / "cozy_ep02_preview_30s.mp4"
    try:
        session(a.idle, 0.5, bgm(0.6, HERE / "audio" / "out" / "cozy_ep02_preview.mp3", 2020), out, 1.5)
    except Exception as e:  # noqa: BLE001
        step.update(status="failed", reason=str(e))
        save_report(rep)
        raise
    RENDERED.mkdir(parents=True, exist_ok=True)
    dst = RENDERED / out.name
    shutil.copy2(out, dst)
    step.update(status="ok", file=str(out), drive=str(dst), duration_sec=duration(out), finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
    save_report(rep)
    log(f"미리보기 완료 → {dst}")


def cmd_full(a, rep: dict) -> None:
    step = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "target_min": a.minutes, "loop_min": a.loop_min}
    rep["steps"]["full"] = step
    audio = bgm(a.minutes + 0.2, HERE / "audio" / "out" / f"{SLUG}.mp3", 2021)
    step["audio"] = str(audio)
    loop_mp4 = OUT / f"{SLUG}_loop.mp4"
    if a.loop_clip:
        subprocess.run([PY, str(HERE / "pack_video.py"), "pack", "--main", str(a.loop_clip), "--minutes", str(a.loop_min), "--audio", str(audio),
                        "--fade", "0", "--out", str(loop_mp4)], check=True)
    else:
        pf = preflight(rep)
        if not pf["ready_to_record"]:
            step.update(status="blocked", reason="녹화 준비 안 됨 (서버·마인크래프트 창) — --loop-clip 으로 기존 루프 클립을 주거나 게임을 켜세요")
            save_report(rep)
            sys.exit(step["reason"])
        session(a.loop_min * 60 + 60, a.loop_min, audio, loop_mp4, 0)
    reps = int(round(a.minutes / a.loop_min))
    final = OUT / f"{SLUG}.mp4"
    total = a.minutes * 60
    # 영상은 루프 클립을 재인코딩 없이 복사 반복, 오디오는 60분 BGM(+빗소리·장작 소리)을 AAC 로
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-stats", "-y", "-stream_loop", str(reps - 1), "-i", str(loop_mp4), "-i", str(audio),
           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", f"afade=t=in:st=0:d=3,afade=t=out:st={total - 5:.1f}:d=5",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.2f}", "-movflags", "+faststart", str(final)]
    subprocess.run(cmd, check=True)
    chap = audio.with_suffix(".chapters.txt")
    if chap.exists():
        final.with_suffix(".description.txt").write_text(f"🎵 Cozy Block Lofi — {TITLE}\n\n" + chap.read_text(encoding="utf-8") +
                                                          "\n음악·빗소리·장작 소리: 직접 합성 (저작권 걱정 없음)\n", encoding="utf-8")
    step.update(status="ok", file=str(final), duration_sec=duration(final), loop_clip=str(loop_mp4), loop_repeats=reps, finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
    save_report(rep)
    log(f"본편 완료 {final} ({step['duration_sec']}s)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight")
    p = sub.add_parser("preview")
    p.add_argument("--idle", type=float, default=75, help="고정 카메라 녹화 초 (호흡 주기 20s 의 배수 루프로 잘림)")
    f = sub.add_parser("full")
    f.add_argument("--minutes", type=float, default=60)
    f.add_argument("--loop-min", type=float, default=10, help="루프 클립 길이(분, 10~20). minutes 의 약수 권장")
    f.add_argument("--loop-clip", type=Path, default=None)
    a = ap.parse_args()
    rep = load_report()
    if a.cmd == "preflight":
        print(json.dumps(preflight(rep), ensure_ascii=False, indent=2))
        save_report(rep)
    elif a.cmd == "preview":
        cmd_preview(a, rep)
    else:
        cmd_full(a, rep)


if __name__ == "__main__":
    main()
