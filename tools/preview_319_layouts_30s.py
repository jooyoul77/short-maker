"""preview_319_layouts_30s — LAYOUTS_ON=1 30초 무음 프리뷰(L1 4컷+L5 6컷, 3초 하드컷). 검수 전용, 업로드 금지.

  LAYOUTS_ON=1 python tools/preview_319_layouts_30s.py [--out rendered/visual_325] [--drive] [--fade-off] [--plan] [--keep-frames]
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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from PIL import Image  # noqa: E402

from stats_longform import layouts as L  # noqa: E402
from studio.pipeline import news_frame as NF  # noqa: E402
import visual_sample_319 as V  # noqa: E402

DRIVE_DIR = V.DRIVE_DIR
FPS, DUR, NCUT = 25, 3.0, 10
FR = round(FPS * DUR)

L1A = {"kind": "headline", "kicker": "분석", "text": "엔화 19년 만에 최저\n일본은행은 금리 인상", "highlight": "19년 만에 최저",
       "sub": "17~18일 1.50%로 올리면 31년 만 최고",
       "kpis": [{"label": "현재", "value": "1.25%"}, {"label": "방침", "value": "1.50%"}, {"label": "원·엔", "value": "816원"}],
       "src": "이데일리 · 교도통신", "date": "2026-12-14", "chips": ["엔저", "1,323조 엔", "31년 만"]}
L1B = {"kind": "headline", "kicker": "분석", "text": "일본 나랏빚 1,323조 엔\n1인당 빚 1,079만 엔", "highlight": "1,323조 엔",
       "sub": "2026년 9월 말 · 6월보다 23조 감소",
       "kpis": [{"label": "국채·차입금", "value": "1,323조"}, {"label": "1인당", "value": "1,079만 엔"},
                {"label": "6월보다", "value": "23조 감소"}],
       "src": "재무성 · 시사통신", "date": "2026-11-10", "chips": ["나랏빚", "1,079만 엔", "23조 감소"]}
L5A = {"kind": "kpi", "label": "원·엔 재정환율 100엔당", "value": "816원", "caption": "2007년 12월 이후 19년 만에 최저",
       "src": "이데일리 · 2026-12-14",
       "bars": [{"label": "12/7", "value": 816.28, "text": "816.28"}, {"label": "12/11", "value": 822.26, "text": "822.26"}]}
L5B = {"kind": "kpi", "label": "일본 기준금리", "value": "1.50%", "caption": "1995년 이후 31년 만에 가장 높은 수준",
       "src": "파이낸셜뉴스 · 2026-12-10",
       "bars": [{"label": "현재", "value": 1.25, "text": "1.25%"}, {"label": "17~18일", "value": 1.50, "text": "1.50%"}]}

_C1, _C2, _C3 = ["17~18일", "금리 인상"], ["원·엔", "19년 만"], ["기준금리", "31년 만"]
_C5 = ["2026년 9월", "재무성 발표"]


def _cut(layout, card, chips, line, sub, tag, badge):
    return {"layout": layout, "card": card, "dur": DUR,
            "chapter": {"news": {"tag": tag, "headline": badge}, "chips": chips, "line": line, "subtitle": sub}}


CUTS = [
    _cut("L1", L1A, _C1, "엔화 19년 만에 최저 · 일본은행 금리 인상", "100엔에 816원", "분석", "엔화 19년 만에"),
    _cut("L5", L5A, _C2, "12월 7일 장중 816원", "19년 만에 가장 낮아요", "분석", "원·엔 19년 만"),
    _cut("L1", L1A, _C1, "17~18일 1.50%로 인상", "31년 만에 가장 높아요", "속보", "일본은행 금리 인상"),
    _cut("L5", L5B, _C3, "지난 6월 0.75%에서 세 번 인상", "1년에 세 번은 37년 만", "분석", "일본 기준금리"),
    _cut("L1", L1B, _C5, "일본 나랏빚 1,323조 엔", "1인당 1,079만 엔이에요", "분석", "나랏빚 1,323조"),
    _cut("L5", L5B, _C3, "인상하면 3개월 만의 추가 인상", "1.50%까지 올라가요", "분석", "3개월 만의 인상"),
    _cut("L1", L1A, _C1, "엔·달러 161엔대, 4개월 만에 최약", "엔화는 계속 약해져요", "분석", "엔·달러 161엔대"),
    _cut("L5", L5A, _C2, "12월 11일 822원으로 반등", "나흘 만에 822원이에요", "분석", "822원으로 반등"),
    _cut("L1", L1B, _C5, "6월보다 23조 엔 줄었어요", "엔화 매수 개입 영향", "분석", "23조 엔 감소"),
    _cut("L5", L5B, _C3, "1995년 이후 31년 만 최고", "31년 만이에요", "분석", "31년 만 최고"),
]
for _i, _c in enumerate(CUTS):
    _c["start"] = _i * DUR


def _bg_list() -> tuple[list[Image.Image], str]:
    for sub in ("stats_06_jp_rates", "stats_01"):
        fs = sorted((ROOT / "work" / sub / "bg").glob("*.png"))
        if fs:
            return [_scale(Image.open(f).convert("RGB")) for f in fs], f"work/{sub}/bg ({len(fs)})"
    return [_scale(V._gradient())], "PIL gradient"


def _scale(im: Image.Image) -> Image.Image:
    """cover → 1920x1080 → 어둡게 → 1.08배 확대본(프레임별 크롭용)."""
    r = max(L.W / im.width, L.H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    l, t = (im.width - L.W) // 2, (im.height - L.H) // 2
    im = V._darken(im.crop((l, t, l + L.W, t + L.H)))
    return im.resize((round(L.W * 1.08), round(L.H * 1.08)), Image.LANCZOS)


def _crop(big: Image.Image, k: float, ci: int) -> Image.Image:
    z = 1.0 + 0.05 * k
    w, h = L.W / z * 1.0, L.H / z * 1.0
    # big 은 1.08배 → 원 기준 중앙에서 z 배 확대 크롭
    cx = big.width / 2 + (16 if ci % 2 else -16) * (1 - k)
    cy = big.height / 2
    sw, sh = min(w * 1.08, big.width), min(h * 1.08, big.height)
    x0 = min(max(cx - sw / 2, 0), big.width - sw)
    y0 = min(max(cy - sh / 2, 0), big.height - sh)
    box = (x0, y0, x0 + sw, y0 + sh)
    return big.resize((L.W, L.H), Image.BILINEAR, box=box)


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def render(out: Path, fade_off: bool, keep_frames: bool, deadline: float) -> dict:
    from stats_longform.longform_render import fade_filter
    work = out / "_work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    bgs, bg_src = _bg_list()
    flts, cut_mp4 = [], []
    for si, c in enumerate(CUTS):
        if time.time() > deadline:
            raise TimeoutError(f"20분 초과 — cut mp4 {len(cut_mp4)}개 저장")
        flt = fade_filter(False, False, DUR, si, NCUT, on=not fade_off)
        flts.append(flt)
        ov = NF.compose_frame(c["layout"], c["card"], c["chapter"])
        big = bgs[si % len(bgs)]
        for f in range(FR):
            k = f / (FR - 1)
            frame = _crop(big, k, si).convert("RGBA")
            if f < 3:
                t = (f + 1) / 3
                sl = Image.new("RGBA", ov.size, (0, 0, 0, 0))
                sl.paste(ov, (round(-48 * (1 - t)), 0))
                cur = Image.blend(Image.new("RGBA", ov.size, (0, 0, 0, 0)), sl, t)
            else:
                cur = ov
            frame.alpha_composite(cur)
            frame.convert("RGB").save(work / f"cut_{si:02d}_{f:03d}.png", compress_level=1)
        mp = work / f"cut_{si:02d}.mp4"
        r = _run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(work / f"cut_{si:02d}_%03d.png"),
                  "-vf", flt, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an", str(mp)])
        if r.returncode:
            raise RuntimeError("cut 인코딩 실패: " + "\n".join(r.stderr.strip().splitlines()[-3:]))
        cut_mp4.append(mp)
        if si in (0, 1):  # 프레임 샘플용 보관(중간 프레임)
            pass
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in cut_mp4), encoding="utf-8")
    name = "preview_319_layouts_30s" + ("_fadeoff" if fade_off else "") + ".mp4"
    dst = out / name
    r = _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
              "-c", "copy", "-movflags", "+faststart", str(dst)])
    if r.returncode:
        raise RuntimeError("concat 실패: " + "\n".join(r.stderr.strip().splitlines()[-3:]))
    return {"file": dst, "filters": flts, "bg": bg_src, "work": work}


def verify(mp4: Path, out: Path) -> dict:
    m: dict = {}
    pr = json.loads(_run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate",
                          "-show_entries", "format=duration", "-of", "json", str(mp4)]).stdout)
    v = [s for s in pr["streams"] if s["codec_type"] == "video"]
    m["duration"] = float(pr["format"]["duration"])
    m["size"] = [v[0]["width"], v[0]["height"]]
    m["fps"] = v[0]["r_frame_rate"]
    m["audio_streams"] = sum(1 for s in pr["streams"] if s["codec_type"] == "audio")
    m["probe_ok"] = abs(m["duration"] - 30.0) <= 0.1 and m["size"] == [1920, 1080] and m["fps"] == "25/1" and m["audio_streams"] == 0
    bd = _run(["ffmpeg", "-i", str(mp4), "-vf", "blackdetect=d=0.04:pix_th=0.10", "-an", "-f", "null", "-"]).stderr
    segs = [[float(a), float(b)] for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", bd)]
    m["blackdetect"] = segs
    m["blackdetect_ok"] = all(sg[1] <= 0.3 or sg[0] >= 29.7 for sg in segs)   # 컷 경계(3~27초)에 검정 0
    m["blackdetect_note"] = "끝 페이드는 마지막 프레임(29.96초)이 완전 검정이 아니라 구간으로 안 잡힐 수 있음"
    sc = _run(["ffmpeg", "-i", str(mp4), "-vf", "select='gt(scene,0.08)',metadata=print", "-an", "-f", "null", "-"]).stderr
    ts = [round(float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", sc)]
    m["scene_changes"] = ts
    m["scene_ok"] = all(any(abs(t - b) <= 0.2 for t in ts) for b in range(3, 30, 3))
    fd = out / "frames"
    shutil.rmtree(fd, ignore_errors=True)
    fd.mkdir(parents=True)
    for i in range(NCUT):
        _run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{i * 3 + 1.5}", "-i", str(mp4), "-frames:v", "1",
              str(fd / f"cut{i + 1:02d}_mid.png")])
    yavg = {}
    for t, nm in ((2.95, "boundary_2.95"), (3.05, "boundary_3.05")):
        _run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t}", "-i", str(mp4), "-frames:v", "1", str(fd / f"{nm}.png")])
        r = _run(["ffmpeg", "-i", str(fd / f"{nm}.png"), "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                  "-f", "null", "-"]).stderr
        mm = re.search(r"YAVG=([\d.]+)", r)
        yavg[nm] = float(mm.group(1)) if mm else None
    m["boundary_yavg"] = yavg
    m["boundary_ok"] = all(y is not None and y >= 60 for y in yavg.values())
    m["frames"] = len(list(fd.glob("*.png")))
    return m


def copy_drive(files: list[Path], frames: list[Path]) -> dict:
    try:
        if not DRIVE_DIR.parent.parent.exists():
            return {"status": "skipped", "reason": "G: 드라이브 없음"}
        (DRIVE_DIR / "frames").mkdir(parents=True, exist_ok=True)
        res = []
        for f, sub in [(x, "") for x in files] + [(x, "frames") for x in frames]:
            dst = DRIVE_DIR / sub / f.name
            shutil.copy2(f, dst)
            if dst.stat().st_size != f.stat().st_size:
                return {"status": "skipped", "reason": f"바이트 불일치 {f.name}"}
            res.append({"name": f"{sub}/{dst.name}".lstrip("/"), "bytes": dst.stat().st_size})
        return {"status": "copied", "dir": str(DRIVE_DIR), "files": res}
    except Exception as e:  # noqa: BLE001
        return {"status": "skipped", "reason": f"{type(e).__name__}: {e}"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="rendered/visual_325")
    ap.add_argument("--drive", action="store_true")
    ap.add_argument("--fade-off", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--keep-frames", action="store_true")
    a = ap.parse_args(argv)
    if os.environ.get("LAYOUTS_ON") != "1":
        print("LAYOUTS_ON=1 로 실행하세요")
        return 2
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    if a.plan:
        for i, c in enumerate(CUTS):
            print(i + 1, c["start"], c["layout"], c["chapter"]["news"]["headline"], "|", c["chapter"]["subtitle"])
        print("cuts", len(CUTS), "total", sum(c["dur"] for c in CUTS))
        return 0
    meta = {"LAYOUTS_ON_const": L.LAYOUTS_ON, "layouts_on()": L.layouts_on()}
    assert meta["LAYOUTS_ON_const"] is False and meta["layouts_on()"] is True
    t0 = time.time()
    try:
        r = render(out, a.fade_off, a.keep_frames, t0 + 1200)
    except Exception as e:  # noqa: BLE001
        meta["error"] = f"{type(e).__name__}: {e}"
        (out / "preview_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        print(meta["error"])
        return 1
    mp4 = r["file"]
    meta.update({"file": mp4.name, "bytes": mp4.stat().st_size, "filters": r["filters"], "bg": r["bg"],
                 "fade_off": a.fade_off, "render_sec": round(time.time() - t0)})
    meta.update(verify(mp4, out) if not a.fade_off else {})
    if a.fade_off:
        meta["blackdetect"] = [[float(x), float(y)] for x, y in re.findall(
            r"black_start:([\d.]+) black_end:([\d.]+)",
            _run(["ffmpeg", "-i", str(mp4), "-vf", "blackdetect=d=0.04:pix_th=0.10", "-an", "-f", "null", "-"]).stderr)]
    if not a.keep_frames:
        shutil.rmtree(r["work"], ignore_errors=True)
    if a.drive and not a.fade_off:
        fd = out / "frames"
        files = [mp4] + [p for p in (out / "preview_319_layouts_30s_fadeoff.mp4",) if p.exists()]
        pick = [fd / n for n in ("boundary_2.95.png", "boundary_3.05.png", "cut01_mid.png", "cut02_mid.png")]
        meta["drive"] = copy_drive(files, [p for p in pick if p.exists()])
    mf = out / ("preview_meta_fadeoff.json" if a.fade_off else "preview_meta.json")
    mf.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in meta.items() if k != "filters"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
