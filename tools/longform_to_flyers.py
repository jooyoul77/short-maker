"""롱폼 mp4 + 챕터/대본 JSON -> 30~55초 9:16 전단지 쇼츠 후보 5~8편.

챕터 JSON: [{"start":초,"end":초,"title":"후킹 제목"}, ...]  (또는 {"chapters":[...]})
사용: python tools/longform_to_flyers.py 롱폼.mp4 챕터.json [-o 출력폴더] [--dry-run]
          python tools/longform_to_flyers.py --selftest
발행하지 않는다(후보 생성만).
"""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path

MIN_SEC, MAX_SEC, MIN_N, MAX_N = 30.0, 55.0, 5, 8
BANNER = "전체 영상은 관련 동영상"
FONT = "C\\:/Windows/Fonts/malgunbd.ttf"


def plan_clips(chapters: list[dict], total: float | None = None) -> list[dict]:
    """챕터를 30~55초로 맞춰 후보 선정(최대 8편). 긴 챕터는 55초로 자르고, 짧은 건 뒤로 늘린다."""
    out = []
    for c in chapters:
        s, e = float(c["start"]), float(c["end"])
        if total:
            e = min(e, total)
        d = e - s
        if d < MIN_SEC:
            e = s + MIN_SEC
            if total and e > total:
                s, e = max(0.0, total - MIN_SEC), total
            if e - s < MIN_SEC:
                continue
        elif d > MAX_SEC:
            e = s + MAX_SEC
        out.append({"start": round(s, 2), "end": round(e, 2),
                    "title": str(c.get("title") or c.get("text") or "")[:30]})
    return out[:MAX_N]


def _esc(t: str) -> str:
    return t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


def ffmpeg_cmd(src: str, clip: dict, dst: str) -> list[str]:
    vf = (
        "scale=-2:1920,crop=1080:1920,"
        f"drawbox=x=0:y=0:w=iw:h=260:color=black@0.6:t=fill,"
        f"drawtext=fontfile='{FONT}':text='{_esc(clip['title'])}':fontcolor=white:fontsize=64:x=(w-text_w)/2:y=100,"
        f"drawbox=x=0:y=ih-200:w=iw:h=200:color=black@0.6:t=fill,"
        f"drawtext=fontfile='{FONT}':text='{_esc(BANNER)}':fontcolor=yellow:fontsize=52:x=(w-text_w)/2:y=h-120"
    )
    return ["ffmpeg", "-y", "-ss", str(clip["start"]), "-to", str(clip["end"]), "-i", src,
            "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", dst]


def load_chapters(p: str) -> list[dict]:
    d = json.load(open(p, encoding="utf-8"))
    return d["chapters"] if isinstance(d, dict) else d


def run(src, chap, outdir, dry) -> list[dict]:
    clips = plan_clips(load_chapters(chap))
    if len(clips) < MIN_N:
        print(f"경고: 후보 {len(clips)}편 (<{MIN_N}) — 챕터를 더 주세요", file=sys.stderr)
    out = Path(outdir)
    for i, c in enumerate(clips, 1):
        dst = str(out / f"flyer_{i:02d}.mp4")
        c["dst"], c["cmd"] = dst, ffmpeg_cmd(src, c, dst)
        print(f"[{i}] {c['start']}-{c['end']}s ({c['end']-c['start']:.0f}s) {c['title']}")
        if not dry:
            out.mkdir(parents=True, exist_ok=True)
            subprocess.run(c["cmd"], check=True)
    return clips


def selftest() -> int:
    ch = [{"start": i * 100, "end": i * 100 + d, "title": f"t{i}"}
          for i, d in enumerate([20, 40, 90, 55, 31, 60, 35, 45, 50])]
    cl = plan_clips(ch)
    assert MIN_N <= len(cl) <= MAX_N, len(cl)
    assert all(MIN_SEC <= c["end"] - c["start"] <= MAX_SEC for c in cl)
    cmd = ffmpeg_cmd("a.mp4", cl[0], "o.mp4")
    assert BANNER in " ".join(cmd) and "1080:1920" in " ".join(cmd)
    print("selftest OK", len(cl))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?")
    ap.add_argument("chapters", nargs="?")
    ap.add_argument("-o", "--out", default="flyers_out")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not (a.src and a.chapters):
        ap.error("src, chapters 필요")
    run(a.src, a.chapters, a.out, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
