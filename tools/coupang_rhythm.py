"""쿠팡 인기 쇼츠 컷 리듬 추출 + real_photo_mode 검증 (Phase 66, 작업 지시서 #59).

  studio\\.venv\\Scripts\\python.exe tools\\coupang_rhythm.py --extract      # yt-dlp 다운로드 → PySceneDetect 리듬 → 프리셋
  studio\\.venv\\Scripts\\python.exe tools\\coupang_rhythm.py --verify       # 실제 사진 모드 샘플 조합 렌더 시험 (GPU 불필요)
  studio\\.venv\\Scripts\\python.exe tools\\coupang_rhythm.py --extract --verify --publish

결과
  ai_gateway/presets/coupang_rhythm.json      통합 리듬 템플릿 (product_short real_photo_mode 가 읽는다)
  output/coupang_rhythm/coupang_rhythm_report.json (+ --publish 시 드라이브 shorts-queue/rendered/)
레퍼런스 영상은 '리듬'만 쓴다 (내용·화면은 쓰지 않음). 받은 MP4 는 output/coupang_rhythm/refs/ (커밋 안 됨).
다운로드가 안 되는 영상은 건너뛰고 받은 영상만으로 집계한다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

URLS = ["https://www.youtube.com/shorts/4VGIRvxyReo",
        "https://www.youtube.com/shorts/MWnS7qo3XZA",
        "https://www.youtube.com/shorts/hV7v_kAxyUc"]
OUT = ROOT / "output" / "coupang_rhythm"
REFS = OUT / "refs"
PRESET = ROOT / "ai_gateway" / "presets" / "coupang_rhythm.json"
REPORT = OUT / "coupang_rhythm_report.json"
BINS = [0.0, 0.8, 1.2, 1.6, 2.2, 3.0, 1e9]
BIN_LABELS = ["<0.8", "0.8-1.2", "1.2-1.6", "1.6-2.2", "2.2-3.0", ">=3.0"]
HOOK_RANGE = (0.9, 1.2)    # Phase 72: 첫 컷
BODY_RANGE = (1.2, 1.6)    # Phase 72: 본문 컷


# --------------------------------------------------------------------------- 1) 다운로드
def download(url: str) -> tuple[Path | None, str | None]:
    vid = url.rstrip("/").split("/")[-1]
    REFS.mkdir(parents=True, exist_ok=True)
    have = sorted(REFS.glob(f"{vid}.*"))
    have = [p for p in have if p.suffix in (".mp4", ".webm", ".mkv")]
    if have:
        return have[0], None
    try:
        import yt_dlp  # type: ignore
    except ImportError:
        return None, "yt_dlp 미설치"
    opts = {"outtmpl": str(REFS / "%(id)s.%(ext)s"), "format": "bv*[height<=1920][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
            "merge_output_format": "mp4", "quiet": True, "no_warnings": True, "noprogress": True,
            "noplaylist": True, "retries": 2}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            y.extract_info(url, download=True)
    except Exception as e:  # 비공개·지역 제한·봇 확인 등 → 건너뛴다
        return None, f"{type(e).__name__}: {str(e)[:200]}"
    got = [p for p in REFS.glob(f"{vid}.*") if p.suffix in (".mp4", ".webm", ".mkv")]
    return (got[0], None) if got else (None, "다운로드 결과 파일 없음")


# --------------------------------------------------------------------------- 2) 집계
def _r(x, n=2):
    return None if x is None else round(float(x), n)


def summarize(bp: dict) -> dict:
    d = [c["dur"] for c in bp["cuts"]]
    hist = np.histogram(d, bins=BINS)[0].tolist() if d else [0] * len(BIN_LABELS)
    return {"duration_sec": bp["duration_sec"], "aspect_ratio": bp["aspect_ratio"], "detector": bp["detector"],
            "total_cuts": bp["total_cuts"], "avg_cut_sec": bp["avg_cut_sec"], "median_cut_sec": bp["median_cut_sec"],
            "cuts_per_10s": bp["cuts_per_10s"], "first_cut_sec": bp["first_cut_sec"],
            "hook_cuts_under_3s": bp["hook_cuts_under_3s"],
            "cut_len_distribution": dict(zip(BIN_LABELS, hist)),
            "cut_durations": [round(x, 2) for x in d],
            "caption_avg_hold_sec": (bp.get("captions") or {}).get("avg_hold_sec"),
            "audio_energy_jumps": len((bp.get("audio") or {}).get("energy_jumps") or [])}


def build_template(per: list[dict]) -> dict:
    """영상별 요약 → product_short real_photo_mode 템포 템플릿. 범위는 실측 분위수를 쇼츠 안전 범위로 자른다."""
    allc = [x for p in per for x in p["cut_durations"]]
    # 마지막 컷(엔딩·CTA 정지)은 길게 늘어지는 경우가 많아 본문 통계에서 뺀다
    body = [x for p in per for x in p["cut_durations"][1:-1]] or allc
    firsts = [p["first_cut_sec"] for p in per if p.get("first_cut_sec")]
    hooks = [p["hook_cuts_under_3s"] for p in per]
    clamp = lambda v, lo, hi: float(min(hi, max(lo, v)))  # noqa: E731
    if body:
        p25, p50, p75 = (float(np.percentile(body, q)) for q in (25, 50, 75))
    else:
        p25, p50, p75 = 1.2, 1.6, 2.2
    hook_med = float(np.median(firsts)) if firsts else 1.8
    hist = np.histogram(allc, bins=BINS)[0].tolist() if allc else [0] * len(BIN_LABELS)
    tot = max(1, sum(hist))
    # 레퍼런스는 실영상(손·동작)이라 훅 0.6~1.2초로 매우 빠르다. 정지 사진은 읽을 시간이 조금 필요하므로
    # 범위는 Phase 72(작업 지시서 #66) 기준(첫 컷 0.9~1.2·본문 1.2~1.6)으로 고정하고, 실측값으로 그 안의 목표만 당긴다.
    return {
        "hook_cut_sec": list(HOOK_RANGE),
        "hook_cut_target_sec": round(clamp(hook_med + 0.3, *HOOK_RANGE), 2),
        "body_cut_sec": list(BODY_RANGE),
        "body_cut_target_sec": round(clamp(p50 + 0.3, *BODY_RANGE), 2),
        "photo_tempo_note": "Phase 72: 실측(실영상) 컷 + 약 0.3초 = 정지 사진 가독 보정 (첫 컷 0.9~1.2·본문 1.2~1.6초)",
        "hook_transitions_target": int(round(float(np.median(hooks)))) if hooks else 2,
        "measured": {"videos": len(per), "cuts": len(allc), "avg_cut_sec": _r(np.mean(allc)) if allc else None,
                     "median_cut_sec": _r(np.median(allc)) if allc else None,
                     "body_p25_p50_p75": [_r(p25), _r(p50), _r(p75)],
                     "first_cut_median_sec": _r(hook_med), "hook_cuts_under_3s_mean": _r(np.mean(hooks)) if hooks else None,
                     "cut_len_distribution_pct": {k: round(v * 100 / tot, 1) for k, v in zip(BIN_LABELS, hist)}},
    }


DEFAULT_TEMPLATE = {"hook_cut_sec": list(HOOK_RANGE), "hook_cut_target_sec": 1.0, "body_cut_sec": list(BODY_RANGE),
                    "body_cut_target_sec": 1.4, "hook_transitions_target": 2}


def extract() -> dict:
    from studio_v2.rhythm_extractor import build_blueprint
    per, skipped = [], []
    for url in URLS:
        path, err = download(url)
        if not path:
            print(f"[건너뜀] {url}: {err}", flush=True)
            skipped.append({"url": url, "reason": err})
            continue
        bp = build_blueprint(path, detector="auto")
        (OUT / f"{path.stem}_rhythm_blueprint.json").write_text(json.dumps(bp, ensure_ascii=False, indent=2), encoding="utf-8")
        s = {"url": url, "id": path.stem, **summarize(bp)}
        per.append(s)
        print(f"{path.stem}: {s['duration_sec']}초 · 컷 {s['total_cuts']} · 평균 {s['avg_cut_sec']}초 · "
              f"3초 안 전환 {s['hook_cuts_under_3s']} · {s['detector']}", flush=True)
    tpl = build_template(per) if per else {**DEFAULT_TEMPLATE, "measured": None}
    preset = {
        "schema": "coupang_rhythm_v1", "phase": 72,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "note": "쿠팡 인기 쇼츠 컷 리듬(내용이 아니라 컷 길이만). product_short real_photo_mode(실사진 포커스 이동) 의 컷 템포 기준.",
        "sources": [{"url": p["url"], "duration_sec": p["duration_sec"], "total_cuts": p["total_cuts"],
                     "avg_cut_sec": p["avg_cut_sec"], "hook_cuts_under_3s": p["hook_cuts_under_3s"]} for p in per],
        "skipped": skipped,
        **tpl,
        "motion": {"zoom_range": [1.0, 1.08], "pan_px_ratio": 0.05, "focus_zoom": [1.35, 1.45],
                   "cycle": ["zoom_in", "pan_left", "focus_detail", "zoom_out", "pan_right", "focus_detail"]},
        "sfx": {"kind": "kitchen_snap", "every_n_cuts": 2},
        "caption_snap_sec": 0.35,
    }
    PRESET.write_text(json.dumps(preset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"프리셋 저장: {PRESET.relative_to(ROOT)}  (훅 {preset['hook_cut_sec']}s · 본문 {preset['body_cut_sec']}s)", flush=True)
    return {"videos": per, "skipped": skipped, "template": {k: preset[k] for k in
            ("hook_cut_sec", "hook_cut_target_sec", "body_cut_sec", "body_cut_target_sec", "hook_transitions_target")},
            "measured": preset.get("measured")}


# --------------------------------------------------------------------------- 3) real_photo_mode 검증
def _sample_photos(d: Path) -> list[Path]:
    """실제 상품 사진 대용 샘플 3장 (가로 4:3·정사각·세로 3:4, 흰 배경 상품컷 비슷하게)."""
    from PIL import Image, ImageDraw
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for i, (w, h, col) in enumerate([(1600, 1200, (210, 70, 60)), (1000, 1000, (60, 120, 200)), (900, 1200, (70, 160, 90))]):
        im = Image.new("RGB", (w, h), (246, 246, 244))
        dr = ImageDraw.Draw(im)
        cx, cy = w // 2, h // 2
        dr.rounded_rectangle([cx - w // 4, cy - h // 4, cx + w // 4, cy + h // 4], radius=min(w, h) // 12, fill=col)
        dr.ellipse([cx - w // 10, cy - h // 3, cx + w // 10, cy - h // 3 + h // 8], fill=(40, 40, 40))
        for k in range(0, w, 40):                                  # 미세 질감 (줌/패닝이 보이도록)
            dr.line([(k, h - 60), (k + 20, h - 20)], fill=(200, 200, 198), width=3)
        p = d / f"sample_{i + 1}.{'jpg' if i != 1 else 'png'}"
        im.save(p, quality=92)
        out.append(p)
    return out


def verify(render: bool = True) -> dict:
    from studio.core import timeline
    from studio.pipeline import ffmpeg as ff
    from studio.pipeline import real_photo as rp
    work = OUT / "verify"
    if work.exists():
        shutil.rmtree(work)
    photos = _sample_photos(work / "photos")
    rel = [p.relative_to(ROOT).as_posix() for p in photos]
    # 7씬 product_short 모양의 최소 프로젝트 (est 초 = 실제 대본 길이 근사)
    durs = [2.6, 4.2, 3.4, 5.0, 3.0, 3.8, 2.8]
    scenes = [{"id": f"s{i + 1:02d}", "narration": f"장면 {i + 1}", "est_seconds": d, "prompt_image": "", "prompt_i2v": "",
               "prompt_source": "draft", "seed": 1, "image": None} for i, d in enumerate(durs)]
    clips, t = [], 0.0
    for i, d in enumerate(durs):
        clips.append({"id": f"c{i + 1:03d}", "scene_id": f"s{i + 1:02d}", "kind": "video", "src": "input/x.mp4",
                      "in": 0.0, "out": d, "speed": 1.0, "freeze_tail": 0.0,
                      "transition": {"type": "cut", "duration": 0.0}})
        t += d
    # 자막: 실제 align 처럼 씬(내레이션)마다 시작하고, 씬 안은 1.3~2.1초 덩어리 (조금씩 들쭉날쭉)
    subs, s0, widths = [], 0.0, [1.7, 1.4, 2.0, 1.6, 1.9, 1.3, 1.8]
    for d in durs:
        tt, j = s0, 0
        while tt < s0 + d - 0.6:
            w = min(widths[(len(subs) + j) % len(widths)], s0 + d - tt)
            subs.append({"id": f"t{len(subs) + 1:03d}", "start": round(tt, 2), "end": round(tt + w, 2), "text": "자막",
                         "style": "d", "timing_source": "proportional"})
            tt += w
            j += 1
        s0 += d
    project = {"meta": {"fps": 30, "width": 1080, "height": 1920, "duration": round(t, 3)}, "scenes": scenes,
               "clips": clips, "subtitles": subs, "export": {}}
    order = {"real_photo_mode": True, "reference_images": rel, "kit": "rp_verify"}
    checks = []

    def chk(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"  [{'OK' if ok else 'FAIL'}] {name} {detail}", flush=True)

    applied, warns = rp.apply_order(project, order, img_dir=work / "fitted")
    chk("apply_order: 모든 씬 real_photo", applied == [s["id"] for s in scenes], ",".join(applied))
    chk("가상 제품 생성·I2V 건너뜀 표시", all(s.get("mode") == "real_photo" and s.get("skip_generate") for s in scenes))
    chk("클립이 still(실사진)로 전환", all(c["kind"] == "still" and "fitted" in c["src"] for c in project["clips"]))
    from PIL import Image
    sizes = {Image.open(ROOT / p).size for s in scenes for p in s["real_images"]}
    chk("9:16 배경 맞춤 1080x1920", sizes == {(1080, 1920)}, str(sizes))
    tpl = rp.load_rhythm()
    p2, ids, sw = rp.expand(project)
    durs2 = [timeline.clip_duration(c) for c in p2["clips"]]
    hook = durs2[0]
    body = durs2[1:-1]
    lo_h, hi_h = tpl["hook_cut_sec"]
    lo_b, hi_b = tpl["body_cut_sec"]
    chk("총 길이 보존", abs(sum(durs2) - t) < 1 / 30 + 1e-6, f"{sum(durs2):.3f}/{t:.3f}")
    chk("첫 훅 컷 길이", lo_h - 0.25 <= hook <= hi_h + 0.25, f"{hook:.2f}s (목표 {lo_h}~{hi_h})")
    tol = 0.4   # 자막 경계 스냅 허용 폭
    chk("본문 컷 길이 범위", all(lo_b - tol <= d <= hi_b + tol for d in body),
        f"min {min(body):.2f} · max {max(body):.2f} · 평균 {np.mean(body):.2f} (목표 {lo_b}~{hi_b})")
    starts = np.cumsum([0.0] + durs2[:-1])
    cue = [s["start"] for s in subs]
    snapped = sum(any(abs(st - c) < 0.05 for c in cue) for st in starts[1:])
    chk("자막 경계 싱크", snapped >= len(starts[1:]) * 0.5, f"{snapped}/{len(starts) - 1} 컷이 자막 시작과 일치")
    chk("효과음 전환 시각", len(sw) >= 3, f"{len(sw)}회")
    motions = [c.get("kb", {}).get("move") for c in p2["clips"]]
    chk("Ken Burns 줌/패닝 교차", len(set(motions)) >= 3, ",".join(str(m) for m in motions[:8]))
    result = {"checks": checks, "cuts": len(durs2), "cut_durations": [round(d, 2) for d in durs2],
              "switch_times": sw, "warnings": warns}
    if render:   # 실제 ffmpeg 렌더 (세그먼트 → concat) — 필터가 진짜 도는지
        seg_dir = work / "segments"
        seg_dir.mkdir(parents=True, exist_ok=True)
        names = []
        for i, c in enumerate(p2["clips"], 1):
            nm = f"seg_{i:03d}.mp4"
            args, _ = ff.segment_args(c, (seg_dir / nm).relative_to(ROOT).as_posix(), 540, 960, 30)
            ff.run_ffmpeg(args, cwd=ROOT)
            names.append(nm)
        (seg_dir / "concat.txt").write_text("".join(f"file '{n}'\n" for n in names), encoding="utf-8", newline="\n")
        mp4 = work / "real_photo_sample.mp4"
        ff.run_ffmpeg(["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", str(mp4)], cwd=seg_dir)
        L = ff.probe_duration(mp4)
        chk("샘플 렌더(540x960) 길이", abs(L - t) < 0.15, f"{L:.2f}s / {t:.2f}s → {mp4.relative_to(ROOT)}")
        result["sample_mp4"] = mp4.relative_to(ROOT).as_posix()
        result["sample_duration"] = round(L, 3)
    result["ok"] = all(c["ok"] for c in checks)
    return result


def publish(paths: list[Path]) -> list[str]:
    from studio_v2.rhythm_extractor import publish as pub
    return pub(paths)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--extract", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--no-render", action="store_true", help="--verify 에서 ffmpeg 샘플 렌더 생략 (dry-run)")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args(argv)
    if not (a.extract or a.verify):
        a.extract = a.verify = True
    OUT.mkdir(parents=True, exist_ok=True)
    rep = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {}
    rep.update({"schema": "coupang_rhythm_report_v1", "phase": 66, "updated_at": datetime.now().isoformat(timespec="seconds")})
    if a.extract:
        print("== 쿠팡 쇼츠 리듬 추출 ==", flush=True)
        rep["rhythm"] = extract()
        rep["preset"] = PRESET.relative_to(ROOT).as_posix()
    if a.verify:
        print("== real_photo_mode 검증 ==", flush=True)
        rep["real_photo_mode"] = verify(render=not a.no_render)
    rep["ok"] = bool((rep.get("real_photo_mode") or {}).get("ok", True)) and bool((rep.get("rhythm") or {}).get("videos", [1]))
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"리포트: {REPORT.relative_to(ROOT)}  ok={rep['ok']}", flush=True)
    if a.publish:
        for p in publish([REPORT, PRESET]):
            print("드라이브 복사:", p, flush=True)
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
