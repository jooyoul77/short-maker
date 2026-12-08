"""Cozy Block Lofi 유입용 9:16 세로 쇼츠 (작업 지시서 #106) — 10시간 본편 하이라이트 15~20초 파생.

  python -m cozy_lofi.short_ep build [--sec 18] [--out x.mp4] [--no-upload]   # 렌더 + 영문 메타 + 리포트
  python -m cozy_lofi.short_ep selftest
  python -m cozy_lofi.short_ep upload <short.mp4>                               # @CozyBlockLofi 업로드 (프레임 게이트만, 가사·대본 없음)

본편(ai_motion_attic.py full) 이 끝나면 자동으로 build_short() 가 호출된다(--no-short 로 끔).
화면: 본편 1920x1080 프레임에서 창가·난로 영역 607x1080 을 천천히 패닝하며 잘라 1080x1920 으로 확대(좌우 잘림 없는 세로 리프레임).
자막 100% 영문 2줄(상단 Can't sleep? / 하단 10-hour cozy attic ...). 오디오: cozy_sleep_01.mp3 에너지 최고 구간 + 페이드 인/아웃.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ai_motion_attic as M  # noqa: E402
import voxel_attic as V  # noqa: E402

OUT = HERE / "output"
RENDERED = M.RENDERED
SW, SH = 1080, 1920
CROP_W = int(round(M.H * 9 / 16))                # 607 — 1080 높이 전체 사용(상하 잘림 없음)
NAME = "cozy_ep06_short_vertical.mp4"
TOP_TEXT = "Can't sleep? \u2744\ufe0f"
BOTTOM_TEXT = "10-hour cozy attic stargazing loop on our channel \U0001F319"
PAN_CX = (800, 1050)                              # 본편 1920 좌표계 크롭 중심 x: 창가 → 난로 방향 (--pan 으로 변경)
MIN_SEC, MAX_SEC = 15.0, 20.0
BGM = V.BGM_DIR / "cozy_sleep_01.mp3"
FONT_EMOJI = Path(r"C:\Windows\Fonts\seguiemj.ttf")
FONT_TXT = Path(r"C:\Windows\Fonts\segoeuib.ttf")

SHORT_META = {
    "title": "Cozy Voxel Attic Snowfall & Stargazing \U0001F319 (10H Sleep Loop on Channel) #lofi #sleepmusic",
    "desc": ("Can't sleep? Watch the snow fall outside a warm, cozy voxel attic while the fireplace crackles and "
             "the stars drift by.\n\nWatch the full 10-hour stargazing sleep loop on our channel: Cozy Block Lofi\n\n"
             "#lofi #sleepmusic #cozyattic #stargazing #ambient"),
    "tags": "#lofi #sleepmusic #cozyattic #stargazing #ambient",
    "pinned": "Full 10-hour loop is on our channel. Sweet dreams \U0001F319",
}
SHORT_METAS = {
    "stargaze_10h": SHORT_META,
    "aurora_tent_10h": {
        "title": "Cozy Snow Tent Under the Aurora \U0001F319 (10H Sleep Loop on Channel) #lofi #sleepmusic",
        "desc": ("Can't sleep? Rest beside a warm little tent in the snow while emerald and violet aurora drift "
                 "overhead and a small campfire glows.\n\nWatch the full 10-hour snowy tent & aurora sleep loop on "
                 "our channel: Cozy Block Lofi\n\n#lofi #sleepmusic #aurora #cozytent #ambient"),
        "tags": "#lofi #sleepmusic #aurora #cozytent #ambient",
        "pinned": "Full 10-hour loop is on our channel. Sweet dreams \U0001F319",
    },
}
log = V.log


def text_layer(lines_text: str, size: int, max_w: int) -> Image.Image:
    """RGBA 한 장(그림자 포함). 이모지 폰트가 없으면 이모지 글자는 뺀다. 폭 넘치면 2줄로 자동 줄바꿈."""
    has_emoji = FONT_EMOJI.exists()
    txt = lines_text if has_emoji else "".join(c for c in lines_text if ord(c) < 0x2000).strip()
    font = ImageFont.truetype(str(FONT_TXT), size)
    words, lines, cur = txt.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if font.getlength(t) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    lh = int(size * 1.35)
    im = Image.new("RGBA", (max_w + 80, lh * len(lines) + 40), (0, 0, 0, 0))
    for layer, off, fill in (("shadow", 4, (0, 0, 0, 200)), ("main", 0, (255, 248, 235, 255))):
        d = ImageDraw.Draw(im)
        for i, ln in enumerate(lines):
            body = "".join(c for c in ln if ord(c) < 0x2000 or ord(c) in (0x2019,))
            emo = "".join(c for c in ln if ord(c) >= 0x2000 and ord(c) != 0x2019) if has_emoji else ""
            w_body = font.getlength(body)
            tw = w_body + (size * 1.3 if emo else 0)
            x0, y0 = (im.width - tw) / 2 + off, 10 + i * lh + off
            d.text((x0, y0), body, font=font, fill=fill)
            if emo:
                try:
                    ef = ImageFont.truetype(str(FONT_EMOJI), int(size * 0.95))
                    if layer == "main":
                        d.text((x0 + w_body + size * 0.15, y0), emo.replace("\ufe0f", ""), font=ef, embedded_color=True)
                except OSError:
                    pass
    return im


def overlay(frame: np.ndarray, layer: Image.Image, cy: int) -> None:
    a = np.asarray(layer)
    h, w = a.shape[:2]
    x0, y0 = (SW - w) // 2, int(cy - h / 2)
    y0, y1 = max(0, y0), min(SH, y0 + h)
    x0c, x1 = max(0, x0), min(SW, x0 + w)
    sub = a[y0 - int(cy - h / 2):y1 - int(cy - h / 2), x0c - x0:x1 - x0]
    al = sub[..., 3:4].astype(np.float32) / 255.0
    frame[y0:y1, x0c:x1] = (frame[y0:y1, x0c:x1] * (1 - al) + sub[..., 2::-1] * al).astype(np.uint8)


def vignette_band(frame: np.ndarray, y0: int, y1: int, top: bool) -> None:
    """자막 영역을 살짝 어둡게(가독성). 위/아래 가장자리로 갈수록 진하게."""
    h = y1 - y0
    g = np.linspace(0.55, 0.0, h) if top else np.linspace(0.0, 0.55, h)
    frame[y0:y1] = (frame[y0:y1] * (1 - g[:, None, None])).astype(np.uint8)


def pick_highlight(sec: float) -> float:
    """cozy_sleep_01.mp3 에서 RMS 가 가장 큰 sec 길이 구간의 시작 초 (앞뒤 5% 제외)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(BGM), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True)
    x = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)
    if len(x) < int(8000 * (sec + 2)):
        return 0.0
    e = np.convolve(x * x, np.ones(8000, dtype=np.float32), mode="valid")[::8000]   # 1초 단위 에너지
    k = int(sec)
    csum = np.concatenate([[0], np.cumsum(e)])
    win = csum[k:] - csum[:-k]
    lo, hi = int(len(win) * 0.05), max(int(len(win) * 0.95), int(len(win) * 0.05) + 1)
    return float(lo + int(np.argmax(win[lo:hi])))


def main_frames(path: Path, n: int, fps: int) -> list[np.ndarray]:
    """--main mp4 의 앞부분을 쇼츠 fps 로 n장 (원본이 짧으면 순방향 반복). 1920x1080 으로 맞춘다."""
    cap = cv2.VideoCapture(str(path))
    src_fps = cap.get(cv2.CAP_PROP_FPS) or float(fps)
    got: list[np.ndarray] = []
    need = int(np.ceil(n * src_fps / fps)) + 1
    while len(got) < need:
        ok, f = cap.read()
        if not ok:
            break
        got.append(cv2.resize(f, (M.W, M.H), interpolation=cv2.INTER_LANCZOS4))
    cap.release()
    if not got:
        raise SystemExit(f"영상을 읽을 수 없음: {path}")
    return [got[int(i * src_fps / fps) % len(got)] for i in range(n)]


def frame_at(C, i: int, n: int, fps: int, pan: tuple[int, int], layers) -> np.ndarray:
    """C: ep06 합성기(M.Comp) 또는 --main 에서 읽은 프레임 리스트."""
    t = i / fps
    f = C[i] if isinstance(C, list) else M.render_frame(C, t, V.PREVIEW_SEC, V.PREVIEW_DAWN_SEC)   # 1920x1080 BGR
    p = i / max(1, n - 1)
    cx = pan[0] + (pan[1] - pan[0]) * (p * p * (3 - 2 * p))               # smoothstep 패닝
    x0 = int(round(min(max(cx - CROP_W / 2, 0), M.W - CROP_W)))
    out = cv2.resize(f[:, x0:x0 + CROP_W], (SW, SH), interpolation=cv2.INTER_CUBIC)
    vignette_band(out, 0, 420, True)
    vignette_band(out, SH - 520, SH, False)
    a = min(1.0, t / 0.8) if t < 0.8 else 1.0                              # 자막 0.8초 페이드인
    if a >= 1.0:
        overlay(out, layers[0], 250)
        overlay(out, layers[1], SH - 300)
    else:
        tmp = out.copy()
        overlay(tmp, layers[0], 250)
        overlay(tmp, layers[1], SH - 300)
        out = cv2.addWeighted(tmp, a, out, 1 - a, 0)
    return out


def build_short(sec: float = 18.0, out: Path | None = None, fps: int = 24, pan: tuple[int, int] = PAN_CX,
                nvenc: bool = True, upload: bool = True, main_video: Path | None = None,
                top: str = TOP_TEXT, bottom: str = BOTTOM_TEXT, meta_key: str = "stargaze_10h") -> dict:
    """본편 하이라이트 → 1080x1920 영문 쇼츠 1편 + 영문 메타. 반환: 리포트 dict."""
    assert MIN_SEC <= sec <= MAX_SEC, f"쇼츠 길이는 {MIN_SEC:.0f}~{MAX_SEC:.0f}초"
    OUT.mkdir(exist_ok=True)
    out = Path(out or OUT / NAME)
    if not BGM.exists() and (V.DRIVE_QUEUE / BGM.name).exists():
        BGM.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(V.DRIVE_QUEUE / BGM.name, BGM)
    if not BGM.exists():
        raise SystemExit(f"BGM 없음: {BGM}")
    start = pick_highlight(sec)
    n = int(round(sec * fps))
    C = main_frames(Path(main_video), n, fps) if main_video else M.Comp()
    layers = (text_layer(top, 92, 900), text_layer(bottom, 54, 900))
    enc = (["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "0"] if nvenc
           else ["-c:v", "libx264", "-preset", "medium", "-crf", "18"])
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{SW}x{SH}", "-r", str(fps), "-i", "-",
           "-ss", f"{start:.2f}", "-t", f"{sec:.2f}", "-i", str(BGM), *enc, "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-af", f"afade=t=in:d=1.5,afade=t=out:st={sec - 2.5:.2f}:d=2.5",
           "-t", f"{sec:.2f}", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        proc.stdin.write(frame_at(C, i, n, fps, pan, layers).tobytes())
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0 or not out.exists():
        raise SystemExit(f"쇼츠 렌더 실패 rc={rc} (NVENC 문제면 --cpu)")
    cv2.imwrite(str(out.with_suffix(".check.png")), frame_at(C, n // 2, n, fps, pan, layers))
    meta = out.with_name(out.stem + "_meta.txt")
    meta.write_text(build_short_meta(key=meta_key), encoding="utf-8")
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,duration",
                                       "-of", "json", str(out)], capture_output=True, text=True).stdout or "{}")
    rep = {"work_order": "#130" if main_video else "#106", "main": str(main_video) if main_video else None,
           "text": [top, bottom], "output": str(out), "meta": str(meta), "size": [SW, SH], "duration_sec": sec, "bgm": BGM.name,
           "bgm_start_sec": start, "pan_cx": list(pan), "language": "English", "channel": "Cozy Block Lofi",
           "ffprobe": probe, "elapsed_sec": round(time.time() - t0, 1), "made_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "upload_cmd": upload_cmd(out, meta)}
    out.with_name(out.stem + "_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if upload and RENDERED.parent.exists():
        RENDERED.mkdir(parents=True, exist_ok=True)
        for p_ in (out, meta):
            shutil.copy2(p_, RENDERED / p_.name)
    log(f"쇼츠 완료: {out} ({sec:.0f}초, {rep['elapsed_sec']}s)")
    log("업로드: " + " ".join(rep["upload_cmd"]))
    return rep


def build_short_meta(full_url: str | None = None, key: str = "stargaze_10h") -> str:
    m = dict(SHORT_METAS[key])
    if full_url:                       # #112: 설명란·고정댓글에 10시간 본편 링크
        m["desc"] = f"Full 10-hour version: {full_url}\n\n{m['desc']}"
        m["pinned"] = f"Full 10-hour loop: {full_url}\nSweet dreams \U0001F319"
    assert len(m["title"]) <= 100
    for s in (m["title"], m["desc"], m["pinned"]):
        assert not any("\uac00" <= c <= "\ud7a3" for c in s), "영문만 허용 (한글 금지)"
    return (f"[제목]\n{m['title']}\n\n[설명]\n{m['desc']}\n\n[해시태그]\n{m['tags']}\n\n"
            f"[태그]\n{', '.join(x.lstrip('#') for x in m['tags'].split())}\n\n[언어]\nEnglish\n\n[고정댓글]\n{m['pinned']}\n")


def upload_cmd(video: Path, meta: Path) -> list[str]:
    return ["python", "youtube_uploader.py", "--channel", "Cozy Block Lofi",
            "--video", str(video), "--meta", str(meta), "--instrumental"]


def upload(video: Path) -> int:
    meta = video.with_name(video.stem + "_meta.txt")
    return subprocess.call(upload_cmd(video, meta), cwd=str(HERE.parent))


def selftest() -> None:
    meta = build_short_meta()
    assert "[언어]\nEnglish" in meta and "#lofi" in meta
    assert CROP_W * 16 == M.H * 9 or abs(CROP_W / M.H - 9 / 16) < 0.002
    layers = (text_layer(TOP_TEXT, 92, 900), text_layer(BOTTOM_TEXT, 54, 900))
    fr = np.zeros((SH, SW, 3), np.uint8)
    overlay(fr, layers[0], 250)
    overlay(fr, layers[1], SH - 300)
    assert fr.sum() > 0
    print("selftest OK")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["build", "upload", "selftest"])
    ap.add_argument("video", nargs="?", type=Path)
    ap.add_argument("--sec", type=float, default=18.0)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--pan", default=f"{PAN_CX[0]},{PAN_CX[1]}", help="크롭 중심 x 시작,끝 (1920 좌표)")
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--name", default=NAME, help="output/ 아래 출력 파일명 (--out 이 우선)")
    ap.add_argument("--top", default=TOP_TEXT)
    ap.add_argument("--bottom", default=BOTTOM_TEXT)
    ap.add_argument("--main", type=Path, default=None, help="세로 크롭 원본 mp4 (없으면 ep06 합성 화면)")
    ap.add_argument("--meta-key", default="stargaze_10h", choices=sorted(SHORT_METAS))
    ap.add_argument("--no-upload", action="store_true", help="드라이브 복사 안 함")
    a = ap.parse_args()
    if a.mode == "selftest":
        return selftest()
    if a.mode == "upload":
        raise SystemExit(upload(a.video))
    p0, p1 = (int(x) for x in a.pan.split(","))
    build_short(a.sec, a.out or OUT / a.name, pan=(p0, p1), nvenc=not a.cpu, upload=not a.no_upload,
                main_video=a.main, top=a.top, bottom=a.bottom, meta_key=a.meta_key)


if __name__ == "__main__":
    main()
