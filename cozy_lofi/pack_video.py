"""Cozy Block Lofi — 마인크래프트 녹화 + 로파이 합성 → 1920x1080 60fps MP4.

두 단계 (각각 따로 실행 가능)
  1) record : FFmpeg gdigrab 으로 마인크래프트 창(또는 전체 화면)을 녹화
       python pack_video.py record                       # 'Minecraft' 창 자동 탐지, q 또는 Ctrl+C 로 종료
       python pack_video.py record --seconds 600 --window desktop
  2) pack   : 영상(들) + 로파이 → 최종 MP4
       python pack_video.py pack --intro recordings/build.mkv --intro-speed 6 \
                                 --main recordings/idle.mkv --minutes 30
       python pack_video.py pack --main obs_output.mp4 --audio audio/out/cozy_lofi_30min_seed7.mp3
     - intro : 건축 타임랩스 (배속 적용)
     - main  : 완성된 집을 비추는 잔잔한 장면 → 목표 길이까지 끊김 없이 반복
     - 오디오를 안 주면 make_lofi_bgm.py 로 길이에 맞춰 새로 생성
     - --game-audio 0.25 : 원본 게임 소리(모닥불·빗소리)를 로파이 아래에 살짝 섞기 (OBS 녹화처럼 소리가 있을 때)
"""
from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REC_DIR = HERE / "recordings"
OUT_DIR = HERE / "output"
W, H, FPS = 1920, 1080, 60


def ff(name: str = "ffmpeg") -> str:
    exe = shutil.which(name)
    if not exe:
        sys.exit(f"{name} 가 PATH 에 없습니다")
    return exe


def probe(path: Path) -> dict:
    r = subprocess.run([ff("ffprobe"), "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    return {"duration": float(d["format"]["duration"]),
            "has_audio": any(s["codec_type"] == "audio" for s in d["streams"]),
            "video": next((s for s in d["streams"] if s["codec_type"] == "video"), None)}


def has_nvenc() -> bool:
    r = subprocess.run([ff(), "-hide_banner", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.1", "-c:v", "h264_nvenc",
                        "-f", "null", "-"], capture_output=True, text=True)
    return r.returncode == 0


def video_codec(quality: int) -> list[str]:
    if has_nvenc():
        return ["-c:v", "h264_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr", "-cq", str(quality), "-b:v", "0",
                "-profile:v", "high", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "medium", "-crf", str(quality - 2), "-pix_fmt", "yuv420p"]


def find_minecraft_window() -> str | None:
    # 브라우저 탭 제목("Minecraft ... - Chrome")을 게임 창으로 오인하지 않게 브라우저 프로세스 제외
    ps = ("Get-Process | Where-Object { $_.MainWindowTitle -like 'Minecraft*' -and $_.MainWindowTitle -notlike '*Launcher*' -and "
          "$_.ProcessName -notin @('chrome','msedge','firefox','brave','opera','whale') } | "
          "Select-Object -First 1 -ExpandProperty MainWindowTitle")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="replace")
    t = r.stdout.strip()
    return t or None


# ---------------------------------------------------------------- record
def record_cmd(window: str, out: Path, seconds: float | None = None) -> list[str]:
    if window == "auto":
        title = find_minecraft_window()
        if not title:
            sys.exit("Minecraft 창을 찾지 못했습니다. 게임을 켜거나 --window desktop 으로 전체 화면을 녹화하세요.")
        src = ["-i", f"title={title}"]
        print(f"[record] 창: {title}")
    elif window == "desktop":
        src = ["-i", "desktop"]
        print("[record] 전체 화면")
    else:
        src = ["-i", f"title={window}"]
    cmd = [ff(), "-hide_banner", "-loglevel", "warning", "-stats", "-y",
           "-f", "gdigrab", "-framerate", str(FPS), "-draw_mouse", "0", *src]
    if seconds:
        cmd += ["-t", str(seconds)]
    # 녹화 중엔 가볍게(빠른 프리셋) → pack 단계에서 고품질 재인코딩. mkv 는 중간에 끊겨도 살아남음
    cmd += ["-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=yuv420p"]
    if has_nvenc():
        cmd += ["-c:v", "h264_nvenc", "-preset", "p3", "-rc", "constqp", "-qp", "16"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "16"]
    return cmd + [str(out)]


def cmd_record(a) -> None:
    REC_DIR.mkdir(exist_ok=True)
    out = a.out or REC_DIR / f"raw_{time.strftime('%Y%m%d_%H%M%S')}.mkv"
    cmd = record_cmd(a.window, out, a.seconds)
    print("[record] 시작 — 멈추려면 이 창에서 q (또는 Ctrl+C)")
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        pass
    print(f"[record] 저장: {out}")


def cut(src: Path, dst: Path, start: float, end: float | None) -> Path:
    cmd = [ff(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", str(src)]
    if end is not None:
        cmd += ["-t", f"{end - start:.3f}"]
    q = ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "constqp", "-qp", "16"] if has_nvenc() else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16"]
    subprocess.run(cmd + q + ["-an", str(dst)], check=True)
    return dst


# ---------------------------------------------------------------- session: 실내 고정 (Phase 85)
def session_indoor(a) -> None:
    """실내 고정 앵글: 봇이 방을 다 지은 뒤(건축 장면은 녹화 안 함) 카메라가 고정되면 그때부터 녹화.
    카메라는 breath-period 초 주기로 아주 미세하게 숨 쉬고, 녹화본은 그 주기의 정수배로 잘라 이음매 없는 루프 클립으로 쓴다."""
    REC_DIR.mkdir(exist_ok=True)
    deadline = time.time() + a.window_wait * 60
    while a.window == "auto" and not find_minecraft_window():
        if time.time() > deadline:
            sys.exit(f"Minecraft 창을 {a.window_wait:g}분 동안 찾지 못했습니다 (게임을 켜고 127.0.0.1:25565 접속)")
        print("[session] Minecraft 창 대기 중…", flush=True)
        time.sleep(5)
    node = shutil.which("node") or sys.exit("node 가 PATH 에 없습니다")
    extra = [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'" else t for t in shlex.split(a.bot_args, posix=False)]
    P = a.breath_period
    bot_cmd = [node, "build_bot.js", "--delay", str(a.delay), *(["--clear"] if not a.no_clear else []), "--shot-mode", "indoor_fixed",
               "--breath-period", str(P), "--drift-seconds", str(int(a.idle + 90)), *extra]
    marker = HERE / "logs" / "camera_ready.json"
    marker.unlink(missing_ok=True)
    print("[session] 봇 실행(건축 먼저, 녹화는 카메라 고정 후):", " ".join(bot_cmd[1:]))
    bot = subprocess.Popen(bot_cmd, cwd=HERE / "bot")
    try:
        while not marker.exists():
            if bot.poll() is not None:
                sys.exit(f"봇이 카메라 고정 전에 종료됨 (code {bot.returncode})")
            if time.time() > deadline + 3600:
                sys.exit("카메라 고정 신호(logs/camera_ready.json) 대기 시간 초과")
            time.sleep(1)
        ready = json.loads(marker.read_text(encoding="utf-8"))
        stamp = time.strftime("%Y%m%d_%H%M%S")
        raw = REC_DIR / f"indoor_{stamp}.mkv"
        rec = subprocess.Popen(record_cmd(a.window, raw), stdin=subprocess.PIPE)
        t_rec = time.time()
        print(f"[session] 실내 고정 녹화 {a.idle:.0f}s (호흡 주기 {P}s)", flush=True)
        time.sleep(a.idle)
        try:
            rec.stdin.write(b"q")
            rec.stdin.flush()
            rec.wait(timeout=30)
        except Exception:
            rec.kill()
    finally:
        if bot.poll() is None:
            bot.terminate()
    # 호흡 위상이 처음과 같아지는 지점(마커 + k*P)에서 P 의 정수배만큼 자른다 (ffmpeg 시작 지연 ~1s 감안해 2초 여유)
    lag = t_rec - ready["t"] / 1000 + 2.0
    start = (-(-lag // P)) * P - (t_rec - ready["t"] / 1000)
    n = int((a.idle - start - 1) // P)
    if n < 1:
        sys.exit(f"녹화 {a.idle}s 가 호흡 주기 {P}s 보다 짧아 루프 클립을 못 만듭니다")
    loop = cut(raw, REC_DIR / f"indoor_{stamp}_loop.mkv", start, start + n * P)
    print(f"[session] 루프 클립 {loop.name} = {n * P}s ({n}주기)")
    a.intro, a.main = None, loop
    cmd_pack(a)


# ---------------------------------------------------------------- session (원클릭)
def cmd_session(a) -> None:
    """녹화 시작 → 봇 건축 → 완성 후 idle 초 더 녹화 → 건축/완성 구간 분리 → 로파이 합성."""
    if a.indoor_fixed:
        return session_indoor(a)
    REC_DIR.mkdir(exist_ok=True)
    # 창이 포커스를 잃으면 게임이 'Game Menu' 일시정지 화면을 띄워 그 화면이 그대로 녹화된다 → 미리 막는다
    opts = Path.home() / "AppData" / "Roaming" / ".minecraft" / "options.txt"
    if opts.exists() and "pauseOnLostFocus:true" in opts.read_text(encoding="utf-8", errors="replace"):
        msg = ("[session] Minecraft 옵션 pauseOnLostFocus:true — 녹화 중 일시정지 메뉴가 찍힙니다. "
               "게임에서 F3+P 로 끄거나 options.txt 를 false 로 바꾸세요 (--allow-pause 로 무시)")
        if not a.allow_pause:
            sys.exit(msg)
        print(msg)
    deadline =time.time() + a.window_wait * 60
    while a.window == "auto" and not find_minecraft_window():
        if time.time() > deadline:
            sys.exit(f"Minecraft 창을 {a.window_wait:g}분 동안 찾지 못했습니다 (게임을 켜고 127.0.0.1:25565 접속)")
        print("[session] Minecraft 창 대기 중…", flush=True)
        time.sleep(5)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    raw = REC_DIR / f"session_{stamp}.mkv"
    rec = subprocess.Popen(record_cmd(a.window, raw), stdin=subprocess.PIPE)
    t0 = time.time()
    time.sleep(3)
    node = shutil.which("node") or sys.exit("node 가 PATH 에 없습니다")
    # posix=False 는 따옴표를 남기므로 "..." 로 묶인 값(--design "숲속 카페")의 따옴표를 벗긴다
    extra = [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'" else t for t in shlex.split(a.bot_args, posix=False)]
    bot_cmd = [node, "build_bot.js", "--delay", str(a.delay), *(["--clear"] if not a.no_clear else []), *extra]
    print("[session] 봇 실행:", " ".join(bot_cmd[1:]))
    t_start = time.time() - t0
    marker = HERE / "logs" / "build_start.json"
    marker.unlink(missing_ok=True)
    code = subprocess.run(bot_cmd, cwd=HERE / "bot").returncode
    t_build = time.time() - t0
    # 봇이 남긴 '건축 시작' 시각으로 타임랩스 시작점 보정 → 녹화자 대기·카메라 이동 장면이 영상에 안 들어감
    try:
        t_start = max(t_start, json.loads(marker.read_text(encoding="utf-8"))["t"] / 1000 - t0)
    except (OSError, ValueError, KeyError):
        pass
    print(f"[session] 건축 종료(code {code}) {t_build:.0f}s — 완성 장면 {a.idle}s 더 녹화")
    time.sleep(a.idle)
    try:
        rec.stdin.write(b"q")
        rec.stdin.flush()
        rec.wait(timeout=30)
    except Exception:
        rec.kill()
    intro = cut(raw, REC_DIR / f"session_{stamp}_build.mkv", max(0.0, t_start - 1), t_build)
    main = cut(raw, REC_DIR / f"session_{stamp}_idle.mkv", t_build + 2, None)  # 봇 퇴장 2초 제외
    print(f"[session] 분리: {intro.name} / {main.name}")
    a.intro, a.main = intro, main
    cmd_pack(a)


# ---------------------------------------------------------------- pack
def make_audio(minutes: float, seed: int | None, extra: list[str]) -> Path:
    py = sys.executable
    out = HERE / "audio" / "out" / f"pack_{int(time.time())}.mp3"
    cmd = [py, str(HERE / "audio" / "make_lofi_bgm.py"), "--minutes", f"{minutes:.2f}", "--out", str(out), *extra]
    if seed is not None:
        cmd += ["--seed", str(seed)]
    print("[pack] 로파이 생성:", " ".join(cmd[1:]))
    subprocess.run(cmd, check=True)
    return out


def cmd_pack(a) -> None:
    OUT_DIR.mkdir(exist_ok=True)
    if not a.main and not a.intro:
        sys.exit("--main 또는 --intro 영상이 필요합니다")
    intro = probe(a.intro) if a.intro else None
    main = probe(a.main) if a.main else None
    intro_dur = intro["duration"] / a.intro_speed if intro else 0.0
    if a.minutes:
        total = a.minutes * 60
    else:
        total = intro_dur + (main["duration"] if main else 0)
    if not main and total > intro_dur + 0.05:
        total = intro_dur
    print(f"[pack] 길이 {total / 60:.2f}분 (인트로 {intro_dur:.1f}s ×{a.intro_speed} 배속" + (", 메인 반복" if main else "") + ")")

    audio = Path(a.audio) if a.audio else make_audio(total / 60 + 0.1, a.seed, a.lofi_args or [])
    aud = probe(audio)

    inputs: list[str] = []
    fc: list[str] = []
    vlabels: list[str] = []
    norm = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,format=yuv420p")
    idx = 0
    game_audio = []
    if intro:
        inputs += ["-i", str(a.intro)]
        fc.append(f"[{idx}:v]setpts=PTS/{a.intro_speed},{norm},trim=duration={intro_dur:.3f},setpts=PTS-STARTPTS[vi]")
        vlabels.append("[vi]")
        idx += 1
    if main:
        main_len = total - intro_dur
        inputs += ["-stream_loop", "-1", "-i", str(a.main)]
        fc.append(f"[{idx}:v]{norm},trim=duration={main_len:.3f},setpts=PTS-STARTPTS[vm]")
        vlabels.append("[vm]")
        if a.game_audio > 0 and main["has_audio"]:
            fc.append(f"[{idx}:a]atrim=duration={main_len:.3f},asetpts=PTS-STARTPTS,adelay={int(intro_dur * 1000)}:all=1,"
                      f"volume={a.game_audio}[ga]")
            game_audio.append("[ga]")
        idx += 1
    if len(vlabels) > 1:
        fc.append(f"{''.join(vlabels)}concat=n={len(vlabels)}:v=1:a=0[vcat]")
        vsrc = "[vcat]"
    else:
        vsrc = vlabels[0]
    fade_out = max(0.0, total - a.fade)
    if a.fade > 0:
        fc.append(f"{vsrc}fade=t=in:st=0:d=1.5,fade=t=out:st={fade_out:.3f}:d={a.fade}[vout]")
    else:  # --fade 0: 루프 소재(반복해서 이어 붙일 클립)는 페이드 없이
        fc.append(f"{vsrc}null[vout]")

    loop_audio = aud["duration"] < total
    inputs += (["-stream_loop", "-1"] if loop_audio else []) + ["-i", str(audio)]
    fc.append(f"[{idx}:a]atrim=duration={total:.3f},asetpts=PTS-STARTPTS,volume={a.music_volume}[lofi]")
    if game_audio:
        fc.append(f"[lofi]{''.join(game_audio)}amix=inputs=2:duration=first:normalize=0[mix]")
        alab = "[mix]"
    else:
        alab = "[lofi]"
    fc.append(f"{alab}afade=t=in:st=0:d=2,afade=t=out:st={fade_out:.3f}:d={a.fade}[aout]" if a.fade > 0 else f"{alab}anull[aout]")

    out = Path(a.out) if a.out else OUT_DIR / f"cozy_lofi_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    cmd = [ff(), "-hide_banner", "-loglevel", "warning", "-stats", "-y", *inputs,
           "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
           *video_codec(a.quality), "-r", str(FPS), "-g", str(FPS * 2),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)]
    t0 = time.time()
    subprocess.run(cmd, check=True)
    p = probe(out)
    v = p["video"]
    print(f"[pack] 완료 {out}  {v['width']}x{v['height']} @ {v['r_frame_rate']}  {p['duration'] / 60:.2f}분  ({time.time() - t0:.0f}s)")

    chapters = Path(str(audio).replace(".mp3", ".chapters.txt"))
    if chapters.exists():
        desc = out.with_suffix(".description.txt")
        desc.write_text(f"🎵 Cozy Block Lofi — {a.desc_title}\n\n" + chapters.read_text(encoding="utf-8") +
                        "\n음악: 직접 합성한 자작 로파이 (저작권 걱정 없음)\n", encoding="utf-8")
        print(f"[pack] 유튜브 설명(챕터) 초안: {desc}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="gdigrab 화면 녹화")
    r.add_argument("--window", default="auto", help="auto | desktop | 정확한 창 제목")
    r.add_argument("--seconds", type=float, default=None)
    r.add_argument("--out", type=Path, default=None)
    p = sub.add_parser("pack", help="영상 + 로파이 → 1080p60 MP4")
    p.add_argument("--intro", type=Path, help="건축 타임랩스 원본")
    p.add_argument("--main", type=Path, help="완성 장면 (목표 길이까지 반복)")
    s = sub.add_parser("session", help="원클릭: 녹화 + 봇 건축 + 합성")
    s.add_argument("--window", default="auto")
    s.add_argument("--idle", type=float, default=150, help="완공 후 더 녹화할 초 (반복 재생될 완성 장면)")
    s.add_argument("--delay", type=int, default=300, help="봇 블록 간격 ms (타임랩스용으로 느긋하게)")
    s.add_argument("--no-clear", action="store_true", help="부지를 비우지 않고 이어 짓기")
    s.add_argument("--bot-args", default="", help='build_bot.js 추가 인자 한 줄 (예: --bot-args "--design 숲속카페 --time 12500")')
    s.add_argument("--indoor-fixed", action="store_true", help="실내 고정 앵글(건축 장면 없이 방 안 고정 카메라 루프) — Phase 85")
    s.add_argument("--breath-period", type=float, default=20, help="실내 고정 카메라 호흡 주기(초). 녹화 루프 클립은 이 값의 배수")
    s.add_argument("--allow-pause", action="store_true", help="pauseOnLostFocus:true 여도 진행")
    s.add_argument("--window-wait", type=float, default=30, help="Minecraft 창이 뜰 때까지 기다릴 분")
    for q in (p, s):
        q.add_argument("--intro-speed", type=float, default=6.0)
        q.add_argument("--minutes", type=float, default=None, help="최종 길이(분). 없으면 원본 길이 합")
        q.add_argument("--audio", type=Path, default=None, help="로파이 mp3/wav (없으면 자동 생성)")
        q.add_argument("--seed", type=int, default=None)
        q.add_argument("--music-volume", type=float, default=1.0)
        q.add_argument("--game-audio", type=float, default=0.0, help="원본 게임 소리 섞는 비율 (0=끔)")
        q.add_argument("--fade", type=float, default=4.0)
        q.add_argument("--quality", type=int, default=20, help="NVENC cq (낮을수록 고화질)")
        q.add_argument("--out", type=Path, default=None)
        q.add_argument("--desc-title", default="Cozy Cabin Campfire Lofi", help="설명문 첫 줄 제목 (기본 영문, #105)")
        q.add_argument("--lofi-args", nargs=argparse.REMAINDER, help="make_lofi_bgm.py 에 넘길 추가 인자 (맨 뒤에)")
    a = ap.parse_args()
    {"record": cmd_record, "pack": cmd_pack, "session": cmd_session}[a.cmd](a)


if __name__ == "__main__":
    main()
