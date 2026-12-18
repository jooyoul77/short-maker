#!/usr/bin/env python3
"""news 브리지 JSON → `StoryGenNews` 실제 렌더 프레임 기반 HTML 시각 시안 1장.

쓰는 법
  python scripts/news_bridge_to_html.py \
      --bridge ../storygen-studio/fixtures/nasdaq_20261218.bridge.json \
      --assets ../work_1218_nasdaq/assets \
      --out downloads/sian_nasdaq_news_20261218.html

  python scripts/news_bridge_to_html.py --props news-props.json --out sian_x.html

무엇을 하나
  1) `project.template == "news"` 브리지(shots_bridge_v1)를 StoryGen `newsProps.build()`와 same 규칙으로
     `storygen_news_props_v1` props 로 바꾸고, 컷 그림을 `<remotion>/public/news_<slug>/` 에 스테이징한다.
     (이미 만들어진 props JSON 이 있으면 `--props` 로 그대로 넘긴다.)
  2) 컷마다 대표 프레임 1장을 **실제 `StoryGenNews` 컴포지션**으로 렌더한다
     (`npx remotion still src/index.ts StoryGenNews out.png --props=… --frame=N`).
     → HTML 속 컷 이미지는 가짜 목업이 아니라 최종 MP4에 박히는 화면 그대로다.
  3) 그 프레임 + 짧은 키워드 칩 + 숫자 카드·차트 요약 + TTS 나레이션 대본 + 연출 메모를
     컷별 카드로 묶어 외부 링크 0·이미지 base64 인라인 HTML 1장으로 저장한다.
     → 이 HTML에서 화면을 컨펌하면 같은 `news-props.json` 그대로 MP4를 굽는다(100% 일치).

- 0원: 외부 API·유료 서비스 없음. 렌더는 로컬 Remotion(Chrome)뿐.
- 그림 해석·문장 생성 없음: 브리지/props 에 이미 있는 값만 옮긴다(클로드 토큰 0).

반환: 0 = 정상, 1 = 입력/렌더 실패, 2 = 인자 오류
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REMOTION = ROOT / "studio" / "fusion" / "remotion"
SCHEMA = "storygen_news_props_v1"
IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp")

# ---------------------------------------------------------------- 계약 상수
# storygen-studio/backend/src/services/bakeSkills/newsProps.js 와 같은 값(계약: news_props_v1.schema.json).
ASPECTS = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}
PALETTE = {
    "bg": "#070b14", "panel": "#0f1723", "panel_rgb": "15,23,35", "ink": "#f2f6fb",
    "paper": "#f3ead6", "sub": "#9fb0c3", "accent": "#f6cf55", "alert": "#e0261c",
    "up": "#22c55e", "down": "#e0261c", "flat": "#9fb0c3",
}
TYPE_SCALE = {
    "headline": 96, "kicker": 40, "stat_label": 28, "stat_value": 56, "chart_title": 34,
    "chiron": 36, "ticker": 30, "source": 24, "line": 34,
}
LAYOUTS = {
    "9:16": {
        "safe": [0, 0, 1080, 1920], "kicker": [64, 176, 640, 56], "headline": [64, 246, 952, 250],
        "chart": [64, 536, 952, 470], "stats": [64, 1036, 952, 170], "statGap": 16,
        "source": [64, 1006, 952, 40], "chiron": [0, 1660, 1080, 90], "ticker": [0, 1790, 1080, 60],
    },
    "16:9": {
        "safe": [0, 0, 1920, 1080], "kicker": [96, 64, 900, 56], "headline": [96, 132, 1728, 190],
        "chart": [96, 350, 1728, 480], "stats": [96, 848, 1728, 150], "statGap": 20,
        "source": [96, 818, 1728, 36], "chiron": [0, 916, 1920, 80], "ticker": [0, 1002, 1920, 54],
    },
}


# ---------------------------------------------------------------- helpers
def esc(value) -> str:
    return html.escape(str(value if value is not None else ""))


def slugify(value) -> str:
    raw = str(value or "storygen_project").strip()
    safe = re.sub(r"[^\w.\-가-힣]+", "_", raw).strip("_")
    return (safe or "storygen_project")[:80]


def normalize_aspect(aspect) -> str:
    a = str(aspect or "9:16").strip().replace("：", ":")
    a = a.replace("x", ":").replace("×", ":")
    if a in ("9:16", "916", "9-16", "vertical", "portrait"):
        return "9:16"
    if a in ("16:9", "169", "16-9", "horizontal", "landscape", "wide"):
        return "16:9"
    return "9:16"


def keyword_chips(chiron, headline, explicit=None, max_n: int = 3) -> list[str]:
    """StoryGenNews `keywordChips()`와 같은 규칙 — 차트 없는 컷에 얹는 짧은 키워드."""
    if isinstance(explicit, list):
        got = [str(k).strip() for k in explicit if str(k or "").strip()]
        if got:
            return got[:max_n]
    ch = str(chiron or "").strip()
    if not ch:
        hd = str(headline or "").strip()
        return [hd] if hd else []
    parts = [p.strip() for p in re.split(r"\s+[·•|/]\s+", ch) if p.strip()]
    return (parts if parts else [ch])[:max_n]


def secs(v) -> str:
    try:
        return f"{float(v):.1f}"
    except (TypeError, ValueError):
        return "-"


# ---------------------------------------------------------------- 브리지 → props
def resolve_shot_image(shot: dict, asset_dirs: list[Path]) -> Path | None:
    """컷 그림 파일 찾기: assetId 파일명 우선, 없으면 references[].id 이름(확장자 유무)."""
    names: list[str] = []
    still = shot.get("still") if isinstance(shot.get("still"), dict) else {}
    for aid in (still.get("assetId"), shot.get("assetId")):
        if aid:
            names.append(str(aid))
    refs = shot.get("references") if isinstance(shot.get("references"), list) else []
    for r in refs:
        if isinstance(r, dict):
            if r.get("assetId"):
                names.append(str(r["assetId"]))
            if r.get("id"):
                names.append(str(r["id"]))
    if not names:
        return None
    for d in asset_dirs:
        d = Path(d)
        if not d.is_dir():
            continue
        for n in names:
            stems = [n] if Path(n).suffix else [n]
            stems.append(Path(n).stem)
            for stem in stems:
                for ext in ("",) + IMG_EXTS:
                    p = d / (stem + ext)
                    if p.is_file():
                        return p
    return None


def build_props_from_bridge(bridge: dict, asset_dirs: list[Path], remotion_dir: Path,
                            out_dir: str | None = None) -> tuple[dict, list[dict]]:
    """브리지(shots_bridge_v1·news) → storygen_news_props_v1. (props, staged) 반환."""
    project = bridge.get("project") if isinstance(bridge.get("project"), dict) else {}
    template = project.get("template") or "cartoon"
    if template != "news":
        raise ValueError(f'뉴스 스킬은 project.template: "news" 브리지만 받습니다 (지금: {template!r})')
    aspect = normalize_aspect(project.get("aspect"))
    width, height = ASPECTS[aspect]
    fps = int(project.get("fps") or 30)
    slug_src = project.get("slug")
    if not slug_src or slug_src == "storygen_project":
        slug_src = project.get("title") or "news"
    slug = slugify(slug_src)
    layout = LAYOUTS[aspect]
    pnews = project.get("news") if isinstance(project.get("news"), dict) else {}

    public_dir = remotion_dir / "public"
    warnings: list[str] = []
    asset_map: dict[str, str] = {}
    staged: list[dict] = []
    shots_out: list[dict] = []
    cursor = 0.0

    src_shots = bridge.get("shots") if isinstance(bridge.get("shots"), list) else []
    for index, shot in enumerate(src_shots):
        duration = float(shot.get("duration") or 0)
        start = round(cursor, 1)
        end = round(cursor + duration, 1)
        cursor = end
        news = shot.get("news") if isinstance(shot.get("news"), dict) else {}
        headline = news.get("headline") or None
        chiron = news.get("chiron") or None

        asset_rel = None
        video_rel = None
        bg_spec = news.get("background") if isinstance(news.get("background"), dict) else {}
        if bg_spec.get("kind") == "video":
            vname = str(bg_spec.get("asset") or "").strip()
            vsrc = None
            if vname:
                for d in asset_dirs:
                    p = Path(d) / vname
                    if p.is_file():
                        vsrc = p
                        break
            if vsrc is None:
                warnings.append(f"컷 {index + 1}: 영상 배경을 찾지 못했습니다 ({vname or 'asset 없음'})")
            else:
                vsafe = re.sub(r"[^\w.\-]", "_", vsrc.name, flags=re.ASCII)[-40:]
                video_rel = f"news_{slug}/{index + 1:02d}_{vsafe}"
                vtarget = public_dir / f"news_{slug}" / f"{index + 1:02d}_{vsafe}"
                vtarget.parent.mkdir(parents=True, exist_ok=True)
                if vsrc.resolve() != vtarget.resolve():
                    shutil.copyfile(vsrc, vtarget)
                asset_map[video_rel] = video_rel
                staged.append({"shot": index + 1, "from": str(vsrc), "to": video_rel})
        img = None if video_rel else resolve_shot_image(shot, asset_dirs)
        if img is None and not video_rel:
            warnings.append(f"컷 {index + 1}: 그림을 찾지 못했습니다 (assetId={shot.get('still', {}).get('assetId') if isinstance(shot.get('still'), dict) else None})")
        elif img is not None:
            safe = re.sub(r"[^\w.\-]", "_", img.name, flags=re.ASCII)[-40:]
            fname = f"{index + 1:02d}_{safe}"
            asset_rel = f"news_{slug}/{fname}"
            target = public_dir / f"news_{slug}" / fname
            target.parent.mkdir(parents=True, exist_ok=True)
            if img.resolve() != target.resolve():
                shutil.copyfile(img, target)
            asset_map[asset_rel] = asset_rel
            staged.append({"shot": index + 1, "from": str(img), "to": asset_rel})

        chart = news.get("chart") if isinstance(news.get("chart"), dict) else None
        if chart and not (2 <= len(chart.get("series") or []) <= 24):
            warnings.append(f"컷 {index + 1}: 차트 series 가 2~24점이 아닙니다")
        stats = news.get("stats") if isinstance(news.get("stats"), list) else []
        sub = shot.get("subtitle") if isinstance(shot.get("subtitle"), dict) else None
        entry = {
            "index": index,
            "id": f"shot_{index + 1:02d}",
            "start": start,
            "end": end,
            "duration": duration,
            "frames": [round(start * fps), round(end * fps)],
            "headline": headline,
            "chiron": chiron,
            "stats": stats,
            "chart": chart,
            "photo": news.get("photo") or "real",
            "background": ({"kind": "video", "asset": video_rel, "muted": bool(bg_spec.get("muted", True)),
                            "loop": bool(bg_spec.get("loop", False))} if video_rel
                           else {"kind": "still", "asset": asset_rel, "kenburns": [1, 1.06]}),
            "line": shot.get("line") or "",
            "subtitle": {"text": sub.get("text")} if sub and sub.get("text") else None,
            "keywords": keyword_chips(chiron, headline, news.get("keywords")),
        }
        if news.get("tag"):
            entry["tag"] = str(news.get("tag"))
        if "source" in news:
            entry["source"] = news.get("source") or ""
        shots_out.append(entry)

    total = round(cursor, 1)
    props = {
        "schema": SCHEMA,
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "template": "news",
        "slug": slug,
        "title": project.get("title") or "",
        "brand": pnews.get("brand") or project.get("brand") or "",
        "kicker": pnews.get("kicker") or "",
        "headline": pnews.get("headline") or project.get("title") or "",
        "ticker": pnews.get("ticker") if isinstance(pnews.get("ticker"), list) else [],
        "source": pnews.get("source") or pnews.get("brand") or project.get("brand") or "",
        "format": {
            "width": width, "height": height, "fps": fps, "frames": round(total * fps),
            "duration_s": total, "aspect": aspect, "transition_frames": 8,
        },
        "palette": dict(PALETTE),
        "type_scale": dict(TYPE_SCALE),
        "layout": json.loads(json.dumps(layout)),
        "shots": shots_out,
        "assets": asset_map,
        "audio": {"file": None, "muted": True},
        "warnings": warnings[:12],
        "outDir": str(Path(out_dir).resolve()) if out_dir else None,
    }
    return props, staged


# ---------------------------------------------------------------- 렌더 (npx remotion still)
def find_node_bin(explicit: str | None = None) -> str | None:
    """node/npx 가 있는 bin 폴더. 인자 → PATH → env → 흔한 로컬 설치 순."""
    if explicit and Path(explicit).is_dir():
        return str(Path(explicit))
    env_dir = os.environ.get("NEWS_HTML_NODE_BIN")
    if env_dir and Path(env_dir).is_dir():
        return env_dir
    w = shutil.which("npx") or shutil.which("npx.cmd")
    if w:
        return str(Path(w).parent)
    roots = [Path.home() / ".node", ROOT / ".node", ROOT.parent / ".node", Path("/workspace/.node")]
    for r in roots:
        try:
            for d in sorted(r.glob("node-*/bin")):
                if (d / "npx").exists() or (d / "npx.cmd").exists():
                    return str(d)
        except OSError:
            continue
    return None


def _npx_path(node_bin: str | None) -> str:
    if node_bin and Path(node_bin).is_dir():
        for n in ("npx", "npx.cmd", "npx.exe"):
            p = Path(node_bin) / n
            if p.exists():
                return str(p)
    w = shutil.which("npx") or shutil.which("npx.cmd")
    return w or "npx"


def _run(cmd: list[str], cwd: Path, env: dict, timeout: int):
    if os.name == "nt":
        return subprocess.run(subprocess.list2cmdline(cmd), cwd=str(cwd), env=env,
                              shell=True, capture_output=True, text=True, timeout=timeout)
    return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)


def render_still(npx: str, node_bin: str | None, remotion_dir: Path, props_path: Path,
                 out_png: Path, frame: int, timeout: int = 300) -> tuple[bool, str]:
    cmd = [npx, "remotion", "still", "src/index.ts", "StoryGenNews", str(out_png),
           f"--props={props_path}", f"--frame={frame}"]
    env = os.environ.copy()
    if node_bin:
        env["PATH"] = str(node_bin) + os.pathsep + env.get("PATH", "")
    try:
        res = _run(cmd, remotion_dir, env, timeout)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    ok = res.returncode == 0 and out_png.is_file()
    tail = (res.stderr or res.stdout or "").strip().splitlines()[-6:]
    return ok, "\n".join(tail)


# ---------------------------------------------------------------- 이미지 인라인
def data_uri(path: Path, maxw: int = 480, quality: int = 78) -> str | None:
    if not path or not Path(path).is_file():
        return None
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore
        im = cv2.imdecode(np.frombuffer(Path(path).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        if im is not None:
            h, w = im.shape[:2]
            if w > maxw:
                im = cv2.resize(im, (maxw, max(1, int(h * maxw / w))), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", im, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
            if ok:
                return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    except Exception:  # noqa: BLE001
        pass
    try:
        from PIL import Image  # type: ignore
        import io
        im = Image.open(path).convert("RGB")
        if im.width > maxw:
            im = im.resize((maxw, max(1, int(im.height * maxw / im.width))))
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:  # noqa: BLE001
        pass
    try:
        suffix = Path(path).suffix.lower().lstrip(".")
        mime = "png" if suffix == "png" else "jpeg"
        return f"data:image/{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- HTML
CSS = """
*{box-sizing:border-box}
body{margin:0;padding:28px 20px 60px;background:#070b14;color:#e8eef7;
 font-family:-apple-system,BlinkMacSystemFont,"Malgun Gothic","Apple SD Gothic Neo","Noto Sans KR",sans-serif;
 line-height:1.5;-webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;margin:0 auto}
header{border-bottom:1px solid #24365a;padding-bottom:18px;margin-bottom:18px}
.eyebrow{font-size:12px;letter-spacing:.08em;color:#f6cf55;font-weight:700;margin-bottom:8px}
h1{margin:0 0 10px;font-size:26px;line-height:1.3;color:#f2f6fb;letter-spacing:-.5px}
.sub{color:#9fb0c3;font-size:13.5px;margin:0 0 14px}
.meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px 16px;font-size:13px}
.meta div{background:#0f1723;border:1px solid #24365a;border-radius:10px;padding:8px 12px}
.meta b{display:block;font-size:11px;color:#7f93ad;font-weight:600;letter-spacing:.04em;margin-bottom:2px}
.hint{margin-top:12px;background:#111c30;border:1px solid #2c4370;border-left:4px solid #f6cf55;
 border-radius:8px;padding:10px 14px;font-size:13px;color:#c9d6e8}
.sheet{display:flex;gap:10px;overflow-x:auto;padding:4px 0 14px}
.sheet a{flex:0 0 auto;text-decoration:none;color:#9fb0c3;font-size:11px;text-align:center}
.sheet img{display:block;height:120px;border-radius:6px;border:1px solid #24365a}
.cut{display:flex;gap:20px;background:#0f1723;border:1px solid #24365a;border-radius:16px;
 padding:16px;margin-bottom:18px}
.frame{flex:0 0 300px;min-width:0}
.frame.wide{flex-basis:460px}
.fbadge{display:inline-block;background:#f6cf55;color:#131722;font-weight:700;font-size:12px;
 padding:3px 9px;border-radius:6px;margin-bottom:8px}
.frame img{display:block;width:100%;border-radius:10px;border:1px solid #2c4370;background:#000}
.fcap{margin-top:6px;font-size:11.5px;color:#7f93ad}
.info{flex:1;min-width:0}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
.chip{display:inline-flex;align-items:center;gap:8px;padding:6px 14px;border-radius:10px;
 background:#0a1120;border:1.5px solid rgba(246,207,85,.7);color:#f2f6fb;font-weight:700;font-size:14px}
.chip::before{content:"";width:8px;height:8px;background:#f6cf55;display:inline-block}
.chip.muted{border-color:#2c4370;color:#7f93ad;font-weight:400}
.chip.muted::before{background:#2c4370}
.headline{font-size:19px;font-weight:700;color:#f2f6fb;background:#111d34;border-left:4px solid #f6cf55;
 border-radius:8px;padding:8px 12px;margin-bottom:12px;letter-spacing:-.4px}
dl{margin:0;display:grid;grid-template-columns:96px 1fr;gap:7px 14px;font-size:13.5px}
dt{color:#7f93ad;font-weight:600}
dd{margin:0;color:#dbe5f1}
table.stats{border-collapse:collapse;font-size:13px;margin:0}
table.stats td{padding:2px 10px 2px 0;white-space:nowrap}
table.stats td.v{font-weight:700;color:#f2f6fb}
.delta{display:inline-block;padding:1px 7px;border-radius:6px;font-size:11.5px;font-weight:700}
.delta.up{background:#22c55e;color:#0f2418}
.delta.down{background:#e0261c;color:#fff}
.delta.flat{background:#33445e;color:#e8eef7}
.chartline{color:#c9d6e8;font-size:12.5px}
.chartline b{color:#f6cf55}
.narration{background:#0a1120;border:1px dashed #3a547c;border-radius:8px;padding:8px 12px;
 color:#e8eef7;font-size:13.5px;line-height:1.55}
.narration .tag{display:block;font-size:11px;color:#7f93ad;margin-bottom:3px}
.note{color:#a9bdd4;font-size:12.5px;line-height:1.55}
footer{margin-top:26px;border-top:1px solid #24365a;padding-top:14px;font-size:12.5px;color:#8da1bb}
code{background:#0a1120;border:1px solid #24365a;border-radius:5px;padding:1px 6px;font-size:12px;color:#e3c86a}
@media (max-width:760px){.cut{flex-direction:column}.frame{flex:none}}
"""


def _stats_html(stats: list) -> str:
    if not stats:
        return '<span class="note">—</span>'
    rows = []
    for s in stats:
        if not isinstance(s, dict):
            continue
        tone = s.get("tone") or "flat"
        delta = s.get("delta")
        dhtml = f'<span class="delta {esc(tone)}">{esc(delta)}</span>' if delta else ""
        rows.append(
            f'<tr><td>{esc(s.get("label", ""))}</td><td class="v">{esc(s.get("value", ""))}</td>'
            f'<td>{dhtml}</td><td style="color:#7f93ad">{esc(tone)}</td></tr>'
        )
    return '<table class="stats">' + "".join(rows) + "</table>" if rows else '<span class="note">—</span>'


def _chart_html(chart) -> str:
    if not isinstance(chart, dict) or not chart.get("series"):
        return '<span class="note">— (차트 없는 컷 → 키워드 칩)</span>'
    unit = chart.get("unit") or ""
    parts = []
    for pt in chart.get("series") or []:
        if not isinstance(pt, dict):
            continue
        try:
            v = float(pt.get("value"))
            vtxt = f"{v:g}{unit}"
        except (TypeError, ValueError):
            vtxt = f'{pt.get("value")}{unit}'
        parts.append(f'<b>{esc(pt.get("label", ""))}</b> {esc(vtxt)}')
    src = chart.get("source") or ""
    return (f'{esc(chart.get("kind", ""))} · <b>{esc(chart.get("title", ""))}</b> — '
            + " / ".join(parts) + (f' <span style="color:#7f93ad">(출처 {esc(src)})</span>' if src else ""))


def render_html(props: dict, *, bridge: dict | None, frames: list[dict],
                props_path: Path, out_path: Path, work_dir: Path, frame_pos: float) -> str:
    fmt = props.get("format") or {}
    shots = props.get("shots") or []
    aspect = fmt.get("aspect") or "9:16"
    wide = aspect == "16:9"
    bridge_shots = (bridge or {}).get("shots") if isinstance((bridge or {}).get("shots"), list) else []
    audio = props.get("audio") or {}
    has_audio = bool(audio.get("file") and not audio.get("muted"))
    title = props.get("title") or props.get("slug") or "news"

    meta_items = [
        ("템플릿", "news · StoryGenNews"),
        ("비율 · 크기", f'{aspect} · {fmt.get("width")}×{fmt.get("height")}'),
        ("길이", f'{secs(fmt.get("duration_s"))}초 · {fmt.get("frames")}프레임 · {fmt.get("fps")}fps'),
        ("컷 수", f"{len(shots)}컷"),
        ("브랜드", props.get("brand") or "—"),
        ("킥커", props.get("kicker") or "—"),
        ("출처", props.get("source") or "—"),
        ("음성", (audio.get("file") if has_audio else "없음(무음 렌더)")),
    ]
    meta_html = "".join(f"<div><b>{esc(k)}</b>{esc(v)}</div>" for k, v in meta_items)

    ticker = props.get("ticker") or []
    ticker_html = (" · ".join(esc(t) for t in ticker) if ticker else "—")

    # 컷별 카드
    cards = []
    sheet = []
    for i, shot in enumerate(shots):
        f = frames[i] if i < len(frames) else {}
        fr = shot.get("frames") or [0, 0]
        dur = shot.get("duration")
        photo = shot.get("photo") or "real"
        photo_kr = shot.get("tag") or ("실사 컷" if photo == "real" else "그래픽 컷")
        bshot = bridge_shots[i] if i < len(bridge_shots) and isinstance(bridge_shots[i], dict) else {}
        is_chart = bool(shot.get("chart") and len(shot.get("chart", {}).get("series") or []) >= 2)
        chips = shot.get("keywords") if isinstance(shot.get("keywords"), list) else keyword_chips(
            shot.get("chiron"), shot.get("headline"))

        uri = data_uri(Path(f["png"]), maxw=(640 if wide else 420)) if f.get("png") else None
        if uri is None and f.get("fallback_png"):
            uri = data_uri(Path(f["fallback_png"]), maxw=(640 if wide else 420))
        img_tag = (f'<img src="{uri}" alt="컷 {i + 1} 미리보기">' if uri
                   else '<div style="padding:60px 10px;text-align:center;color:#7f93ad">프레임 없음</div>')
        if uri:
            sheet.append(f'<a href="#cut-{i + 1}"><img src="{uri}" alt="컷 {i + 1}"><br>컷 {i + 1}</a>')

        if is_chart:
            chips_html = '<span class="chip muted">차트 카드 컷 — 화면엔 키워드 칩 없음</span>'
        elif chips:
            chips_html = "".join(f'<span class="chip">{esc(k)}</span>' for k in chips)
        else:
            chips_html = '<span class="chip muted">키워드 없음 (치론·헤드라인 없음)</span>'

        headline = shot.get("headline") or props.get("headline") or "—"
        if shot.get("headline") is None:
            headline = f'{props.get("headline") or "—"} <span style="color:#7f93ad;font-size:12px;font-weight:400">(컷 헤드라인 없음 → 프로젝트 헤드라인)</span>'

        line = shot.get("line") or (bshot.get("line") if isinstance(bshot, dict) else "") or ""
        desc = bshot.get("description") if isinstance(bshot, dict) else None
        scene = bshot.get("scene") if isinstance(bshot, dict) else None
        bg_obj = shot.get("background") or {}
        bg_asset = (bg_obj.get("asset") or "—") + ("  (영상 배경 · 투명 WebM, kind=video)" if bg_obj.get("kind") == "video" else "")
        frame_note = f.get("note") or ""

        card = f"""
  <section class="cut" id="cut-{i + 1}">
    <div class="frame{' wide' if wide else ''}">
      <span class="fbadge">컷 {i + 1} · {secs(shot.get('start'))} ~ {secs(shot.get('end'))}초 ({secs(dur)}초) · 프레임 #{fr[0]}–{fr[1]}</span>
      {img_tag}
      <div class="fcap">실제 StoryGenNews 렌더 프레임 #{f.get('frame', '?')} · {photo_kr}{(' · ' + esc(frame_note)) if frame_note else ''}</div>
    </div>
    <div class="info">
      <div class="chips">{chips_html}</div>
      <div class="headline">{headline}</div>
      <dl>
        <dt>치론</dt><dd>{esc(shot.get('chiron') or '—')}</dd>
        <dt>숫자 카드</dt><dd>{_stats_html(shot.get('stats') or [])}</dd>
        <dt>차트</dt><dd class="chartline">{_chart_html(shot.get('chart'))}</dd>
        <dt>나레이션<br><span style="font-weight:400;font-size:11px">(TTS 대본 · 화면 자막 아님)</span></dt><dd><div class="narration">{esc(line) or '—'}</div></dd>
        {f'<dt>씬</dt><dd>{esc(scene)}</dd>' if scene else ''}
        {f'<dt>연출 메모</dt><dd class="note">{esc(desc)}</dd>' if desc else ''}
        <dt>배경 그림</dt><dd class="note">{esc(bg_asset)}</dd>
      </dl>
    </div>
  </section>"""
        cards.append(card)

    warn_html = ""
    if props.get("warnings"):
        warn_html = ('<div class="hint" style="border-left-color:#e0261c">⚠ 경고: '
                     + "; ".join(esc(w) for w in props["warnings"]) + "</div>")

    render_cmd = (f'npx remotion render src/index.ts StoryGenNews out/{props.get("slug", "news")}.mp4 '
                  f'--props="{props_path.name}" --concurrency=50%' + ("" if has_audio else " --muted"))

    html_doc = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(props.get('slug') or 'news')} · StoryGenNews 화면 시안</title>
<meta name="generator" content="news_bridge_to_html.py · 실렌더 프레임">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="eyebrow">StoryGenNews 실제 렌더 프레임 시안 · storygen_news_props_v1</div>
    <h1>{esc(title)}</h1>
    <p class="sub">컷별 이미지는 목업이 아니라 <b>StoryGenNews</b> 컴포지션을 그 프레임에서 실제로 렌더한 화면입니다.
    화면 자막에는 짧은 키워드 칩만 두고, 긴 문장(나레이션)은 화면과 분리해 아래에 적었습니다.</p>
    <div class="meta">{meta_html}</div>
    <div class="hint">이 화면을 컨펌하면 같은 <code>news-props.json</code> 그대로 MP4를 굽습니다 →
      <code>{esc(render_cmd)}</code><br>
      props 파일: <code>{esc(str(props_path))}</code></div>
    {warn_html}
  </header>

  <nav class="sheet">{''.join(sheet)}</nav>

  {''.join(cards)}

  <footer>
    티커: {ticker_html}<br>
    생성: {esc(dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))} · news_bridge_to_html.py ·
    대표 프레임 위치 {int(round(frame_pos * 100))}% · 작업 폴더 <code>{esc(str(work_dir))}</code>
  </footer>
</div>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8")
    return html_doc


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="news 브리지 → StoryGenNews 실렌더 프레임 HTML 시안")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--bridge", help="news 브리지 JSON (shots_bridge_v1, project.template=news)")
    src.add_argument("--props", help="이미 만든 storygen_news_props_v1 JSON")
    ap.add_argument("--assets", action="append", default=[], help="컷 그림(assetId/참조 id) 폴더. 여러 번 지정 가능")
    ap.add_argument("--out", required=True, help="출력 HTML 경로")
    ap.add_argument("--work-dir", help="props·프레임 작업 폴더(기본: <out 폴더>/news_html_work/<slug>)")
    ap.add_argument("--remotion-dir", default=str(DEFAULT_REMOTION), help="short-maker studio/fusion/remotion")
    ap.add_argument("--node-bin", help="node/npx 가 있는 bin 폴더(기본: PATH·로컬 .node 자동)")
    ap.add_argument("--frame-pos", type=float, default=0.5, help="컷 대표 프레임 위치 0~1 (기본 0.5=가운데)")
    ap.add_argument("--no-render", action="store_true", help="remotion still 생략(그림 파일로 대체)")
    ap.add_argument("--render-timeout", type=int, default=300, help="still 1장 타임아웃(초)")
    args = ap.parse_args(argv)
    if not (0.0 <= args.frame_pos <= 1.0):
        ap.error("--frame-pos 는 0~1")

    out_path = Path(args.out).expanduser().resolve()
    remotion_dir = Path(args.remotion_dir).expanduser().resolve()
    if not (remotion_dir / "src" / "index.ts").is_file():
        print(f"[news_html] remotion 폴더가 아닙니다: {remotion_dir}", file=sys.stderr)
        return 1

    bridge = None
    props = None
    try:
        if args.bridge:
            bridge = json.loads(Path(args.bridge).read_text(encoding="utf-8"))
        if args.props:
            props = json.loads(Path(args.props).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"[news_html] 입력을 읽지 못했습니다: {exc}", file=sys.stderr)
        return 1

    slug = slugify(props.get("slug") if args.props else ((bridge.get("project") or {}).get("slug") or (bridge.get("project") or {}).get("title")))
    work_dir = Path(args.work_dir).expanduser().resolve() if args.work_dir else (out_path.parent / "news_html_work" / slug)
    work_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = work_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    if props is None:
        asset_dirs = [Path(a).expanduser().resolve() for a in args.assets]
        try:
            props, staged = build_props_from_bridge(bridge, asset_dirs, remotion_dir, out_dir=str(work_dir))
        except Exception as exc:  # noqa: BLE001
            print(f"[news_html] props 를 만들지 못했습니다: {exc}", file=sys.stderr)
            return 1
        print(f"[news_html] props {len(props['shots'])}컷 · {props['format']['frames']}프레임 · 스테이징 {len(staged)}장")
    else:
        print(f"[news_html] props 파일 사용: {args.props}")

    props_path = work_dir / "news-props.json"
    props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    shots = props.get("shots") or []
    npx = _npx_path(args.node_bin or find_node_bin())
    node_bin = args.node_bin or find_node_bin()
    frames: list[dict] = []
    total_frames = int((props.get("format") or {}).get("frames") or 0)

    for i, shot in enumerate(shots):
        fr = shot.get("frames") or [0, 0]
        f0, f1 = int(fr[0]), int(fr[1])
        frame = int(round(f0 + max(0, (f1 - f0) - 1) * args.frame_pos))
        if total_frames:
            frame = max(0, min(frame, total_frames - 1))
        png = frames_dir / f"cut_{i + 1:02d}_f{frame:04d}.png"
        entry = {"frame": frame, "png": None, "fallback_png": None, "note": ""}
        if not args.no_render:
            print(f"[news_html] 컷 {i + 1}/{len(shots)} 렌더 (frame {frame}) …", flush=True)
            ok, tail = render_still(npx, node_bin, remotion_dir, props_path, png, frame, timeout=args.render_timeout)
            if ok:
                entry["png"] = str(png)
            else:
                entry["note"] = "렌더 실패 → 배경 그림으로 대체"
                print(f"[news_html]  렌더 실패: {tail}", file=sys.stderr)
        # 폴백: 스테이징된 배경 그림
        asset = (shot.get("background") or {}).get("asset")
        if asset:
            fb = remotion_dir / "public" / asset
            if fb.is_file():
                entry["fallback_png"] = str(fb)
        if entry["png"] is None:
            entry["note"] = entry["note"] or "렌더 생략(--no-render) → 배경 그림"
        frames.append(entry)

    render_still_failed = sum(1 for f in frames if f["png"] is None)
    html_doc = render_html(props, bridge=bridge, frames=frames, props_path=props_path,
                           out_path=out_path, work_dir=work_dir, frame_pos=args.frame_pos)
    size_kb = out_path.stat().st_size / 1024
    print(f"[news_html] HTML 저장: {out_path} ({size_kb:.0f} KB) · 컷 {len(shots)} · 실렌더 {len(shots) - render_still_failed}/{len(shots)}")
    print(f"[news_html] props: {props_path}")
    if args.no_render:
        return 0
    return 0 if render_still_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
