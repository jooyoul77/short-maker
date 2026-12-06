"""Cozy Block Lofi 3화 '천문학자의 다락방' — 동쪽 창 별자리 + 10시간 일출 엔딩 (Phase 87, 작업 지시서 #92).

  (모두 studio\\.venv\\Scripts\\python.exe 로 실행 — numpy 필요)
  python stargaze_episode.py preflight           # 서버·마인크래프트 창·도구·게임룰 점검 + 리포트 (녹화 없음)
  python stargaze_episode.py preview             # 30초 미리보기 cozy_ep03_stargaze_preview_30s.mp4 → 드라이브
  python stargaze_episode.py full                # 실내 루프 + 하늘 패스(밤·일출) 촬영 → 10시간 분리 합성
  python stargaze_episode.py full --interior-clip a.mp4 --sky-night-clip b.mp4 --sky-dawn-clip c.mp4 --window-rect 960:0:960:620   # 이미 찍은 클립으로 조립만
  python stargaze_episode.py composite-test      # 20초 분량 합성 시험(촬영 클립 필요, 마스크 위치 확인용)
  python stargaze_episode.py selftest            # 서버 없이 계획·ffmpeg 명령 검증

구조(10시간 = 실내 10분 루프 × 반복 + 창밖 하늘 1회 통과를 10시간에 늘려 합성) — 작업 지시서 #93
  실내 레이어: 하늘 시간 고정(무드 기본 밤)으로 12분→10분 심리스 루프 클립(10초 크로스페이드). 모닥불·랜턴·강아지·창틀 흔들림이 자연 속도로 반복(재인코딩은 최종 합성 1회뿐).
  하늘 레이어: 같은 고정 카메라로 하늘만 1회 통과 촬영 — 밤 14000→22000(20분) + 일출 22500→24000(5분, 1배속).
               밤 패스를 9h55m 로 늘림(setpts, 2fps 저속 시퀀스 — 프레임 간 이동이 ~0.1틱이라 블렌딩 불필요) → 일출과 10초 크로스페이드로 이음 → 같은 별자리 반복 없이 10시간 천천히 이동 + 마지막 5분 동쪽 일출.
  합성: 하늘을 창 유리 마스크(`--window-rect x:y:w:h` 또는 `--window-mask 마스크.png` 흰색=하늘)로 alphamerge → 실내 루프 위에 overlay (ffmpeg 1회, NVENC).
  오디오: make_lofi_bgm.py --preset stargaze_piano (피아노·오르골 + 낮은 장작 + 밤공기, 빗소리 없음).
화면 클린: 서버 게임룰 send_command_feedback/command_block_output/advance_time=false + /weather clear (bot/lib/mood.js stargaze_attic).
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
REPORT_NAME = "cozy_ep03_report.json"
SLUG = "ep03_stargaze_attic_10h"
TITLE = "3화 — 천문학자의 다락방, 동쪽 창 너머 별자리가 흐르는 밤 (10시간 · 일출 엔딩)"
PRESET = "stargaze_piano"
BLUEPRINT = "blueprints/cozy_stargaze_attic.json"
MOOD = "stargaze_attic"
BOT_BASE = f"--blueprint {BLUEPRINT} --mood {MOOD} --viewer DaniClover10 --wait-for-viewer"

NIGHT_FROM, NIGHT_TO = 14000, 22000
DAWN_FROM, DAWN_TO = 22500, 24000
TOTAL_MIN = 600.0          # 10시간
DAWN_MIN = 5.0             # 엔딩
LOOP_MIN = 10.0            # 실내 루프 클립(10분)
SKY_NIGHT_MIN = 20.0       # 하늘 밤 패스 촬영 길이(14000→22000, 1회)
WINDOW_RECT = "960:0:960:620"  # 기본 창 유리 영역 x:y:w:h (1920x1080 기준, 실촬영 후 --window-rect 로 보정)
SKY_FPS = 2               # 늘린 하늘 시퀀스 프레임레이트
XFADE_SEC = 10.0           # 루프 이음매 크로스페이드
PREVIEW_RATE = 12.0        # 미리보기는 별이 눈에 보이게 가속 (초당 틱) — 본편은 night_rate()
REQUIRED_GAMERULES = ["send_command_feedback false", "command_block_output false", "advance_time false"]


def log(m: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [stargaze] {m}", flush=True)


# ---------------------------------------------------------------- 계획 (순수 함수 — selftest 대상)
def night_minutes(total_min: float = TOTAL_MIN, dawn_min: float = DAWN_MIN) -> float:
    return total_min - dawn_min


def night_rate(total_min: float = TOTAL_MIN, dawn_min: float = DAWN_MIN) -> float:
    """밤 구간 14000→22000 을 본편 길이에 걸쳐 흘리는 초당 틱 (10시간 → 0.224)"""
    return (NIGHT_TO - NIGHT_FROM) / (night_minutes(total_min, dawn_min) * 60)


def dawn_rate(dawn_min: float = DAWN_MIN) -> float:
    return (DAWN_TO - DAWN_FROM) / (dawn_min * 60)


def loop_repeats(total_min: float = TOTAL_MIN, dawn_min: float = DAWN_MIN, loop_min: float = LOOP_MIN) -> tuple[int, float]:
    """(루프 반복 횟수, 마지막 반복을 자르는 초). 밤 구간 = 루프 n 번 + 자투리"""
    night = night_minutes(total_min, dawn_min) * 60
    return int(night // (loop_min * 60)) + 1, night


def bot_args(rate: float, t_from: int, t_to: int) -> str:
    return f"{BOT_BASE} --sky-rate {rate:g} --sky-from {t_from} --sky-to {t_to}"


def gamerule_cmds() -> list[str]:
    return ["/gamerule send_command_feedback false", "/gamerule command_block_output false", "/gamerule advance_time false", "/weather clear 1000000"]


def seamless_loop_cmd(src: Path, dst: Path, loop_sec: float, xfade: float, nvenc: bool) -> list[str]:
    """src = loop_sec + xfade 초 촬영본. 앞 xfade 초를 '촬영본 loop_sec 이후 이어지는 꼬리'와 섞어 끝→처음이 끊김 없이 이어지는 loop_sec 클립.
    out[t<x] = mix(src[loop+t] → src[t]) (알파 t/x),  out[x≤t<loop] = src[t]."""
    q = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "16"] if nvenc else ["-c:v", "libx264", "-preset", "medium", "-crf", "16"]
    fc = (f"[0:v]trim=start={loop_sec:.3f}:duration={xfade:.3f},setpts=PTS-STARTPTS[tail];"
          f"[0:v]trim=start=0:duration={loop_sec:.3f},setpts=PTS-STARTPTS,split[a][b];"
          f"[a]trim=start=0:duration={xfade:.3f},setpts=PTS-STARTPTS[head];"
          f"[b]trim=start={xfade:.3f},setpts=PTS-STARTPTS[rest];"
          f"[tail][head]xfade=transition=fade:duration={xfade:.3f}:offset=0[mixed];"
          f"[mixed][rest]concat=n=2:v=1:a=0,format=yuv420p[v]")
    return ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-i", str(src), "-filter_complex", fc, "-map", "[v]", "-an", *q, str(dst)]


def sky_rate_for(minutes: float, t_from: int = NIGHT_FROM, t_to: int = NIGHT_TO) -> float:
    return (t_to - t_from) / (minutes * 60)


def sky_layer_cmd(night: Path, dawn: Path, night_pass_sec: float, night_target_sec: float, dawn_sec: float, xfade: float, dst: Path, nvenc: bool) -> list[str]:
    """하늘 패스(밤 night_pass_sec 초 촬영)를 night_target_sec+xfade 초로 늘리고(setpts, SKY_FPS) 일출 클립과 xfade 로 이음 → 길이 night_target+dawn.
    프레임 드롭 방식이라 인코딩 부담이 작고, 늘린 시퀀스는 SKY_FPS 로 저속 저장."""
    f = (night_target_sec + xfade) / night_pass_sec
    q = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "18"] if nvenc else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
    fc = (f"[0:v]setpts={f:.6f}*PTS,fps={SKY_FPS},format=yuv420p[n];"
          f"[1:v]trim=duration={dawn_sec:.3f},setpts=PTS-STARTPTS,fps={SKY_FPS},format=yuv420p[d];"
          f"[n][d]xfade=transition=fade:duration={xfade:.3f}:offset={night_target_sec:.3f},format=yuv420p[v]")
    return ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-i", str(night), "-i", str(dawn), "-filter_complex", fc, "-map", "[v]", "-an", *q, str(dst)]


def mask_filter(rect: str | None, mask_png: Path | None, size: str = "1920x1080") -> tuple[list[str], str]:
    """(추가 입력 인자, 마스크 필터 체인 → [m]). 마스크 PNG(흰=하늘)가 있으면 입력 2번, 없으면 사각형 rect 로 생성."""
    if mask_png:
        return ["-loop", "1", "-i", str(mask_png)], "[2:v]scale=1920:1080,format=gray[m]"
    x, y, w, h = (int(v) for v in (rect or WINDOW_RECT).split(":"))
    return [], f"color=c=black:s={size}:r={SKY_FPS},drawbox=x={x}:y={y}:w={w}:h={h}:color=white:t=fill,format=gray[m]"


def composite_cmd(interior: Path, sky: Path, audio: Path, total_sec: float, final: Path, nvenc: bool, rect: str | None = None, mask_png: Path | None = None) -> list[str]:
    """실내 루프(-stream_loop -1) 위에 마스크된 하늘 overlay → 최종 10시간. 영상 재인코딩은 이 1회뿐."""
    extra, mchain = mask_filter(rect, mask_png)
    q = ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "21", "-b:v", "0"] if nvenc else ["-c:v", "libx264", "-preset", "medium", "-crf", "21"]
    fc = (f"{mchain};[1:v]scale=1920:1080,format=rgba[s0];[s0][m]alphamerge[sky];"
          f"[0:v][sky]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]")
    return ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-stats", "-y", "-stream_loop", "-1", "-i", str(interior), "-i", str(sky), *extra, "-i", str(audio),
            "-filter_complex", fc, "-map", "[v]", "-map", f"{3 if mask_png else 2}:a:0", *q, "-r", "30", "-af", f"afade=t=in:st=0:d=4,afade=t=out:st={total_sec - 8:.1f}:d=8",
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-t", f"{total_sec:.2f}", "-movflags", "+faststart", str(final)]


# ---------------------------------------------------------------- 공통
def duration(p: Path) -> float | None:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 2)
    except ValueError:
        return None


def load_report() -> dict:
    for p in (RENDERED / REPORT_NAME, OUT / REPORT_NAME):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {"episode": "cozy_ep03", "slug": SLUG, "title": TITLE, "mood": MOOD, "blueprint": BLUEPRINT,
            "composition": ["동쪽(+X) 큰 창 + 동향 계단식 천창, 카메라는 서쪽에서 올려다봄 → 하늘·별자리 화면 절반 이상",
                            "창밖 먼 지평선: 낮은 능선 실루엣 + 작은 등불 3개", "벽난로(모닥불)·랜턴·책장·카펫·앉은 늑대"],
            "plan": {"night_time": [NIGHT_FROM, NIGHT_TO], "dawn_time": [DAWN_FROM, DAWN_TO], "night_rate_tick_per_sec": round(night_rate(), 4),
                     "dawn_rate_tick_per_sec": dawn_rate(), "interior_loop_min": LOOP_MIN, "sky_night_pass_min": SKY_NIGHT_MIN, "window_rect": WINDOW_RECT, "composite": "interior loop + stretched sky overlay (alphamerge mask)", "xfade_sec": XFADE_SEC, "dawn_min": DAWN_MIN, "total_min": TOTAL_MIN,
                     "gamerules": gamerule_cmds(), "audio_preset": PRESET},
            "steps": {}}


def save_report(rep: dict) -> None:
    rep["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    for p in (RENDERED / REPORT_NAME, OUT / REPORT_NAME):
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
    st = subprocess.run(["node", "selftest.js"], cwd=HERE / "bot", capture_output=True, text=True, encoding="utf-8", errors="replace",
                        env={**__import__("os").environ, "PYTHON": PY})
    pf = {"selftest_ok": st.returncode == 0, "selftest_tail": (st.stdout.strip().splitlines() or st.stderr.strip().splitlines())[-1:],
          "ffmpeg": bool(shutil.which("ffmpeg")), "node": bool(shutil.which("node")), "server_25565": port_open(),
          "minecraft_window": mc_window(), "drive_ok": RENDERED.exists(), "gamerules_applied_by_bot": gamerule_cmds(),
          "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    pf["ready_to_record"] = all([pf["selftest_ok"], pf["ffmpeg"], pf["node"], pf["server_25565"], pf["minecraft_window"]])
    rep["preflight"] = pf
    return pf


def bgm(minutes: float, out: Path, seed: int) -> Path:
    if not out.exists():
        subprocess.run([PY, str(HERE / "audio" / "make_lofi_bgm.py"), "--minutes", f"{minutes:.2f}", "--out", str(out), "--seed", str(seed), "--preset", PRESET], check=True)
    return out


def record(seconds: float, args: str, audio: Path, out: Path, fade: float, pack_minutes: float | None = None) -> None:
    """pack_video.py session --indoor-fixed 로 건축(녹화 제외) → 카메라 고정 후 seconds 초 녹화 → 호흡 주기 배수 루프 클립 → out"""
    cmd = [PY, str(HERE / "pack_video.py"), "session", "--indoor-fixed", "--idle", str(seconds), "--audio", str(audio),
           "--out", str(out), "--fade", str(fade), "--window-wait", "240", "--desc-title", TITLE, "--bot-args", args]
    if pack_minutes:  # 없으면 루프 클립 원래 길이 그대로 (본편용 원본은 반복·페이드 없이)
        cmd[6:6] = ["--minutes", f"{pack_minutes:.3f}"]
    log("세션: " + " ".join(cmd[2:]))
    r = subprocess.run(cmd, cwd=HERE)
    if r.returncode:
        raise RuntimeError(f"pack_video session exit {r.returncode}")


def need_ready(rep: dict, step: dict, force: bool = False) -> None:
    pf = preflight(rep)
    if not pf["ready_to_record"]:
        step.update(status="blocked", reason="서버(25565)·마인크래프트 창·셀프테스트 중 하나가 준비되지 않음 — preflight 참고")
        save_report(rep)
        sys.exit("녹화 준비 안 됨: " + json.dumps({k: v for k, v in pf.items() if k not in ("selftest_tail", "gamerules_applied_by_bot")}, ensure_ascii=False))


# ---------------------------------------------------------------- 명령
def cmd_preview(a, rep: dict) -> None:
    step = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "preview_rate_tick_per_sec": a.rate, "note": "미리보기는 별이 보이도록 가속(본편은 0.224틱/초)"}
    rep["steps"]["preview"] = step
    save_report(rep)
    need_ready(rep, step)
    out = OUT / "cozy_ep03_stargaze_preview_30s.mp4"
    try:
        record(a.idle, bot_args(a.rate, NIGHT_FROM, NIGHT_TO), bgm(0.6, HERE / "audio" / "out" / "cozy_ep03_preview.mp3", 3030), out, 1.5, pack_minutes=0.5)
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


def has_nvenc() -> bool:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True)
    return r.returncode == 0


def cmd_full(a, rep: dict) -> None:
    step = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "total_min": a.minutes, "dawn_min": a.dawn_min, "mode": "interior_loop + sky_layer composite (#93)",
            "window_rect": a.window_rect, "window_mask": str(a.window_mask) if a.window_mask else None}
    rep["steps"]["full"] = step
    total = a.minutes * 60
    nv = has_nvenc()
    audio = bgm(a.minutes + 0.2, HERE / "audio" / "out" / f"{SLUG}.mp3", 3031)
    step["audio"] = str(audio)
    loop_sec, xf = a.loop_min * 60, XFADE_SEC
    night_target = night_minutes(a.minutes, a.dawn_min) * 60
    # 1) 실내 레이어: 하늘 시간 고정, 10분 심리스 루프
    if a.interior_clip:
        raw_in = a.interior_clip
    else:
        need_ready(rep, step)
        raw_in = OUT / f"{SLUG}_interior_raw.mp4"
        record(loop_sec + xf + 60, BOT_BASE, audio, raw_in, 0)  # --sky-rate 없음 → 시간 고정
    interior = OUT / f"{SLUG}_interior_loop.mp4"
    subprocess.run(seamless_loop_cmd(raw_in, interior, loop_sec, xf, nv), check=True)
    # 2) 하늘 레이어: 밤 패스 1회(20분) + 일출 패스(5분)
    if a.sky_night_clip:
        sky_n = a.sky_night_clip
    else:
        need_ready(rep, step)
        sky_n = OUT / f"{SLUG}_sky_night_raw.mp4"
        record(a.sky_night_min * 60, bot_args(sky_rate_for(a.sky_night_min), NIGHT_FROM, NIGHT_TO), audio, sky_n, 0)
    if a.sky_dawn_clip:
        sky_d = a.sky_dawn_clip
    else:
        need_ready(rep, step)
        sky_d = OUT / f"{SLUG}_sky_dawn_raw.mp4"
        record(a.dawn_min * 60, bot_args(dawn_rate(a.dawn_min), DAWN_FROM, DAWN_TO), audio, sky_d, 0)
    sky = OUT / f"{SLUG}_sky_layer.mp4"
    night_pass = duration(Path(sky_n)) or a.sky_night_min * 60
    subprocess.run(sky_layer_cmd(Path(sky_n), Path(sky_d), night_pass, night_target, a.dawn_min * 60, xf, sky, nv), check=True)
    # 3) 합성
    final = OUT / f"{SLUG}.mp4"
    subprocess.run(composite_cmd(interior, sky, audio, total, final, nv, a.window_rect, a.window_mask), check=True)
    step.update(status="ok", file=str(final), duration_sec=duration(final), interior_loop=str(interior), sky_layer=str(sky), finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
    save_report(rep)
    log(f"본편 완료 {final} ({step['duration_sec']}s)")


def cmd_composite_test(a, rep: dict) -> None:
    """촬영 클립으로 20초 합성만 — 창 마스크 위치 확인용"""
    out = OUT / "cozy_ep03_composite_test_20s.mp4"
    cmd = composite_cmd(a.interior_clip, a.sky_night_clip, bgm(0.5, HERE / "audio" / "out" / "cozy_ep03_preview.mp3", 3030), 20, out, has_nvenc(), a.window_rect, a.window_mask)
    subprocess.run(cmd, check=True)
    rep["steps"]["composite_test"] = {"status": "ok", "file": str(out), "window_rect": a.window_rect}
    log(f"합성 시험 → {out}")


def cmd_selftest(rep: dict) -> None:
    ok = []

    def check(name: str, cond: bool) -> None:
        if not cond:
            sys.exit(f"selftest FAIL: {name}")
        ok.append(name)
        print(f"  ✓ {name}")

    check("밤 속도 = 8000틱/9h55m ≈ 0.224", abs(night_rate() - 0.224) < 0.001)
    check("일출 속도 = 1500틱/5분 = 5", abs(dawn_rate() - 5.0) < 1e-9)
    reps, night_sec = loop_repeats()
    check("밤 9시간 55분 = 35700초", night_sec == 35700)
    check("루프 × 반복이 밤 구간을 덮음", reps * LOOP_MIN * 60 >= night_sec > (reps - 1) * LOOP_MIN * 60)
    check("밤+일출 = 10시간", abs(night_sec + DAWN_MIN * 60 - TOTAL_MIN * 60) < 1e-6)
    check("봇 인자에 sky-rate/from/to 와 stargaze 무드·청사진", all(t in bot_args(0.224, 14000, 22000) for t in ("--sky-rate 0.224", "--sky-from 14000", "--sky-to 22000", MOOD, "cozy_stargaze_attic")))
    check("필수 게임룰 3개 + 맑은 날씨", all(any(r in c for c in gamerule_cmds()) for r in REQUIRED_GAMERULES) and "/weather clear 1000000" in gamerule_cmds())
    cmd = seamless_loop_cmd(Path("a.mp4"), Path("b.mp4"), 720, 10, False)
    check("루프 크로스페이드 필터(xfade+concat) 구성", "xfade" in cmd[cmd.index("-filter_complex") + 1] and "trim=start=720.000:duration=10.000" in cmd[cmd.index("-filter_complex") + 1])
    sk = sky_layer_cmd(Path("n.mp4"), Path("d.mp4"), 1200, 35700, 300, 10, Path("s.mp4"), False)
    fcs = sk[sk.index("-filter_complex") + 1]
    check("하늘 레이어: 1200초 패스를 35710초로 늘림(×29.758) + xfade offset 35700", "setpts=29.758333*PTS" in fcs and "offset=35700.000" in fcs)
    check("밤 하늘 패스 속도 = 8000틱/20분 ≈ 6.667", abs(sky_rate_for(20) - 6.6667) < 0.001)
    c2 = composite_cmd(Path("i.mp4"), Path("s.mp4"), Path("x.mp3"), 36000, Path("f.mp4"), False, "100:50:800:500")
    fcc = c2[c2.index("-filter_complex") + 1]
    check("합성: 실내 -stream_loop -1 + alphamerge 마스크 overlay + 10시간 -t", "-stream_loop" in c2 and "alphamerge" in fcc and "overlay" in fcc and "drawbox=x=100:y=50:w=800:h=500" in fcc and "36000.00" in c2)
    c3 = composite_cmd(Path("i.mp4"), Path("s.mp4"), Path("x.mp3"), 36000, Path("f.mp4"), False, None, Path("m.png"))
    check("PNG 마스크 지정 시 오디오 입력 3번", "3:a:0" in c3 and "m.png" in c3)
    mood = (HERE / "bot" / "lib" / "mood.js").read_text(encoding="utf-8")
    check("무드 stargaze_attic 등록", "stargaze_attic" in mood and "send_command_feedback" in mood)
    bp = json.loads((HERE / "bot" / BLUEPRINT).read_text(encoding="utf-8"))
    check("청사진 카메라가 동쪽(+X)을 향함 (target.x > pos.x)", bp["camera"]["indoor_fixed"]["target"][0] > bp["camera"]["indoor_fixed"]["pos"][0] + 5)
    check("청사진 horizon(능선·등불 3) 정의", bp["horizon"]["lights"] == 3 and bp["horizon"]["x0"] >= 40)
    r = subprocess.run([PY, str(HERE / "audio" / "make_lofi_bgm.py"), "--print-preset", PRESET], capture_output=True, text=True)
    p = json.loads(r.stdout)
    check("BGM 프리셋 stargaze_piano: 빗소리 0·장작·밤공기·드럼 없음", p["rain"] == 0 and p["fire"] > 0 and p["night"] > 0 and p["no_drums"])
    rep["selftest"] = {"ok": True, "checks": ok, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    print(f"stargaze selftest OK ({len(ok)}개)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight")
    sub.add_parser("selftest")
    p = sub.add_parser("preview")
    p.add_argument("--idle", type=float, default=75, help="고정 카메라 녹화 초 (호흡 주기 20s 배수 루프로 잘려 30초 안팎)")
    p.add_argument("--rate", type=float, default=PREVIEW_RATE, help="미리보기 별 이동 속도(초당 틱, 가속)")
    f = sub.add_parser("full")
    f.add_argument("--minutes", type=float, default=TOTAL_MIN)
    f.add_argument("--dawn-min", type=float, default=DAWN_MIN)
    f.add_argument("--loop-min", type=float, default=LOOP_MIN)
    f.add_argument("--sky-night-min", type=float, default=SKY_NIGHT_MIN)
    for q in (f, sub.add_parser("composite-test")):
        q.add_argument("--interior-clip", type=Path, default=None, help="이미 촬영한 실내 원본(하늘 고정, loop_min+10초 이상)")
        q.add_argument("--sky-night-clip", type=Path, default=None, help="이미 촬영한 하늘 밤 패스 원본")
        q.add_argument("--window-rect", default=WINDOW_RECT, help="창 유리 영역 x:y:w:h (1920x1080)")
        q.add_argument("--window-mask", type=Path, default=None, help="창 마스크 PNG(흰=하늘). 지정 시 rect 무시")
    f.add_argument("--sky-dawn-clip", type=Path, default=None, help="이미 촬영한 일출 5분 클립")
    a = ap.parse_args()
    rep = load_report()
    if a.cmd == "preflight":
        print(json.dumps(preflight(rep), ensure_ascii=False, indent=2))
    elif a.cmd == "selftest":
        cmd_selftest(rep)
    elif a.cmd == "preview":
        cmd_preview(a, rep)
    elif a.cmd == "composite-test":
        cmd_composite_test(a, rep)
    else:
        cmd_full(a, rep)
    save_report(rep)


if __name__ == "__main__":
    main()
