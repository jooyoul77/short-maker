"""실사용 제품 쇼츠 컷별 구도·액션 분석기 (Phase 67, 작업 지시서 #60).

  studio\\.venv\\Scripts\\python.exe tools\\analyze_real_short.py URL [URL ...] [-o 이름.json] [--publish]
  studio\\.venv\\Scripts\\python.exe tools\\analyze_real_short.py --wrap-cutter --publish   # 랩 커터기 2편 실측

흐름: yt-dlp 다운로드 → PySceneDetect 컷 분할(시작·끝·길이) → 컷 중간 프레임 1장 →
      로컬 gemma4:12b 비전(ai_gateway.generate_text, images=)으로 컷마다
      camera_angle · subject_action · text_overlay_pos · reusable_for_real_photo 를 JSON 으로 정리.
결과: output/real_short/<이름>.json (+ --publish 시 드라이브 shorts-queue/rendered/)
레퍼런스는 구도·리듬만 참고한다 (화면·내용 재사용 금지). 받은 MP4·프레임은 output/real_short/ (커밋 안 됨).
다운로드가 안 되는 영상은 사유를 failed 에 남기고 받은 영상만으로 저장한다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OUT = ROOT / "output" / "real_short"
REFS = OUT / "refs"
FRAMES = OUT / "frames"
MODEL = "gemma4_12b"
WRAP_CUTTER = {"name": "wrap_cutter_real_storyboard.json",
               "urls": ["https://www.youtube.com/shorts/2ZaF-6SZj00",    # 자석 슬라이딩 랩 디스펜서
                        "https://www.youtube.com/shorts/WEe2lEzxyA0"]}   # 슬라이드 커터 손 시연
ANGLES = ["top-down", "45deg close-up", "45deg medium", "front close-up", "front medium", "front wide",
          "side close-up", "side medium", "low angle", "pov hands", "extreme close-up (macro)"]
OVERLAY_POS = ["top", "upper-middle", "center", "lower-middle", "bottom", "none"]

SYSTEM = ("You analyze one frame from a vertical product short video (real-life usage demo). "
          "Answer ONLY a JSON object. Be concrete and literal about what is visible.")
PROMPT = """이 이미지는 실사용 제품 쇼츠의 컷 #{idx} (길이 {dur:.2f}초) 중간 프레임입니다.
아래 키만 가진 JSON 으로 답하세요.
{{
  "camera_angle": "다음 중 하나: {angles}",
  "shot_size": "extreme close-up | close-up | medium | wide 중 하나",
  "subject_action": "화면에 무엇이 보이고 어떤 동작이 일어나는지 한국어 한 문장 (손·제품·재료·변화 위주)",
  "hands_visible": true 또는 false,
  "motion_type": "static_product | hand_demo | mechanical_change | before_after_result | person_talking | text_card 중 하나",
  "text_overlay_pos": "화면 속 자막/강조 문구 위치, 다음 중 하나: {pos}",
  "text_overlay_text": "보이는 자막 문구를 그대로 (없으면 빈 문자열)",
  "reusable_for_real_photo": true 또는 false,
  "reusable_reason": "실제 상품 사진 한 장에 줌/패닝(켄번즈)만으로 이 컷을 대체할 수 있는지 한국어 짧은 이유"
}}
판단 기준: 제품만 놓인 정지 구도·결과물 클로즈업·패키지/구성품 컷은 true,
손으로 당기거나 자르는 동작·물리 변화가 핵심인 컷은 false."""


# --------------------------------------------------------------------------- 1) 다운로드
def vid_of(url: str) -> str:
    m = re.search(r"(?:shorts/|v=|youtu\.be/)([\w-]{6,})", url)
    return m.group(1) if m else re.sub(r"\W", "_", url)[-20:]


def download(url: str) -> tuple[Path | None, dict, str | None]:
    vid = vid_of(url)
    REFS.mkdir(parents=True, exist_ok=True)
    meta_p = REFS / f"{vid}.info.json"
    have = [p for p in sorted(REFS.glob(f"{vid}.*")) if p.suffix in (".mp4", ".webm", ".mkv")]
    if have:
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
        return have[0], meta, None
    try:
        import yt_dlp  # type: ignore
    except ImportError:
        return None, {}, "yt_dlp 미설치 (pip install yt-dlp)"
    opts = {"outtmpl": str(REFS / "%(id)s.%(ext)s"), "format": "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
            "merge_output_format": "mp4", "quiet": True, "no_warnings": True, "noprogress": True,
            "noplaylist": True, "retries": 2}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=True) or {}
    except Exception as e:  # 비공개·지역 제한·봇 확인 등 → 건너뛴다
        return None, {}, f"{type(e).__name__}: {str(e)[:300]}"
    meta = {k: info.get(k) for k in ("id", "title", "channel", "duration", "width", "height", "fps", "upload_date")}
    meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    got = [p for p in REFS.glob(f"{vid}.*") if p.suffix in (".mp4", ".webm", ".mkv")]
    return (got[0], meta, None) if got else (None, meta, "다운로드 결과 파일 없음")


# --------------------------------------------------------------------------- 2) 컷 분할
def split_cuts(path: Path, threshold: float = 27.0) -> tuple[list[tuple[float, float]], float, str]:
    """PySceneDetect ContentDetector → [(start, end)] 초. 컷이 없으면 영상 전체 1컷."""
    from scenedetect import ContentDetector, detect, open_video  # type: ignore
    sec = lambda tc: float(tc.seconds if hasattr(type(tc), "seconds") else tc.get_seconds())  # noqa: E731
    v = open_video(str(path))
    total = sec(v.duration)
    scenes = detect(str(path), ContentDetector(threshold=threshold, min_scene_len=8))
    cuts = [(sec(s), sec(e)) for s, e in scenes] or [(0.0, total)]
    return cuts, total, f"pyscenedetect_content(threshold={threshold})"


def grab_frame(path: Path, t: float, out: Path, width: int = 576) -> Path:
    import cv2  # type: ignore
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
    ok, fr = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"프레임 읽기 실패 {t:.2f}s")
    h, w = fr.shape[:2]
    if w > width:
        fr = cv2.resize(fr, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
    out.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", fr, [cv2.IMWRITE_JPEG_QUALITY, 88])
    out.write_bytes(buf.tobytes())   # 한글 경로 안전 (cv2.imwrite 대신)
    return out


# --------------------------------------------------------------------------- 3) 비전 분석
def _pick(v, choices: list[str], default: str) -> str:
    s = str(v or "").strip().lower()
    for c in choices:
        if s == c.lower():
            return c
    for c in choices:
        if c.lower() in s:          # "top-down view" → "top-down"
            return c
    return s or default             # 목록 밖 답은 그대로 둔다


def _bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "yes", "1", "y", "예", "가능")


def analyze_frame(img: Path, idx: int, dur: float) -> dict:
    from ai_gateway import TextRequest, generate_text
    req = TextRequest(model=MODEL, system=SYSTEM, json_mode=True, temperature=0.1, max_tokens=700, timeout_sec=300,
                      prompt=PROMPT.format(idx=idx, dur=dur, angles=" | ".join(ANGLES), pos=" | ".join(OVERLAY_POS)),
                      images=[str(img)])
    r = generate_text(req)
    if not r.ok:
        return {"vision_error": r.error}
    try:
        j = json.loads(r.text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", r.text, re.S)
        try:
            j = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            j = {}
        if not j:
            return {"vision_error": "JSON 파싱 실패", "raw": r.text[:400]}
    return {
        "camera_angle": _pick(j.get("camera_angle"), ANGLES, "front medium"),
        "shot_size": str(j.get("shot_size") or "").strip(),
        "subject_action": str(j.get("subject_action") or "").strip(),
        "hands_visible": _bool(j.get("hands_visible")),
        "motion_type": str(j.get("motion_type") or "").strip(),
        "text_overlay_pos": _pick(j.get("text_overlay_pos"), OVERLAY_POS, "none"),
        "text_overlay_text": str(j.get("text_overlay_text") or "").strip(),
        "reusable_for_real_photo": _bool(j.get("reusable_for_real_photo")),
        "reusable_reason": str(j.get("reusable_reason") or "").strip(),
        "vision_sec": r.elapsed_sec,
    }


def analyze_video(url: str, vision: bool = True) -> tuple[dict | None, dict | None]:
    path, meta, err = download(url)
    if not path:
        print(f"[실패] {url}: {err}", flush=True)
        return None, {"url": url, "reason": err}
    cuts, total, detector = split_cuts(path)
    vid = path.stem
    print(f"{vid}: {total:.1f}초 · 컷 {len(cuts)}개 ({detector})", flush=True)
    rows = []
    for i, (s, e) in enumerate(cuts, 1):
        mid = (s + e) / 2
        fr = grab_frame(path, mid, FRAMES / vid / f"cut_{i:02d}.jpg")
        row = {"cut_index": i, "start_sec": round(s, 3), "end_sec": round(e, 3), "duration_sec": round(e - s, 3),
               "frame_sec": round(mid, 3), "frame": fr.relative_to(ROOT).as_posix()}
        if vision:
            row.update(analyze_frame(fr, i, e - s))
            print(f"  컷 {i:02d} {s:5.2f}-{e:5.2f}s [{row.get('camera_angle')}] {row.get('subject_action', '')[:40]}"
                  f" · 자막 {row.get('text_overlay_pos')} · 사진대체 {row.get('reusable_for_real_photo')}", flush=True)
        rows.append(row)
    d = [r["duration_sec"] for r in rows]
    reuse = sum(1 for r in rows if r.get("reusable_for_real_photo"))
    angles: dict[str, int] = {}
    pos: dict[str, int] = {}
    for r in rows:
        if "camera_angle" in r:
            angles[r["camera_angle"]] = angles.get(r["camera_angle"], 0) + 1
            pos[r["text_overlay_pos"]] = pos.get(r["text_overlay_pos"], 0) + 1
    return {"url": url, "id": vid, "title": meta.get("title"), "channel": meta.get("channel"),
            "duration_sec": round(total, 2), "detector": detector, "total_cuts": len(rows),
            "avg_cut_sec": round(sum(d) / len(d), 2) if d else None,
            "first_cut_sec": d[0] if d else None,
            "summary": {"camera_angles": angles, "text_overlay_pos": pos,
                        "reusable_for_real_photo": f"{reuse}/{len(rows)}",
                        "needs_live_demo_cuts": [r["cut_index"] for r in rows
                                                 if "reusable_for_real_photo" in r and not r["reusable_for_real_photo"]]},
            "cuts": rows}, None


def run(urls: list[str], name: str, vision: bool = True) -> tuple[Path, dict]:
    OUT.mkdir(parents=True, exist_ok=True)
    videos, failed = [], []
    for u in urls:
        v, f = analyze_video(u, vision=vision)
        (videos if v else failed).append(v or f)
    doc = {"schema": "real_short_storyboard_v1", "phase": 67,
           "created_at": datetime.now().isoformat(timespec="seconds"),
           "vision_model": "gemma4:12b (ollama, ai_gateway)" if vision else None,
           "note": "실사용 쇼츠 컷별 구도·액션 설계도. 구도·리듬만 참고하고 화면·내용은 재사용하지 않는다. "
                   "reusable_for_real_photo=false 컷은 real_photo_mode 에서 before→after 컷 전환으로 대체.",
           "videos": videos, "failed": failed}
    out = OUT / name
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return out, doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("urls", nargs="*")
    ap.add_argument("-o", "--out", default="real_short_storyboard.json", help="output/real_short/ 아래 파일 이름")
    ap.add_argument("--wrap-cutter", action="store_true", help="랩 커터기 실사용 쇼츠 2편 (지시서 #60)")
    ap.add_argument("--no-vision", action="store_true", help="컷 분할·프레임만 (gemma 호출 생략)")
    ap.add_argument("--publish", action="store_true", help="드라이브 shorts-queue/rendered/ 로 복사")
    a = ap.parse_args(argv)
    urls, name = a.urls, a.out
    if a.wrap_cutter:
        urls, name = urls or WRAP_CUTTER["urls"], WRAP_CUTTER["name"] if a.out == ap.get_default("out") else a.out
    if not urls:
        ap.error("URL 을 1개 이상 주거나 --wrap-cutter 를 쓰세요")
    out, doc = run(urls, name, vision=not a.no_vision)
    print(f"저장: {out.relative_to(ROOT)}  (영상 {len(doc['videos'])} · 실패 {len(doc['failed'])})", flush=True)
    if a.publish:
        from studio_v2.rhythm_extractor import publish
        for p in publish([out]):
            print("드라이브 복사:", p, flush=True)
    return 0 if doc["videos"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
