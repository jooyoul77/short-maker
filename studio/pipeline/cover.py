"""썸네일 커버 (스펙 §10-3-4): final.mp4 의 0.5초 프레임 + 제목 -> 1080x1920 PNG (drawtext)."""
from __future__ import annotations

import textwrap
from pathlib import Path

from studio.core import project as proj
from studio.core.paths import ROOT, KitPaths
from studio.pipeline import ffmpeg as ff

FONT_WIN = Path(r"C:\Windows\Fonts\malgunbd.ttf")    # 굵은 글씨(볼드) 우선: 두꺼운 테두리에도 흰 속이 남도록. 없으면 아래 대체 폰트
FONT_ALT = [Path(p) for p in (
    r"C:\Windows\Fonts\malgun.ttf",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc")]


def find_font() -> Path:
    for f in [FONT_WIN, *FONT_ALT]:
        if f.exists():
            return f
    raise RuntimeError("한글 폰트를 찾지 못했습니다 (C:\\Windows\\Fonts\\malgun.ttf).")


def make_cover(kit: str, title: str | None = None, log=print) -> Path:
    kp = KitPaths(kit)
    if not kp.final.exists():
        raise FileNotFoundError(f"{kp.final} 가 없습니다. 먼저 render 를 실행하세요.")
    ff.ensure_tools()
    p = proj.load(kit)
    title = (title or p["meta"]["title"]).strip()
    w, h = p["meta"]["width"], p["meta"]["height"]
    out = kp.out / "cover.png"
    # 제목을 글자수 기준으로 줄바꿈해 textfile 로 넘긴다 (drawtext 이스케이프 문제·한글 깨짐 방지)
    # 떡상 쇼츠 표준: 사진은 100% 살리고, 상단(여백 180~250px)에 굵은 흰 글씨 1~2줄 + 두꺼운 검정 테두리 + 부드러운 그림자
    text = "\n".join(textwrap.wrap(title, 10)[:2])
    tf = kp.out / "cover_title.txt"
    tf.write_text(text, encoding="utf-8", newline="\n")
    font = find_font().as_posix().replace(":", r"\:")
    fs = 100
    top = round(h * 0.115)          # 1920 기준 221px
    common = (f"fontfile='{font}':textfile='{KitPaths.rel(tf)}':fontsize={fs}:line_spacing=14:"
              f"x=(w-text_w)/2:y={top}")
    # 그림자: 글자만 흰색으로 그린 마스크를 블러 -> 검정에 alpha(0.55)로 합성, 살짝 아래로 이동
    fc = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,format=yuv420p[bg];"
          f"color=c=black:s={w}x{h},format=gray,drawtext={common}:fontcolor=white:borderw=9:bordercolor=white,"
          f"gblur=sigma=14,lut=y='val*0.55'[m];"
          f"color=c=black:s={w}x{h},format=rgba[c];[c][m]alphamerge[shadow];"
          f"[bg][shadow]overlay=x=0:y=8:format=auto,"
          f"drawtext={common}:fontcolor=white:borderw=9:bordercolor=black")
    from studio.pipeline import render as _r
    hk = _r.hook_settings(p)   # 훅 타이틀이 커버 글자와 겹치지 않도록 훅이 끝난 뒤 프레임을 쓴다
    ss = f"{float(hk['seconds']) + 0.4:.2f}" if hk["enabled"] else "0.5"
    args = ["-y", "-ss", ss, "-i", KitPaths.rel(kp.final), "-filter_complex", fc, "-frames:v", "1", KitPaths.rel(out)]
    ff.run_ffmpeg(args, ROOT)
    log(f"커버 생성: {out}")
    return out
