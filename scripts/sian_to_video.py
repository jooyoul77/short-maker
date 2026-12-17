#!/usr/bin/env python3
"""시안(shots.json + text-overlays.json) -> 실제 .mp4 직행 조립기 (`sian_to_video` v1).

`shotkit_sian` 이 만든 시안(HTML 스토리보드)과 렌더된 영상 사이의 빈 구간을 채운다.
    shots.json + text-overlays.json  ->  컷별 정지/분할/클립 + Wan2.2 모션(또는 켄번즈)
                                      + Edge TTS 음성 + 자막(한글 폰트 PNG) + 효과음  ->  .mp4

설계 원칙
- 클로드 개입 없이 `python scripts/sian_to_video.py ...` 한 번으로 끝난다(0원).
- 어떤 시안이든 받는다. 샷/비트에서 그림을 자동으로 고르고, `--visuals` 로 컷별로 덮어쓴다.
- 모델·GPU 가 없어도 실패하지 않는다: Wan2.2 가 안 되면 같은 자리에서 켄번즈(ffmpeg)로 폴백하고
  `report.json` 의 `motion[i].fallback` 에 이유를 남긴다.
- 실패는 조용히 넘기지 않는다: 게이트(G1~G6) 전부 통과해야 종료 코드 0.
- 업로드는 하지 않는다(파일만 만든다). `--drive-dir` 를 주면 mp4·grid·srt·report 를 그 폴더로 복사만 한다.

예)
  # 시안만 확인 (렌더 없음)
  python scripts/sian_to_video.py --shots docs/sian/shots.json --dry-run
  # 실제 조립 (Wan2.2 자동, 드라이브 복사)
  python scripts/sian_to_video.py --shots docs/sian/shots.json \
      --overlays docs/sian/text-overlays.json --visuals docs/sian/visuals.json \
      --real-dir kits/entrance_curtain_v1 --out-dir D:/cache/sian_video/rabbit_entrance

`--visuals` 파일(선택)
  {"shot_01": {"pose": "pose_01_entrance_guard", "i2v_prompt": "...", "camera": "push_in"},
   "shot_03": {"real": "short_20_before_detail.png"},
   "shot_04": {"split": ["short_20_before.png", "short_20_after.png"], "labels": ["전", "후"]},
   "shot_05": {"clip": "output/i2v/clip05.mp4"}}
  최상위가 {"shots": {...}} 여도 된다. 같은 키를 shots.json 샷 안에 직접 넣어도 된다.

샷 키(자동 선택보다 우선): image · asset · pose · real · split · clip · i2v_prompt · camera
자동 선택: beat 가 reframe/proof 이고 `--real-dir` 가 있으면 실사 사진(2장 이상이면 분할),
그 밖에는 `--character` 의 poses/ 에서 beat 순서대로 고른다(hook→첫 장, pain→둘째, cta→마지막).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:          # scripts/ 로 실행해도 studio·ai_gateway 를 import 한다
    sys.path.insert(0, str(ROOT))

SCHEMA = "sian_to_video_v1"
DEFAULT_VOICE = "ko-KR-SunHiNeural"
DEFAULT_RATE = "+8%"
INK = (46, 42, 38)            # #2E2A26
ACCENT = (225, 104, 60)       # #E1683C
CREAM = (251, 246, 238)       # #FBF6EE
SIZE_PX = {"display": 104, "headline": 78, "body": 56}
CAMERA = {"push": "push_in", "push_in": "push_in", "static": "static", "locked_off": "locked_off",
          "handheld": "handheld", "pull": "pull_out", "pull_out": "pull_out",
          "pan": "pan_right", "pan_left": "pan_left", "pan_right": "pan_right",
          "tilt": "tilt_up", "orbit": "orbit"}
BEAT_SFX = {"hook": "ding", "pain": "whoosh", "reframe": "snap", "proof": "snap", "cta": "ding", "solution": "pop"}
FONT_CANDIDATES = (
    "assets/studio_kit/fonts/Jua-Regular.ttf",
    "assets/fonts/Jua-Regular.ttf",
    "C:/Windows/Fonts/Jua-Regular.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "C:/Windows/Fonts/NanumGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
I2V_MODEL = "wan2_2_5b"
I2V_SIZE = (480, 832)         # #385c 실측: 12GB 에서 54초/2초 클립


# --------------------------------------------------------------------- 공통
def log(msg: str) -> None:
    print(f"[sian] {msg}", flush=True)


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def ffmpeg_bin() -> str:
    return os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg") or "ffmpeg"


def ffprobe_bin() -> str:
    return os.environ.get("FFPROBE_BIN") or shutil.which("ffprobe") or "ffprobe"


def ffprobe(path: Path) -> dict:
    cmd = [ffprobe_bin(), "-v", "error", "-show_entries",
           "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size",
           "-of", "json", str(path)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 or not p.stdout.strip():
        return {}
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return {}


def media_duration(path: Path) -> float:
    try:
        return float((ffprobe(path).get("format") or {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        return 0.0


def run_ffmpeg(args: list[str], *, what: str = "ffmpeg", timeout: int = 1800) -> subprocess.CompletedProcess:
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error", *args]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        tail = (p.stderr or "").strip().splitlines()[-8:]
        raise RuntimeError(f"{what} 실패(rc={p.returncode}): " + " | ".join(tail))
    return p


def _posix(p: Path | str) -> str:
    return Path(p).as_posix()


# --------------------------------------------------------------------- 시안 읽기
@dataclass
class Shot:
    id: str
    index: int
    start: float
    end: float
    beat: str = ""
    framing: str = ""
    motion: str = ""
    subject: str = ""
    vo: str = ""
    sfx: str = ""
    raw: dict = field(default_factory=dict)

    @property
    def dur(self) -> float:
        return max(0.2, self.end - self.start)


def parse_shots(shots: dict) -> list[Shot]:
    items = shots.get("shots")
    if not isinstance(items, list) or not items:
        raise ValueError("shots.json 에 shots 배열이 없습니다")
    out: list[Shot] = []
    cursor = 0.0
    for i, s in enumerate(items):
        if not isinstance(s, dict):
            raise ValueError(f"shots[{i}] 가 객체가 아닙니다")
        sid = str(s.get("id") or f"shot_{i + 1:02d}")
        start = s.get("start")
        end = s.get("end")
        if start is None or end is None:
            start = cursor
            end = cursor + float(s.get("duration") or 3.0)
        start, end = float(start), float(end)
        if end <= start:
            raise ValueError(f"{sid}: end({end}) 가 start({start}) 보다 작거나 같습니다")
        cursor = end
        out.append(Shot(id=sid, index=i, start=start, end=end, beat=str(s.get("beat") or ""),
                        framing=str(s.get("framing") or ""), motion=str(s.get("motion") or ""),
                        subject=str(s.get("subject") or ""), vo=str(s.get("vo") or ""),
                        sfx=str(s.get("sfx") or ""), raw=s))
    return out


def parse_overlays(overlays: dict | None) -> dict[str, dict]:
    if not overlays:
        return {}
    items = overlays.get("overlays")
    if not isinstance(items, list):
        return {}
    out: dict[str, dict] = {}
    for i, o in enumerate(items):
        if not isinstance(o, dict):
            continue
        sid = str(o.get("shot_id") or "")
        if sid:
            out[sid] = o
        out.setdefault(f"#{i}", o)
    return out


# --------------------------------------------------------------------- 그림 고르기
def _pose_files(character_dir: Path) -> list[Path]:
    poses = character_dir / "poses"
    if poses.is_dir():
        found = sorted([p for p in poses.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")])
        if found:
            return found
    sheet = character_dir / "sheet.png"
    return [sheet] if sheet.is_file() else []


def _match_pose(poses: list[Path], key: str, index: int) -> Path | None:
    if key:
        # 1) 파일 이름 그대로 / 2) 부분 일치 / 3) 숫자(1부터)
        for p in poses:
            if p.stem == key or p.name == key:
                return p
        stem = Path(key).stem
        for p in poses:
            if stem and stem in p.stem:
                return p
        if key.isdigit():
            n = int(key) - 1
            if 0 <= n < len(poses):
                return poses[n]
        return None
    if not poses:
        return None
    return poses[min(index, len(poses) - 1)]


def resolve_visual(shot: Shot, *, spec: dict, asset_kit: Path | None, character: str,
                   real_dir: Path | None, real_cursor: int) -> dict:
    """샷 하나의 그림 계획. 반환: {"kind": still|split|clip, "sources": [Path], "labels": [...]}"""
    s = {**shot.raw, **(spec or {})}

    def _path(v) -> Path:
        p = Path(str(v))
        return p if p.is_absolute() else (ROOT / p)

    if s.get("clip"):
        return {"kind": "clip", "sources": [_path(s["clip"])], "labels": [], "origin": "clip"}
    if s.get("split"):
        vals = s["split"] if isinstance(s["split"], list) else [s["split"]]
        return {"kind": "split", "sources": [_path(v) for v in vals],
                "labels": list(s.get("labels") or []), "origin": "split"}
    if s.get("image"):
        return {"kind": "still", "sources": [_path(s["image"])], "labels": [], "origin": "image"}
    if s.get("real"):
        base = real_dir or ROOT
        p = Path(str(s["real"]))
        return {"kind": "still", "sources": [p if p.is_absolute() else base / p], "labels": [], "origin": "real"}
    if s.get("asset") or s.get("pose"):
        cid = str(s.get("asset") or character)
        cdir = (asset_kit or (ROOT / "assets/studio_kit")) / "characters" / cid
        poses = _pose_files(cdir)
        hit = _match_pose(poses, str(s.get("pose") or ""), shot.index)
        return {"kind": "still", "sources": [hit] if hit else [], "labels": [], "origin": f"asset:{cid}"}

    # 자동: 실사 컷(reframe/proof) -> real_dir 사진
    if shot.beat in ("reframe", "proof") and real_dir and real_dir.is_dir():
        photos = sorted([p for p in real_dir.iterdir()
                         if p.suffix.lower() in (".png", ".jpg", ".jpeg") and p.is_file()])
        if photos:
            if shot.beat == "proof" and len(photos) >= 2:
                pair = photos[real_cursor % len(photos):] + photos[:real_cursor % len(photos)]
                labels = [("후" if "after" in p.stem else "전") for p in pair[:2]]
                return {"kind": "split", "sources": pair[:2], "labels": labels, "origin": "auto:real-split"}
            p = photos[real_cursor % len(photos)]
            return {"kind": "still", "sources": [p], "labels": [], "origin": "auto:real"}

    # 자동: 캐릭터 포즈
    cdir = (asset_kit or (ROOT / "assets/studio_kit")) / "characters" / character
    poses = _pose_files(cdir)
    if poses:
        hit = _match_pose(poses, str(s.get("pose") or ""), shot.index)
        if hit:
            return {"kind": "still", "sources": [hit], "labels": [], "origin": "auto:asset"}
    return {"kind": "still", "sources": [], "labels": [], "origin": "none"}


# --------------------------------------------------------------------- 이미지 합성
def _font(path: str | None, size: int):
    from PIL import ImageFont
    if path and Path(path).is_file():
        return ImageFont.truetype(str(path), size)
    for cand in FONT_CANDIDATES:
        p = Path(cand) if Path(cand).is_absolute() else ROOT / cand
        if p.is_file():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def find_font(explicit: str | None = None) -> str | None:
    if explicit and Path(explicit).is_file():
        return explicit
    for cand in FONT_CANDIDATES:
        p = Path(cand) if Path(cand).is_absolute() else ROOT / cand
        if p.is_file():
            return str(p)
    return None


def _cover(img, w: int, h: int):
    """비율 유지 크롭(가운데) -> w×h."""
    from PIL import Image
    sw, sh = img.size
    scale = max(w / sw, h / sh)
    nw, nh = max(w, int(round(sw * scale))), max(h, int(round(sh * scale)))
    img = img.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - w) // 2, (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def compose_still(src: Path, out: Path, w: int, h: int) -> Path:
    from PIL import Image
    img = Image.open(src).convert("RGB")
    _cover(img, w, h).save(out, quality=95)
    return out


def compose_split(sources: list[Path], out: Path, w: int, h: int, labels: list[str] | None = None) -> Path:
    from PIL import Image, ImageDraw
    half = w // 2
    canvas = Image.new("RGB", (w, h), CREAM)
    for i, src in enumerate(sources[:2]):
        img = _cover(Image.open(src).convert("RGB"), half - 4, h)
        canvas.paste(img, (i * (half + 8), 0))
    draw = ImageDraw.Draw(canvas, "RGBA")
    draw.rectangle([half - 4, 0, half + 4, h], fill=CREAM)
    font = _font(find_font(), max(34, int(w * 0.045)))
    for i, text in enumerate((labels or [])[:2]):
        if not text:
            continue
        pad = int(w * 0.018)
        box = draw.textbbox((0, 0), text, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        x = i * (half + 8) + pad
        y = int(h * 0.055)
        draw.rounded_rectangle([x, y, x + tw + pad * 2, y + th + pad * 2], radius=pad,
                               fill=(251, 246, 238, 225))
        draw.text((x + pad, y + pad - box[1]), text, font=font, fill=INK + (255,))
    canvas.save(out, quality=95)
    return out


# --------------------------------------------------------------------- 자막 PNG
def _wrap(words: list[tuple[str, bool]], font, draw, max_w: int) -> list[list[tuple[str, bool]]]:
    lines: list[list[tuple[str, bool]]] = []
    cur: list[tuple[str, bool]] = []
    cur_w = 0.0
    space = draw.textlength(" ", font=font)
    for word, emph in words:
        wlen = draw.textlength(word, font=font)
        if wlen > max_w:                      # 한 단어가 한 줄보다 김 -> 글자 단위로 쪼갠다
            if cur:
                lines.append(cur)
                cur, cur_w = [], 0.0
            chunk = ""
            for ch in word:
                if draw.textlength(chunk + ch, font=font) > max_w and chunk:
                    lines.append([(chunk, emph)])
                    chunk = ch
                else:
                    chunk += ch
            if chunk:
                cur, cur_w = [(chunk, emph)], draw.textlength(chunk, font=font)
            continue
        add = wlen + (space if cur else 0)
        if cur and cur_w + add > max_w:
            lines.append(cur)
            cur, cur_w = [(word, emph)], wlen
        else:
            cur.append((word, emph))
            cur_w += add
    if cur:
        lines.append(cur)
    return lines


def _emph_words(text: str, emphasis: str) -> list[tuple[str, bool]]:
    emph = [e for e in re.split(r"\s+", emphasis or "") if e]
    out = []
    for w in re.split(r"\s+", text.strip()):
        if not w:
            continue
        hit = any(e and (e in w or w in e) for e in emph)
        out.append((w, hit))
    return out


# Jua 같은 한글 폰트에 없는 기호는 두부(□)로 나온다 -> 있는 글자로 바꾼다
GLYPH_FALLBACK = {"→": ">", "←": "<", "↑": "^", "↓": "v", "·": ".", "…": "...", "‘": "'", "’": "'",
                  "“": '"', "”": '"', "—": "-", "–": "-", "▶": ">", "●": "o", "○": "o", "□": "[]",
                  "※": "*", "™": "TM", "★": "*", "☆": "*"}
_CMAP_CACHE: dict[str, set] = {}


def _font_cmap(font_path: str | None) -> set | None:
    if not font_path:
        return None
    if font_path in _CMAP_CACHE:
        return _CMAP_CACHE[font_path]
    try:
        from fontTools.ttLib import TTFont
        cmap = set(TTFont(font_path).getBestCmap())
    except Exception:  # noqa: BLE001  fontTools 없으면 검사 없이 그대로 쓴다
        cmap = None
    _CMAP_CACHE[font_path] = cmap
    return cmap


def sanitize_text(text: str, font_path: str | None) -> str:
    cmap = _font_cmap(font_path)
    if cmap is None:
        return text
    out = []
    for ch in text:
        if ch in " \t\n" or ord(ch) in cmap:
            out.append(ch)
        else:
            out.append(GLYPH_FALLBACK.get(ch, ""))
    return "".join(out)


def render_overlay_png(overlay: dict, out: Path, w: int, h: int, font_path: str | None = None,
                       scale: float = 1.0) -> Path:
    """시안의 on_screen_text 를 투명 PNG 한 장으로 굽는다(kicker + 본문 + 강조색)."""
    from PIL import Image, ImageDraw
    content = sanitize_text(str(overlay.get("content") or "").strip(), font_path)
    kicker = sanitize_text(str(overlay.get("kicker") or "").strip(), font_path)
    size_key = str(overlay.get("size") or "headline")
    position = str(overlay.get("position") or "lower-third")
    color = _hex(overlay.get("color"), INK)
    emphasis = sanitize_text(str(overlay.get("emphasis") or ""), font_path)

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if not content and not kicker:
        img.save(out)
        return out

    base = int(SIZE_PX.get(size_key, SIZE_PX["headline"]) * scale)
    font = _font(font_path, base)
    kfont = _font(font_path, max(24, int(base * 0.40)))
    max_w = int(w * 0.86)

    lines = _wrap(_emph_words(content, emphasis), font, draw, max_w) if content else []
    line_h = int(base * 1.22)
    kbox = draw.textbbox((0, 0), kicker, font=kfont) if kicker else (0, 0, 0, 0)
    k_h = (kbox[3] - kbox[1]) if kicker else 0
    block_h = k_h + (int(base * 0.32) if kicker else 0) + line_h * len(lines)
    top = int(h * 0.34 - block_h / 2) if position == "center" else int(h * 0.70)

    # kicker: 강조 점 + 작은 글씨
    y = top
    if kicker:
        kw = draw.textlength(kicker, font=kfont)
        x = (w - kw) / 2
        draw.ellipse([x - int(base * 0.22), y + k_h * 0.45, x - int(base * 0.10), y + k_h * 0.45 + int(base * 0.12)],
                     fill=ACCENT + (255,))
        _text_shadow(draw, (x, y - kbox[1]), kicker, kfont, color)
        y += k_h + int(base * 0.32)

    for line in lines:
        text_w = sum(draw.textlength(t, font=font) for t, _ in line) + draw.textlength(" ", font=font) * (len(line) - 1)
        x = (w - text_w) / 2
        for word, emph in line:
            if emph:
                _text_shadow(draw, (x, y), word, font, ACCENT)
            else:
                _text_shadow(draw, (x, y), word, font, color)
            x += draw.textlength(word, font=font) + draw.textlength(" ", font=font)
        y += line_h
    img.save(out)
    return out


def _text_shadow(draw, xy, text: str, font, fill) -> None:
    x, y = xy
    for dx, dy in ((3, 3), (2, 2), (0, 3)):
        draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0, 110))
    draw.text((x, y), text, font=font, fill=fill + (255,))


def _hex(value, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    s = str(value or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            return fallback
    return fallback


# --------------------------------------------------------------------- 모션
def kenburns_filter(preset: str, duration: float, fps: int, w: int, h: int) -> str:
    """정지 사진에 카메라 움직임만 준다 (ai_gateway 켄번즈 폴백과 같은 식)."""
    table = {"static": (1.0, 1.03, 0, 0), "push_in": (1.0, 1.18, 0, 0), "pull_out": (1.18, 1.0, 0, 0),
             "pan_left": (1.12, 1.12, 1, 0), "pan_right": (1.12, 1.12, -1, 0), "tilt_up": (1.12, 1.12, 0, 1),
             "orbit": (1.05, 1.15, -1, 0), "handheld": (1.06, 1.08, 0, 0), "locked_off": (1.0, 1.0, 0, 0)}
    z0, z1, dx, dy = table.get(preset, table["static"])
    n = max(1, int(round(duration * fps)))
    z = f"({z0}+({z1}-{z0})*on/{n})"
    x = f"(iw-iw/zoom)/2+({dx})*(iw-iw/zoom)/2*(2*on/{n}-1)"
    y = f"(ih-ih/zoom)/2+({dy})*(ih-ih/zoom)/2*(1-2*on/{n})"
    return (f"scale={w * 3}:{h * 3}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={w * 3}:{h * 3},zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps={fps},format=yuv420p")


def kenburns_clip(still: Path, out: Path, duration: float, w: int, h: int, fps: int, preset: str) -> Path:
    run_ffmpeg(["-loop", "1", "-i", _posix(still), "-vf", kenburns_filter(preset, duration, fps, w, h),
                "-t", f"{duration:.3f}", "-r", str(fps), "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "18", "-pix_fmt", "yuv420p", _posix(out)], what="켄번즈 클립")
    return out


def _comfy_ready(timeout: int = 420) -> tuple[bool, str]:
    """ComfyUI 를 켠다. 실패해도 예외를 올리지 않고 (False, 이유) 를 돌려준다."""
    try:
        from studio import worker  # noqa: PLC0415
    except Exception as e:  # noqa: BLE001
        return False, f"studio.worker import 실패: {type(e).__name__}: {e}"
    try:
        if worker.comfy_up():
            return True, "이미 켜져 있음"
    except Exception as e:  # noqa: BLE001
        return False, f"comfy_up 실패: {e}"
    try:
        fh = open(worker.LOG_DIR / "comfyui.log", "ab") if hasattr(worker, "LOG_DIR") else None
        worker.ensure_comfy(fh, wait=timeout)
        return True, "자동 기동"
    except Exception as e:  # noqa: BLE001
        return False, f"ComfyUI 기동 실패: {type(e).__name__}: {str(e)[:200]}"


def wan_available() -> tuple[bool, str]:
    try:
        from ai_gateway import registry  # noqa: PLC0415
        model = registry.get(I2V_MODEL)
        if not model.get("installed"):
            return False, f"{I2V_MODEL} 모델 미설치"
        return True, "설치됨"
    except Exception as e:  # noqa: BLE001
        return False, f"registry 조회 실패: {type(e).__name__}: {e}"


def i2v_clip(still: Path, out: Path, *, prompt: str, duration: float, camera: str,
             log_path: Path | None = None, timeout: int = 420) -> dict:
    """Wan2.2 TI2V 5B fp8 로 2초 클립. 실패하면 {"ok": False, "error": ...} (예외 없음)."""
    t0 = time.time()
    ok, why = wan_available()
    if not ok:
        return {"ok": False, "error": why, "seconds": round(time.time() - t0, 1)}
    ok, why = _comfy_ready(timeout)
    if not ok:
        return {"ok": False, "error": why, "seconds": round(time.time() - t0, 1)}
    try:
        from PIL import Image  # noqa: PLC0415
        from ai_gateway import registry  # noqa: PLC0415
        from ai_gateway.adapters import comfyui_video as cv  # noqa: PLC0415
        from ai_gateway.adapters.base import VideoRequest  # noqa: PLC0415

        iw, ih = I2V_SIZE
        start = out.with_name(out.stem + "_start.png")
        _cover(Image.open(still).convert("RGB"), iw, ih).save(start)
        model = registry.get(I2V_MODEL)

        # 12GB VRAM: UNETLoader weight_dtype 를 fp8 로 (모델 기본값은 fp16)
        orig = cv.build_workflow

        def _patched(m, req, image_name):
            graph = orig(m, req, image_name)
            for node in graph.values():
                if isinstance(node, dict) and node.get("class_type") == "UNETLoader":
                    node.setdefault("inputs", {})["weight_dtype"] = "fp8_e4m3fn"
            return graph

        cv.build_workflow = _patched  # type: ignore[assignment]
        try:
            req = VideoRequest(model=I2V_MODEL, start_image=str(start), prompt=prompt,
                               camera_preset=camera or "push_in", duration_sec=duration,
                               seed=402, width=iw, height=ih, fps=24, steps=20,
                               out_path=str(out), timeout_sec=min(900, timeout * 2))
            res = cv.ComfyVideoAdapter().generate(model, req)
        finally:
            cv.build_workflow = orig  # type: ignore[assignment]
        return {"ok": bool(res.ok), "error": res.error, "seconds": round(time.time() - t0, 1),
                "path": res.path, "frames": (res.extra or {}).get("frames"),
                "vram_mb": res.peak_vram_mb, "tries": (res.extra or {}).get("tries")}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}",
                "seconds": round(time.time() - t0, 1)}


# --------------------------------------------------------------------- 음성·효과음
def tts_line(text: str, out_mp3: Path, voice: str, rate: str, log_path: Path | None = None) -> dict:
    if not text.strip():
        return {"ok": False, "error": "빈 대사"}
    try:
        from studio.pipeline import tts as tts_mod  # noqa: PLC0415
        tts_mod.synth_with_retry(text, voice, rate, out_mp3)
        return {"ok": out_mp3.is_file(), "seconds": media_duration(out_mp3), "error": None}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "seconds": 0.0}


def fit_audio(src: Path, out: Path, target: float) -> dict:
    """대사를 컷 길이에 맞춘다: 1.35배까지 빠르게, 그보다 길면 끝을 자른다."""
    dur = media_duration(src)
    if dur <= 0:
        return {"ok": False, "error": "길이 0", "atempo": 1.0, "trim": False}
    atempo, trim = 1.0, False
    if dur > target and target > 0.1:
        need = dur / target
        atempo = min(1.35, need)
        trim = need > 1.35
    args = ["-i", _posix(src)]
    filters = []
    if atempo != 1.0:
        filters.append(f"atempo={atempo:.4f}")
    if trim:
        filters.append(f"atrim=0:{max(0.1, target - 0.05):.3f}")
    if filters:
        args += ["-filter:a", ",".join(filters)]
    args += ["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", _posix(out)]
    run_ffmpeg(args, what="음성 길이 맞춤")
    return {"ok": True, "atempo": round(atempo, 3), "trim": trim, "seconds": media_duration(out)}


def sfx_path(kind: str) -> Path | None:
    try:
        from studio.pipeline import sfx as sfx_mod  # noqa: PLC0415
        p = sfx_mod.ensure_sfx(kind)
        return Path(p) if Path(p).is_file() else None
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------- 조립
@dataclass
class Ctx:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    work: Path = Path(".")
    font: str | None = None


def build_still_assets(shot: Shot, vis: dict, ctx: Ctx) -> tuple[Path | None, dict]:
    """still/split 이면 1080x1920 배경 PNG 를 만든다."""
    srcs = [p for p in vis["sources"] if p and Path(p).is_file()]
    info = {"kind": vis["kind"], "sources": [str(p) for p in vis["sources"]], "origin": vis.get("origin")}
    if vis["kind"] == "clip":
        info["clip"] = str(vis["sources"][0]) if vis["sources"] else None
        return None, info
    if vis["kind"] == "split":
        if len(srcs) < 2:
            info["error"] = f"분할 컷인데 그림이 {len(srcs)}장뿐"
            return None, info
        out = ctx.work / f"{shot.id}_still.png"
        compose_split(srcs, out, ctx.width, ctx.height, vis.get("labels"))
        info["still"] = str(out)
        return out, info
    if not srcs:
        info["error"] = "그림을 찾지 못함"
        return None, info
    out = ctx.work / f"{shot.id}_still.png"
    compose_still(srcs[0], out, ctx.width, ctx.height)
    info["still"] = str(out)
    return out, info


def plan_shots(shots: list[Shot], *, visuals: dict, asset_kit: Path | None, character: str,
               real_dir: Path | None) -> list[tuple[Shot, dict]]:
    plan, real_cursor = [], 0
    for shot in shots:
        spec = {}
        for key in (shot.id, shot.index, f"#{shot.index}"):
            if key in visuals and isinstance(visuals[key], dict):
                spec = visuals[key]
                break
        vis = resolve_visual(shot, spec=spec, asset_kit=asset_kit, character=character,
                             real_dir=real_dir, real_cursor=real_cursor)
        if vis["kind"] != "clip" and vis.get("origin", "").startswith(("auto:real", "real")):
            real_cursor += 1
        merged = {**shot.raw, **spec}
        vis["camera"] = CAMERA.get(str(merged.get("camera") or shot.motion or "").lower(), "push_in")
        vis["i2v_prompt"] = merged.get("i2v_prompt") or ""
        plan.append((shot, vis))
    return plan


def blend_i2v_shot(clip: Path, still: Path, out: Path, *, duration: float, hold: float,
                   w: int, h: int, fps: int, camera: str, fade: float = 0.35) -> dict:
    """Wan2.2 클립을 컷 앞부분에만 쓰고, 뒤는 같은 정지화면 켄번즈로 이어 붙인다.

    2초 넘게 늘리면 얼굴이 녹는 드리프트가 보여서(402b 실측) 클립은 `hold` 초까지만 쓰고
    나머지는 켄번즈로 채운 뒤 xfade 로 붙인다. 컷이 짧으면 클립만 쓴다.
    """
    clip_dur = media_duration(clip)
    hold = max(0.4, min(float(hold), duration))
    norm = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps}")
    if clip_dur <= 0:
        return {"mode": "kenburns", "reason": "클립 길이 0"}
    if duration <= hold + 0.25 or clip_dur <= hold:
        run_ffmpeg(["-i", _posix(clip), "-an", "-vf", norm, "-t", f"{duration:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                    _posix(out)], what="I2V 클립 정규화")
        return {"mode": "i2v", "hold": round(min(hold, duration), 3), "tail": 0.0,
                "clip_seconds": round(clip_dur, 3)}
    head = out.with_name(out.stem + "_head.mp4")
    tail = out.with_name(out.stem + "_tail.mp4")
    run_ffmpeg(["-i", _posix(clip), "-an", "-vf", norm, "-t", f"{hold:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                _posix(head)], what="I2V 앞부분")
    tail_dur = max(0.4, duration - hold + fade)
    kenburns_clip(still, tail, tail_dur, w, h, fps, camera)
    run_ffmpeg(["-i", _posix(head), "-i", _posix(tail), "-filter_complex",
                f"[0:v]format=yuv420p,settb=AVTB,fps={fps}[a];"
                f"[1:v]scale={w}:{h},setsar=1,format=yuv420p,settb=AVTB,fps={fps}[b];"
                f"[a][b]xfade=transition=fade:duration={fade:.3f}:offset={max(0.0, hold - fade):.3f},"
                f"format=yuv420p[v]",
                "-map", "[v]", "-t", f"{duration:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "18", "-pix_fmt", "yuv420p", _posix(out)], what="I2V+켄번즈 연결")
    return {"mode": "i2v+kenburns", "hold": round(hold, 3), "tail": round(duration - hold, 3),
            "fade": fade, "clip_seconds": round(clip_dur, 3)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="시안(shots.json) -> 영상(.mp4) 직행 조립기")
    ap.add_argument("--shots", required=True, help="shots.json 경로")
    ap.add_argument("--overlays", default=None, help="text-overlays.json 경로")
    ap.add_argument("--visuals", default=None, help="컷별 그림 지정 JSON (선택)")
    ap.add_argument("--out-dir", default=None, help="출력 폴더 (기본 output/sian_video/<이름>)")
    ap.add_argument("--name", default=None, help="출력 파일 이름 (기본: --out-dir 이름)")
    ap.add_argument("--asset-kit", default=None, help="assets/studio_kit 경로")
    ap.add_argument("--character", default="mini_rabbit", help="캐릭터 자산 id")
    ap.add_argument("--real-dir", default=None, help="실사 사진 폴더")
    ap.add_argument("--motion", choices=("auto", "i2v", "still"), default="auto",
                    help="auto: Wan2.2 가능하면 i2v / still: 켄번즈만")
    ap.add_argument("--max-i2v", type=int, default=2, help="Wan2.2 클립 최대 개수")
    ap.add_argument("--i2v-seconds", type=float, default=2.0, help="클립 1개 길이(초)")
    ap.add_argument("--i2v-hold", type=float, default=1.3,
                    help="만든 클립을 화면에 쓰는 최대 길이(초). 그 뒤는 켄번즈로 이어 붙인다(드리프트 방지)")
    ap.add_argument("--tts", choices=("auto", "off"), default="auto")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--rate", default=DEFAULT_RATE)
    ap.add_argument("--sfx", choices=("auto", "off"), default="auto")
    ap.add_argument("--bgm", default=None, help="배경음 파일 (선택)")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--font", default=None)
    ap.add_argument("--drive-dir", default=None, help="결과 복사 폴더 (예: G:/내 드라이브/shorts-queue/rendered)")
    ap.add_argument("--no-copy-drive", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="계획만 출력하고 렌더하지 않는다")
    ap.add_argument("--json-out", default=None, help="report.json 경로")
    args = ap.parse_args(argv)

    t_start = time.time()
    shots_doc = load_json(Path(args.shots))
    overlays_doc = load_json(Path(args.overlays)) if args.overlays else None
    visuals_doc = load_json(Path(args.visuals)) if args.visuals else {}
    visuals = visuals_doc.get("shots", visuals_doc) if isinstance(visuals_doc, dict) else {}

    shots = parse_shots(shots_doc)
    overlays = parse_overlays(overlays_doc)
    project = shots_doc.get("project") or {}
    total = float(project.get("duration_s") or shots[-1].end)
    asset_kit = Path(args.asset_kit) if args.asset_kit else ROOT / "assets/studio_kit"
    real_dir = Path(args.real_dir) if args.real_dir else None

    name = args.name or (Path(args.out_dir).name if args.out_dir else "sian_video")
    out_dir = Path(args.out_dir) if args.out_dir else ROOT / "output" / "sian_video" / name
    work = out_dir / "work"
    font = find_font(args.font)

    plan = plan_shots(shots, visuals=visuals, asset_kit=asset_kit, character=args.character, real_dir=real_dir)
    plan_view = [{"id": s.id, "start": s.start, "end": s.end, "beat": s.beat, "kind": v["kind"],
                  "origin": v.get("origin"), "sources": [str(p) for p in v["sources"]],
                  "camera": v["camera"], "has_overlay": s.id in overlays} for s, v in plan]
    log(f"컷 {len(plan)}개 · 총 {total:.1f}초 · 폰트 {font or '기본'} · 출력 {out_dir}")

    missing = [(s.id, v) for s, v in plan if v["kind"] != "clip" and not any(Path(p).is_file() for p in v["sources"])]
    if args.dry_run:
        print(json.dumps({"schema": SCHEMA, "ok": not missing, "project": project, "shots": plan_view,
                          "missing": [{"id": i, "origin": v.get("origin")} for i, v in missing],
                          "font": font}, ensure_ascii=False, indent=2))
        return 0 if not missing else 3
    if missing:
        log("그림을 찾지 못한 컷: " + ", ".join(f"{i}({v.get('origin')})" for i, v in missing))
        log("→ `--visuals` 로 컷별 그림을 지정하거나 `--real-dir`/`--character` 를 확인하세요")
        return 3

    out_dir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    ctx = Ctx(width=args.width, height=args.height, fps=args.fps, work=work, font=font)
    report: dict = {"schema": SCHEMA, "name": name, "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "project": project, "inputs": {"shots": str(args.shots), "overlays": str(args.overlays),
                                                   "visuals": str(args.visuals), "real_dir": str(args.real_dir),
                                                   "font": font},
                    "settings": {"motion": args.motion, "tts": args.tts, "voice": args.voice, "rate": args.rate,
                                 "width": args.width, "height": args.height, "fps": args.fps,
                                 "max_i2v": args.max_i2v, "i2v_seconds": args.i2v_seconds,
                                 "i2v_hold": args.i2v_hold},
                    "shots": [], "motion": [], "audio": [], "gates": {}, "ok": False}

    # 1) 그림 + 모션 클립
    motion_budget = args.max_i2v if args.motion in ("auto", "i2v") else 0
    if args.motion == "auto":
        avail, why = wan_available()
        if not avail:
            log(f"Wan2.2 사용 불가({why}) → 켄번즈로 조립")
            motion_budget = 0
    clips: list[Path] = []
    t_i2v0 = time.time()
    for shot, vis in plan:
        still, info = build_still_assets(shot, vis, ctx)
        entry = {"id": shot.id, "start": shot.start, "end": shot.end, "beat": shot.beat, "kind": vis["kind"],
                 "origin": vis.get("origin"), "still": str(still) if still else None,
                 "camera": vis["camera"], "dur": round(shot.dur, 3)}
        clip = work / f"{shot.id}_motion.mp4"

        if vis["kind"] == "clip" and info.get("clip"):
            src = Path(info["clip"])
            run_ffmpeg(["-i", _posix(src), "-t", f"{shot.dur:.3f}", "-an", "-vf",
                        f"scale={ctx.width}:{ctx.height}:force_original_aspect_ratio=increase,crop={ctx.width}:{ctx.height},fps={ctx.fps},setsar=1",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                        _posix(clip)], what=f"{shot.id} 클립 정규화")
            entry["motion"] = {"type": "clip"}
            motion_budget = max(0, motion_budget)   # 제공 클립은 예산을 쓰지 않는다
        elif motion_budget > 0 and shot.beat in ("hook", "pain", "cta", "solution", "demo") and still:
            prompt = vis.get("i2v_prompt") or (
                "the cute chibi bunny mascots keep their exact shape, colors and clothes, "
                "gentle natural movement, subtle breathing and blinking, soft cinematic light, "
                "no text, no morphing")
            res = i2v_clip(still, work / f"{shot.id}_i2v.mp4", prompt=str(prompt),
                           duration=min(args.i2v_seconds, MAX_I2V_SEC), camera=vis["camera"])
            if res.get("ok"):
                # 클립은 앞부분만(기본 1.3초) 쓰고 뒤는 같은 화면 켄번즈로 이어 붙인다(드리프트 방지)
                blend = blend_i2v_shot(Path(res["path"]), still, clip, duration=shot.dur,
                                       hold=args.i2v_hold, w=ctx.width, h=ctx.height,
                                       fps=ctx.fps, camera=vis["camera"])
                entry["motion"] = {"type": "i2v", **{k: res.get(k) for k in ("seconds", "vram_mb", "frames")},
                                   **blend}
                motion_budget -= 1
                log(f"{shot.id} Wan2.2 클립 완료 ({res.get('seconds')}s, {blend.get('mode')})")
            else:
                entry["motion"] = {"type": "kenburns", "fallback": "i2v 실패", "error": str(res.get("error"))[:300]}
                kenburns_clip(still, clip, shot.dur, ctx.width, ctx.height, ctx.fps, vis["camera"])
                motion_budget -= 1
                log(f"{shot.id} Wan2.2 실패 → 켄번즈: {str(res.get('error'))[:120]}")
        elif still:
            entry["motion"] = {"type": "kenburns"}
            kenburns_clip(still, clip, shot.dur, ctx.width, ctx.height, ctx.fps, vis["camera"])
        else:
            entry["motion"] = {"type": "none", "error": info.get("error")}
        if clip.is_file():
            clips.append(clip)
        report["shots"].append({**entry, "clip": str(clip) if clip.is_file() else None})
        report["motion"].append({"id": shot.id, **(entry.get("motion") or {})})

    if len(clips) != len(plan):
        log(f"모션 클립이 {len(clips)}/{len(plan)}개만 만들어졌습니다")
        report["error"] = "모션 클립 부족"
        _finish(report, out_dir, name, args, t_start, ok=False)
        return 3
    log(f"모션 클립 {len(clips)}개 완료 (Wan2.2 구간 {sum(1 for m in report['motion'] if m.get('type') == 'i2v')}개, "
        f"{round(time.time() - t_i2v0, 1)}초)")

    # 2) 자막 PNG
    overlay_files: dict[str, Path] = {}
    for shot, vis in plan:
        ov = overlays.get(shot.id)
        if not ov:
            continue
        p = work / f"{shot.id}_text.png"
        render_overlay_png(ov, p, ctx.width, ctx.height, font_path=font, scale=ctx.width / 1080)
        overlay_files[shot.id] = p
    log(f"자막 {len(overlay_files)}장")

    # 3) 컷별 자막 번인 -> concat (PNG 입력은 컷마다 한 장만 쓰도록 컷 단위로 굽는다)
    silent = out_dir / f"{name}_silent.mp4"
    for shot, _ in plan:
        motion = work / f"{shot.id}_motion.mp4"
        baked = work / f"{shot.id}_shot.mp4"
        if shot.id in overlay_files and motion.is_file():
            ts = max(0.0, ov_enter(overlays[shot.id], shot))
            te = max(0.05, min(shot.dur, ov_exit(overlays[shot.id], shot)))
            run_ffmpeg(["-i", _posix(motion), "-loop", "1", "-i", _posix(overlay_files[shot.id]),
                        "-filter_complex",
                        f"[1:v]format=rgba[txt];[0:v][txt]overlay=0:0:enable='between(t,{ts:.3f},{te:.3f})',"
                        f"scale={ctx.width}:{ctx.height},setsar=1,fps={ctx.fps},format=yuv420p[v]",
                        "-map", "[v]", "-t", f"{shot.dur:.3f}", "-an", "-r", str(ctx.fps),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                        _posix(baked)], what=f"{shot.id} 자막 번인")
        elif motion.is_file():
            run_ffmpeg(["-i", _posix(motion), "-vf",
                        f"scale={ctx.width}:{ctx.height},setsar=1,fps={ctx.fps},format=yuv420p",
                        "-t", f"{shot.dur:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "19", "-pix_fmt", "yuv420p", _posix(baked)], what=f"{shot.id} 정규화")
    baked_clips = [work / f"{shot.id}_shot.mp4" for shot, _ in plan]
    inputs: list[str] = []
    for c in baked_clips:
        inputs += ["-i", _posix(c)]
    labels = "".join(f"[{i}:v]" for i in range(len(baked_clips)))
    run_ffmpeg([*inputs, "-filter_complex",
                f"{labels}concat=n={len(baked_clips)}:v=1:a=0,format=yuv420p[vout]",
                "-map", "[vout]", "-r", str(ctx.fps),
                "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                "-t", f"{total:.3f}", _posix(silent)], what="영상 합치기", timeout=2400)
    log(f"무음 영상 {media_duration(silent):.2f}초")

    # 4) 목소리·효과음
    audio_inputs: list[str] = []
    audio_filters: list[str] = []
    mix_labels: list[str] = []
    for i, (shot, vis) in enumerate(plan):
        if args.tts != "off" and shot.vo.strip():
            mp3 = work / f"{shot.id}_vo.mp3"
            r = tts_line(shot.vo, mp3, args.voice, args.rate)
            if r["ok"]:
                wav = work / f"{shot.id}_vo.wav"
                fit = fit_audio(mp3, wav, shot.dur)
                audio_inputs += ["-i", _posix(wav)]
                idx = len(audio_inputs) // 2 - 1
                delay = int(round((shot.start + 0.10) * 1000))
                audio_filters.append(f"[{idx}:a]adelay={delay}|{delay}[a{i}]")
                mix_labels.append(f"[a{i}]")
                report["audio"].append({"id": shot.id, "type": "vo", **r, **fit, "delay_ms": delay})
            else:
                log(f"{shot.id} 대사 실패: {r.get('error')}")
                report["audio"].append({"id": shot.id, "type": "vo", "ok": False, "error": r.get("error")})
        elif args.tts != "off":
            log(f"{shot.id} 대사 없음(vo 빈 값)")
        if args.sfx != "off":
            kind = BEAT_SFX.get(shot.beat, "")
            p = sfx_path(kind) if kind else None
            if p:
                audio_inputs += ["-i", _posix(p)]
                idx = len(audio_inputs) // 2 - 1
                delay = int(round(shot.start * 1000))
                audio_filters.append(f"[{idx}:a]volume=0.22,adelay={delay}|{delay}[s{i}]")
                mix_labels.append(f"[s{i}]")
                report["audio"].append({"id": shot.id, "type": "sfx", "kind": kind})
            else:
                log(f"{shot.id} 효과음 없음(beat={shot.beat or '-'}, kind={kind or '-'})")
    if args.bgm and Path(args.bgm).is_file():
        audio_inputs += ["-stream_loop", "-1", "-i", _posix(Path(args.bgm))]
        idx = len(audio_inputs) // 2 - 1
        audio_filters.append(f"[{idx}:a]volume=0.10,atrim=0:{total:.3f},afade=t=out:st={max(0.0, total - 1.5):.3f}:d=1.5[bg]")
        mix_labels.append("[bg]")
        report["audio"].append({"type": "bgm", "path": args.bgm})
    mixed = out_dir / f"{name}_audio.m4a"
    if mix_labels:
        audio_filters.append("".join(mix_labels) + f"amix=inputs={len(mix_labels)}:normalize=0:duration=longest,"
                                                    f"alimiter=limit=0.95[aout]")
        run_ffmpeg([*audio_inputs, "-filter_complex", ";".join(audio_filters), "-map", "[aout]",
                    "-t", f"{total:.3f}", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
                    _posix(mixed)], what="오디오 믹스")
        log("오디오 믹스 완료")
    else:
        log("음성·효과음 없음(무음)")

    # 5) 최종 mux
    final = out_dir / f"{name}.mp4"
    if mixed.is_file():
        run_ffmpeg(["-i", _posix(silent), "-i", _posix(mixed), "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", _posix(final)], what="최종 mux")
    else:
        shutil.copy2(silent, final)

    # 6) srt·grid
    srt = out_dir / f"{name}.srt"
    write_srt(overlays, srt)
    grid = out_dir / f"{name}_grid.png"
    make_grid(final, [s for s, _ in plan], grid, ctx)

    ok = _finish(report, out_dir, name, args, t_start, final=final, grid=grid, srt=srt)
    log(f"완료: {final} ({media_duration(final):.2f}초, {final.stat().st_size / 1e6:.1f}MB)")
    return 0 if ok else 3


MAX_I2V_SEC = 2.5


def ov_enter(ov: dict, shot: Shot) -> float:
    at = ((ov.get("enter") or {}).get("at"))
    try:
        return float(at) - shot.start
    except (TypeError, ValueError):
        return 0.0


def ov_exit(ov: dict, shot: Shot) -> float:
    at = ((ov.get("exit") or {}).get("at"))
    try:
        return float(at) - shot.start
    except (TypeError, ValueError):
        return shot.dur


def write_srt(overlays: dict[str, dict], path: Path) -> Path:
    def ts(t: float) -> str:
        ms = int(round(max(0.0, t) * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    rows, n = [], 1
    # parse_overlays 는 같은 자막을 shot_id 키와 '#i' 키 두 곳에 담는다 -> 한 번만 쓴다
    uniq, seen = [], set()
    for ov in overlays.values():
        if id(ov) in seen:
            continue
        seen.add(id(ov))
        uniq.append(ov)
    for ov in sorted(uniq, key=lambda o: float((o.get("enter") or {}).get("at") or 0.0)):
        if not str(ov.get("content") or "").strip():
            continue
        start = float((ov.get("enter") or {}).get("at") or 0.0)
        end = float((ov.get("exit") or {}).get("at") or start + 2.0)
        text = str(ov.get("content")).strip()
        if ov.get("kicker"):
            text = f"{str(ov['kicker']).strip()} · {text}"
        rows.append(f"{n}\n{ts(start)} --> {ts(end)}\n{text}\n")
        n += 1
    path.write_text("\n".join(rows), encoding="utf-8")
    return path


def make_grid(video: Path, shots: list[Shot], out: Path, ctx: Ctx) -> Path:
    """컷 중간 프레임을 뽑아 한 장 그리드로 붙인다 (최대 6컷)."""
    from PIL import Image, ImageDraw
    picks = shots[:6]
    thumbs = []
    for shot in picks:
        t = max(0.05, (shot.start + shot.end) / 2)
        png = ctx.work / f"grid_{shot.id}.png"
        try:
            run_ffmpeg(["-ss", f"{t:.3f}", "-i", _posix(video), "-frames:v", "1", "-q:v", "2", _posix(png)],
                       what=f"{shot.id} 프레임")
            thumbs.append((shot.id, Image.open(png).convert("RGB")))
        except Exception as e:  # noqa: BLE001
            log(f"그리드 프레임 실패({shot.id}): {str(e)[:120]}")
    if not thumbs:
        return out
    tw = ctx.width // 3
    th = int(tw * ctx.height / ctx.width)
    cols = min(3, len(thumbs))
    rows = (len(thumbs) + cols - 1) // cols
    pad = 12
    canvas = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * (th + 46) + (rows + 1) * pad), CREAM)
    draw = ImageDraw.Draw(canvas)
    font = _font(ctx.font, 26)
    for i, (sid, img) in enumerate(thumbs):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = pad + r * (th + 46 + pad)
        canvas.paste(img.resize((tw, th), Image.LANCZOS), (x, y))
        draw.text((x + 4, y + th + 8), sid, font=font, fill=INK)
    canvas.save(out)
    return out


def _finish(report: dict, out_dir: Path, name: str, args, t_start: float, *,
            final: Path | None = None, grid: Path | None = None, srt: Path | None = None,
            ok: bool = True) -> bool:
    total = float((report.get("project") or {}).get("duration_s") or 0.0)
    gates: dict[str, dict] = {}
    if final and final.is_file():
        info = ffprobe(final)
        streams = info.get("streams") or []
        v = next((s for s in streams if s.get("codec_type") == "video"), {})
        a = next((s for s in streams if s.get("codec_type") == "audio"), {})
        dur = media_duration(final)
        gates["G1_plan"] = {"ok": all(s.get("clip") for s in report["shots"]), "shots": len(report["shots"])}
        gates["G2_duration"] = {"ok": total <= 0 or abs(dur - total) <= 0.35, "actual": round(dur, 3), "expect": total}
        gates["G3_audio"] = {"ok": bool(a) if args.tts != "off" else True, "codec": a.get("codec_name")}
        gates["G4_format"] = {"ok": (v.get("codec_name") == "h264" and int(v.get("width") or 0) == args.width
                                     and int(v.get("height") or 0) == args.height),
                              "codec": v.get("codec_name"), "size": f"{v.get('width')}x{v.get('height')}"}
        gates["G5_overlays"] = {"ok": sum(1 for s in report["shots"]) > 0,
                                "rendered": sum(1 for s in report["shots"] if s.get("clip"))}
        gates["G6_grid"] = {"ok": bool(grid and grid.is_file())}
    else:
        gates["G0_render"] = {"ok": False, "error": report.get("error") or "최종 파일 없음"}
    ok = ok and all(g.get("ok") for g in gates.values()) if gates else False
    report.update({"gates": gates, "ok": bool(ok), "elapsed_sec": round(time.time() - t_start, 1),
                   "files": {"video": str(final) if final else None, "grid": str(grid) if grid else None,
                             "srt": str(srt) if srt else None},
                   "bytes": final.stat().st_size if final and final.is_file() else 0})
    path = Path(args.json_out) if getattr(args, "json_out", None) else out_dir / f"{name}_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["files"]["report"] = str(path)

    if (not getattr(args, "no_copy_drive", False)) and getattr(args, "drive_dir", None):
        dest = Path(args.drive_dir)
        try:
            dest.mkdir(parents=True, exist_ok=True)      # 드라이브 마운트가 살아 있으면 폴더를 만든다
        except OSError as e:
            log(f"드라이브 폴더 접근 실패({dest}): {e}")
        if dest.is_dir():
            for f in (final, grid, srt, path):
                if f and Path(f).is_file():
                    try:
                        shutil.copy2(f, dest / Path(f).name)
                    except OSError as e:
                        log(f"드라이브 복사 실패({Path(f).name}): {e}")
            report["files"]["drive"] = str(dest)
            path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RESULT " + json.dumps({"ok": report["ok"], "video": report["files"].get("video"),
                                  "duration": (gates.get("G2_duration") or {}).get("actual"),
                                  "gates": {k: v.get("ok") for k, v in gates.items()},
                                  "i2v": sum(1 for m in report.get("motion", []) if m.get("type") == "i2v"),
                                  "bytes": report.get("bytes")}, ensure_ascii=False), flush=True)
    return bool(ok)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:  # noqa: BLE001
        log(f"치명적 오류: {type(exc).__name__}: {exc}")
        raise
