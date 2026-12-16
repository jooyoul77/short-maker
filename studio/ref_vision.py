"""#376 로컬 Ollama qwen3-vl 키프레임 Vision — 실패는 전부 빈 결과로 폴백"""
from __future__ import annotations
import base64, json, re, subprocess, urllib.request
from pathlib import Path
VISION_MODEL = "qwen3-vl:8b"
OLLAMA_URL = "http://localhost:11434"
MAX_FRAMES = 8
FRAME_SIZE = 448
FIELDS = ("layout", "caption_style", "technique", "borrowed_visual", "why_used")

def _pick_times(timestamps, max_frames: int) -> list[float]:
    if max_frames <= 0: return []
    vals: list[float] = []
    for v in timestamps or []:
        try: t = float(v)
        except (TypeError, ValueError): continue
        if t >= 0: vals.append(round(t, 3))
    uniq = sorted(set(vals))
    n = len(uniq)
    if n <= max_frames: return uniq
    if max_frames == 1: return [uniq[0]]
    idx = sorted({round(i * (n - 1) / (max_frames - 1)) for i in range(max_frames)})
    return [uniq[i] for i in idx]

def extract_keyframes(media_path, timestamps, out_dir, max_frames: int = 8, size: int = 448) -> list[dict]:
    if not Path(media_path).is_file():
        return []
    times = _pick_times(timestamps, max_frames)
    if not times:
        return []
    out_dir = Path(out_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        return []
    results: list[dict] = []
    for i, t in enumerate(times):
        dest = out_dir / f"kf_{i:02d}_{t:07.2f}.jpg"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(media_path), "-frames:v", "1", "-vf", f"scale={size}:{size}:force_original_aspect_ratio=decrease", "-q:v", "3", str(dest)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if proc.returncode == 0 and dest.is_file() and dest.stat().st_size > 0:
                results.append({"t": round(float(t), 3), "path": str(dest)})
        except Exception:
            continue
    return results

def _parse_json(text) -> dict | None:
    if not isinstance(text, str): return None
    fence = chr(96) * 3
    s = text.strip()
    if s.startswith(fence): s = s[3:]
    s = s.strip()
    if s.endswith(fence): s = s[:-3].strip()
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < i: return None
    try: v = json.loads(s[i:j+1])
    except Exception: return None
    return v if isinstance(v, dict) else None

def _clean(v) -> str:
    return "" if v is None else " ".join(str(v).split())[:200]

def _frame_prompt(t: float, subtitle: str) -> str:
    lines = ["이 이미지는 유튜브 숏폼/뉴스 레퍼런스 영상의 한 장면이다.",
        "아래 5개 키만 가진 JSON 객체 하나만 출력하라(설명·코드펜스 금지). 각 값은 40자 이내 한국어.",
        "layout: 분할/앵커/전체자막/자료화면 등 화면 구성·대비",
        "caption_style: 자막 색·위치·강조",
        "technique: 줌인/패닝/전환 등 편집 기법",
        "borrowed_visual: 차용한 이미지·기사·그래프",
        "why_used: 왜 이 자료·연출을 썼는지",
        f"시간(초): {t:.2f}", f"구간 자막: {(subtitle or '')[:400]}"]
    return "\n".join(lines)

def _lookup_sub(subs, t: float) -> str:
    if not isinstance(subs, dict): return ""
    for k in (t, str(t)):
        if k in subs:
            v = subs.get(k)
            return "" if v is None else str(v)
    best, bd = None, 1.5
    for k in subs:
        try: kt = float(k)
        except (TypeError, ValueError): continue
        d = abs(kt - t)
        if d <= bd: best, bd = k, d
    v = subs.get(best) if best is not None else None
    return "" if v is None else str(v)

def _request_ollama(image_path, prompt: str, model: str, ollama_url: str, timeout=30, transport=None) -> dict:
    b64 = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    body = {"model": model, "messages": [{"role": "user", "content": prompt, "images": [b64]}], "stream": False, "format": "json", "options": {"temperature": 0.1, "num_ctx": 4096}}
    req = urllib.request.Request(ollama_url.rstrip("/") + "/api/chat", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    if transport is not None:
        return transport(req, timeout=timeout)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def analyze_keyframes(frames, subtitles_by_ts, model: str = "qwen3-vl:8b", ollama_url: str = "http://localhost:11434", timeout: int = 120, transport=None) -> list[dict]:
    out: list[dict] = []
    if not frames:
        return out
    for f in frames:
        if not isinstance(f, dict):
            continue
        try:
            t = float(f["t"])
            prompt = _frame_prompt(t, _lookup_sub(subtitles_by_ts, t))
            resp = _request_ollama(f["path"], prompt, model, ollama_url, timeout, transport)
            if isinstance(resp, dict) and "error" in resp:
                continue
            data = _parse_json(((resp.get("message") or {}).get("content")))
            if data is None:
                continue
            item = {"t": t}
            for k in FIELDS:
                item[k] = _clean(data.get(k))
            out.append(item)
        except Exception:
            continue
    return out
