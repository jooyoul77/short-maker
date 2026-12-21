"""1분 경제학 카툰 쇼츠(econ_cartoon) 렌더러 — 주문서 JSON 1개 → 9:16 MP4. 0원 로컬 파이프라인.

  FLUX.1 schnell(ComfyUI) 글자 없는 일러스트 → Pillow 로 한글 제목·말풍선·수치 합성 → matplotlib 비교 차트
  → edge-tts 문장별 내레이션 → faster-whisper 단어 시각으로 ASS 하단 자막 → FFmpeg(zoompan 미세 줌 + xfade 0.25초
  + 자막 번인) → shorts-queue/rendered/ 에 preview.png · final.mp4 · meta.txt · report.json
  (Phase 37) 지표 차트는 matplotlib 프레임 누적으로 왼쪽→오른쪽 그려지고(30fps 약 4.75초) 신호 표시가 '톡' 등장,
  말풍선·라벨은 씬 시작 0.35초에 팝인. 소리 = 내레이션 + BGM(assets/bgm/calm_econ_loop.wav 또는 주문서 "bgm",
  말할 때 내레이션 대비 13.5% 덕킹) + 효과음(전환 whoosh · 팝인 pop · 신호 O ding · 가짜 신호 X alert_low), 피크 -1 dBFS 이하.

실행:
  studio\\.venv\\Scripts\\python.exe econ_cartoon\\render.py --ep econ_cartoon_01_20261204 --preview-only   (씬 1 대표 컷만)
  studio\\.venv\\Scripts\\python.exe econ_cartoon\\render.py --ep econ_cartoon_01_20261204                  (전체 + 업로드)
옵션: --no-publish (rendered 복사 안 함) · --variant v2 (시험 빌드: {prefix}_v2_test.mp4 + _v2_report.json + 컷 시안
      {prefix}_v2_test.png, meta 없음) · --layout fullbleed|classic (주문서 layout 덮어쓰기)
(Phase 38) 레이아웃 "fullbleed"(새 기본): FLUX 세로 768x1344 로 화면 전체를 채우고 제목·자막 자리엔 반투명 다크 그라데이션만.
  cartoon 씬은 "cuts" 로 1~4컷(문장 시작에 맞춰 빠른 컷 + 작은 whoosh), 컷마다 세로 풀스크린 그림 또는 "split" 웹툰 2컷 분할
  (위칸 전체 상황 + 아래칸 클로즈업/결과). 지표 차트는 y 260~1600 세로 꽉 + 핵심 신호 배지. 기존 주문서는 "layout": "classic".

씬 type: hook_contrast(2분할 대비) · cartoon(일러스트 1컷 + 말풍선/라벨) · chart(막대 비교) · signature(한 줄 코멘트)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from stats_longform.common import econ_atempo, ffmpeg_bin, find_queue, font  # noqa: E402

W, H, FPS = 1080, 1920, 30
XF = 0.25                      # xfade 길이
BG = (11, 18, 32)              # #0B1220
PAL = {"white": (244, 246, 251), "muted": (150, 160, 182), "ink": (8, 12, 22),
       "up": (255, 90, 95), "down": (61, 143, 239), "flat": (138, 148, 168), "gold": (255, 200, 87)}
TITLE_Y = 250                  # 제목 블록 세로 중심
ART = (450, 1290)              # 일러스트 영역 y 범위
SUB = {"font": "Malgun Gothic", "size": 78, "outline": 6, "shadow": 2, "margin_v": 420, "line_chars": 12}
CHART_BG = (15, 23, 42)        # #0F172A 지표 차트 바탕
FOOTER_Y = 1560               # footer_note(투자 안내 등) 세로 중심 — 자막(MarginV 420) 바로 아래
LEAD, SENT_GAP, TAIL, END_TAIL = 0.20, 0.12, 0.35, 1.3
# (Phase 38) 9:16 풀스크린 레이아웃: 그림이 화면 전체(0~1920)를 채우고, 제목·자막 자리엔 반투명 다크 그라데이션만.
#   말풍선·라벨 xy 는 두 레이아웃 모두 ART(450~1290) 기준이라 주문서를 그대로 쓸 수 있다.
FB_TOP = (0, 640, 0.85)        # 위 그라데이션: y 0~640, 맨 위 불투명도 85% → 0
FB_BOT = (1000, 1920, 0.88)    # 아래 그라데이션: y 1000~1920, 0 → 맨 아래 88% (자막 자리 약 40%)
FB_SPLIT = (900, 820, 22)      # 웹툰 2컷 분할선: 왼쪽 y · 오른쪽 y · 칸 사이 간격
FB_CHART = (260, 1600)         # 풀스크린 차트 영역 y 범위
FB_CHART_TITLE_Y = 140         # 차트 씬 제목 세로 중심 (차트가 260 부터 시작)
FB_CHART_SUB_MV = 330          # 차트 씬 자막 MarginV (차트 아래 여백 1380~1600 에 자막)
FB_ZOOM = 0.06                 # 풀스크린 컷 줌 폭 (컷이 짧아 조금 더 움직인다)
CUT_GAIN_DB = -17.0            # 씬 안 컷 전환 whoosh (씬 전환보다 작게)
SPLIT_TOP_HINT = "wide shot, characters and key objects placed in the lower half of the frame, open sky or ceiling space above"

EPISODES = HERE / "episodes"
OUT = ROOT / "output" / "econ_cartoon"

ARROWS = "→↗↘➜➔⇒▶►"
TRANSLATIONESE = ("을 통해", "를 통해", "측면에서", "제공합니다")


def log(msg: str) -> None:
    print(f"[econ] {msg}", flush=True)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"명령 실패 ({Path(cmd[0]).name}): {r.stderr[-1500:]}")


# =========================================================================== 1. 주문서 검사 (AI 슬롭 금지 규칙)
def screen_texts(ep: dict) -> list[str]:
    out = [ep.get("title", ""), ep.get("source", "")]
    for s in ep["scenes"]:
        out += ["".join(t for t, _ in line) for line in s.get("title_lines", [])]
        out += [p.get("sticker", "") + p.get("name", "") for p in s.get("panels", [])]
        for c in [s] + s.get("cuts", []):
            out += [b["text"] for b in c.get("bubbles", [])]
            out += [" ".join(lb["lines"]) for lb in c.get("labels", [])]
        out += s.get("quote", [])
        out += [b["label"] + b["text"] for b in s.get("chart", {}).get("bars", [])]
        out += list(s.get("chart", {}).get("labels", {}).values()) + [s.get("footer_note", "")]
    return [t for t in out if t]


def lint(ep: dict) -> list[str]:
    """치명적 문제 목록(비면 통과)."""
    errs = []
    if not ep.get("scenes"):
        return ["scenes 가 비었습니다"]
    if len(ep.get("title_candidates", [])) != 3:
        errs.append("title_candidates 는 3개여야 합니다")
    for t in screen_texts(ep) + [s["narration"] for s in ep["scenes"]]:
        if any(a in t for a in ARROWS):
            errs.append(f"화살표 금지: {t!r}")
    for t in screen_texts(ep):
        if re.fullmatch(r"[A-Z][A-Z .&'-]{2,}", t.strip()):
            errs.append(f"영어 대문자 라벨 금지: {t!r}")
    terms = ep.get("terms", {})
    for k, v in terms.items():
        if re.search(r"[A-Za-z]", v):
            errs.append(f"terms 발음 '{k}' 은 한글로 적어야 합니다")
    for s in ep["scenes"]:
        n = s.get("narration", "")
        if not n:
            errs.append(f"{s['id']}: narration 없음")
        for k in terms:                 # 지표 이름(RSI 등)은 자막엔 그대로, 음성은 한글 발음으로 읽는다
            n = n.replace(k, "")
        if re.search(r"[A-Za-z]", n):
            errs.append(f"{s['id']}: 대본에 영어 혼입 금지 ({n[:30]}…)")
        for bad in TRANSLATIONESE:
            if bad in n:
                errs.append(f"{s['id']}: 번역투 '{bad}'")
        if "링크" in n:
            errs.append(f"{s['id']}: CTA 는 '링크' 대신 '설명란·고정댓글'")
        prompts = [s.get("prompt", "")] + [x["prompt"] for x in s.get("panels", [])]
        for c in s.get("cuts", []):
            prompts += [c.get("prompt", "")] + [x["prompt"] for x in c.get("split", [])]
        for p in prompts:
            if re.search(r"\d|[가-힣]|\btext\b|\bletters?\b|\bwords?\b|\bsign\b", p):
                errs.append(f"{s['id']}: FLUX 프롬프트에 글자·숫자 요소 금지 ({p[:40]}…)")
        if len(s.get("title_lines", [])) > 2:
            errs.append(f"{s['id']}: 제목은 2줄 이내")
        if s.get("cuts"):
            if layout(ep) != "fullbleed":
                errs.append(f"{s['id']}: cuts(여러 컷·웹툰 분할)는 \"layout\": \"fullbleed\" 에서만 씁니다")
            if s["type"] != "cartoon" or not 1 <= len(s["cuts"]) <= 4:
                errs.append(f"{s['id']}: cuts 는 cartoon 씬에 1~4개")
            for c in s["cuts"]:
                if not (c.get("prompt") or len(c.get("split", [])) == 2):
                    errs.append(f"{s['id']}: 컷마다 prompt 또는 split(위칸·아래칸 2개)이 필요합니다")
                if len(c.get("bubbles", [])) + len(c.get("labels", [])) > 2:
                    errs.append(f"{s['id']}: 한 컷의 강조(말풍선·라벨)는 2개 이하 — 시선 분산 금지")
    if layout(ep) not in ("classic", "fullbleed"):
        errs.append(f"layout 은 classic 또는 fullbleed ({ep.get('layout')})")
    return errs


def layout(ep: dict) -> str:
    """주문서 "layout": "fullbleed"(9:16 풀스크린, 새 기본) | "classic"(Phase 32~37 의 그림 띠 450~1290)."""
    return ep.get("layout", "fullbleed")


def cuts_of(ep: dict, s: dict) -> list[dict]:
    """씬 → 컷 목록. 풀스크린에서 cartoon 은 "cuts"(없으면 씬 자체 1컷), hook_contrast 는 웹툰 2컷 분할 1컷.
    컷 = {"prompt", "seed", "focus_y"} (세로 풀스크린 그림) 또는 {"split": [위칸, 아래칸]} (웹툰 2컷 분할)
          + "bubbles"·"labels"(그 컷에서 톡 등장)."""
    if layout(ep) != "fullbleed" or s["type"] not in ("cartoon", "hook_contrast"):
        return [s]
    if s["type"] == "hook_contrast":
        return [{"split": s["panels"], "contrast": True, "bubbles": s.get("bubbles", []), "labels": s.get("labels", [])}]
    if s.get("cuts"):
        return s["cuts"]
    return [{k: s[k] for k in ("prompt", "seed", "focus_y", "bubbles", "labels") if k in s}]


# =========================================================================== 2. FLUX 일러스트 (글자 없음)
def flux(ep: dict, key: str, prompt: str, seed: int, w: int, h: int, wd: Path) -> Path:
    dst = wd / "img" / f"{key}.png"
    if dst.exists():
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    from studio.pipeline import image as I
    from studio.pipeline import image_gate as G
    from studio import worker as Wk
    if not Wk.comfy_up():
        log("ComfyUI 가 꺼져 있어 켭니다 (최대 7분)")
        Wk.ensure_comfy(open(wd / "comfy.log", "a", encoding="utf-8"))
    wf0 = json.loads(I.WORKFLOW.read_text(encoding="utf-8"))
    full = f"{prompt}, {ep['style_prompt']}, {ep['negative_words']}"
    last = None
    for attempt in range(3):           # OCR 로 글자가 잡히면 시드를 바꿔 다시
        sd = seed + attempt * 1000
        t0 = time.time()
        pid = I.http_json("/prompt", {"prompt": I.patch_workflow(wf0, full, sd, w, h)})["prompt_id"]
        dl = time.time() + 600
        while time.time() < dl:
            hist = I.http_json(f"/history/{pid}")
            if pid in hist and hist[pid].get("outputs"):
                break
            time.sleep(1.5)
        else:
            raise RuntimeError(f"FLUX 타임아웃: {key}")
        im = next(i for o in hist[pid]["outputs"].values() for i in o.get("images", []))
        q = urllib.parse.urlencode({"filename": im["filename"], "subfolder": im.get("subfolder", ""), "type": im.get("type", "output")})
        tmp = dst.with_suffix(".tmp.png")
        tmp.write_bytes(urllib.request.urlopen(f"{I.COMFY}/view?{q}", timeout=60).read())
        try:
            gate = G.check_image(tmp)
        except Exception as e:   # noqa: BLE001  (OCR 엔진이 없으면 통과)
            gate = {"ok": True, "reasons": [f"gate 생략: {e}"]}
        last = gate
        log(f"FLUX {key} seed={sd} {time.time() - t0:.1f}s gate={gate.get('ok')} {gate.get('reasons')}")
        if gate.get("ok") or attempt == 2:
            tmp.replace(dst)
            return dst
        tmp.unlink(missing_ok=True)
    raise RuntimeError(f"FLUX 실패: {key} {last}")


def scene_images(ep: dict, scenes: list[dict], wd: Path) -> dict[str, Path]:
    paths = {}
    for s in scenes:
        if layout(ep) == "fullbleed" and s["type"] in ("cartoon", "hook_contrast"):
            for k, c in enumerate(cuts_of(ep, s)):      # 세로 768x1344 (위아래 검은 띠 없이 꽉) · 분할 칸은 1152x1024
                if c.get("split"):
                    for j, p in enumerate(c["split"]):
                        key = f"{s['id']}_c{k}_p{j}"
                        # 위칸 윗부분은 제목 자리 → 인물·핵심 소품은 아래쪽 절반에 두라고 덧붙인다 (얼굴이 제목에 가리지 않게)
                        pr = p["prompt"] + (", " + SPLIT_TOP_HINT if j == 0 else "")
                        paths[key] = flux(ep, key, pr, p["seed"], 1152, 1024, wd)
                else:
                    key = f"{s['id']}_c{k}_v"
                    paths[key] = flux(ep, key, c["prompt"], c["seed"], 768, 1344, wd)
        elif s["type"] == "hook_contrast":
            for i, p in enumerate(s["panels"]):
                paths[f"{s['id']}_{i}"] = flux(ep, f"{s['id']}_{i}", p["prompt"], p["seed"], 1344, 640, wd)
        elif s["type"] == "cartoon":
            paths[s["id"]] = flux(ep, s["id"], s["prompt"], s["seed"], 1152, 896, wd)
        elif s["type"] == "signature" and s.get("prompt"):
            paths[s["id"]] = flux(ep, s["id"], s["prompt"], s["seed"], 768, 1344, wd)
    return paths


# =========================================================================== 3. Pillow 합성
def cover(im: Image.Image, w: int, h: int, focus_y: float = 0.5) -> Image.Image:
    sc = max(w / im.width, h / im.height)
    im = im.convert("RGB").resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
    x = (im.width - w) // 2
    y = int((im.height - h) * focus_y)
    return im.crop((x, y, x + w, y + h))


def canvas() -> Image.Image:
    """다크 네이비 + 아주 옅은 세로 그라데이션(위가 살짝 밝음)."""
    im = Image.new("RGB", (W, H), BG)
    top = Image.new("RGB", (W, H), (20, 32, 56))
    m = Image.linear_gradient("L").resize((W, H)).point(lambda v: int((255 - v) * 0.55))
    return Image.composite(top, im, m)


def feather_mask(w: int, h: int, edge: int = 70) -> Image.Image:
    """위·아래 가장자리를 배경으로 녹이는 마스크 (네모 카드 느낌 제거)."""
    m = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(m)
    for i in range(edge):
        a = int(255 * (i / edge) ** 1.4)
        d.line([(0, i), (w, i)], fill=a)
        d.line([(0, h - 1 - i), (w, h - 1 - i)], fill=a)
    return m


def _bottom_fade(y1: int, edge: int = 60) -> Image.Image:
    m = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(m)
    for i in range(edge):
        d.line([(0, y1 - 1 - i), (W, y1 - 1 - i)], fill=int(255 * (i / edge) ** 1.4))
    d.rectangle((0, y1, W, H), fill=0)
    return m


def text_w(f, t: str) -> float:
    return f.getlength(t)


def fit(size: int, weight: str, text: str, max_w: float):
    f = font(size, weight)
    while text_w(f, text) > max_w and size > 40:
        size -= 4
        f = font(size, weight)
    return f


def draw_outlined(d: ImageDraw.ImageDraw, xy, text: str, f, fill, stroke: int = 10, anchor: str = "la") -> None:
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=PAL["ink"], anchor=anchor)


def draw_title(fg: Image.Image, lines: list, cy: int = TITLE_Y, size: int = 104) -> None:
    """[[ [글자, 색], ... ], ...] — 한 줄 안에서 색만 바꾼다 (기울임·영문 라벨 없음)."""
    d = ImageDraw.Draw(fg)
    full = ["".join(t for t, _ in ln) for ln in lines]
    f = fit(size, "black", max(full, key=len), 980)
    lh = int(f.size * 1.22)
    y0 = cy - lh * len(lines) // 2
    for i, ln in enumerate(lines):
        x = (W - text_w(f, full[i])) / 2
        for t, c in ln:
            draw_outlined(d, (x, y0 + i * lh), t, f, PAL[c], stroke=10)
            x += text_w(f, t)


def pill(d: ImageDraw.ImageDraw, xy, text: str, tone: str, size: int = 92, anchor: str = "lt") -> tuple:
    f = font(size, "black")
    tw = text_w(f, text)
    px, py = int(size * 0.42), int(size * 0.16)
    w, h = int(tw + 2 * px), int(size * 1.12 + 2 * py)
    x, y = xy
    if anchor[0] == "r":
        x -= w
    if anchor[1] == "b":
        y -= h
    d.rounded_rectangle((x + 8, y + 10, x + w + 8, y + h + 10), radius=h // 2, fill=(0, 0, 0, 110))
    d.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=PAL[tone])
    d.text((x + w / 2, y + h / 2 + 2), text, font=f, fill=PAL["white"], anchor="mm")
    return x, y, w, h


def bubble(d: ImageDraw.ImageDraw, cx: float, cy: float, text: str, tail: str = "down") -> None:
    f = font(52, "bold")
    tw = text_w(f, text)
    w, h = tw + 64, 98
    x0, y0 = cx - w / 2, cy - h / 2
    d.rounded_rectangle((x0 + 6, y0 + 8, x0 + w + 6, y0 + h + 8), radius=40, fill=(0, 0, 0, 90))
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=40, fill=PAL["white"], outline=PAL["ink"], width=5)
    tx = x0 + w * 0.32
    if tail == "down":
        tri = [(tx - 20, y0 + h - 4), (tx + 22, y0 + h - 4), (tx - 8, y0 + h + 38)]
    else:
        tri = [(tx - 20, y0 + 4), (tx + 22, y0 + 4), (tx - 8, y0 - 38)]
    d.polygon(tri, fill=PAL["white"], outline=PAL["ink"])
    d.line(tri[0:1] + tri[2:3], fill=PAL["ink"], width=5)
    d.line(tri[1:3], fill=PAL["ink"], width=5)
    d.text((cx, cy + 2), text, font=f, fill=PAL["ink"], anchor="mm")


def label_tag(d: ImageDraw.ImageDraw, cx: float, cy: float, lines: list[str], tone: str) -> None:
    f1, f2 = font(46, "bold"), font(58, "black")
    w = max(text_w(f1, lines[0]), text_w(f2, lines[1])) + 56
    h = 150
    x0, y0 = cx - w / 2, cy - h / 2
    d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=28, fill=(8, 12, 22, 215), outline=PAL[tone], width=5)
    d.text((cx, y0 + 44), lines[0], font=f1, fill=PAL["white"], anchor="mm")
    d.text((cx, y0 + 106), lines[1], font=f2, fill=PAL[tone], anchor="mm")


def fb_shade() -> Image.Image:
    """풀스크린 글자 자리용 반투명 다크 그라데이션 (위: 제목, 아래: 자막). 그림은 보이고 글자는 또렷하게."""
    a = Image.new("L", (1, H), 0)
    t0, t1, ta = FB_TOP
    b0, b1, ba = FB_BOT
    for y in range(H):
        v = 0.0
        if y < t1:
            v = ta * (1 - (y - t0) / (t1 - t0)) ** 1.6
        if y > b0:
            v = max(v, ba * ((y - b0) / (b1 - b0)) ** 1.0)
        a.putpixel((0, y), int(255 * v))
    sh = Image.new("RGBA", (W, H), (*PAL["ink"], 0))
    sh.putalpha(a.resize((W, H)))
    return sh


def split_panels(bg: Image.Image, a: Image.Image, b: Image.Image, fa: float = 0.55, fb: float = 0.35) -> None:
    """웹툰 2컷 분할: 위칸(전체 상황)·아래칸(클로즈업/결과)을 사선 간격으로 맞물리고 칸 테두리는 흰 선."""
    yl, yr, gap = FB_SPLIT
    top = cover(a, W, yl + 40, fa)
    bot = cover(b, W, H - (yr + gap - 40), fb)
    mt = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mt).polygon([(0, 0), (W, 0), (W, yr), (0, yl)], fill=255)
    layer = Image.new("RGB", (W, H), PAL["ink"])
    layer.paste(top, (0, 0))
    bg.paste(layer, (0, 0), mt)
    mb = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mb).polygon([(0, yl + gap), (W, yr + gap), (W, H), (0, H)], fill=255)
    layer = Image.new("RGB", (W, H), PAL["ink"])
    layer.paste(bot, (0, yr + gap - 40))
    bg.paste(layer, (0, 0), mb)
    d = ImageDraw.Draw(bg)
    gut = [(0, yl), (W, yr), (W, yr + gap), (0, yl + gap)]
    d.polygon(gut, fill=PAL["ink"])
    d.line([(0, yl), (W, yr)], fill=PAL["white"], width=6)
    d.line([(0, yl + gap), (W, yr + gap)], fill=PAL["white"], width=6)


def cut_tag(sid: str, k: int) -> str:
    return sid if k == 0 else f"{sid}__c{k}"


def compose(ep: dict, s: dict, imgs: dict[str, Path], wd: Path) -> tuple[Path, Path]:
    """씬 → 컷마다 합성 레이어. 반환은 첫 컷의 (bg.png, fg.png).
    (Phase 38) 풀스크린 컷이 여럿이면 {id}_cuts.json 에 컷 이름 목록을 남기고, 컷 k>0 은 {id}__c{k}_*.png."""
    cuts = cuts_of(ep, s)
    tags = [cut_tag(s["id"], k) for k in range(len(cuts))]
    first = None
    for k, c in enumerate(cuts):
        r = _compose_one(ep, s, c, k, imgs, wd, tags[k])
        first = first or r
    cj = wd / "comp" / f"{s['id']}_cuts.json"
    cj.write_text(json.dumps({"tags": tags}, ensure_ascii=False), encoding="utf-8")
    return first


def _compose_one(ep: dict, s: dict, c: dict, k: int, imgs: dict[str, Path], wd: Path, tag: str) -> tuple[Path, Path]:
    """컷 1개 → (배경 bg.png: 줌 대상, 전경 fg.png: 고정 글자 레이어 RGBA).
    (Phase 37) 말풍선·라벨은 {tag}_pop.png 로 따로 저장해 컷 시작 POP_AT 초에 '톡' 등장시키고,
    지표 차트는 {tag}_chart.png(+ .json 위치)로 따로 저장해 그려지는 애니메이션으로 얹는다. flat.png 는 완성 상태."""
    fb = layout(ep) == "fullbleed"
    bg = canvas()
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if fb and s["type"] in ("cartoon", "hook_contrast"):
        fg.alpha_composite(fb_shade())
    d = ImageDraw.Draw(fg)
    pop = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dp = ImageDraw.Draw(pop)
    chart_layer = None
    title_y, title_size = TITLE_Y, 104
    y0, y1 = ART
    if fb and s["type"] in ("cartoon", "hook_contrast"):
        sid = s["id"]
        if c.get("split"):
            p0, p1 = c["split"]
            split_panels(bg, Image.open(imgs[f"{sid}_c{k}_p0"]), Image.open(imgs[f"{sid}_c{k}_p1"]),
                         p0.get("focus_y", 0.55), p1.get("focus_y", 0.35))
            if c.get("contrast"):          # hook_contrast: 칸마다 수치 알약 + 이름
                fn = font(50, "bold")
                _, py, _, ph = pill(d, (48, y0 + 40), p0["sticker"], p0["tone"], 96)
                draw_outlined(d, (60, py + ph + 14), p0["name"], fn, PAL["white"], stroke=7)
                right = p1.get("sticker_side", "left") == "right"
                bx = W - 48 if right else 48
                _, py, _, ph = pill(d, (bx, y1 - 10), p1["sticker"], p1["tone"], 96, anchor="rb" if right else "lb")
                draw_outlined(d, (bx - 12 if right else bx + 12, py - 14), p1["name"], fn, PAL["white"], stroke=7,
                              anchor="rs" if right else "ls")
        else:
            bg = cover(Image.open(imgs[f"{sid}_c{k}_v"]), W, H, c.get("focus_y", 0.5))
        for b in c.get("bubbles", []):
            bubble(dp, b["xy"][0] * W, y0 + b["xy"][1] * (y1 - y0), b["text"], b.get("tail", "down"))
        for lb in c.get("labels", []):
            label_tag(dp, lb["xy"][0] * W, y0 + lb["xy"][1] * (y1 - y0), lb["lines"], lb["tone"])
    elif s["type"] == "hook_contrast":
        # 대각선 2분할: 위(왼쪽이 높은) 상승 / 아래 하락. 같은 네모 카드 두 장이 아니라 사선으로 맞물린다.
        mid_l, mid_r, gap = y0 + 450, y0 + 360, 16
        p0, p1 = s["panels"]
        top = cover(Image.open(imgs[f"{s['id']}_0"]), W, mid_l - y0, p0.get("focus_y", 0.45))
        bot = cover(Image.open(imgs[f"{s['id']}_1"]), W, y1 - (mid_r + gap), p1.get("focus_y", 0.5))
        mt = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mt).polygon([(0, y0), (W, y0), (W, mid_r), (0, mid_l)], fill=255)
        layer = Image.new("RGB", (W, H), BG)
        layer.paste(top, (0, y0))
        bg.paste(layer, (0, 0), mt)
        mb = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mb).polygon([(0, mid_l + gap), (W, mid_r + gap), (W, y1), (0, y1)], fill=255)
        layer = Image.new("RGB", (W, H), BG)
        layer.paste(bot, (0, mid_r + gap))
        mb = Image.composite(mb, Image.new("L", (W, H), 0), _bottom_fade(y1))
        bg.paste(layer, (0, 0), mb)
        fn = font(50, "bold")
        _, py, _, ph = pill(d, (48, y0 + 34), p0["sticker"], p0["tone"], 96)
        draw_outlined(d, (60, py + ph + 14), p0["name"], fn, PAL["white"], stroke=7)
        right = p1.get("sticker_side", "left") == "right"     # 캐릭터 얼굴을 가리지 않는 쪽 (주문서에서 고른다)
        bx = W - 48 if right else 48
        _, py, _, ph = pill(d, (bx, y1 - 40), p1["sticker"], p1["tone"], 96, anchor="rb" if right else "lb")
        draw_outlined(d, (bx - 12 if right else bx + 12, py - 14), p1["name"], fn, PAL["white"], stroke=7,
                      anchor="rs" if right else "ls")
    elif s["type"] == "cartoon":
        art = cover(Image.open(imgs[s["id"]]), W, y1 - y0)
        bg.paste(art, (0, y0), feather_mask(W, y1 - y0))
        for b in s.get("bubbles", []):
            bubble(dp, b["xy"][0] * W, y0 + b["xy"][1] * (y1 - y0), b["text"], b.get("tail", "down"))
        for lb in s.get("labels", []):
            label_tag(dp, lb["xy"][0] * W, y0 + lb["xy"][1] * (y1 - y0), lb["lines"], lb["tone"])
    elif s["type"] == "chart":
        kind = s["chart"].get("kind")
        if kind in ("bollinger_rsi", "bollinger_macd", "bollinger_volume"):
            maker = {"bollinger_rsi": make_bb_chart, "bollinger_macd": make_bb_macd_chart,
                     "bollinger_volume": make_bb_volume_chart}[kind]
            spec = {**s["chart"], "_tall": True} if fb else s["chart"]   # 풀스크린: 세로 260~1600 꽉 + 큰 콜아웃
            ch = Image.open(maker(spec, wd)).convert("RGBA")
            cy0 = FB_CHART[0] if fb else y0 - 20
            band = Image.new("RGB", (W, ch.height), CHART_BG)       # 차트 바탕 #0F172A, 위아래는 배경에 녹인다
            bg.paste(band, (0, cy0), feather_mask(W, ch.height, 60))
            if fb:
                title_y, title_size = FB_CHART_TITLE_Y, 92
            if s["chart"].get("animate", True):                    # 그려지는 차트 (씬 클립에서 프레임으로 얹는다)
                chart_layer = (ch, (0, cy0), spec)
            else:
                fg.alpha_composite(ch, (0, cy0))
        else:
            ch = Image.open(make_chart(s["chart"], wd)).convert("RGBA")
            fg.alpha_composite(ch, (0, y0 + 10))
    elif s["type"] == "signature":
        if s["id"] in imgs:
            art = cover(Image.open(imgs[s["id"]]), W, H, 0.5)
            art = Image.blend(Image.new("RGB", (W, H), BG), art, 0.38).filter(ImageFilter.GaussianBlur(1.2))
            bg = art
        fq = font(220, "black")
        d.text((W / 2, 470), "“", font=fq, fill=PAL["gold"], anchor="mm")
        lines = s["quote"]
        fl = fit(74, "black", max(lines, key=len), 960)
        lh = int(fl.size * 1.42)
        ys = 620
        for i, ln in enumerate(lines):
            color = PAL["gold"] if s.get("highlight", "피신") in ln else PAL["white"]
            draw_outlined(d, (W / 2, ys + i * lh), ln, fl, color, stroke=6, anchor="mt")
        fs = font(36, "regular")
        d.text((W / 2, 1585), ep["source"], font=fs, fill=PAL["muted"], anchor="mm")
        d.text((W / 2, 1640), ep["channel"], font=font(38, "bold"), fill=PAL["white"], anchor="mm")
    if s.get("title_lines"):
        draw_title(fg, s["title_lines"], title_y, title_size)
    if s.get("footer_note"):           # 하단 고정 안내 (자막 아래 · 쇼츠 UI 위)
        draw_outlined(d, (W / 2, FOOTER_Y), s["footer_note"], font(38, "bold"), PAL["muted"] if not fb else PAL["white"],
                      stroke=4 if not fb else 6, anchor="mm")
    bgp, fgp = wd / "comp" / f"{tag}_bg.png", wd / "comp" / f"{tag}_fg.png"
    bgp.parent.mkdir(parents=True, exist_ok=True)
    bg.save(bgp)
    fg.save(fgp)
    popp, chp = wd / "comp" / f"{tag}_pop.png", wd / "comp" / f"{tag}_chart.json"
    popp.unlink(missing_ok=True)
    chp.unlink(missing_ok=True)
    flat = bg.convert("RGBA")
    if chart_layer:
        flat.alpha_composite(chart_layer[0], chart_layer[1])
        chp.write_text(json.dumps({"xy": list(chart_layer[1]), "spec": chart_layer[2]}, ensure_ascii=False), encoding="utf-8")
    flat.alpha_composite(fg)
    if pop.getbbox():
        pop.save(popp)
        flat.alpha_composite(pop)
    flat.convert("RGB").save(wd / "comp" / f"{tag}_flat.png")
    return bgp, fgp


# =========================================================================== 4. matplotlib 차트
def make_chart(spec: dict, wd: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
    from stats_longform.common import _font_path
    fb = _font_path("Pretendard-Bold.otf", "malgunbd.ttf")
    fr = _font_path("Pretendard-Regular.otf", "malgun.ttf")
    pb, pr = fm.FontProperties(fname=str(fb)), fm.FontProperties(fname=str(fr))
    hexc = lambda c: "#%02x%02x%02x" % PAL[c]  # noqa: E731
    bars = spec["bars"]
    vals = [b["value"] for b in bars]
    lo, hi = min(min(vals), 0), max(max(vals), 0)
    span = hi - lo or 1
    fig = plt.figure(figsize=(10.8, 8.2), dpi=100)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0.25, 0.06, 0.70, 0.88])
    ax.set_facecolor("none")
    ys = list(range(len(bars)))[::-1]
    for y, b in zip(ys, bars):
        v = b["value"]
        tone = "up" if v > 0 else "down" if v < 0 else "flat"
        if v == 0:
            ax.barh(y, span * 0.012, left=-span * 0.006, height=0.5, color=hexc("flat"))
        else:
            ax.barh(y, v, height=0.62, color=hexc(tone), edgecolor="none")
        pad = span * 0.03
        x = v + pad if v > 0 else pad * 1.2       # 음수·보합 값은 0선 오른쪽 (항목 이름과 겹치지 않게)
        ax.text(x, y, b["text"], va="center", ha="left",
                fontproperties=pb, fontsize=44, color=hexc("white") if v else hexc("muted"))
        ax.text(lo - span * 0.06, y, b["label"], va="center", ha="right", fontproperties=pb, fontsize=40, color=hexc("white"))
    ax.axvline(0, color=(1, 1, 1, 0.45), lw=2)
    ax.set_xlim(lo - span * 0.03, max(hi, 0) + span * 0.40)
    ax.set_ylim(-0.6, len(bars) - 0.4)
    ax.axis("off")
    ax.text(0, -0.62, "0", ha="center", va="top", fontproperties=pr, fontsize=24, color=hexc("muted"))
    out = wd / "comp" / "chart.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, transparent=True)
    plt.close(fig)
    return out


def indicators(close, n: int = 20, k: float = 2.0, rp: int = 14):
    """볼린저밴드(n, k) 상·중·하단 + RSI(rp, 와일더 평활). 앞부분 계산 불가 구간은 nan."""
    import numpy as np
    c = np.asarray(close, float)
    mid, up, lo = (np.full_like(c, np.nan) for _ in range(3))
    for i in range(n - 1, len(c)):
        w = c[i - n + 1:i + 1]
        mid[i], sd = w.mean(), w.std()
        up[i], lo[i] = mid[i] + k * sd, mid[i] - k * sd
    d = np.diff(c)
    g, l_ = np.clip(d, 0, None), np.clip(-d, 0, None)
    rsi = np.full_like(c, np.nan)
    ag, al = g[:rp].mean(), l_[:rp].mean()
    for i in range(rp, len(c)):
        if i > rp:
            ag = (ag * (rp - 1) + g[i - 1]) / rp
            al = (al * (rp - 1) + l_[i - 1]) / rp
        rsi[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return mid, up, lo, rsi


def bb_series(seed: int, n: int = 130):
    """교육용 가상 주가: 횡보 → 하단 첫 터치(RSI 아직 높음, 가짜 신호) → 밴드 타고 하락 → 하단 + RSI 30 아래(진짜 반등)
    → 반등 후 상단 타고 강한 상승. 조건을 만족하는 첫 시드를 쓴다 (결정적)."""
    import numpy as np
    for sd in range(seed, seed + 3000):
        rng = np.random.default_rng(sd)
        drift = np.r_[np.full(40, 0.0005), np.full(6, -0.008), np.full(4, 0.002), np.full(22, -0.010),
                      np.full(18, 0.007), np.full(n - 90, 0.010)]
        vol = np.r_[np.full(40, 0.006), np.full(n - 40, 0.011)]
        c = 100 * np.exp(np.cumsum(drift + vol * rng.standard_normal(n)))
        mid, up, lo, rsi = indicators(c)
        touch = [i for i in range(30, n - 12) if c[i] <= lo[i] * 1.003]
        fake = [i for i in touch if 40 <= i <= 50 and rsi[i] >= 36]
        real = [i for i in touch if 58 <= i <= 74 and 18 <= rsi[i] < 30]
        if not fake or not real:
            continue
        x, o = fake[0], min(real, key=lambda i: c[i])
        if not (c[o] < c[x] * 0.88 and c[min(o + 15, n - 1)] > c[o] * 1.10 and c[o] == c[o - 3:o + 4].min()):
            continue
        ride = [i for i in range(95, n) if c[i] >= up[i] * 0.995 and rsi[i] >= 70]
        if len(ride) < 4 or np.nanmax(rsi[o + 1:]) > 92:
            continue
        return c, mid, up, lo, rsi, x, o, ride
    raise RuntimeError("볼린저·RSI 예시 데이터 조건을 만족하는 시드를 못 찾음")


def chart_fig(spec: dict, a2_rect: list[float]):
    """지표 차트 도화지. 기본 = 1080x880 (그림 띠 안), 풀스크린("_tall") = 1080x1340 (y 260~1600 꽉):
    위 패널 y 300~1020 · 아래 패널 1060~1380 · 1380~1600 은 자막 자리. 풀스크린에선 콜아웃 글자·표시를 크게 키우고
    핵심 신호(진짜 반등·돌파) 라벨은 테두리 배지로 강조한다.
    반환: (fig, 위 축, 아래 축, 글자 크기 함수, 점 크기 함수, 핵심 배지 bbox 또는 None)."""
    import matplotlib.pyplot as plt
    tall = bool(spec.get("_tall"))
    fig = plt.figure(figsize=(10.8, 13.4 if tall else 8.8), dpi=100)
    fig.patch.set_alpha(0)
    if tall:
        a1 = fig.add_axes([0.05, 0.433, 0.76, 0.537])
        a2 = fig.add_axes([0.05, 0.164, 0.76, 0.239], sharex=a1)
    else:
        a1 = fig.add_axes([0.05, 0.36, 0.80, 0.56])
        a2 = fig.add_axes(a2_rect, sharex=a1)
    for ax in (a1, a2):
        ax.set_facecolor("none")
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(left=False, bottom=False, labelleft=False, labelbottom=False)
    fz = (lambda n: round(n * (1.5 if n >= 28 else 1.3))) if tall else (lambda n: n)    # 콜아웃(28pt 이상) 1.5배
    ms = (lambda n: n * 1.8) if tall else (lambda n: n)
    key_box = ({"boxstyle": "round,pad=0.35", "fc": "#%02x%02x%02x" % CHART_BG, "ec": "#%02x%02x%02x" % PAL["gold"], "lw": 3.5}
               if tall else None)
    return fig, a1, a2, fz, ms, key_box


def make_bb_chart(spec: dict, wd: Path, keep: bool = False):
    """다크 네이비 2단 차트: 위 = 주가 + 볼린저밴드(20, 2) + 가짜 신호(X)·진짜 반등(O), 아래 = RSI(14) + 70/30 선.
    y축은 패널마다 하나(이중 축 없음), 선 이름은 범례 대신 선 끝에 바로 적는다."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib import font_manager as fm
    from matplotlib import patheffects as pe
    from stats_longform.common import _font_path
    pb = fm.FontProperties(fname=str(_font_path("Pretendard-Bold.otf", "malgunbd.ttf")))
    hexc = lambda c: "#%02x%02x%02x" % PAL[c]  # noqa: E731
    halo = [pe.withStroke(linewidth=7, foreground="#%02x%02x%02x" % CHART_BG)]   # 선 위 글자도 또렷하게
    L = {"upper": "상단", "mid": "중심", "lower": "하단", "fake": "가짜 신호", "real": "진짜 반등", "trend": "강한 추세",
         "price_title": "주가 + 볼린저밴드(20, 2)", "rsi_title": "RSI(14)", "hot": "70 과열", "cold": "30 침체",
         **spec.get("labels", {})}
    c, mid, up, lo, rsi, x, o, ride = bb_series(spec.get("seed", 7))
    t = np.arange(len(c))
    s0 = 22                                     # 밴드가 계산되는 곳부터 그린다
    band_c, white, muted = "#8FA3C8", hexc("white"), hexc("muted")
    fig, a1, a2, fz, ms, key_box = chart_fig(spec, [0.05, 0.05, 0.80, 0.22])
    # ---- 위: 주가 + 밴드
    a1.fill_between(t[s0:], lo[s0:], up[s0:], color=band_c, alpha=0.13, lw=0)
    a1.plot(t[s0:], up[s0:], color=band_c, lw=2)
    a1.plot(t[s0:], lo[s0:], color=band_c, lw=2)
    a1.plot(t[s0:], mid[s0:], color=band_c, lw=1.6, ls=(0, (4, 4)), alpha=0.8)
    a1.plot(t[s0:], c[s0:], color=white, lw=3, solid_capstyle="round")
    e = len(c) - 1
    for v, key in ((up[e], "upper"), (mid[e], "mid"), (lo[e], "lower")):
        a1.text(e + 2, v, L[key], va="center", ha="left", fontproperties=pb, fontsize=fz(26), color=muted, gid="end")
    yr = np.nanmax(up[s0:]) - np.nanmin(lo[s0:])
    a1.set_ylim(np.nanmin(lo[s0:]) - yr * 0.16, np.nanmax(up[s0:]) + yr * 0.10)
    a1.set_xlim(s0 - 1, e + 1)
    # 가짜 신호 X: 하단 닿았지만 RSI 가 아직 높다 → 더 빠짐
    a1.scatter([x], [c[x]], marker="x", s=ms(420), lw=5, color=hexc("up"), zorder=5, gid="sig:fake")
    a1.text(x, c[x] + yr * 0.07, L["fake"], ha="center", va="bottom", fontproperties=pb, fontsize=fz(30), color=white,
            path_effects=halo, zorder=6, gid="sig:fake")
    # 진짜 반등 O: 하단 + RSI 30 아래
    a1.scatter([o], [c[o]], marker="o", s=ms(900), facecolors="none", edgecolors=hexc("gold"), lw=5, zorder=5, gid="sig:real")
    a1.text(o, c[o] - yr * 0.085, L["real"], ha="center", va="top", fontproperties=pb, fontsize=fz(30), color=hexc("gold"), bbox=key_box,
            path_effects=halo, zorder=6, gid="sig:real")
    # 상단 돌파 + RSI 70 위 유지 구간
    r0, r1 = ride[0], ride[-1]
    a1.text(r0 - 3, c[r0], L["trend"], ha="right", va="center", fontproperties=pb, fontsize=fz(28), color=white,
            path_effects=halo, zorder=6, gid="sig:trend")
    a1.text(s0, a1.get_ylim()[1], L["price_title"], ha="left", va="top", fontproperties=pb, fontsize=fz(28), color=muted, gid="static")
    # ---- 아래: RSI
    a2.axhspan(70, 100, color=hexc("up"), alpha=0.12, lw=0, gid="static")
    a2.axhspan(0, 30, color=hexc("down"), alpha=0.14, lw=0, gid="static")
    a2.axhline(70, color=hexc("up"), lw=2, ls=(0, (5, 4)), gid="static")
    a2.axhline(30, color=hexc("down"), lw=2, ls=(0, (5, 4)), gid="static")
    a2.plot(t[s0:], rsi[s0:], color=white, lw=2.6)
    a2.text(e + 2, 70, L["hot"], va="center", ha="left", fontproperties=pb, fontsize=fz(24), color=white, gid="static")
    a2.text(e + 2, 30, L["cold"], va="center", ha="left", fontproperties=pb, fontsize=fz(24), color=white, gid="static")
    a2.set_ylim(5, 100)
    for i, col, g in ((x, hexc("up"), "sig:fake"), (o, hexc("gold"), "sig:real")):
        a2.scatter([i], [rsi[i]], s=ms(160), color=col, edgecolors=hexc("ink"), lw=2, zorder=5, gid=g)
        a2.text(i + 2.2, rsi[i], f"{rsi[i]:.0f}", va="center", ha="left", fontproperties=pb, fontsize=fz(26), color=white,
                path_effects=halo, gid=g)
    a2.text(s0, 99, L["rsi_title"], ha="left", va="top", fontproperties=pb, fontsize=fz(26), color=muted, gid="static")
    # 같은 날을 위·아래로 잇는 세로 점선 (이중 축 없이 두 패널을 맞춰 읽게)
    for i, col, g in ((x, hexc("up"), "sig:fake"), (o, hexc("gold"), "sig:real")):
        for ax in (a1, a2):
            ax.axvline(i, color=col, lw=1.4, ls=(0, (2, 4)), alpha=0.55, zorder=1, gid=g)
    if keep:      # 그려지는 차트 애니메이션용 (신호 시각 = 그 날까지 그려졌을 때, 효과음 종류)
        return fig, {"x0": s0 - 1, "x1": e + 1, "head": (a1, t, c),
                     "sig": {"fake": (int(x), "alert_low"), "real": (int(o), "ding"), "trend": (int(r0), "pop")}}
    out = wd / "comp" / "chart_bb_rsi.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, transparent=True)
    plt.close(fig)
    (wd / "comp" / "chart_bb_rsi.json").write_text(json.dumps(
        {"fake_idx": int(x), "fake_rsi": round(float(rsi[x]), 1), "real_idx": int(o), "real_rsi": round(float(rsi[o]), 1),
         "drop_after_fake_pct": round(float((c[o] / c[x] - 1) * 100), 1)}, ensure_ascii=False), encoding="utf-8")
    return out


def ema(x, n: int):
    import numpy as np
    a, o = 2 / (n + 1), np.empty(len(x))
    o[0] = x[0]
    for i in range(1, len(x)):
        o[i] = a * x[i] + (1 - a) * o[i - 1]
    return o


def macd(close, fast: int = 12, slow: int = 26, sig: int = 9):
    """MACD 선(EMA12 - EMA26) · 시그널(MACD 의 EMA9) · 히스토그램(둘의 차)."""
    import numpy as np
    c = np.asarray(close, float)
    m = ema(c, fast) - ema(c, slow)
    s = ema(m, sig)
    return m, s, m - s


def squeeze_series(seed: int, n: int = 112):
    """교육용 가상 주가: 출렁이며 하락(밴드 넓음) → 좁은 횡보(스퀴즈) → 상단 돌파 급등.
    조건: 돌파 직전 8일 안에 0선 아래 골든크로스, 그 뒤 20일간 데드크로스 없음, 돌파 후 10일 안에 MACD 0선 위로(양전환),
    스퀴즈 폭이 앞 구간 최대 폭의 45% 미만, 돌파 뒤 25% 이상 상승. 조건을 만족하는 첫 시드를 쓴다 (결정적)."""
    import numpy as np
    for sd in range(seed, seed + 3000):
        rng = np.random.default_rng(sd)
        drift = np.r_[np.full(45, -0.004), np.full(40, -0.0004), np.full(n - 85, 0.010)]
        vol = np.r_[np.full(45, 0.016), np.full(40, 0.0035), np.full(n - 85, 0.010)]
        c = 100 * np.exp(np.cumsum(drift + vol * rng.standard_normal(n)))
        mid, up, lo, _ = indicators(c)
        bw = (up - lo) / mid
        m, sg, h = macd(c)
        brk = [i for i in range(84, 100) if c[i] > up[i - 1]]
        if not brk:
            continue
        b = brk[0]
        cross = [i for i in range(60, n) if (h[i - 1] <= 0 < h[i]) or (h[i - 1] >= 0 > h[i])]
        gc = [i for i in cross if b - 8 <= i <= b + 1 and h[i] > 0 and m[i] < 0]
        if not gc:
            continue
        g = gc[-1]
        if any(g < i < b + 20 for i in cross):
            continue
        z = [i for i in range(g, n) if m[i - 1] <= 0 < m[i]]
        wide = float(np.nanmax(bw[25:45]))
        sq = int(np.nanargmin(bw[50:b])) + 50
        if not z or z[0] > b + 10 or not bw[sq] < 0.45 * wide or c[-1] < c[b] * 1.25:
            continue
        s0 = next(i for i in range(45, b) if bw[i] < 0.4 * wide)       # 폭이 40% 아래로 줄어든 날부터
        return {"c": c, "mid": mid, "up": up, "lo": lo, "bw": bw, "macd": m, "signal": sg, "hist": h,
                "brk": b, "gc": g, "zero": z[0], "sq0": s0, "sq1": b - 1, "seed": sd, "wide": wide}
    raise RuntimeError("스퀴즈·MACD 예시 데이터 조건을 만족하는 시드를 못 찾음")


def make_bb_macd_chart(spec: dict, wd: Path, keep: bool = False):
    """다크 네이비 2단 차트: 위 = 주가 + 볼린저밴드(20, 2) + 스퀴즈 구간 박스 + 상단 돌파,
    아래 = MACD(12, 26, 9) 선·시그널 선 + 0선 히스토그램 + 골든크로스 동그라미·양전환. 이중 축 없음, 선 이름은 선 끝에."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib import font_manager as fm
    from matplotlib import patheffects as pe
    from matplotlib.patches import Rectangle
    from stats_longform.common import _font_path
    pb = fm.FontProperties(fname=str(_font_path("Pretendard-Bold.otf", "malgunbd.ttf")))
    hexc = lambda c: "#%02x%02x%02x" % PAL[c]  # noqa: E731
    halo = [pe.withStroke(linewidth=7, foreground="#%02x%02x%02x" % CHART_BG)]
    L = {"upper": "상단", "mid": "중심", "lower": "하단", "squeeze": "스퀴즈 구간", "breakout": "상단 돌파",
         "price_title": "주가 + 볼린저밴드(20, 2)", "macd_title": "MACD(12, 26, 9)", "macd": "MACD", "signal": "시그널",
         "golden": "골든크로스", "zero": "0선 위로", **spec.get("labels", {})}
    d = squeeze_series(spec.get("seed", 7))
    c, mid, up, lo = d["c"], d["mid"], d["up"], d["lo"]
    m, sg, h = d["macd"], d["signal"], d["hist"]
    b, g, z, q0, q1 = d["brk"], d["gc"], d["zero"], d["sq0"], d["sq1"]
    t = np.arange(len(c))
    s0 = 22
    e = len(c) - 1
    band_c, white, muted, gold = "#8FA3C8", hexc("white"), hexc("muted"), hexc("gold")
    fig, a1, a2, fz, ms, key_box = chart_fig(spec, [0.05, 0.04, 0.80, 0.25])
    # ---- 위: 주가 + 밴드
    a1.fill_between(t[s0:], lo[s0:], up[s0:], color=band_c, alpha=0.13, lw=0)
    a1.plot(t[s0:], up[s0:], color=band_c, lw=2)
    a1.plot(t[s0:], lo[s0:], color=band_c, lw=2)
    a1.plot(t[s0:], mid[s0:], color=band_c, lw=1.6, ls=(0, (4, 4)), alpha=0.8)
    a1.plot(t[s0:], c[s0:], color=white, lw=3, solid_capstyle="round")
    for v, key in ((up[e], "upper"), (mid[e], "mid"), (lo[e], "lower")):
        a1.text(e + 2, v, L[key], va="center", ha="left", fontproperties=pb, fontsize=fz(26), color=muted, gid="end")
    ymin, ymax = np.nanmin(lo[s0:]), np.nanmax(up[s0:])
    yr = ymax - ymin
    a1.set_ylim(ymin - yr * 0.08, ymax + yr * 0.12)
    a1.set_xlim(s0 - 1, e + 1)
    # 스퀴즈 구간: 좁아진 밴드를 감싸는 골드 점선 박스
    bl, bh = np.nanmin(lo[q0:q1 + 1]), np.nanmax(up[q0:q1 + 1])
    pad = yr * 0.035
    a1.add_patch(Rectangle((q0 - 0.5, bl - pad), q1 - q0 + 1, bh - bl + 2 * pad, fc=(1, 0.784, 0.341, 0.05),
                           ec=gold, lw=2.6, ls=(0, (5, 3)), zorder=4, gid="sig:squeeze"))
    a1.text((q0 + q1) / 2, bl - pad - yr * 0.03, L["squeeze"], ha="center", va="top", fontproperties=pb, fontsize=fz(30),
            color=gold, path_effects=halo, zorder=6, gid="sig:squeeze")
    # 상단 돌파 점 + 이름
    a1.scatter([b], [c[b]], s=ms(200), color=hexc("up"), edgecolors=hexc("ink"), lw=2, zorder=6, gid="sig:breakout")
    a1.annotate(L["breakout"], (b, c[b]), xytext=(b - 3, max(c[b], bh + pad) + yr * 0.16), ha="right", va="bottom", bbox=key_box,
                fontproperties=pb, fontsize=fz(30), color=hexc("up"), path_effects=halo, zorder=6, gid="sig:breakout",
                arrowprops={"arrowstyle": "-", "color": hexc("up"), "lw": 2, "shrinkA": 4, "shrinkB": 8})
    a1.text(s0, a1.get_ylim()[1], L["price_title"], ha="left", va="top", fontproperties=pb, fontsize=fz(28), color=muted, gid="static")
    # ---- 아래: MACD
    hc = [hexc("up") if v >= 0 else hexc("down") for v in h[s0:]]
    a2.bar(t[s0:], h[s0:], width=0.75, color=hc, alpha=0.55, lw=0)
    a2.axhline(0, color=(1, 1, 1, 0.35), lw=1.6, gid="static")
    a2.plot(t[s0:], m[s0:], color=white, lw=2.8)
    a2.plot(t[s0:], sg[s0:], color=gold, lw=2.2, ls=(0, (5, 3)))
    lo2 = min(np.min(m[s0:]), np.min(sg[s0:]), np.min(h[s0:]))
    hi2 = max(np.max(m[s0:]), np.max(sg[s0:]), np.max(h[s0:]))
    r2 = hi2 - lo2
    a2.set_ylim(lo2 - r2 * 0.30, hi2 + r2 * 0.22)
    gap = r2 * 0.09                                   # 선 끝 이름이 겹치지 않게 위·아래로 벌린다
    ym, ys = (m[e] + gap, sg[e] - gap) if m[e] >= sg[e] else (m[e] - gap, sg[e] + gap)
    a2.text(e + 2, ym, L["macd"], va="center", ha="left", fontproperties=pb, fontsize=fz(24), color=white, gid="end")
    a2.text(e + 2, ys, L["signal"], va="center", ha="left", fontproperties=pb, fontsize=fz(24), color=gold, gid="end")
    # 골든크로스 동그라미 (MACD 가 시그널을 아래에서 위로)
    a2.scatter([g], [m[g]], marker="o", s=ms(700), facecolors="none", edgecolors=gold, lw=4, zorder=6, gid="sig:golden")
    a2.text(g - 2.5, m[g] - r2 * 0.12, L["golden"], ha="right", va="top", fontproperties=pb, fontsize=fz(28), color=gold,
            path_effects=halo, zorder=7, gid="sig:golden")
    # 양전환 (MACD 0선 위로)
    a2.scatter([z], [m[z]], s=ms(130), color=hexc("up"), edgecolors=hexc("ink"), lw=2, zorder=6, gid="sig:zero")
    a2.text(z + 2.5, -r2 * 0.05, L["zero"], ha="left", va="top", fontproperties=pb, fontsize=fz(26),
            color=hexc("up"), path_effects=halo, zorder=7, gid="sig:zero")
    a2.text(s0, a2.get_ylim()[1], L["macd_title"], ha="left", va="top", fontproperties=pb, fontsize=fz(26), color=muted, gid="static")
    # 골든크로스 날을 위·아래로 잇는 세로 점선
    for ax in (a1, a2):
        ax.axvline(g, color=gold, lw=1.4, ls=(0, (2, 4)), alpha=0.55, zorder=1, gid="sig:golden")
    if keep:
        return fig, {"x0": s0 - 1, "x1": e + 1, "head": (a1, t, c),
                     "sig": {"squeeze": (int(q1), "pop"), "golden": (int(g), "ding"), "breakout": (int(b), "pop"),
                             "zero": (int(z), None)}}
    out = wd / "comp" / "chart_bb_macd.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, transparent=True)
    plt.close(fig)
    (wd / "comp" / "chart_bb_macd.json").write_text(json.dumps(
        {"seed": d["seed"], "squeeze": [int(q0), int(q1)], "breakout_idx": int(b), "golden_idx": int(g),
         "golden_macd": round(float(m[g]), 3), "zero_cross_idx": int(z),
         "squeeze_width_ratio": round(float(np.nanmin(d["bw"][q0:q1 + 1]) / d["wide"]), 2),
         "rise_after_breakout_pct": round(float((c[e] / c[b] - 1) * 100), 1)}, ensure_ascii=False), encoding="utf-8")
    return out


def breakout_series(seed: int, n: int = 112):
    """교육용 가상 주가 + 거래량: 횡보 → 상단을 살짝 넘는 가짜 돌파(거래량 평균 이하) → 중심선 아래로 되밀림 → 횡보
    → 상단을 강하게 뚫는 진짜 돌파(거래량 = 직전 20일 평균의 2.5배) → 밴드 상단을 타고 상승. 조건을 만족하는 첫 시드 (결정적)."""
    import numpy as np
    for sd in range(seed, seed + 5000):
        rng = np.random.default_rng(sd)
        drift = np.r_[np.full(40, 0.0), np.full(5, 0.011), np.full(7, -0.009), np.full(30, 0.001),
                      np.full(4, 0.022), np.full(n - 86, 0.006)]
        vol = np.r_[np.full(82, 0.007), np.full(n - 82, 0.011)]
        c = 100 * np.exp(np.cumsum(drift + vol * rng.standard_normal(n)))
        mid, up, lo, _ = indicators(c)
        over = [i for i in range(25, n) if c[i] > up[i]]
        fake = [i for i in over if 40 <= i <= 50]
        real = [i for i in over if 81 <= i <= 88]
        if not fake or not real or any(50 < i < real[0] for i in over) or any(25 <= i < 40 for i in over):
            continue
        f, r = fake[0], real[0]
        if not 1.008 <= max(c[i] / up[i] for i in fake) <= 1.03 or c[r] / up[r] < 1.01:
            continue
        back = [i for i in range(f + 1, min(f + 12, n)) if c[i] < mid[i]]       # 금방 안으로 되밀림
        ride = [i for i in range(r, n) if c[i] >= up[i] * 0.985]
        if not back or c[r] <= max(c[i] for i in fake) or c[-1] < c[r] * 1.12 or len(ride) < 10 or min(c[r:]) < c[r] * 0.97:
            continue
        v = 1e6 * np.exp(0.22 * rng.standard_normal(n))
        for i in range(max(f - 2, 0), min(f + 4, n)):                           # 가짜 돌파 구간: 평균보다 조용
            v[i] = 0.72 * v[i - 20:i].mean()
        v[r] = 2.5 * v[r - 20:r].mean()                                         # 진짜 돌파: 직전 20일 평균의 2.5배
        for k, mult in enumerate((1.9, 1.6, 1.4), 1):
            v[r + k] = mult * v[r - 20:r].mean()
        avg = np.full(n, np.nan)
        for i in range(20, n):
            avg[i] = v[i - 20:i].mean()                                         # 직전 20일 평균(당일 제외)
        return {"c": c, "mid": mid, "up": up, "lo": lo, "vol": v, "vavg": avg, "fake": fake, "f": f, "r": r,
                "back": back[0], "seed": sd}
    raise RuntimeError("볼린저·거래량 예시 데이터 조건을 만족하는 시드를 못 찾음")


def make_bb_volume_chart(spec: dict, wd: Path, keep: bool = False):
    """다크 네이비 2단 차트: 위 = 주가 + 볼린저밴드(20, 2) + 가짜 돌파(X, 파랑)·진짜 돌파(O, 골드),
    아래 = 거래량 막대 + 직전 20일 평균 점선 — 가짜 구간은 평균 이하(파랑), 진짜 돌파 날은 2.5배(골드)와 뒤이은 큰 거래(빨강).
    이중 축 없음, 선 이름은 선 끝에 직접."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib import font_manager as fm
    from matplotlib import patheffects as pe
    from stats_longform.common import _font_path
    pb = fm.FontProperties(fname=str(_font_path("Pretendard-Bold.otf", "malgunbd.ttf")))
    hexc = lambda c: "#%02x%02x%02x" % PAL[c]  # noqa: E731
    halo = [pe.withStroke(linewidth=7, foreground="#%02x%02x%02x" % CHART_BG)]
    d = breakout_series(spec.get("seed", 7))
    c, mid, up, lo, v, avg = d["c"], d["mid"], d["up"], d["lo"], d["vol"], d["vavg"]
    f, r, fake = d["f"], d["r"], d["fake"]
    ratio = v[r] / avg[r]
    L = {"upper": "상단", "mid": "중심", "lower": "하단", "fake": "가짜 돌파", "real": "진짜 돌파",
         "price_title": "주가 + 볼린저밴드(20, 2)", "vol_title": "거래량", "avg": "20일 평균",
         "quiet": "평균 이하(조용)", "burst": f"거래량 {ratio:.1f}배 폭발", **spec.get("labels", {})}
    t = np.arange(len(c))
    s0, e = 22, len(c) - 1
    band_c, white, muted, gold = "#8FA3C8", hexc("white"), hexc("muted"), hexc("gold")
    fig, a1, a2, fz, ms, key_box = chart_fig(spec, [0.05, 0.04, 0.80, 0.25])
    # ---- 위: 주가 + 밴드
    a1.fill_between(t[s0:], lo[s0:], up[s0:], color=band_c, alpha=0.13, lw=0)
    a1.plot(t[s0:], up[s0:], color=band_c, lw=2)
    a1.plot(t[s0:], lo[s0:], color=band_c, lw=2)
    a1.plot(t[s0:], mid[s0:], color=band_c, lw=1.6, ls=(0, (4, 4)), alpha=0.8)
    a1.plot(t[s0:], c[s0:], color=white, lw=3, solid_capstyle="round")
    for val, key in ((up[e], "upper"), (mid[e], "mid"), (lo[e], "lower")):
        a1.text(e + 2, val, L[key], va="center", ha="left", fontproperties=pb, fontsize=fz(26), color=muted, gid="end")
    ymin, ymax = np.nanmin(lo[s0:]), np.nanmax(up[s0:])
    yr = ymax - ymin
    a1.set_ylim(ymin - yr * 0.06, ymax + yr * 0.12)
    a1.set_xlim(s0 - 1, e + 1)
    fx = max(fake, key=lambda i: c[i])                       # 가장 높이 고개 내민 날에 X
    a1.scatter([fx], [c[fx]], marker="x", s=ms(420), lw=5, color=hexc("down"), zorder=6, gid="sig:fake")
    a1.text(fx, c[fx] + yr * 0.07, L["fake"], ha="center", va="bottom", fontproperties=pb, fontsize=fz(30),
            color=hexc("down"), path_effects=halo, zorder=7, gid="sig:fake")
    a1.scatter([r], [c[r]], marker="o", s=ms(900), facecolors="none", edgecolors=gold, lw=5, zorder=6, gid="sig:real")
    a1.text(r + 2.5, c[r] - yr * 0.02, L["real"], ha="left", va="top", fontproperties=pb, fontsize=fz(30), color=gold, bbox=key_box,
            path_effects=halo, zorder=7, gid="sig:real")
    a1.text(s0, a1.get_ylim()[1], L["price_title"], ha="left", va="top", fontproperties=pb, fontsize=fz(28), color=muted, gid="static")
    # ---- 아래: 거래량
    quiet = set(range(max(f - 2, 0), min(f + 4, len(c))))
    cols = [hexc("down") if i in quiet else gold if i == r else hexc("up") if r < i <= r + 3 else "#5B6B8C"
            for i in t[s0:]]
    a2.bar(t[s0:], v[s0:], width=0.75, color=cols, lw=0)
    a2.plot(t[s0:], avg[s0:], color=white, lw=2, ls=(0, (4, 3)), alpha=0.85)
    a2.text(e + 2, avg[e], L["avg"], va="center", ha="left", fontproperties=pb, fontsize=fz(22), color=white, gid="end")
    a2.set_ylim(0, v[s0:].max() * 1.32)
    qx = (min(quiet) + max(quiet)) / 2
    a2.text(qx, max(v[max(f - 8, 0):f + 8].max(), avg[f]) * 1.08, L["quiet"], ha="center", va="bottom", fontproperties=pb, fontsize=fz(26),
            color=hexc("down"), path_effects=halo, zorder=7, gid="sig:quiet")
    tall = bool(spec.get("_tall"))                            # 풀스크린은 글자가 커서 막대 왼쪽에 (오른쪽 잘림 방지)
    a2.text(r - 1.8 if tall else r + 1.8, v[r] * 1.02, L["burst"], ha="right" if tall else "left", va="top", fontproperties=pb, fontsize=fz(28), color=gold,
            path_effects=halo, zorder=7, gid="sig:real")
    a2.text(s0, a2.get_ylim()[1], L["vol_title"], ha="left", va="top", fontproperties=pb, fontsize=fz(26), color=muted, gid="static")
    for i, col, g in ((fx, hexc("down"), "sig:fake"), (r, gold, "sig:real")):   # 같은 날을 위·아래로 잇는 세로 점선
        for ax in (a1, a2):
            ax.axvline(i, color=col, lw=1.4, ls=(0, (2, 4)), alpha=0.55, zorder=1, gid=g)
    if keep:
        return fig, {"x0": s0 - 1, "x1": e + 1, "head": (a1, t, c),
                     "sig": {"fake": (int(fx), "alert_low"), "quiet": (int(max(quiet)), None), "real": (int(r), "ding")}}
    out = wd / "comp" / "chart_bb_volume.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, transparent=True)
    plt.close(fig)
    (wd / "comp" / "chart_bb_volume.json").write_text(json.dumps(
        {"seed": d["seed"], "fake_idx": int(fx), "fake_over_upper_pct": round(float((c[fx] / up[fx] - 1) * 100), 2),
         "fake_vol_ratio": round(float(max(v[i] / avg[i] for i in quiet)), 2), "back_below_mid_idx": int(d["back"]),
         "real_idx": int(r), "real_vol_ratio": round(float(ratio), 2),
         "rise_after_real_pct": round(float((c[e] / c[r] - 1) * 100), 1)}, ensure_ascii=False), encoding="utf-8")
    return out


# =========================================================================== 4-1. 그려지는 차트 애니메이션 (Phase 37)
CHART_MAKERS = {"bollinger_rsi": "make_bb_chart", "bollinger_macd": "make_bb_macd_chart",
                "bollinger_volume": "make_bb_volume_chart"}
ANIM = {"delay": 0.30, "draw": 4.0, "pop": 0.28, "end_fade": 0.30, "tail": 0.45}   # 초 (합계 약 4.75초)


def _ease_io(p):
    import numpy as np
    return 0.5 - 0.5 * np.cos(np.pi * np.clip(p, 0, 1))


def _ease_back(q: float) -> float:
    """0→1, 살짝 넘쳤다 돌아오는 '톡' 곡선."""
    c1 = 1.70158
    q = min(max(q, 0.0), 1.0)
    return 1 + (c1 + 1) * (q - 1) ** 3 + c1 * (q - 1) ** 2


def animate_chart(spec: dict, wd: Path, sid: str, fps: int = FPS) -> dict:
    """matplotlib 프레임 누적 렌더: 주가선·밴드·보조지표가 왼쪽→오른쪽으로 그려지고(펜 끝 점),
    신호 표시(X·O·박스·라벨)는 그 날까지 그려지는 순간 '톡' 나타나며, 선 끝 이름은 다 그린 뒤 페이드인.
    → wd/anim/<sid>/f_0000.png … (1080x880 RGBA) + 신호 시각/효과음 목록."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.collections import PathCollection
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle
    from matplotlib.text import Annotation, Text
    from matplotlib.transforms import blended_transform_factory
    fig, info = globals()[CHART_MAKERS[spec["kind"]]](spec, wd, keep=True)
    out = wd / "anim" / sid
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    x0, x1 = info["x0"], info["x1"]
    n = int(round((ANIM["delay"] + ANIM["draw"] + ANIM["tail"]) * fps))
    ts = np.arange(n) / fps
    xs = x0 + (x1 - x0) * _ease_io((ts - ANIM["delay"]) / ANIM["draw"])
    t_end = ANIM["delay"] + ANIM["draw"]
    sig_t = {}
    for name, (idx, _) in info["sig"].items():
        k = int(np.argmax(xs >= idx)) if (xs >= idx).any() else n - 1
        sig_t[name] = float(ts[k])
    groups: dict[str, list] = {"data": [], "end": [], "sig": []}
    for ax in fig.axes:
        for a in [*ax.lines, *ax.collections, *ax.patches, *ax.texts]:
            g = a.get_gid() or ""
            if g == "static":
                continue
            base = 1.0 if a.get_alpha() is None else a.get_alpha()
            if g.startswith("sig:"):
                groups["sig"].append((a, g[4:], base, a.get_sizes().copy() if isinstance(a, PathCollection) else None))
            elif g == "end" or isinstance(a, Text):
                groups["end"].append((a, base))
            else:
                groups["data"].append((ax, a))
    hax, ht, hc = info["head"]                     # 펜 끝: 주가선 맨 앞에서 빛나는 점
    glow = hax.scatter([], [], s=520, color=(1, 1, 1, 0.18), lw=0, zorder=8)
    dot = hax.scatter([], [], s=90, color="#ffffff", lw=0, zorder=9)
    for i in range(n):
        t, xk = ts[i], float(xs[i])
        clip = {ax: Rectangle((x0 - 1, -1), xk - x0 + 1, 3, transform=blended_transform_factory(ax.transData, ax.transAxes))
                for ax in fig.axes}
        for ax, a in groups["data"]:
            a.set_clip_path(clip[ax])
        for a, base in groups["end"]:
            q = (t - t_end) / ANIM["end_fade"]
            a.set_visible(q > 0)
            a.set_alpha(base * min(1.0, max(q, 0.0)))
        for a, name, base, sizes in groups["sig"]:
            q = (t - sig_t[name]) / ANIM["pop"]
            a.set_visible(q > 0)
            if q <= 0:
                continue
            if sizes is not None:                  # 점·동그라미·X: 0 → 120% → 100% 크기
                a.set_sizes(sizes * max(_ease_back(q), 0.0) ** 2)
            elif isinstance(a, (Text, Line2D)):
                a.set_alpha(base * min(1.0, q * 1.6))
                if isinstance(a, Annotation) and a.arrow_patch is not None:
                    a.arrow_patch.set_alpha(min(1.0, q * 1.6))
        drawing = ANIM["delay"] <= t <= t_end + 0.15
        if drawing and ht[0] <= xk <= ht[-1]:
            yk = float(np.interp(xk, ht, hc))
            fade = min(1.0, max(0.0, (t_end + 0.15 - t) / 0.15))
            glow.set_offsets([[xk, yk]])
            dot.set_offsets([[xk, yk]])
            glow.set_alpha(0.18 * fade)
            dot.set_alpha(fade)
        else:
            glow.set_offsets(np.empty((0, 2)))
            dot.set_offsets(np.empty((0, 2)))
        fig.canvas.draw()
        Image.fromarray(np.asarray(fig.canvas.buffer_rgba())).save(out / f"f_{i:04d}.png", compress_level=1)
    size = fig.canvas.get_width_height()
    plt.close(fig)
    events = [{"t": round(sig_t[nm], 3), "kind": kind, "why": f"chart:{nm}"}
              for nm, (_, kind) in info["sig"].items() if kind]
    meta = {"dir": str(out), "frames": n, "fps": fps, "size": list(size), "draw_sec": ANIM["draw"],
            "anim_sec": round(n / fps, 2), "signals": {k: round(v, 3) for k, v in sig_t.items()},
            "events": sorted(events, key=lambda e: e["t"])}
    (out / "anim.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


# =========================================================================== 5. TTS · 타임라인 · 자막
def sentences(text: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.?!])\s+", text.strip()) if x.strip()]


def say(ep: dict, text: str) -> str:
    """음성용 문장: 주문서 terms(예: RSI→알에스아이)를 한글 발음으로 바꾼다. 자막은 원문 그대로."""
    for k, v in sorted(ep.get("terms", {}).items(), key=lambda kv: -len(kv[0])):
        text = text.replace(k, v)
    from ai_gateway.tts_numbers import to_spoken   # 작업 지시서 #80: 음성은 한글 숫자, 자막은 원문 숫자
    from studio.pipeline.number_ko import apply_pronunciation      # 작업 지시서 #110: 발음 사전
    return to_spoken(apply_pronunciation(text))


def _econ_default_voice(ep: dict) -> bool:
    """#267: 주문서에 다른 목소리를 명시하지 않았거나 SunHi 면 경제 기본 성우(+15%·+3Hz) 경로."""
    return not ep.get("voice") or ep.get("voice") == "ko-KR-SunHiNeural"


def _tts_gemini(ep: dict, wd: Path, voice: str) -> list[list[tuple[str, Path, float]]]:
    """주문서 "tts_engine": "gemini" — Gemini TTS(예: ko-kr-podcaster-4) 한 번 합성 → 문장별 wav.
    무료 티어 모델당 하루 10회라서 문장마다 부르지 않고 전체 대본을 1요청으로 합성해 ASR 로 자른다.
    대본·성우가 바뀌면 해시가 달라져 새로 합성한다(옛 wav 재사용 함정 방지)."""
    from studio.pipeline import gemini_tts as G
    texts = [[(t, say(ep, t)) for t in sentences(s["narration"])] for s in ep["scenes"]]
    flat = [sp for row in texts for _, sp in row]
    key = hashlib.sha1(f"gemini|{voice}|{econ_atempo_gemini()}|" .encode() + "\n".join(flat).encode()).hexdigest()[:12]
    wavs = [wd / "tts" / f"g_{key}_{i:02d}.wav" for i in range(len(flat))]
    if not all(w.exists() for w in wavs):
        parts, used, info = G.synth_script(flat, voice=voice, style="차분하고 또렷하게 뉴스 앵커처럼", model=ep.get("tts_model") or None)
        (wd / "tts" / f"g_{key}_info.json").write_text(json.dumps({"model": used, "voice": voice, "texts": flat,
                                                                 "info": {k: v for k, v in info.items() if k != "synth"}},
                                                                ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        for w, pcm in zip(wavs, parts):
            raw = w.with_suffix(".raw.wav")
            G.write_pcm(raw, pcm)
            run([ffmpeg_bin(), "-hide_banner", "-y", "-i", str(raw), "-af",
                 "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                 "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(w)])
            raw.unlink(missing_ok=True)
    from ai_gateway import audio_defects as AD
    for w in wavs:  # TTS 말미 풀스케일 노이즈 버스트('지직') 제거 — 캐시된 wav 에도 적용(멱등)
        cut = AD.trim_tail_burst(w)
        if cut is not None:
            print(f"[tts] {w.name}: 말미 노이즈 버스트 {cut:.2f}s 이후 제거")
    out, i = [], 0
    for row in texts:
        r = []
        for t, _ in row:
            with wave.open(str(wavs[i])) as w:
                r.append((t, wavs[i], w.getnframes() / w.getframerate()))
            i += 1
        out.append(r)
    return out


def econ_atempo_gemini() -> str:
    return "atempo=1.00"


def _tts_econ(ep: dict, wd: Path) -> list[list[tuple[str, Path, float]]]:
    """#409 경제 기본 성우: 전체 문장을 한 번에(Gemini Kore → 실패 시 전체를 로컬 복제). 두 목소리를 섞지 않는다."""
    from ai_gateway import econ_voice
    texts = [[(t, say(ep, t)) for t in sentences(s["narration"])] for s in ep["scenes"]]
    flat = [sp for row in texts for _, sp in row]
    key = hashlib.sha1(("econ409|" + "\n".join(flat)).encode()).hexdigest()[:12]
    wavs = [wd / "tts" / f"e_{key}_{i:02d}.wav" for i in range(len(flat))]
    if not all(w.exists() for w in wavs):
        econ_voice.speak_many([{"text": sp, "out": str(w)} for sp, w in zip(flat, wavs)], log=print)
    out, i = [], 0
    for row in texts:
        r = []
        for t, _ in row:
            with wave.open(str(wavs[i])) as w:
                r.append((t, wavs[i], w.getnframes() / w.getframerate()))
            i += 1
        out.append(r)
    return out


def tts(ep: dict, wd: Path) -> list[list[tuple[str, Path, float]]]:
    from ai_gateway import econ_voice
    from studio.pipeline import tts as T
    default = _econ_default_voice(ep)
    voice = ep.get("voice") or econ_voice.VOICE
    rate = ep.get("rate") or econ_voice.RATE
    pitch = ep.get("pitch") or econ_voice.PITCH
    out = []
    (wd / "tts").mkdir(parents=True, exist_ok=True)
    if ep.get("tts_engine") == "gemini":
        return _tts_gemini(ep, wd, voice)
    if default and ep.get("tts_engine") != "edge_sunhi":
        return _tts_econ(ep, wd)
    for s in ep["scenes"]:
        row = []
        for t in sentences(s["narration"]):
            spoken = say(ep, t)
            # 작업 지시서 #91: 말속도 1.15~1.2배. #267 기본 성우는 rate 안에 속도가 있어 배속 없음(1.00)
            tempo = "atempo=1.00" if default else econ_atempo()
            h = hashlib.sha1(f"{voice}|{rate}|{pitch}|{tempo}|{econ_voice.MASTER_VERSION}|{spoken}".encode()).hexdigest()[:12]
            wav = wd / "tts" / f"{h}.wav"
            if not wav.exists() and default:
                econ_voice.speak(spoken, wav, voice=voice, rate=rate, pitch=pitch, master=False, work_dir=wd / "tts")
            elif not wav.exists():
                mp3 = wav.with_suffix(".mp3")
                T.synth_with_retry(spoken, voice, rate, mp3)
                run([ffmpeg_bin(), "-hide_banner", "-y", "-i", str(mp3), "-af",
                     "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse," + tempo,
                     "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
            with wave.open(str(wav)) as w:
                row.append((t, wav, w.getnframes() / w.getframerate()))
        out.append(row)
    return out


def plan(ep: dict, voice: list) -> tuple[list[float], list[list[float]]]:
    """씬 길이 D_i 와 문장 시작 시각(최종 타임라인 기준)."""
    n = len(voice)
    lo, hi = ep.get("target_sec", [48, 55])
    tails = [TAIL] * (n - 1) + [END_TAIL]

    def lengths():
        return [LEAD + sum(x[2] for x in row) + SENT_GAP * (len(row) - 1) + tails[i] + (XF if i < n - 1 else 0)
                for i, row in enumerate(voice)]
    D = lengths()
    total = sum(D) - XF * (n - 1)
    if total < lo:                       # 너무 짧으면 각 씬 끝 여운을 고르게 늘린다
        extra = (lo + 0.5 - total) / n
        tails = [t + extra for t in tails]
        D = lengths()
    starts, acc = [], 0.0
    for i, row in enumerate(voice):
        s0 = acc - XF * i + LEAD
        st = []
        for t, _, dur in row:
            st.append(round(s0, 3))
            s0 += dur + SENT_GAP
        starts.append(st)
        acc += D[i]
    return D, starts


def build_narration(voice: list, starts: list, total: float, wd: Path) -> Path:
    import numpy as np
    sr = 48000
    buf = np.zeros(int((total + 0.5) * sr), dtype=np.int16)
    for row, st in zip(voice, starts):
        for (_, wav, _), t0 in zip(row, st):
            with wave.open(str(wav)) as w:
                a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            i = int(t0 * sr)
            buf[i:i + len(a)] = a[: len(buf) - i]
    out = wd / "narration.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(buf.tobytes())
    return out


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def subtitles(voice: list, starts: list, nar: Path, wd: Path, warns: list[str], margins: list[int] | None = None) -> Path:
    """margins[i] = 씬 i 자막 MarginV (0 = 기본 SUB margin_v). 풀스크린 차트 씬은 차트 아래 여백으로 내린다."""
    from studio.pipeline import align as A
    try:
        words, dev = A.transcribe(str(nar), "large-v3", log=lambda m: log(m.strip()))
        word_starts = [w[1] for w in words]
        log(f"whisper {dev}: 단어 {len(words)}개")
    except Exception as e:   # noqa: BLE001
        word_starts = []
        warns.append(f"whisper 실패 → 글자 수 비례 배분: {str(e)[:120]}")
    events = []
    margins = margins or [0] * len(voice)
    for row, st, mv in zip(voice, starts, margins):
        for (text, _, dur), t0 in zip(row, st):
            chunks = A.chunk_text(text, smart=True)
            near = [w for w in word_starts if t0 - 0.2 <= w <= t0 + dur + 0.2]
            spans = A.distribute(chunks, t0, t0 + dur, near, t0, t0 + dur + SENT_GAP)
            for c, (a, b) in zip(chunks, spans):
                line = A.strip_line_periods(A.wrap_lines(c, SUB["line_chars"], 2, smart=True)).rstrip(",")
                line = "\n".join(x.rstrip(",") for x in line.split("\n"))
                b = max(b, a + 0.6)
                if A.cps(c, a, b) > A.NF_CPS_MAX:
                    warns.append(f"자막 속도 {A.cps(c, a, b):.1f}자/초 > 12: {c}")
                events.append((a, b, line, mv))
    hdr = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
           "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
           f"Style: Sub,{SUB['font']},{SUB['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,"
           f"{SUB['outline']},{SUB['shadow']},2,60,60,{SUB['margin_v']},1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    body = "".join(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Sub,,0,0,{mv},,{t.replace(chr(10), chr(92) + 'N')}\n"
                   for a, b, t, mv in events)
    out = wd / "subs.ass"
    out.write_text(hdr + body, encoding="utf-8")
    srt = "".join(f"{i}\n{ass_time(a)} --> {ass_time(b)}\n{t}\n\n" for i, (a, b, t, _) in enumerate(events, 1))
    (wd / "subs.txt").write_text(srt, encoding="utf-8")
    return out


# =========================================================================== 6. FFmpeg · 소리
POP_AT = 0.35                  # 말풍선·라벨 '톡' 등장 (씬 시작 기준 초, xfade 끝난 직후)
SFX_GAIN = {"whoosh": -13.0, "pop": -14.0, "ding": -12.0, "alert_low": -13.0}   # dB (파일 피크 -3 dBFS 기준)
SFX_MIN_GAP = 0.30
BGM_UNDER = 0.135              # 말할 때 BGM = 내레이션 대비 13.5% (12~15%)
BGM_OPEN_DB = 3.0              # 말 쉬는 틈엔 +3dB 만 살짝 올라온다 (덕킹)
PEAK_MAX = 10 ** (-1.0 / 20)   # 믹스 피크 상한 -1 dBFS


def cut_times(dur: float, ncut: int, sent_rel: list[float] | None = None) -> list[float]:
    """씬 안 컷 시작 시각(씬 시작 기준 초). 컷 수 = 문장 수면 문장 시작에 맞추고, 아니면 고르게 나눈다.
    너무 짧은 컷(1.2초 미만)이 생기면 고르게 나눈다."""
    if ncut <= 1:
        return [0.0]
    if sent_rel and len(sent_rel) == ncut:
        t = [0.0] + [max(0.0, x - 0.05) for x in sent_rel[1:]]      # 말 시작 직전에 컷
    else:
        t = [dur * k / ncut for k in range(ncut)]
    ends = t[1:] + [dur]
    if any(b - a < 1.2 for a, b in zip(t, ends)):
        t = [dur * k / ncut for k in range(ncut)]
    return [round(x, 3) for x in t]


def scene_clip(i: int, s: dict, bgp: Path, fgp: Path, dur: float, wd: Path, fb: bool = False,
               sent_rel: list[float] | None = None, ep: dict | None = None,
               engine: str = "remotion") -> tuple[Path, dict | None, list[float]]:
    """씬 클립. 컷마다 배경 줌 + (그려지는 차트 프레임) + 글자 레이어 + (말풍선·라벨 컷 시작 POP_AT 초 페이드인),
    컷이 여럿이면 빠른 컷(하드 컷)으로 잇는다. 반환: (클립, 차트 애니메이션 정보 또는 None, 컷 시작 시각들)."""
    n = int(round(dur * FPS))
    cj = wd / "comp" / f"{s['id']}_cuts.json"
    tags = json.loads(cj.read_text(encoding="utf-8"))["tags"] if cj.exists() else [s["id"]]
    times = cut_times(dur, len(tags), sent_rel)
    fr = [int(round(t * FPS)) for t in times] + [n]
    out = wd / "clips" / f"{i:02d}_{s['id']}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    if engine == "remotion":          # 기본: 떨림 없는 StoryGenNews (zoompan 미사용)
        from econ_cartoon import news_engine as NE
        props = NE.scene_props(ep, s, tags, fr, FPS, wd / "comp")
        NE.render_scene(props, out, wd / "news_props")
        return out, None, times
    anim = None
    parts = []
    for k, tag in enumerate(tags):
        p = out if len(tags) == 1 else out.with_name(f"{out.stem}__c{k}.mp4")
        a = _cut_clip(s, tag, k, fr[k + 1] - fr[k], wd, fb, p)
        anim = anim or a
        parts.append(p)
    if len(parts) > 1:
        lst = out.with_suffix(".txt")
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
        run([ffmpeg_bin(), "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", out.name],
            cwd=out.parent)
    return out, anim, times


def _cut_clip(s: dict, tag: str, k: int, n: int, wd: Path, fb: bool, out: Path) -> dict | None:
    if s["type"] == "chart":
        z = f"1+0.015*on/{n}"
    elif fb:                           # 풀스크린 컷: 줌인/줌아웃을 번갈아 (컷마다 움직임이 달라 보이게)
        z = f"1+{FB_ZOOM}*on/{n}" if k % 2 == 0 else f"1+{FB_ZOOM}*(1-on/{n})"
    else:
        z = f"1+0.045*on/{n}"
    bgp, fgp = wd / "comp" / f"{tag}_bg.png", wd / "comp" / f"{tag}_fg.png"
    ins = ["-i", str(bgp)]
    fc = [f"[0:v]scale={W * 3}:{H * 3}:flags=lanczos,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={n}:s={W}x{H}:fps={FPS}[b]"]
    last, j = "[b]", 1
    anim = None
    chj = wd / "comp" / f"{tag}_chart.json"
    if chj.exists():
        cj = json.loads(chj.read_text(encoding="utf-8"))
        anim = animate_chart(cj["spec"], wd, tag)
        ins += ["-framerate", str(FPS), "-i", str(Path(anim["dir"]) / "f_%04d.png")]
        fc.append(f"{last}[{j}:v]overlay={cj['xy'][0]}:{cj['xy'][1]}:eof_action=repeat[c]")
        last, j = "[c]", j + 1
    ins += ["-loop", "1", "-framerate", str(FPS), "-i", str(fgp)]
    fc.append(f"{last}[{j}:v]overlay=0:0:shortest=1[f]")
    last, j = "[f]", j + 1
    popp = wd / "comp" / f"{tag}_pop.png"
    if popp.exists():
        ins += ["-loop", "1", "-framerate", str(FPS), "-i", str(popp)]
        fc.append(f"[{j}:v]format=rgba,fade=t=in:st={POP_AT}:d=0.12:alpha=1[p];{last}[p]overlay=0:0:shortest=1[g]")
        last = "[g]"
    fc.append(f"{last}format=yuv420p[v]")
    run([ffmpeg_bin(), "-hide_banner", "-y", *ins, "-filter_complex", ";".join(fc), "-map", "[v]", "-frames:v", str(n),
         "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "16", str(out)])
    return anim


def scene_starts(D: list[float]) -> list[float]:
    """최종 타임라인에서 씬 i 가 시작(= xfade 시작)하는 시각."""
    out, acc = [], 0.0
    for i, d in enumerate(D):
        out.append(round(acc - XF * i, 3))
        acc += d
    return out


def sfx_plan(scenes: list[dict], D: list[float], anims: list[dict | None], pops: list, total: float) -> list[dict]:
    """씬 전환 whoosh · 씬 안 컷 전환 작은 whoosh · 말풍선/라벨 pop · 차트 신호 ding(O)/alert_low(X)/pop.
    서로 SFX_MIN_GAP 이상 (우선순위 순). pops[i] = bool(씬 첫 컷 팝) 또는 [(컷 시작 초, 팝 여부), ...]."""
    st = scene_starts(D)
    ev = []
    for i, s in enumerate(scenes):
        if i > 0:
            ev.append({"t": max(0.0, st[i] - 0.05), "kind": "whoosh", "why": "transition", "prio": 2})
        cuts = pops[i] if isinstance(pops[i], list) else [(0.0, bool(pops[i]))]
        for k, (ct, has_pop) in enumerate(cuts):
            if k > 0:
                ev.append({"t": st[i] + ct, "kind": "whoosh", "why": "cut", "prio": 2, "gain": CUT_GAIN_DB})
            if has_pop:
                ev.append({"t": st[i] + ct + POP_AT, "kind": "pop", "why": "bubble", "prio": 1})
        for e in (anims[i] or {}).get("events", []):
            ev.append({"t": st[i] + e["t"], "kind": e["kind"], "why": e["why"], "prio": 0 if e["kind"] != "pop" else 1})
    chosen: list[dict] = []
    for e in sorted(ev, key=lambda x: (x["prio"], x["t"])):
        if e["t"] > total - 0.3 or any(abs(e["t"] - c["t"]) < SFX_MIN_GAP for c in chosen):
            continue
        chosen.append(e)
    return [{"t": round(e["t"], 3), "kind": e["kind"], "why": e["why"], "gain_db": e.get("gain", SFX_GAIN[e["kind"]])}
            for e in sorted(chosen, key=lambda x: x["t"])]


def mix_audio(nar: Path, total: float, events: list[dict], music: Path, wd: Path) -> tuple[Path, dict]:
    """numpy 믹스: 내레이션 + BGM(말할 때 13.5%, 쉴 때 +3dB 덕킹, 앞뒤 페이드) + 효과음 → mix.wav (피크 -1 dBFS 이하)."""
    import numpy as np
    from studio.pipeline import audio_kit as AK
    N = int(round(total * AK.SR))
    v = AK.read_wav(nar)[:N]
    v = np.pad(v, ((0, N - len(v)), (0, 0)))
    vr = AK.speech_rms(v)
    m = AK.loop_to(AK.read_wav(music), N)
    mr = float(np.sqrt((m ** 2).mean())) or 1e-6
    under = BGM_UNDER * vr / mr
    g = AK.duck_gain(v, N, under, under * 10 ** (BGM_OPEN_DB / 20))
    fin, fout = int(1.0 * AK.SR), int(1.8 * AK.SR)
    g[:fin] *= np.linspace(0, 1, fin)
    g[-fout:] *= np.linspace(1, 0, fout)
    bgm_t = m * g[:, None]
    fx = np.zeros((N, 2))
    for e in events:
        x = AK.read_wav(AK.ensure(e["kind"])) * 10 ** (e["gain_db"] / 20)
        i = int(e["t"] * AK.SR)
        fx[i:i + len(x)] += x[: N - i]
    mix = v + bgm_t + fx
    peak = float(np.abs(mix).max())
    scale = min(1.0, PEAK_MAX / peak) if peak else 1.0
    out = wd / "mix.wav"
    AK.write_wav(out, mix * scale)
    act = AK.frame_rms(v) > AK.frame_rms(v).max() * 10 ** (-32 / 20)
    br = AK.frame_rms(bgm_t)[: len(act)]
    info = {"bgm": str(music), "bgm_vs_voice_pct": round(100 * float(np.sqrt((br[act] ** 2).mean())) / vr, 1),
            "bgm_gap_vs_voice_pct": round(100 * float(np.sqrt((br[~act] ** 2).mean())) / vr, 1) if (~act).any() else None,
            "mix_peak_dbfs_before": round(AK.db(peak), 2), "mix_scale_db": round(AK.db(scale), 2),
            "sfx_count": len(events)}
    return out, info


def final_mux(clips: list[Path], D: list[float], mix: Path, ass: Path, total: float, out: Path) -> None:
    ins, fc = [], []
    for c in clips:
        ins += ["-i", str(c)]
    prev, acc = "[0:v]", 0.0
    for k in range(1, len(clips)):
        acc += D[k - 1]
        off = acc - XF * k
        lab = f"[x{k}]"
        fc.append(f"{prev}[{k}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}{lab}")
        prev = lab
    fc.append(f"{prev}subtitles={ass.name},format=yuv420p[v]")
    a = len(clips)
    fc.append(f"[{a}:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,alimiter=limit=0.84:level=disabled,"
              f"atrim=0:{total:.3f}[a]")
    run([ffmpeg_bin(), "-hide_banner", "-y", *ins, "-i", str(mix),
         "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
         "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-r", str(FPS), "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)], cwd=ass.parent)


def audio_check(p: Path) -> dict:
    """최종 MP4 오디오: 최대 음량(dBFS)·평균·클리핑 여부 (max_volume >= -0.1 dB 이면 클리핑 의심)."""
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(p), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    mx = re.search(r"max_volume: (-?[\d.]+) dB", r.stderr)
    mean = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
    mxv = float(mx.group(1)) if mx else None
    return {"max_volume_db": mxv, "mean_volume_db": float(mean.group(1)) if mean else None,
            "clipping": mxv is None or mxv >= -0.1}


def chart_anim_check(final: Path, t0: float, anim: dict, wd: Path, sid: str) -> dict:
    """최종 영상에서 차트 씬의 '그리기 초반'과 '다 그린 뒤' 프레임을 뽑아 차트 영역 픽셀 차이로 재생을 확인."""
    import numpy as np
    xy = json.loads((wd / "comp" / f"{sid}_chart.json").read_text(encoding="utf-8"))["xy"]
    w, h = anim["size"]
    shots = []
    for tag, tt in (("early", t0 + ANIM["delay"] + 0.6), ("mid", t0 + ANIM["delay"] + ANIM["draw"] * 0.55),
                    ("done", t0 + anim["anim_sec"] + 0.3)):
        png = wd / f"check_{sid}_{tag}.png"
        run([ffmpeg_bin(), "-hide_banner", "-y", "-ss", f"{tt:.3f}", "-i", str(final), "-frames:v", "1", str(png)])
        shots.append(np.asarray(Image.open(png).convert("L").crop((xy[0], xy[1], xy[0] + w, xy[1] + h)), float))
    d1 = float(np.abs(shots[1] - shots[0]).mean())
    d2 = float(np.abs(shots[2] - shots[1]).mean())
    return {"diff_early_mid": round(d1, 2), "diff_mid_done": round(d2, 2), "ok": d1 > 1.0 and d2 > 1.0,
            "frames": anim["frames"], "anim_sec": anim["anim_sec"], "signals": anim["signals"]}


def probe(p: Path) -> dict:
    r = subprocess.run([ffmpeg_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type",
                        "-of", "json", str(p)], capture_output=True, text=True)
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    return {"duration": float(j.get("format", {}).get("duration", 0)), "w": v.get("width"), "h": v.get("height"),
            "audio": any(s.get("codec_type") == "audio" for s in j.get("streams", []))}


# =========================================================================== 7. 메타 · 업로드
def meta_text(ep: dict) -> str:
    m = ep["meta"]
    cands = "\n".join(f"  {'*' if c == ep['title'] else '-'} {c}" for c in ep["title_candidates"])
    return (f"[제목]\n{ep['title']}\n\n[제목 후보 3개 (* 선택)]\n{cands}\n\n[설명]\n{m['description']}\n\n"
            f"{ep['source']}\n\n{' '.join(m['hashtags'])}\n\n[해시태그]\n{' '.join(m['hashtags'])}\n\n"
            f"[고정댓글]\n{m['pinned_comment']}\n"
            + ("\n[안내] 고정댓글의 브리핑 링크 자리는 업로드 전에 실제 주소로 바꿔 주세요. 대본 CTA 는 '고정댓글' 로 안내합니다.\n"
               if "여기에 붙여" in m["pinned_comment"] else ""))


def publish(files: dict[str, Path], q: Path | None) -> list[str]:
    if q is None:
        return ["shorts-queue 폴더를 찾지 못해 업로드 생략"]
    dst = q / "rendered"
    dst.mkdir(parents=True, exist_ok=True)
    for name, src in files.items():
        tmp = dst / (name + ".part")
        shutil.copyfile(src, tmp)
        tmp.replace(dst / name)
        log(f"업로드 {dst / name}")
    return []


def contact_sheet(pngs: list[Path], out: Path, cols: int = 5, tw: int = 360) -> Path:
    """세로 화면 여러 장 → 한 장 시안 (컷 번호 작게 표시)."""
    th = tw * H // W
    rows = (len(pngs) + cols - 1) // cols
    gap = 12
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * th + (rows + 1) * gap), (24, 28, 36))
    d = ImageDraw.Draw(sheet)
    for n, p in enumerate(pngs):
        x, y = gap + (n % cols) * (tw + gap), gap + (n // cols) * (th + gap)
        sheet.paste(Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS), (x, y))
        d.text((x + 10, y + 8), f"{n + 1}", font=font(30, "black"), fill=PAL["gold"], stroke_width=4, stroke_fill=PAL["ink"])
    sheet.save(out)
    return out


# =========================================================================== main
def dry_run(ep: dict, wd: Path) -> int:
    """네트워크·GPU 없이: 기존 comp/*_bg.png 로 StoryGenNews props 를 만들고 첫 씬 최대 10초를 Remotion 으로 렌더."""
    from econ_cartoon import news_engine as NE
    ready = [x for x in ep["scenes"] if (wd / "comp" / f"{x['id']}_cuts.json").exists()
             or (wd / "comp" / f"{x['id']}_bg.png").exists()]
    if not ready:
        log(f"dry-run: {wd / 'comp'} 에 합성 이미지가 없다 — 먼저 --preview-only 로 comp 를 만들어야 한다")
        return 1
    s = ready[0]
    cj = wd / "comp" / f"{s['id']}_cuts.json"
    if not cj.exists():
        cj.write_text(json.dumps({"tags": [s["id"]]}), encoding="utf-8")
    tags = json.loads(cj.read_text(encoding="utf-8"))["tags"]
    dur = min(10.0, max(len(s["narration"]) / 6.0, 1.3 * len(tags)))
    times = cut_times(dur, len(tags))
    fr = [int(round(t * FPS)) for t in times] + [int(round(dur * FPS))]
    props = NE.scene_props(ep, s, tags, fr, FPS, wd / "comp")
    out = wd / "dryrun" / f"{s['id']}_news.mp4"
    NE.render_scene(props, out, wd / "news_props")
    pr = probe(out)
    log(json.dumps({"engine": "remotion/StoryGenNews", "zoompan": False, "out": str(out), "cuts": len(tags),
                    "duration": round(pr["duration"], 2), "size": f"{pr['w']}x{pr['h']}"}, ensure_ascii=False))
    return 0 if (pr["w"], pr["h"]) == (W, H) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", required=True)
    ap.add_argument("--preview-only", action="store_true", help="씬 1(훅) 합성 PNG 만 만들고 끝")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--variant", help="시험 빌드 이름(예: v2) → {prefix}_v2_test.mp4 · _v2_report.json (meta 없음, 업로더 대상 아님)")
    ap.add_argument("--layout", choices=["fullbleed", "classic"], help="주문서 layout 덮어쓰기")
    ap.add_argument("--vtuber", action="store_true", help="(기본 ON, 호환용) 둥근 앵커 PIP 버튜버")
    ap.add_argument("--no-vtuber", action="store_true", help="버튜버 PIP 끄기 (주문서 \"vtuber\": false 도 동일)")
    ap.add_argument("--engine", choices=["remotion", "ffmpeg"], default="remotion",
                    help="컷 모션·합성 엔진. remotion=StoryGenNews(기본, 떨림 없음) / ffmpeg=구형 zoompan(비상용)")
    ap.add_argument("--dry-run", action="store_true",
                    help="TTS·이미지 생성 없이 기존 comp 이미지로 StoryGenNews props 만 만든다(씬 1개 샘플 렌더 포함)")
    a = ap.parse_args()
    ep = json.loads((EPISODES / f"{a.ep}.json").read_text(encoding="utf-8"))
    if a.layout:
        ep["layout"] = a.layout
    wd = OUT / ep["id"]
    wd.mkdir(parents=True, exist_ok=True)
    pre = ep.get("out_prefix", ep["id"]) + (f"_{a.variant}" if a.variant else "")
    q = None if a.no_publish else find_queue()
    errors = lint(ep)
    from ai_gateway.fact_check import episode_texts, fact_whitelist_check, facts_path, format_report   # 작업 지시서 #111
    fact = fact_whitelist_check(episode_texts(ep), facts_path(Path(__file__).resolve().parent, ep["id"]))
    errors += format_report(fact) if not fact["ok"] else []
    if errors:
        for e in errors:
            log(f"검사 실패: {e}")
        return 2
    if a.dry_run:
        return dry_run(ep, wd)
    t0 = time.time()
    s1 = ep["scenes"][0]
    imgs = scene_images(ep, [s1], wd)
    compose(ep, s1, imgs, wd)
    preview = wd / f"{pre}_preview.png"
    shutil.copyfile(wd / "comp" / f"{s1['id']}_flat.png", preview)
    log(f"대표 컷: {preview}")
    if a.preview_only:
        publish({preview.name: preview}, q)
        return 0

    warns: list[str] = []
    report = {"ok": False, "episode": ep["id"], "duration_sec": 0, "resolution": "", "scenes_count": len(ep["scenes"]),
              "errors": [], "warnings": warns, "fact_check": fact}
    final = wd / (f"{pre}_test.mp4" if a.variant else f"{pre}_final.mp4")
    test_sheet = None
    try:
        imgs.update(scene_images(ep, ep["scenes"], wd))
        try:
            from studio import worker as Wk
            Wk.comfy_free()            # whisper 에 VRAM 양보
        except Exception:
            pass
        comps = [compose(ep, s, imgs, wd) for s in ep["scenes"]]
        voice = tts(ep, wd)
        D, starts = plan(ep, voice)
        total = sum(D) - XF * (len(D) - 1)
        log("씬 길이: " + ", ".join(f"{s['id']} {d:.2f}s" for s, d in zip(ep["scenes"], D)) + f" → 합계 {total:.2f}s")
        nar = build_narration(voice, starts, total, wd)
        report["tts"] = {"engine": "gemini_kore|qwen_clone" if _econ_default_voice(ep) else "custom",
                         "voice": ep.get("voice") or "Kore|econ_kshape_b", "rate": ep.get("rate") or "+15%",
                         "pitch": ep.get("pitch") or "+3Hz", "master": None, "lufs": None, "true_peak": None}
        try:
            from ai_gateway import econ_voice as _ev
            mres = _ev.master_file(nar)
            report["tts"].update(master=_ev.MASTER_VERSION, lufs=mres.get("lufs"), true_peak=mres.get("true_peak"))
        except Exception as e:  # noqa: BLE001  — 지금 mux 의 loudnorm 이 최종 그물
            warns.append(f"마스터 실패: {e}")
        fb = layout(ep) == "fullbleed"
        margins = [FB_CHART_SUB_MV if fb and s["type"] == "chart" else 0 for s in ep["scenes"]]
        ass = subtitles(voice, starts, nar, wd, warns, margins)
        sst = scene_starts(D)
        made = [scene_clip(i, s, b, f, D[i], wd, fb, [x - sst[i] for x in starts[i]], ep, a.engine)
                for i, (s, (b, f)) in enumerate(zip(ep["scenes"], comps))]
        clips, anims, ctimes = [c for c, _, _ in made], [an for _, an, _ in made], [t for _, _, t in made]
        pops = []
        for s, times in zip(ep["scenes"], ctimes):
            tags = [cut_tag(s["id"], k) for k in range(len(times))]
            pops.append([(t, (wd / "comp" / f"{tg}_pop.png").exists()) for t, tg in zip(times, tags)])
        report["layout"] = layout(ep)
        report["cuts"] = {s["id"]: t for s, t in zip(ep["scenes"], ctimes)}
        report["cuts_total"] = sum(len(t) for t in ctimes)
        events = sfx_plan(ep["scenes"], D, anims, pops, total)
        from studio.pipeline import audio_kit as AK
        music = AK.bgm_path(ep.get("bgm"))
        mix, ainfo = mix_audio(nar, total, events, music, wd)
        log("효과음: " + ", ".join(f"{e['kind']}@{e['t']:.2f}s" for e in events))
        log(f"BGM {music.name}: 말할 때 내레이션 대비 {ainfo['bgm_vs_voice_pct']}%")
        final_mux(clips, D, mix, ass, total, final)
        if not a.no_vtuber and ep.get("vtuber", True) is not False:   # 작업 지시서 #91: 둥근 앵커 PIP 기본 ON
            from vtuber_overlay import overlay_in_place
            log("버튜버 PIP: " + str(overlay_in_place(final, nar, "shorts", pip=True)))
        pr = probe(final)
        ac = audio_check(final)
        report["audio"] = {**ainfo, "final": ac, "sfx": events}
        if ac["clipping"]:
            report["errors"].append(f"오디오 클리핑 의심 (max {ac['max_volume_db']} dB)")
        from ai_gateway import audio_defects as AD  # 파형 검사: 포화·True Peak·말미 버스트
        wd_defects = AD.audit_video(final, ffmpeg_bin())
        report["audio"]["defects"] = wd_defects
        for iss in wd_defects["issues"]:
            report["errors"].append(f"오디오 결함: {iss}")
        st = scene_starts(D)
        report["chart_anim"] = {}
        for i, (s, an) in enumerate(zip(ep["scenes"], anims)):
            if an:
                chk = chart_anim_check(final, st[i], an, wd, s["id"])
                report["chart_anim"][s["id"]] = chk
                if not chk["ok"]:
                    report["errors"].append(f"{s['id']}: 차트 애니메이션 변화가 보이지 않음 {chk}")
        report.update(duration_sec=round(pr["duration"], 2), resolution=f"{pr['w']}x{pr['h']}")
        if a.variant and final.exists():          # 시험 빌드: 컷마다 가운데 프레임을 뽑아 한 장 시안(밀도·가독성 확인용)
            shots = []
            for i, (s, times) in enumerate(zip(ep["scenes"], ctimes)):
                ends = times[1:] + [D[i] - (XF if i < len(D) - 1 else 0)]
                for k, (ta, tb) in enumerate(zip(times, ends)):
                    tt = sst[i] + (ta + tb) / 2 if s["type"] != "chart" else sst[i] + D[i] - 0.6
                    png = wd / "sheet" / f"{i:02d}_{k}.png"
                    png.parent.mkdir(exist_ok=True)
                    run([ffmpeg_bin(), "-hide_banner", "-y", "-ss", f"{tt:.3f}", "-i", str(final), "-frames:v", "1", str(png)])
                    shots.append(png)
            sheet = wd / f"{pre}_test.png"
            contact_sheet(shots, sheet)
            test_sheet = sheet
        lo, hi = ep.get("target_sec", [48, 55])
        if (pr["w"], pr["h"]) != (W, H):
            report["errors"].append(f"해상도 {pr['w']}x{pr['h']}")
        if not pr["audio"]:
            report["errors"].append("오디오 없음")
        if not (lo - 3 <= pr["duration"] <= hi + 3):
            report["errors"].append(f"길이 {pr['duration']:.1f}s 가 목표 {lo}~{hi}s 밖")
    except Exception as e:   # noqa: BLE001
        report["errors"].append(f"{type(e).__name__}: {e}")
    report["ok"] = not report["errors"] and final.exists()
    report["render_sec"] = round(time.time() - t0, 1)
    rep = wd / f"{pre}_report.json"
    meta = wd / f"{pre}_meta.txt"
    meta.write_text(meta_text(ep), encoding="utf-8")
    files = {preview.name: preview} if a.variant else {preview.name: preview, meta.name: meta}
    if final.exists():
        files[final.name] = final
    if test_sheet:
        files[test_sheet.name] = test_sheet
    if not a.no_publish:
        report["errors"] += publish(files, q)
        report["ok"] = report["ok"] and not report["errors"]
    rep.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if q:
        publish({rep.name: rep}, q)
    log(json.dumps({k: report[k] for k in ("ok", "duration_sec", "resolution", "scenes_count", "errors")}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
