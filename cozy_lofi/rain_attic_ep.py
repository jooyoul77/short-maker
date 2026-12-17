"""Cozy Block Lofi 시안 A 「비 오는 다락방 창가」 — 8시간 수면 본편 + 45/60/90초 앰비언스 쇼츠 (벤치마크 A안).

2026-12-18 코지 로파이 벤치마크 보고서(`downloads/cozy_benchmark_report.md`) §5 시안 A 를 그대로 조립한다.
  · 길이 8시간(28,800초) — 수면 검색의 표준값
  · 소리 rain_attic_sleep 프리셋(64 BPM·드럼 없음·빗소리 1.4) 12분 마스터 → `-stream_loop` 로 8시간
  · 제목 형식 A(소문자 문장형 훅 + 괄호 소리 목록), AI 고지 한 줄, `[NO AI]` 없음
  · 썸네일 소문자 2단어(`rainy attic`), 쇼츠 45·60·90초(화면에 광고 문구 없음)
업로드는 하지 않는다(본편·쇼츠 파일과 메타만 만든다).

  (studio\\.venv\\Scripts\\python.exe 로 실행 — numpy·opencv·PIL·ffmpeg 만 필요, GPU·ComfyUI·게임 불필요)
  python -m cozy_lofi.rain_attic_ep scene     # 장면 정지 그림 (로컬 ComfyUI z_image_turbo · seed 318 → 1920x1080)
  python -m cozy_lofi.rain_attic_ep bgm       # 12분 빗소리·피아노 마스터 (−18 LUFS, 루프 안전)
  python -m cozy_lofi.rain_attic_ep loop      # --src 8초 I2V 클립 → 심리스 유닛 / --image 정지 그림 → 20초 느린 줌 루프
  python -m cozy_lofi.rain_attic_ep preview   # 30초 미리보기(화면+소리) — 드라이런
  python -m cozy_lofi.rain_attic_ep full      # 8시간 본편 (기본 --minutes 480)
  python -m cozy_lofi.rain_attic_ep meta      # 영문 메타(제목·설명·태그·고정댓글·AI 고지)
  python -m cozy_lofi.rain_attic_ep thumb     # 썸네일 1280x720 소문자 `rainy attic`
  python -m cozy_lofi.rain_attic_ep shorts    # 45·60·90초 세로 쇼츠 3편
  python -m cozy_lofi.rain_attic_ep all       # scene(없으면) → bgm → loop → preview → full → meta → thumb → shorts
  python -m cozy_lofi.rain_attic_ep selftest  # 자산 없이 규격·계획·메타 점검

장면 원본(둘 중 하나, 없으면 위 `scene` 이 ComfyUI 로 만들거나 `--print-scene` 으로 프롬프트만 받는다):
  A) I2V 8초 클립  output/rain_attic/cozy_rain_attic_loop_8s.mp4   (`--src`)
  B) 정지 그림      output/rain_attic/cozy_rain_attic.png          (`--image`, 느린 줌으로 20초 루프)
  장면 프롬프트·시드는 `python -m cozy_lofi.make_cozy317_thumb --scene rain_attic --print-scene`.

종료 코드: 0 완료 / 2 인자·import 오류 / 3 원본·자산 없음 / 4 ffmpeg 실패 / 5 점검 실패
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "output" / "rain_attic"
DRIVE_QUEUE = Path(os.environ.get("COZY_DRIVE_QUEUE", r"G:\내 드라이브\shorts-queue"))
REPORT_DIR = ROOT / "rendered"

CHANNEL = "Cozy Block Lofi"
META_KEY = "rain_attic_8h"
PRESET = "rain_attic_sleep"

W, H, FPS = 1920, 1080, 24
XFADE = 0.5                 # 영상 크로스페이드(초) — 유닛 반복 이음새
UNIT_COPIES = 6             # 8.083초 클립 ×6 → 45.5초 유닛
IMAGE_LOOP_SEC = 20.0       # 정지 그림 경로의 루프 길이(느린 줌 1주기)
BGM_MIN = 12.0              # 빗소리 마스터 길이(분) — 8시간은 이 파일을 그대로 반복
LONG_MIN = 480.0            # 8시간
MAXRATE = "2.5M"

CLIP = OUT / "cozy_rain_attic_loop_8s.mp4"
IMAGE = OUT / "cozy_rain_attic.png"
BGM = OUT / f"cozy_rain_attic_bgm_{int(BGM_MIN)}min.mp3"
BGM_WAV = OUT / f"cozy_rain_attic_bgm_{int(BGM_MIN)}min.master.wav"
UNIT = OUT / "cozy_rain_attic_unit.mp4"
LONG = OUT / "cozy_rain_attic_8h.mp4"
PREVIEW = OUT / "cozy_rain_attic_preview_30s.mp4"
REPORT_NAME = "cozy_rain_attic_report.json"


def long_path(minutes: float) -> Path:
    """8시간(480분)이면 `cozy_rain_attic_8h.mp4`, 다른 길이면 `cozy_rain_attic_<N>min.mp4`."""
    return LONG if abs(minutes - 480.0) < 1e-6 else OUT / f"cozy_rain_attic_{minutes:g}min.mp4"


def meta_path(minutes: float) -> Path:
    return OUT / f"cozy_rain_attic_{minutes:g}min_meta.txt"


def log(msg: str) -> None:
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def _ff(args: list[str], code: int = 4) -> subprocess.CompletedProcess:
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        log("ffmpeg 실패: " + " ".join(str(a) for a in args[:10]))
        log((r.stderr or "").strip()[-1200:] or
            "(stderr 없음 — 디스크 여유·출력 파일 크기 제한(ulimit -f / FAT32 4GB)을 확인하세요)")
        raise SystemExit(code)
    return r


def dur(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,size:stream=codec_name,codec_type,width,height,r_frame_rate",
                        "-of", "json", str(path)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {}


# ---------------------------------------------------------------- 계획 (순수 함수 — selftest 대상)
def unit_seconds(clip_sec: float, copies: int = UNIT_COPIES, xfade: float = XFADE) -> float:
    """8초 클립을 copies 번 크로스페이드로 이어 끝→처음을 접은 유닛 길이."""
    return round(copies * (clip_sec - xfade), 6)


def plan_long(minutes: float, unit_sec: float) -> tuple[int, float]:
    """(유닛 반복 횟수, 본편 길이 초). 영상은 재인코딩 없이 `-c copy` 로 반복한다."""
    total = round(minutes * 60.0, 3)
    return max(1, int(math.ceil(total / max(0.1, unit_sec)))), total


def unit_cmd(src: Path, out: Path, clip_sec: float, copies: int = UNIT_COPIES, xfade: float = XFADE,
             maxrate: str = MAXRATE) -> list[str]:
    """클립 copies 번 + xfade → 끝을 접은 심리스 유닛 (libx264 1회 인코딩).

    클립이 1280x720 처럼 작아도 1920x1080 으로 맞춘다(비율이 다르면 채우고 자름 — 레터박스 없음).
    """
    cmd, fc = [], []
    for i in range(copies + 1):
        cmd += ["-i", str(src)]
        fc.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                  f"fps={FPS},setsar=1[v{i}]")
    last = "v0"
    for i in range(1, copies + 1):
        fc.append(f"[{last}][v{i}]xfade=transition=fade:duration={xfade}"
                  f":offset={i * (clip_sec - xfade):.6f}[x{i}]")
        last = f"x{i}"
    end = copies * (clip_sec - xfade) + xfade
    fc.append(f"[{last}]trim=start={xfade}:end={end:.6f},setpts=PTS-STARTPTS,format=yuv420p[v]")
    return [*cmd, "-filter_complex", ";".join(fc), "-map", "[v]", "-an",
            "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", maxrate, "-bufsize", "5M",
            "-g", str(FPS * 2), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)]


def long_cmds(unit: Path, audio: Path, vid: Path, aud: Path, out: Path, total: float, reps: int,
              fps: int = FPS) -> tuple[list[str], list[str], list[str]]:
    """(영상만, 오디오만, 합치기) — 영상은 copy 반복, 오디오는 AAC 1회, 마지막은 둘 다 copy.

    중간 영상은 faststart 를 쓰지 않는다(8시간 파일에서 같은 크기만큼 한 번 더 쓰게 되어 느려짐).
    최종 합치기에서만 `+faststart`.
    """
    vid_cmd = ["-stream_loop", str(reps - 1), "-i", str(unit), "-an", "-c", "copy", "-t", f"{total:.3f}", str(vid)]
    aud_cmd = ["-stream_loop", "-1", "-i", str(audio), "-t", f"{total:.3f}", "-c:a", "aac", "-b:a", "192k",
               "-af", f"afade=t=in:d=3,afade=t=out:st={max(0.0, total - 6):.3f}:d=6", str(aud)]
    mux = ["-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-c", "copy", "-shortest",
           "-movflags", "+faststart", str(out)]
    return vid_cmd, aud_cmd, mux


# ---------------------------------------------------------------- 장면


def generate_scene(force: bool = False, wait_s: int = 120) -> Path:
    """A안 장면 정지 그림 — 로컬 ComfyUI(z_image_turbo)에 SCENES['rain_attic'] 의 프롬프트·시드를 그대로 넣는다.
    1344x768 로 뽑아 1920x1080 으로 키운다(썸네일·I2V·본편이 모두 이 한 장에서 나온다)."""
    from cozy_lofi import make_cozy317_thumb as T
    if IMAGE.is_file() and not force:
        log(f"장면 그림 재사용: {IMAGE}")
        return IMAGE
    spec = T.SCENES["rain_attic"]
    g = spec["generate"]
    sys.path.insert(0, str(HERE))
    try:
        import generate_cozy315_concepts as k
        from ai_gateway.adapters.base import ImageRequest
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"이미지 생성 모듈 import 실패(2): {type(exc).__name__}: {exc}")
    model = k._choose(k._installed_models(), g.get("model"), os.environ.get("COZY315_COMFY_MODEL"))
    if not model:
        raise SystemExit("설치된 상업용 이미지 모델이 없음(3) — docs/reports/294_comfy_models.md 참고")
    adapter = k._comfy_adapter(k._comfy_url())
    if not adapter.is_up() and not k._ensure_comfy(adapter, wait_s):
        raise SystemExit("ComfyUI 꺼짐(3) — 5_start_comfyui.bat 더블클릭 후 다시 실행")
    raw = OUT / "cozy_rain_attic_raw.png"
    IMAGE.parent.mkdir(parents=True, exist_ok=True)
    req = ImageRequest(model=model["id"], prompt=spec["prompt"], seed=int(g["seed"]),
                       width=int(g["size"][0]), height=int(g["size"][1]), steps=None,
                       negative=spec["negative"] or "", out_path=str(raw), timeout_sec=300)
    res = adapter.generate(model, req)
    if not (res.ok and res.path):
        raise SystemExit(f"장면 생성 실패(4): {res.error}")
    k.base.convert_1920(Path(res.path).read_bytes(), IMAGE)
    log(f"장면 그림: {IMAGE} ({model['id']} · seed {g['seed']})")
    write_report({"status": "scene_done", "scene": str(IMAGE), "model": model["id"], "seed": g["seed"],
                  "prompt": spec["prompt"]})
    return IMAGE


# ---------------------------------------------------------------- 자산
def make_bgm(minutes: float = BGM_MIN, seed: int = 2026, force: bool = False) -> Path:
    """rain_attic_sleep 프리셋 마스터. 이미 있으면 재사용(같은 파일명이면 굽지 않는다).

    WAV 마스터를 같이 남긴다(`--wav`): mp3 는 프레임 패딩 때문에 `-stream_loop` 이음새에 아주 작은 틈이
    생길 수 있어, 8시간 본편의 오디오는 WAV 를 반복해 넣는다.
    """
    BGM.parent.mkdir(parents=True, exist_ok=True)
    if BGM.exists() and not force and dur(BGM) > 60:
        log(f"BGM 재사용: {BGM.name} ({dur(BGM) / 60:.1f}분)")
        return BGM
    cmd = [sys.executable, str(HERE / "audio" / "make_lofi_bgm.py"), "--minutes", f"{minutes:g}",
           "--preset", PRESET, "--seed", str(seed), "--out", str(BGM), "--wav"]
    log("BGM 생성: " + " ".join(cmd[2:]))
    if subprocess.run(cmd).returncode:
        raise SystemExit(f"BGM 생성 실패(4): {BGM}")
    return BGM


def audio_loop_source() -> Path:
    """8시간에 반복할 오디오 — WAV 마스터가 있으면 그것, 없으면 mp3."""
    return BGM_WAV if BGM_WAV.is_file() and BGM_WAV.stat().st_size > 0 else BGM


def find_source(src: Path | None = None, image: Path | None = None) -> tuple[str, Path]:
    """('clip'|'image', 경로). --src/--image > 기본 클립 > 기본 그림 순."""
    if src:
        if not Path(src).is_file():
            raise SystemExit(f"클립 없음(3): {src}")
        return "clip", Path(src)
    if image:
        if not Path(image).is_file():
            raise SystemExit(f"그림 없음(3): {image}")
        return "image", Path(image)
    if CLIP.is_file() and CLIP.stat().st_size > 0:
        return "clip", CLIP
    if IMAGE.is_file() and IMAGE.stat().st_size > 0:
        return "image", IMAGE
    raise SystemExit(f"장면 원본 없음(3): {CLIP} 또는 {IMAGE}\n"
                     "  장면 프롬프트·시드: python -m cozy_lofi.make_cozy317_thumb --scene rain_attic --print-scene")


def build_image_loop(img: Path, out: Path, sec: float = IMAGE_LOOP_SEC, fps: int = FPS,
                     zoom: float = 0.03, maxrate: str = MAXRATE) -> Path:
    """정지 그림 → 아주 느린 숨쉬는 줌 1주기 루프. 줌이 cos 주기라 끝과 처음이 정확히 같다(이음새 0)."""
    im = cv2.imread(str(img))
    if im is None:
        raise SystemExit(f"그림을 읽을 수 없음(3): {img}")
    im = cv2.resize(im, (W, H), interpolation=cv2.INTER_LANCZOS4)
    n = max(2, int(round(sec * fps)))
    proc = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                             "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                             "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-maxrate", maxrate,
                             "-bufsize", "5M", "-g", str(fps * 2), "-pix_fmt", "yuv420p",
                             "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        z = 1.0 + zoom * (1 - math.cos(2 * math.pi * i / n)) / 2      # 1.00 → 1.03 → 1.00 (끝=처음)
        cw, ch = int(round(W / z)), int(round(H / z))
        x0, y0 = (W - cw) // 2, (H - ch) // 2
        frame = cv2.resize(im[y0:y0 + ch, x0:x0 + cw], (W, H), interpolation=cv2.INTER_LANCZOS4)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() or not out.exists():
        raise SystemExit(f"그림 루프 인코딩 실패(4): {out}")
    log(f"그림 루프: {out.name} {dur(out):.2f}초 ({n}프레임, 줌 {zoom:.0%}, {time.time() - t0:.0f}s)")
    return out


def build_unit(src: Path | None = None, image: Path | None = None, force: bool = False,
               maxrate: str = MAXRATE) -> Path:
    """장면 원본 → 심리스 유닛(45.5초 또는 그림 20초). 같은 원본으로 만든 유닛만 재사용한다."""
    kind, path = find_source(src, image)
    stamp = UNIT.with_suffix(".source.json")
    if UNIT.is_file() and not force and dur(UNIT) > 5:
        try:
            prev = json.loads(stamp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev = {}
        if prev.get("src") == str(path) and prev.get("mtime") == path.stat().st_mtime and prev.get("kind") == kind:
            log(f"유닛 재사용: {UNIT.name} ({dur(UNIT):.2f}초, 원본 {path.name})")
            return UNIT
        log(f"원본이 바뀌어 유닛을 다시 만든다: {path.name}")
    UNIT.parent.mkdir(parents=True, exist_ok=True)
    if kind == "image":
        out = build_image_loop(path, UNIT, maxrate=maxrate)
        secs = dur(out)
    else:
        d = dur(path)
        if d <= 1:
            raise SystemExit(f"클립 길이를 읽을 수 없음(4): {path}")
        if d <= XFADE * 2:
            raise SystemExit(f"클립이 너무 짧음(3): {d:.2f}초 (크로스페이드 {XFADE}초 ×2 보다 길어야 함)")
        log(f"유닛 생성: 클립 {d:.3f}초 ×{UNIT_COPIES} (xfade {XFADE})")
        _ff(unit_cmd(path, UNIT, d, maxrate=maxrate))
        secs = dur(UNIT)
        log(f"유닛 완료: {UNIT.name} {secs:.3f}초")
    stamp.write_text(json.dumps({"src": str(path), "kind": kind, "mtime": path.stat().st_mtime,
                                 "unit_sec": round(secs, 3), "made_at": time.strftime("%Y-%m-%d %H:%M:%S")},
                                ensure_ascii=False, indent=2), encoding="utf-8")
    return UNIT


def build_preview(sec: float = 30.0, src: Path | None = None, image: Path | None = None,
                  maxrate: str = MAXRATE) -> Path:
    """30초 미리보기(영상 유닛 + 빗소리 BGM) — 본편 전에 눈과 귀로 확인하는 드라이런."""
    unit = build_unit(src, image, maxrate=maxrate)
    make_bgm()
    PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    _ff(["-stream_loop", "-1", "-i", str(unit), "-stream_loop", "-1", "-i", str(BGM), "-map", "0:v", "-map", "1:a",
         "-t", f"{sec:.2f}", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-af", "afade=t=in:d=1.5", "-movflags", "+faststart", str(PREVIEW)])
    log(f"미리보기: {PREVIEW} ({dur(PREVIEW):.1f}초)")
    write_report({"status": "preview_done", "preview": str(PREVIEW), "preview_sec": round(dur(PREVIEW), 2)})
    return PREVIEW


def build_long(minutes: float = LONG_MIN, src: Path | None = None, image: Path | None = None,
               force: bool = False, maxrate: str = MAXRATE) -> Path:
    """8시간 본편: 유닛을 copy 반복(재인코딩 0) + 빗소리 BGM 반복(AAC 1회)."""
    unit = build_unit(src, image, maxrate=maxrate)
    make_bgm()
    reps, total = plan_long(minutes, dur(unit))
    out = long_path(minutes)
    if out.is_file() and not force and abs(dur(out) - total) < 60:
        log(f"본편 재사용: {out.name} ({dur(out) / 60:.2f}분)")
        return out
    vid = OUT / "_video_only.mp4"
    aud = OUT / "_audio.m4a"
    t0 = time.time()
    v, a, m = long_cmds(unit, audio_loop_source(), vid, aud, out, total, reps)
    _ff(v)
    _ff(a)
    _ff(m)
    for tmp in (vid, aud):
        tmp.unlink(missing_ok=True)
    d = dur(out)
    log(f"본편 완료: {out.name} {d / 60:.2f}분, {out.stat().st_size / 1e9:.2f}GB, {time.time() - t0:.0f}s")
    if d < total - 30:
        raise SystemExit(f"본편 길이 부족(5): {d:.0f}초 / 목표 {total:.0f}초")
    write_report({"status": "long_done", "long": str(out), "long_sec": round(d, 2),
                  "long_bytes": out.stat().st_size, "long_ffprobe": probe(out), "minutes": minutes,
                  "unit_sec": round(dur(unit), 3), "reps": reps, "bgm": str(audio_loop_source())})
    return out


# ---------------------------------------------------------------- 메타·썸네일·쇼츠
def write_meta(minutes: float = LONG_MIN) -> Path:
    from cozy_lofi.metadata_en import build_meta
    text = build_meta(META_KEY, chapters=[], hours=minutes / 60.0)
    p = meta_path(minutes)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    log(f"영문 메타: {p}")
    write_report({"status": "meta_done", "meta": str(p), "title": text.splitlines()[1]})
    return p


def build_thumb(force: bool = False) -> Path | None:
    from cozy_lofi import make_cozy317_thumb as T
    scene = T.SCENES["rain_attic"]
    src = scene["src"]
    if not Path(src).is_file():
        log(f"썸네일 건너뜀 — 장면 그림 없음: {src} (--print-scene 로 프롬프트부터)")
        return None
    out = Path(scene["out"])
    if out.is_file() and not force:
        log(f"썸네일 재사용: {out}")
        return out
    rep = T.build(scene["crop"], scene["title"], Path(src), out, scene["cat_bbox"], scene["lower"])
    log(f"썸네일: {out} ({rep['font_px']}px, {rep['title']})")
    write_report({"status": "thumb_done", "thumb": str(out), "thumb_report": rep})
    return out


SHORTS = [
    (45.0, "can't sleep? 🌧️", "45 seconds of rain on the attic window"),
    (60.0, "put your headphones on 🌧️", "rain on the glass, fire low, nothing to do"),
    (90.0, "nothing else is expected of you tonight", "90 seconds in the quietest room"),
]


def build_shorts(secs: tuple[float, ...] = (45.0, 60.0, 90.0), src: Path | None = None,
                 image: Path | None = None, nvenc: bool = True) -> list[Path]:
    """45·60·90초 세로 쇼츠 — 화면에는 질문·장면 문장만, 본편 링크는 설명·고정댓글."""
    from cozy_lofi import short_ep
    unit = build_unit(src, image)
    make_bgm()
    texts = {s: (t, b) for s, t, b in SHORTS}
    out = []
    for s in secs:
        top, bottom = texts.get(float(s), SHORTS[0][1:])
        name = f"cozy_rain_attic_short{int(s)}_vertical.mp4"
        rep = short_ep.build_short(sec=float(s), out=OUT / name, nvenc=nvenc, upload=False,
                                   main_video=unit, top=top, bottom=bottom, meta_key=META_KEY, bgm=BGM)
        out.append(Path(rep["output"]))
        write_report({"status": f"short{int(s)}_done", f"short{int(s)}": rep["output"]})
    return out


def copy_drive(paths: list[Path]) -> None:
    try:
        d = DRIVE_QUEUE / "rendered" / "rain_attic"
        if not DRIVE_QUEUE.is_dir():
            return
        d.mkdir(parents=True, exist_ok=True)
        for p in paths:
            if p and Path(p).is_file() and Path(p).stat().st_size < 500 * 1024 * 1024:   # 큰 본편은 복사 생략
                shutil.copy2(p, d / Path(p).name)
                log(f"드라이브 사본: {d / Path(p).name}")
    except OSError as exc:
        log(f"드라이브 사본 실패(무시): {exc}")


def write_report(extra: dict) -> None:
    p = OUT / REPORT_NAME
    cur = {}
    if p.is_file():
        try:
            cur = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cur = {}
    cur.update({"episode": "cozy_rain_attic_8h", "channel": CHANNEL, "spec": "benchmark_A_2026-12-18",
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), **extra})
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- 자체 점검
def selftest() -> int:
    errs: list[str] = []

    def check(ok, what):
        if not ok:
            errs.append(what)

    check(bool(shutil.which("ffmpeg")) and bool(shutil.which("ffprobe")), "ffmpeg/ffprobe 없음")
    check((UNIT_COPIES, XFADE) == (6, 0.5), "유닛 규격")
    u = unit_seconds(8.083333)
    check(abs(u - 45.5) < 0.01, f"8.083초 클립 유닛 = {u:.3f} (45.5 기대)")
    reps, total = plan_long(480.0, u)
    check(total == 28800.0 and reps * u >= total, "8시간 계획")
    check(reps * u - total < u, "마지막 반복이 한 유닛 이내")
    cmd = unit_cmd(Path("clip.mp4"), Path("unit.mp4"), 8.083333)
    check(cmd.count("-i") == UNIT_COPIES + 1, "유닛 입력 7개")
    check("xfade=transition=fade" in " ".join(cmd) and cmd[-1] == "unit.mp4", "유닛 필터")
    v, a, m = long_cmds(Path("unit.mp4"), Path("bgm.mp3"), Path("v.mp4"), Path("a.m4a"), Path("out.mp4"),
                        28800.0, 633)
    check("-stream_loop" in v and "copy" in v and "-an" in v and v[-1] == "v.mp4", "본편 영상 copy 반복")
    check("-stream_loop" in a and "-1" in a and "aac" in a, "본편 오디오 반복")
    check("copy" in m and "-shortest" in m and m[-1] == "out.mp4", "본편 합치기 copy")
    # 메타: 형식 A(소문자 훅 + 괄호 소리 + 길이) · AI 고지 · [NO AI] 없음
    from cozy_lofi.metadata_en import AI_NOTICE, build_meta, title_problems
    md = build_meta(META_KEY, chapters=[], hours=8)
    title = md.splitlines()[1]
    check(title.startswith("it's raining") and title.endswith("(cozy lofi, soft rain & fireplace, 8 hours)"), "제목 형식 A")
    check(title_problems(title) == [], f"제목 규칙: {title_problems(title)}")
    check(AI_NOTICE in md and "NO AI" not in md, "AI 고지/[NO AI]")
    # 썸네일 장면: 소문자 문구·프롬프트·시드
    from cozy_lofi import make_cozy317_thumb as T
    sc = T.SCENES["rain_attic"]
    check(sc["lower"] and sc["title"] == "rainy attic", "썸네일 소문자 문구")
    check("rain" in (sc["prompt"] or "").lower() and sc["generate"]["seed"], "장면 프롬프트·시드")
    # 쇼츠: 45·60·90초 + 화면 광고 문구 없음
    from cozy_lofi import short_ep
    check(short_ep.MIN_SEC <= 45 <= short_ep.MAX_SEC and short_ep.MAX_SEC >= 90, "쇼츠 45~90초 허용")
    check(all("on our channel" not in t + b for _, t, b in SHORTS), "쇼츠 화면 광고 문구 없음")
    sm = short_ep.build_short_meta("https://www.youtube.com/watch?v=xxxxxxxxxxx", META_KEY)
    check("Full 8-hour version" in sm and AI_NOTICE in sm, "쇼츠 메타(8시간 링크·AI 고지)")
    # BGM 프리셋
    r = subprocess.run([sys.executable, str(HERE / "audio" / "make_lofi_bgm.py"), "--print-preset", PRESET],
                       capture_output=True, text=True)
    try:
        p = json.loads(r.stdout)
    except json.JSONDecodeError:
        p = {}
    check(p.get("bpm") == 64.0 and p.get("rain") == 1.4 and p.get("no_drums") is True and p.get("lufs") == -18.0,
          f"BGM 프리셋 rain_attic_sleep: {p}")
    print("selftest " + ("OK" if not errs else "FAIL: " + "; ".join(errs)))
    return 0 if not errs else 5


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["scene", "bgm", "loop", "preview", "full", "meta", "thumb", "shorts", "all", "selftest"])
    ap.add_argument("--minutes", type=float, default=LONG_MIN, help="본편 길이(분, 기본 480 = 8시간)")
    ap.add_argument("--src", type=Path, default=None, help="장면 I2V 클립(mp4)")
    ap.add_argument("--image", type=Path, default=None, help="장면 정지 그림(png) — 느린 줌 루프로 대체")
    ap.add_argument("--bgm-min", type=float, default=BGM_MIN, help="빗소리 마스터 길이(분, 기본 12)")
    ap.add_argument("--preview-sec", type=float, default=30.0)
    ap.add_argument("--secs", default="45,60,90", help="쇼츠 길이 목록(초)")
    ap.add_argument("--force", action="store_true", help="이미 만든 유닛·본편도 다시 만든다")
    ap.add_argument("--cpu", action="store_true", help="쇼츠 인코딩을 libx264 로")
    ap.add_argument("--maxrate", default=MAXRATE, help="유닛·본편 영상 비트레이트 상한(기본 2.5M → 8시간 약 9GB)")
    ap.add_argument("--no-drive", action="store_true", help="드라이브 사본 생략")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.mode == "selftest":
        raise SystemExit(selftest())
    if a.mode == "scene":
        generate_scene(force=a.force)
        return
    if a.mode == "bgm":
        make_bgm(a.bgm_min, force=a.force)
        return
    if a.mode == "loop":
        build_unit(a.src, a.image, force=a.force, maxrate=a.maxrate)
        return
    if a.mode == "preview":
        p = build_preview(a.preview_sec, a.src, a.image, maxrate=a.maxrate)
        if not a.no_drive:
            copy_drive([p])
        return
    if a.mode == "full":
        p = build_long(a.minutes, a.src, a.image, force=a.force, maxrate=a.maxrate)
        mp = write_meta(a.minutes)
        if not a.no_drive:
            copy_drive([mp])
        log(f"본편: {p}")
        return
    if a.mode == "meta":
        write_meta(a.minutes)
        return
    if a.mode == "thumb":
        build_thumb(force=a.force)
        return
    if a.mode == "shorts":
        secs = tuple(float(x) for x in a.secs.split(",") if x.strip())
        outs = build_shorts(secs, a.src, a.image, nvenc=not a.cpu)
        if not a.no_drive:
            copy_drive(outs)
        return
    # all: scene(없으면) → bgm → loop → preview → full → meta → thumb → shorts (업로드 없음)
    if not CLIP.is_file() and not IMAGE.is_file():
        generate_scene()
    make_bgm(a.bgm_min)
    build_unit(a.src, a.image, force=a.force, maxrate=a.maxrate)
    build_preview(a.preview_sec, maxrate=a.maxrate)
    build_long(a.minutes, force=a.force, maxrate=a.maxrate)
    write_meta(a.minutes)
    build_thumb()
    outs = build_shorts(tuple(float(x) for x in a.secs.split(",") if x.strip()), nvenc=not a.cpu)
    if not a.no_drive:
        copy_drive(outs + [PREVIEW])
    write_report({"status": "all_done", "made_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    log(f"완료 — 본편 {long_path(a.minutes)}, 쇼츠 {len(outs)}편, 메타·썸네일 {OUT}")


if __name__ == "__main__":
    main()
