"""Cozy Block Lofi 10시간 본편 + 유입 쇼츠 자동 공개 업로드 (작업 지시서 #112).

  python -m cozy_lofi.auto_upload [--long x_10h.mp4] [--short y.mp4 | --no-short] [--meta-key k] [--report name]

순서: 본편(영문 메타·4프레임 검수) → 본편 URL 을 쇼츠 설명·고정댓글에 넣고 쇼츠 업로드 → 종합 리포트
(rendered/cozy_ep06_upload_report.json + 드라이브 shorts-queue/rendered/). 본편이 실패하면 쇼츠는 올리지 않는다.
`ai_motion_attic.py full` 끝에 자동 호출 (--no-upload 로 끔). 이미 올린 파일은 업로더가 다시 올리지 않는다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

import youtube_uploader as yu  # noqa: E402

CHANNEL = "Cozy Block Lofi"
DEFAULT_LONG = HERE / "output" / "ep06_stargaze_attic_10h.mp4"
DEFAULT_SHORT = HERE / "output" / "cozy_ep06_short_vertical.mp4"
REPORT_KEY = "cozy_ep06"          # → cozy_ep06_upload_report.json
MIN_LONG_SEC = 35990.0
BLOCK_SHOT = "cozy_ep06_upload_block.png"


def probe(video: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,size:stream=codec_type,codec_name,width,height,duration", "-of", "json",
                        str(video)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def long_ok(info: dict) -> str | None:
    """문제가 있으면 이유, 정상이면 None."""
    kinds = {s.get("codec_type") for s in info.get("streams", [])}
    if not {"video", "audio"} <= kinds:
        return f"영상/오디오 스트림 부족: {sorted(k for k in kinds if k)}"
    dur = float(info.get("format", {}).get("duration") or 0)
    if dur < MIN_LONG_SEC:
        return f"길이 부족: {dur:.0f}초 (10시간 필요)"
    return None


def upload_one(video: Path, meta: Path, landscape: bool) -> dict:
    cmd = [sys.executable, str(ROOT / "youtube_uploader.py"), "--channel", CHANNEL,
           "--video", str(video), "--meta", str(meta), "--instrumental"]
    if landscape:
        cmd.append("--qc-landscape")
    rc = subprocess.call(cmd, cwd=str(ROOT))
    rp = yu.report_path(yu.episode_of(video))
    rep = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    shot = rep.get("block_shot")
    if rc and shot and Path(shot).is_file():          # #113: 막힌 화면은 고정 이름으로도 남긴다
        yu.REPORT_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(shot, yu.REPORT_DIR / BLOCK_SHOT)
    return {**rep, "exit_code": rc}


def qc_summary(rep: dict) -> dict | None:
    fa = (rep.get("qc") or {}).get("frames")
    if not fa:
        return None
    return {"ok": fa.get("ok"), "resolution": f"{fa.get('width')}x{fa.get('height')}", "duration_sec": fa.get("duration"),
            "frames": [{"at": f["at"], "problems": f["problems"]} for f in fa.get("frames", [])],
            "problems": fa.get("problems"), "sheet": fa.get("sheet")}


def entry(video: Path, rep: dict) -> dict:
    return {"video": str(video), "url": rep.get("url"), "status": rep.get("status"), "exit_code": rep.get("exit_code"),
            "pinned_comment": rep.get("pinned_comment"), "error": rep.get("error"), "qc_4frames": qc_summary(rep),
            **{k: rep[k] for k in ("block_text", "block_shot", "verify_page", "popup_attempts") if rep.get(k)}}


def run(long_video: Path = DEFAULT_LONG, short_video: Path | None = DEFAULT_SHORT,
        meta_key: str = "stargaze_10h", report_key: str = REPORT_KEY) -> int:
    from cozy_lofi.metadata_en import build_meta

    if report_key == yu.episode_of(long_video):      # 업로더의 영상별 리포트(중복 업로드 방지용)를 덮어쓰지 않는다
        report_key += "_summary"
    out: dict = {"work_order": "#115" if meta_key == "stargaze_10h" else "#130", "channel": CHANNEL, "ok": False, "long": None, "short": None}

    def finish(code: int) -> int:
        out["ok"] = code == 0
        yu.write_report(report_key, out)
        return code

    if not long_video.is_file():
        out["error"] = f"본편 없음: {long_video}"
        return finish(1)
    info = probe(long_video)
    out["long_ffprobe"] = info
    why = long_ok(info)
    if why:
        out["error"] = why
        return finish(1)

    meta = long_video.with_name(long_video.stem + "_meta.txt")
    meta.write_text(build_meta(meta_key), encoding="utf-8")
    rep = upload_one(long_video, meta, landscape=True)
    out["long"] = entry(long_video, rep)
    if not rep.get("url"):
        if short_video is not None:
            out["short"] = {"video": str(short_video), "url": None, "status": "held", "error": "본편 링크가 없어 업로드 보류"}
        return finish(rep.get("exit_code") or 1)
    full_url = yu.watch_url(yu.video_id_of(rep["url"]))
    out["long"]["url"] = full_url

    if short_video is None:
        return finish(0 if out["long"]["pinned_comment"] else 1)
    from cozy_lofi import short_ep
    if not short_video.is_file():
        if meta_key != "stargaze_10h":       # 기본 렌더는 ep06 화면이라 다른 에피소드에는 쓰지 않는다
            out["short"] = {"video": str(short_video), "url": None, "status": "held", "error": "쇼츠 파일 없음"}
            return finish(1)
        short_ep.build_short(out=short_video)
    smeta = short_video.with_name(short_video.stem + "_meta.txt")
    smeta.write_text(short_ep.build_short_meta(full_url, meta_key), encoding="utf-8")
    srep = upload_one(short_video, smeta, landscape=False)
    out["short"] = entry(short_video, srep)
    done = all(out[k]["url"] and out[k]["pinned_comment"] for k in ("long", "short"))
    return finish(0 if done else 1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--long", type=Path, default=DEFAULT_LONG)
    ap.add_argument("--short", type=Path, default=DEFAULT_SHORT)
    ap.add_argument("--no-short", action="store_true")
    ap.add_argument("--meta-key", default="stargaze_10h", help="metadata_en 템플릿 키")
    ap.add_argument("--report", default=REPORT_KEY, help="종합 리포트 이름 → <이름>_upload_report.json")
    a = ap.parse_args()
    return run(a.long.resolve(), None if a.no_short else a.short.resolve(), a.meta_key, a.report)


if __name__ == "__main__":
    sys.exit(main())
