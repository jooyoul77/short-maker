"""타이포 모션 오버레이 (Phase 23): 훅 타이틀 · 숫자/가격 배지 · CTA 배지.

1순위  Hyperframes(HTML/CSS+GSAP) -> 투명 ProRes 4444 overlay.mov -> render.py 가 FFmpeg overlay 로 합성
폴백   Hyperframes 실행 실패(노드/크롬 없음 등) -> 같은 계획(plan)을 ASS 애니메이션 자막 이벤트로 번인

한 번 템플릿(studio/templates/overlay/product_short/index.html)을 심어 두었으므로, 주문서(JSON)만 넣으면
자막 타이밍에서 자동으로 계획을 세워 0원으로 적용된다. 같은 계획이면 캐시(plan.sha)로 다시 렌더하지 않는다.

project.export.overlay (기본값 DEFAULTS):
  enabled   : 켜기/끄기
  engine    : "hyperframes" | "ass"(강제 폴백)
  hook      : 첫 hook_seconds 초 훅 타이틀 (문구 = export.hook.text > 제목)
  badges    : "auto"(자막에서 가격/숫자 자동 추출) | [{"text": "5,500원", "at": 7.2}] | []
  max_badges: 자동 배지 최대 개수 (기본 2 — 과잉 금지)
  cta       : 마지막 cta_seconds 초 CTA 배지, cta_text 기본 "설명란 · 고정댓글 확인 👇"
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

from studio.core.paths import ROOT

TEMPLATE_DIR = ROOT / "studio" / "templates" / "overlay"
NODE_DIR = ROOT / "tools" / "overlay"
HF_BIN = NODE_DIR / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
GSAP_JS = NODE_DIR / "node_modules" / "gsap" / "dist" / "gsap.min.js"

DEFAULTS = {
    "enabled": False, "engine": "hyperframes", "template": "product_short",
    "hook": True, "hook_seconds": 2.0, "beat": 0.09,
    "badges": "auto", "max_badges": 2, "badge_seconds": 1.6, "badge_gap": 3.0,
    "cta": True, "cta_seconds": 2.6, "cta_text": "설명란 · 고정댓글 확인 👇",
}

# 숫자·가격 강조 후보 (우선순위 순). 콤마 숫자+원 > 숫자+원 > % > 초/분 컷
NUM_PATTERNS = [
    (r"\d{1,3}(?:,\d{3})+\s?원", "price"),
    (r"\d+\s?만\s?원|\d+\s?원", "price"),
    (r"\d+(?:\.\d+)?\s?%", "percent"),
    (r"\d+\s?초", "time"),
    (r"\d+\s?분", "time"),
    (r"\d{1,3}(?:,\d{3})+\s?개", "count"),
]


class OverlayError(RuntimeError):
    pass


def settings(project: dict) -> dict:
    return {**DEFAULTS, **((project.get("export") or {}).get("overlay") or {})}


def _hook_text(project: dict, st: dict) -> str:
    hk = (project.get("export") or {}).get("hook") or {}
    t = (hk.get("text") or project["meta"]["title"]).strip()
    t = re.sub(r"#\S+", "", t)                      # 해시태그 제거
    t = re.sub(r"[\U0001F300-\U0001FAFF]", "", t).strip()   # 이모지 제거 (훅은 글자만)
    return t


def hook_lines(text: str, width: int = 9) -> list[str]:
    """한 줄 최대 width 자, 최대 2줄. 단어(공백) 단위로 끊는다."""
    lines = textwrap.wrap(text, width, break_long_words=False) or [text]
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return lines[:2]


def find_badges(project: dict, st: dict, t_min: float, t_max: float) -> list[dict]:
    """자막에서 가격/숫자 토큰을 찾아 배지 후보. 우선순위·간격(badge_gap)·개수(max_badges) 제한."""
    if isinstance(st.get("badges"), list):
        out = []
        for b in st["badges"]:
            if b.get("text") and b.get("at") is not None:
                out.append({"text": str(b["text"]), "start": float(b["at"]), "kind": b.get("kind", "manual")})
        return out
    if st.get("badges") != "auto":
        return []
    cands = []
    for sub in project.get("subtitles", []):
        txt = sub["text"].replace("\n", " ")
        for prio, (pat, kind) in enumerate(NUM_PATTERNS):
            m = re.search(pat, txt)
            if m:
                tok = re.sub(r"\s+", "", m.group(0))
                if kind == "time":
                    tok = tok + " 컷"          # "3초" -> "3초 컷"
                cands.append({"text": tok, "start": float(sub["start"]), "kind": kind, "prio": prio})
                break
    cands.sort(key=lambda c: (c["prio"], c["start"]))
    chosen: list[dict] = []
    seen = set()
    for c in cands:
        if not (t_min <= c["start"] <= t_max) or c["text"] in seen:
            continue
        if any(abs(c["start"] - x["start"]) < float(st["badge_gap"]) for x in chosen):
            continue
        chosen.append(c)
        seen.add(c["text"])
        if len(chosen) >= int(st["max_badges"]):
            break
    return sorted(chosen, key=lambda c: c["start"])


def plan(project: dict) -> dict | None:
    st = settings(project)
    if not st["enabled"]:
        return None
    meta = project["meta"]
    dur = float(meta["duration"])
    fps = int(meta["fps"])
    p = {"w": meta["width"], "h": meta["height"], "fps": fps, "duration": round(dur, 3),
         "template": st["template"], "beat": float(st["beat"]), "hook": None, "badges": [], "cta": None}
    hook_end = 0.0
    if st["hook"]:
        hook_end = min(float(st["hook_seconds"]), dur)
        p["hook"] = {"lines": hook_lines(_hook_text(project, st)), "start": 0.0, "end": round(hook_end, 3)}
    cta_start = dur
    if st["cta"] and dur > 6:
        cta_start = max(hook_end, dur - float(st["cta_seconds"]))
        p["cta"] = {"text": str(st["cta_text"]), "start": round(cta_start, 3), "end": round(dur, 3)}
    bl = float(st["badge_seconds"])
    for b in find_badges(project, st, hook_end + 0.1, cta_start - 0.6):
        s = max(b["start"], hook_end + 0.05)
        e = min(s + bl, cta_start - 0.05, dur)
        if e - s >= 0.6:
            p["badges"].append({"text": b["text"], "kind": b["kind"], "start": round(s, 3), "end": round(e, 3)})
    if not (p["hook"] or p["badges"] or p["cta"]):
        return None
    return p


# --------------------------------------------------------------------- Hyperframes
def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def build_html(p: dict) -> str:
    tpl = (TEMPLATE_DIR / p["template"] / "index.html").read_text(encoding="utf-8")
    h = p["h"]
    els: list[str] = []
    if p["hook"]:
        hk = p["hook"]
        lines = "".join('<div class="line">' + "".join(f'<span class="w">{_esc(w)}</span>' for w in ln.split()) + "</div>"
                        for ln in hk["lines"])
        els.append(f'      <div class="clip hook" data-start="{hk["start"]}" data-duration="{hk["end"] - hk["start"]:.3f}" '
                   f'data-track-index="1">{lines}</div>')
    for i, b in enumerate(p["badges"]):
        cls = "badge" + (" yellow" if b["kind"] in ("time", "count") else "")
        els.append(f'      <div class="clip badge-wrap" data-start="{b["start"]}" data-duration="{b["end"] - b["start"]:.3f}" '
                   f'data-track-index="{2 + i}"><span class="{cls}">{_esc(b["text"])}</span></div>')
    if p["cta"]:
        c = p["cta"]
        txt = c["text"]
        hand = ""
        if txt.endswith("👇"):
            txt, hand = txt[:-1].rstrip(), '<span class="hand">👇</span>'
        els.append(f'      <div class="clip cta-wrap" data-start="{c["start"]}" data-duration="{c["end"] - c["start"]:.3f}" '
                   f'data-track-index="9"><span class="cta">{_esc(txt)}{hand}</span></div>')
    rep = {"{{W}}": str(p["w"]), "{{H}}": str(h), "{{FPS}}": str(p["fps"]), "{{DUR}}": f'{p["duration"]:.3f}',
           "{{ELEMENTS}}": "\n".join(els), "{{BEAT}}": f'{p["beat"]:.3f}',
           # 위치는 화면 높이 비율로 (1920 기준: 훅 300, 배지 365, CTA 1120 — 자막(y 1290~1450)과 겹치지 않음)
           "{{HOOK_TOP}}": str(round(h * 0.156)), "{{HOOK_SIZE}}": str(round(h * 0.06)),
           "{{BADGE_TOP}}": str(round(h * 0.19)), "{{CTA_TOP}}": str(round(h * 0.583))}
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    return tpl


def plan_key(p: dict) -> str:
    tpl = (TEMPLATE_DIR / p["template"] / "index.html").read_bytes()
    return hashlib.sha1(json.dumps(p, ensure_ascii=False, sort_keys=True).encode() + tpl).hexdigest()


def hyperframes_available() -> bool:
    return HF_BIN.exists() and GSAP_JS.exists() and shutil.which("node") is not None


def render_hyperframes(p: dict, work: Path, log=print, timeout: int = 900) -> Path:
    """work/ 에 index.html + gsap.min.js 를 놓고 투명 overlay.mov 렌더. 캐시가 맞으면 재사용."""
    work = Path(work)
    if not work.is_absolute():
        work = ROOT / work
    work.mkdir(parents=True, exist_ok=True)
    out = work / "overlay.mov"
    key = plan_key(p)
    keyf = work / "plan.sha"
    if out.exists() and keyf.exists() and keyf.read_text().strip() == key:
        log("  [overlay] 캐시 재사용 (계획 동일)")
        return out
    if not hyperframes_available():
        raise OverlayError("Hyperframes 미설치: tools/overlay 에서 'npm install' 필요 (node >= 22.19)")
    proj_dir = work / "hf"
    if proj_dir.exists():
        shutil.rmtree(proj_dir)
    proj_dir.mkdir(parents=True)
    (proj_dir / "index.html").write_text(build_html(p), encoding="utf-8")
    shutil.copy2(GSAP_JS, proj_dir / "gsap.min.js")
    (proj_dir / "plan.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp = work / "overlay.tmp.mov"
    tmp.unlink(missing_ok=True)
    cmd = ["node", str(HF_BIN), "render", str(proj_dir), "-o", str(tmp), "--format", "mov",
           "--fps", str(p["fps"]), "--quiet", "--no-wait"]
    env = dict(os.environ, HYPERFRAMES_SKIP_SKILLS="1", HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1")
    flags = 0x08000000 if os.name == "nt" else 0       # CREATE_NO_WINDOW
    log(f"  [overlay] Hyperframes 렌더: 훅 {'O' if p['hook'] else 'X'} · 배지 {len(p['badges'])} · CTA {'O' if p['cta'] else 'X'}")
    r = subprocess.run(cmd, cwd=str(NODE_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, env=env, creationflags=flags)
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        raise OverlayError(f"hyperframes render 실패(코드 {r.returncode}): {(r.stderr or r.stdout)[-600:]}")
    from studio.pipeline import ffmpeg as ff
    got = ff.probe_duration(tmp)
    if abs(got - p["duration"]) > 0.25:
        log(f"  [overlay] 길이 차이 {got:.2f}s vs {p['duration']:.2f}s (FFmpeg 에서 eof_action=pass 로 처리)")
    os.replace(tmp, out)
    keyf.write_text(key)
    return out


# --------------------------------------------------------------------- ASS 폴백
def ass_styles(p: dict, font: str) -> list[str]:
    h = p["h"]
    return [
        f"Style: OvHook,{font},{round(h * 0.06)},&H0000E5FF,&H000000FF,&H00111111,&H59000000,-1,0,0,0,100,100,0,0,1,10,4,8,50,50,{round(h * 0.156)},1",
        f"Style: OvBadge,{font},{round(h * 0.054)},&H00FFFFFF,&H000000FF,&H00552DFF,&H00552DFF,-1,0,0,0,100,100,0,0,3,14,0,8,50,50,{round(h * 0.19)},1",
        f"Style: OvCta,{font},{round(h * 0.031)},&H00111111,&H000000FF,&H00FFFFFF,&H00FFFFFF,-1,0,0,0,100,100,0,0,3,12,0,8,50,50,{round(h * 0.59)},1",
    ]


def ass_events(p: dict, ass_time, ass_text) -> list[str]:
    ev = []
    if p["hook"]:
        hk = p["hook"]
        ev.append(f"Dialogue: 2,{ass_time(hk['start'])},{ass_time(hk['end'])},OvHook,,0,0,0,,"
                  r"{\fad(40,140)\fscx55\fscy55\t(0,130,\fscx112\fscy112)\t(130,250,\fscx100\fscy100)}"
                  + ass_text("\n".join(hk["lines"])))
    for b in p["badges"]:
        ev.append(f"Dialogue: 2,{ass_time(b['start'])},{ass_time(b['end'])},OvBadge,,0,0,0,,"
                  r"{\fad(0,150)\frz4\fscx0\fscy0\t(0,160,\fscx114\fscy114)\t(160,280,\fscx100\fscy100)}"
                  + ass_text(b["text"]))
    if p["cta"]:
        c = p["cta"]
        ev.append(f"Dialogue: 2,{ass_time(c['start'])},{ass_time(c['end'])},OvCta,,0,0,0,,"
                  r"{\fad(120,120)\fscx80\fscy80\t(0,220,\fscx100\fscy100)}" + ass_text(c["text"]))
    return ev
