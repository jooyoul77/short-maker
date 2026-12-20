"""FFmpeg 명령 조립 + 실행 + -progress 파싱 (스펙 §8).

원칙
- 명령은 항상 리스트로 만든다 (셸 문자열 조합 금지).
- cwd를 프로젝트 루트로 두고 FFmpeg에는 '/' 구분자의 상대경로를 넘긴다 (한글·드라이브 콜론 문제 회피).
- 실패하면 마지막 40줄 stderr를 예외 메시지에 넣는다.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Callable, Optional, Sequence

from studio.core import timeline


class FFmpegError(RuntimeError):
    pass


# --------------------------------------------------------------------- 도구 찾기
def _find_winget_ffmpeg() -> bool:
    """winget으로 방금 설치한 FFmpeg는 PATH에 아직 없을 수 있다 -> 직접 찾아 PATH에 추가."""
    roots = [os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", "")]
    for r in roots:
        if not r:
            continue
        pats = [os.path.join(r, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "**", "bin", "ffmpeg.exe"),
                os.path.join(r, "Microsoft", "WinGet", "Links", "ffmpeg.exe")]
        for pat in pats:
            hits = glob.glob(pat, recursive=True)
            if hits:
                os.environ["PATH"] = os.path.dirname(hits[0]) + os.pathsep + os.environ.get("PATH", "")
                return True
    return False


def ensure_tools() -> None:
    if shutil.which("ffmpeg") is None and sys.platform == "win32":
        _find_winget_ffmpeg()
    for t in ("ffmpeg", "ffprobe"):
        if shutil.which(t) is None:
            raise FFmpegError(f"{t} 를 찾을 수 없습니다. PowerShell에서 'winget install --id Gyan.FFmpeg -e' 후 "
                              f"터미널을 새로 여세요.")


# --------------------------------------------------------------------- 실행
def run_ffmpeg(args: Sequence[str], cwd: Path | str, total: Optional[float] = None,
               on_progress: Optional[Callable[[float], None]] = None) -> None:
    """ffmpeg 실행. -progress pipe:1 의 out_time으로 진행률(0~1)을 콜백한다."""
    ensure_tools()
    cmd = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-progress", "pipe:1", "-nostats", *map(str, args)]
    p = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace")
    tail: deque[str] = deque(maxlen=40)

    def _drain() -> None:
        assert p.stderr is not None
        for line in p.stderr:
            tail.append(line.rstrip())

    th = threading.Thread(target=_drain, daemon=True)
    th.start()
    assert p.stdout is not None
    for line in p.stdout:
        line = line.strip()
        if on_progress and total and (line.startswith("out_time_us=") or line.startswith("out_time_ms=")):
            try:
                sec = int(line.split("=", 1)[1]) / 1_000_000  # out_time_ms 도 실제로는 마이크로초
            except ValueError:
                continue
            on_progress(max(0.0, min(1.0, sec / total)))
    rc = p.wait()
    th.join(timeout=5)
    if rc != 0:
        raise FFmpegError(f"ffmpeg 실패 (종료 코드 {rc}): {' '.join(cmd[:12])} ...\n" + "\n".join(tail))
    if on_progress:
        on_progress(1.0)


def _probe(path: Path | str, entries: Sequence[str], select: str | None = None) -> dict:
    ensure_tools()
    cmd = ["ffprobe", "-v", "error"]
    if select:
        cmd += ["-select_streams", select]
    for e in entries:
        cmd += ["-show_entries", e]
    cmd += ["-of", "json", str(path)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise FFmpegError(f"ffprobe 실패: {path}\n{r.stderr.strip()[-400:]}")
    return json.loads(r.stdout or "{}")


def probe_duration(path: Path | str) -> float:
    d = _probe(path, ["format=duration"])
    return float(d["format"]["duration"])


def probe_video(path: Path | str) -> dict:
    d = _probe(path, ["stream=width,height,r_frame_rate,pix_fmt", "format=duration"], select="v:0")
    s = d["streams"][0]
    s["duration"] = float(d["format"]["duration"])
    return s


def probe_has_audio(path: Path | str) -> bool:
    d = _probe(path, ["stream=codec_type"], select="a:0")
    return bool(d.get("streams"))


# --------------------------------------------------------------------- 명령 조립
def _f(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".") or "0"


ZOOM_PER_SEC = 0.025  # Ken Burns 줌 속도 (초당 2.5%)


def segment_args(clip: dict, out_rel: str, w: int, h: int, fps: int,
                 src_len: Optional[float] = None) -> tuple[list[str], list[str]]:
    """1패스: 클립 하나 -> 정규화된 세그먼트. (args, warnings) 반환."""
    warns: list[str] = []
    dur = timeline.clip_duration(clip)
    frames = timeline.n_frames(dur, fps)
    norm = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"setsar=1,fps={fps},format=yuv420p")
    enc = ["-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-g", "60", "-pix_fmt", "yuv420p",
           "-frames:v", str(frames), out_rel]
    if clip["kind"] == "still" and isinstance(clip.get("kb"), dict):
        # Phase 66 실사진 모드: 컷마다 지정된 줌/패닝 (부드러운 smoothstep, 가장자리 밖으로 안 나가게 clamp)
        n = max(frames - 1, 1)
        kb = clip["kb"]
        z0, z1 = float(kb.get("z0", 1.0)), float(kb.get("z1", 1.08))
        p = f"(on/{n})*(on/{n})*(3-2*(on/{n}))"
        z = f"{_f(z0)}+({_f(z1 - z0)})*{p}"
        cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        mv, a = str(kb.get("move") or "zoom_in"), float(kb.get("pan", 0.05))
        sgn = {"pan_left": -1, "pan_right": 1, "pan_up": -1, "pan_down": 1}.get(mv, 0)
        off = f"{sgn}*{_f(a)}*({p}-0.5)"
        if "fx" in kb or "fy" in kb:
            # Phase 72 포커스 이동: 사진 안 디테일(칼날·자석 뒷면 등) 중심 (fx, fy ∈ 0~1) 으로 크롭해 다가간다
            fx, fy = float(kb.get("fx", 0.5)), float(kb.get("fy", 0.5))
            cx = f"max(0,min(iw-iw/zoom,iw*{_f(fx)}-iw/zoom/2))"
            cy = f"max(0,min(ih-ih/zoom,ih*{_f(fy)}-ih/zoom/2))"
        elif mv in ("pan_left", "pan_right"):
            cx = f"max(0,min(iw-iw/zoom,{cx}+iw*{off}))"
        elif mv in ("pan_up", "pan_down"):
            cy = f"max(0,min(ih-ih/zoom,{cy}+ih*{off}))"
        kbf = (f"scale={w * 3}:{h * 3}:force_original_aspect_ratio=increase:flags=lanczos,crop={w * 3}:{h * 3},"
               f"zoompan=z='{z}':x='{cx}':y='{cy}':d=1:s={w}x{h}:fps={fps},setsar=1,format=yuv420p")
        return (["-loop", "1", "-framerate", str(fps), "-i", clip["src"],
                 "-filter_complex", f"[0:v]{kbf}[v]", "-map", "[v]", *enc], warns)
    if clip["kind"] == "still":
        # Ken Burns: 3배로 키운 뒤 float 좌표 zoompan (정수 반올림 떨림 최소화). 클립 번호 홀짝으로 줌인/줌아웃 교대.
        n = max(frames, 1)
        zin = (int("".join(ch for ch in clip["id"] if ch.isdigit()) or 0) % 2) == 0
        rate = ZOOM_PER_SEC / fps  # 프레임당 확대량: 씬 길이와 무관하게 줌 속도를 일정하게 맞춘다
        z = f"1+{rate:.6f}*on" if zin else f"1+{rate:.6f}*({n - 1}-on)"
        zb = float(clip.get("zoom", 1.0) or 1.0)
        if zb > 1.0:   # Phase 24: 정지 컷 펀치인 (before_after 에서 같은 after 컷이 이어질 때)
            z = f"{_f(zb)}*({z})"
        kb = (f"scale={w * 3}:{h * 3}:force_original_aspect_ratio=increase:flags=lanczos,crop={w * 3}:{h * 3},"
              f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={fps},"
              f"setsar=1,format=yuv420p")
        return (["-loop", "1", "-framerate", str(fps), "-i", clip["src"],
                 "-filter_complex", f"[0:v]{kb}[v]", "-map", "[v]", *enc], warns)

    speed = clip.get("speed", 1.0) or 1.0
    pad = clip.get("freeze_tail", 0.0)
    if src_len is not None and clip["out"] > src_len + 0.05:
        short = (clip["out"] - src_len) / speed
        pad += short
        warns.append(f"{clip['id']}: 소스({src_len:.2f}s)가 out({clip['out']}s)보다 짧아 마지막 프레임으로 "
                     f"{short:.2f}s 채웁니다.")
    chain = f"trim=start={_f(clip['in'])}:end={_f(clip['out'])},setpts=(PTS-STARTPTS)/{_f(speed)}"
    if clip.get("reverse"):   # Phase 23 pingpong 반복 컷 (2.5초 이하 짧은 구간만이라 메모리 부담 없음)
        chain += ",reverse"
    if pad > 0:
        chain += f",tpad=stop_mode=clone:stop_duration={_f(pad)}"
    z = float(clip.get("zoom", 1.0) or 1.0)
    if z > 1.0:   # v4 컷 템포: 중앙 펀치인 (정수 크롭 후 다시 키우므로 먼저 해상도를 맞춘다)
        chain += (f",scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                  f"crop=trunc({w}/{_f(z)}/2)*2:trunc({h}/{_f(z)}/2)*2,scale={w}:{h}:flags=lanczos")
    return (["-i", clip["src"], "-filter_complex", f"[0:v]{chain},{norm}[v]", "-map", "[v]", *enc], warns)


def xfade_args(names: list[str], offsets: list[float], durs: list[float], fps: int, total_frames: int) -> list[str]:
    """2패스(디졸브): cwd=segments. 경계 k의 offset = 그 씬의 시작 시각, 앞 세그먼트는 durs[k]만큼 연장돼 있다."""
    args: list[str] = []
    for n in names:
        args += ["-i", n]
    parts, prev = [], "[0:v]"
    for k in range(1, len(names)):
        lab = f"[x{k}]"
        parts.append(f"{prev}[{k}:v]xfade=transition=fade:duration={_f(durs[k - 1])}:offset={_f(offsets[k - 1])}{lab}")
        prev = lab
    return [*args, "-filter_complex", ";".join(parts), "-map", prev, "-an", "-c:v", "libx264", "-preset", "medium",
            "-crf", "18", "-g", "60", "-pix_fmt", "yuv420p", "-r", str(fps), "-frames:v", str(total_frames),
            "../base.mp4"]


def concat_args() -> list[str]:
    """2패스: cwd를 segments로 두고 상대 파일명만 쓴다. 출력은 ../base.mp4."""
    return ["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "-fflags", "+genpts", "../base.mp4"]


def proxy_args(clip: dict, out_rel: str, fps_src: int = 30) -> list[str]:
    dur = timeline.clip_duration(clip)
    vf = "scale=480:854:force_original_aspect_ratio=increase,crop=480:854,setsar=1,fps=15,format=yuv420p"
    if clip["kind"] == "still":
        pre = ["-loop", "1", "-framerate", "15", "-i", clip["src"], "-t", _f(dur)]
        return [*pre, "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", out_rel]
    chain = f"trim=start={_f(clip['in'])}:end={_f(clip['out'])},setpts=(PTS-STARTPTS)/{_f(clip.get('speed', 1.0))}"
    if clip.get("freeze_tail", 0) > 0:
        chain += f",tpad=stop_mode=clone:stop_duration={_f(clip['freeze_tail'])}"
    return ["-i", clip["src"], "-filter_complex", f"[0:v]{chain},{vf}[v]", "-map", "[v]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", out_rel]


CUT_FADE_SEC = 0.03


def cut_fade(play: Optional[float] = None, fade: float = CUT_FADE_SEC) -> str:
    """컷 경계 클릭 방지용 30ms 페이드인·아웃 필터 조각. play(재생 길이)를 모르면 areverse 로 끝 페이드를 건다.
    xfade/acrossfade 와는 무관(나레이션 씬 wav 단위)이라 중복되지 않는다."""
    f = _f(fade)
    if play is not None:
        if play <= 2 * fade:
            return f"afade=t=in:d={f}"
        return f"afade=t=in:d={f},afade=t=out:st={_f(play - fade)}:d={f}"
    return f"afade=t=in:d={f},areverse,afade=t=in:d={f},areverse"


def narration_mix_args(items: list[tuple], total: float, out_rel: str, sample_rate: int = 48000) -> list[str]:
    """씬별 wav를 start 위치에 놓고 amix -> narration.wav (길이 == meta.duration).

    items 원소: (wav, start) 또는 (wav, start, trim_in, play_dur). trim_in/play_dur 은 UI의 A1 트림(스펙 §7-2)."""
    args: list[str] = []
    labels = []
    parts = []
    for i, it in enumerate(items):
        wav, start = it[0], it[1]
        trim_in = it[2] if len(it) > 2 else 0.0
        play = it[3] if len(it) > 3 else None
        args += ["-i", wav]
        ms = max(0, round(start * 1000))
        trim = ""
        if trim_in > 0 or play is not None:
            trim = f"atrim=start={_f(trim_in)}" + (f":duration={_f(play)}" if play is not None else "") + \
                   ",asetpts=PTS-STARTPTS,"
        parts.append(f"[{i}:a]{trim}aresample={sample_rate},{cut_fade(play)},adelay={ms}|{ms}[a{i}]")
        labels.append(f"[a{i}]")
    fc = ";".join(parts) + ";" + "".join(labels) + \
        f"amix=inputs={len(items)}:duration=longest:dropout_transition=0:normalize=0," \
        f"apad=whole_dur={_f(total)}[out]"
    return [*args, "-filter_complex", fc, "-map", "[out]", "-t", _f(total), "-ar", str(sample_rate), "-ac", "2",
            "-c:a", "pcm_s16le", out_rel]


def final_args(project: dict, base_rel: str, ass_rel: str, out_rel: str,
               narration_rel: Optional[str], bgm: Optional[dict], sfx: Optional[dict] = None,
               overlay_rel: Optional[str] = None) -> list[str]:
    """3패스: 자막 번인 + 오디오 믹스. 필터 문자열은 여기서만 조건 분기로 만든다."""
    meta, exp = project["meta"], project["export"]
    dur = meta["duration"]
    sr = meta["sample_rate"]

    inputs = ["-i", base_rel]
    idx = 1
    nar_idx = bgm_idx = None
    if narration_rel:
        inputs += ["-i", narration_rel]
        nar_idx, idx = idx, idx + 1
    if bgm:
        inputs += ["-stream_loop", "-1", "-i", bgm["src"]]
        bgm_idx, idx = idx, idx + 1
    # 효과음: 예전 형식 {src, gain_db, times} 도 받는다 -> events 로 통일
    events = []
    if sfx and sfx.get("events"):
        events = [e for e in sfx["events"] if e.get("src")]
    elif sfx and sfx.get("times"):
        events = [{"src": sfx["src"], "gain_db": sfx.get("gain_db", -14.0), "t": t} for t in sfx["times"]]
    sfx_inputs: list[tuple[int, list[dict]]] = []      # (입력 번호, 그 파일을 쓰는 이벤트들)
    if events and (nar_idx is not None or bgm_idx is not None):
        by_src: dict[tuple, list[dict]] = {}
        for e in events:
            by_src.setdefault((e["src"], float(e.get("gain_db", -14.0))), []).append(e)
        for (src, _g), evs in by_src.items():
            inputs += ["-i", src]
            sfx_inputs.append((idx, evs))
            idx += 1
    silent_idx = None
    if nar_idx is None and bgm_idx is None:
        inputs += ["-f", "lavfi", "-t", _f(dur), "-i", f"anullsrc=r={sr}:cl=stereo"]
        silent_idx, idx = idx, idx + 1
    ovl_idx = None
    if overlay_rel:   # Phase 23: 투명 모션 오버레이 (ProRes 4444 알파) — 영상 위, 자막 아래
        inputs += ["-i", overlay_rel]
        ovl_idx, idx = idx, idx + 1

    if ovl_idx is not None:
        fc = [f"[0:v][{ovl_idx}:v]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[vo]",
              f"[vo]ass={ass_rel}[v]"]
    else:
        fc = [f"[0:v]ass={ass_rel}[v]"]
    mix_in = []
    if nar_idx is not None:
        nar = next((a for a in project["audio"] if a["role"] == "narration"), None)
        gain = nar["gain_db"] if nar else 0.0
        fc.append(f"[{nar_idx}:a]aresample={sr},volume={_f(gain)}dB[nar]")
        mix_in.append("[nar]")
    if bgm_idx is not None:
        span = bgm["out"] - bgm["in"]
        f = f"[{bgm_idx}:a]aresample={sr},atrim={_f(bgm['in'])}:{_f(bgm['out'])},asetpts=PTS-STARTPTS," \
            f"volume={_f(bgm['gain_db'])}dB"
        if bgm.get("fade_in", 0) > 0:
            f += f",afade=t=in:st=0:d={_f(bgm['fade_in'])}"
        if bgm.get("fade_out", 0) > 0:
            f += f",afade=t=out:st={_f(max(0.0, span - bgm['fade_out']))}:d={_f(bgm['fade_out'])}"
        if bgm.get("start", 0) > 0:
            ms = round(bgm["start"] * 1000)
            f += f",adelay={ms}|{ms}"
        fc.append(f + "[bgm]")
        mix_in.append("[bgm]")

    if silent_idx is not None:
        amap = f"{silent_idx}:a"
    else:
        if len(mix_in) == 2 and bgm.get("duck_db", 0) < 0:
            # 덕킹 (스펙 §8-3): 나레이션이 나올 때만 BGM을 낮춘다. duck_db 가 클수록(절댓값) ratio 를 높인다.
            ratio = min(20, max(2, round(-bgm["duck_db"] * 1.2)))
            fc.append("[nar]asplit=2[nar1][nar2]")
            fc.append(f"[bgm][nar2]sidechaincompress=threshold=0.05:ratio={ratio}:attack=5:release=300[bgmd]")
            fc.append("[nar1][bgmd]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]")
        elif len(mix_in) == 2:
            fc.append("[nar][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]")
        else:
            fc.append(f"{mix_in[0]}anull[mix]")
        if sfx_inputs:   # 효과음: 파일별 볼륨(-14~-12dB) -> 이벤트 시각마다 adelay -> 하나로 합쳐 메인 믹스에 얹는다
            dl = []
            q = 0
            for in_idx, evs in sfx_inputs:
                g = float(evs[0].get("gain_db", -14.0))
                labs = [f"[q{q + i}]" for i in range(len(evs))]
                fc.append(f"[{in_idx}:a]aresample={sr},volume={_f(g)}dB"
                          + (f",asplit={len(evs)}" if len(evs) > 1 else "") + "".join(labs))
                for i, e in enumerate(evs):
                    ms = round(max(0.0, float(e["t"])) * 1000)
                    fc.append(f"{labs[i]}adelay={ms}|{ms}[d{q + i}]")
                    dl.append(f"[d{q + i}]")
                q += len(evs)
            if len(dl) > 1:
                fc.append("".join(dl) + f"amix=inputs={len(dl)}:duration=longest:dropout_transition=0:normalize=0[sfxm]")
            else:
                fc.append(f"{dl[0]}anull[sfxm]")
            # 바로 앞에서 만든 메인 믹스 라벨 [mix] 를 [mixa] 로 바꾸고 효과음을 얹는다
            for j in range(len(fc) - 1, -1, -1):
                if fc[j].endswith("[mix]"):
                    fc[j] = fc[j][:-5] + "[mixa]"
                    break
            fc.append("[mixa][sfxm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]")
        fc.append(f"[mix]loudnorm={exp['loudnorm']}[a]")
        amap = "[a]"

    return [*inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", amap,
            "-c:v", "libx264", "-preset", exp["encoder_preset"], "-crf", str(exp["crf"]), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", exp["audio_bitrate"], "-ar", str(sr),
            "-movflags", "+faststart", "-t", _f(dur), out_rel]
