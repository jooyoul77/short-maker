"""3호기(#108) 마무리 — Phase 95 품질 게이트(4프레임 + Whisper STT) → 통과 시에만 드라이브 업로드 → stats_03_report.json.

  python -m stats_longform.finalize_auto_ev [--no-upload]
유튜브는 올리지 않는다(공개 금지·보고 후 메인 비서가 확인). 게이트 실패 시 업로드하지 않고 qc_failed 로 기록.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import os  # noqa: E402
_CUDA = ROOT / "tts_venv" / "Lib" / "site-packages" / "torch" / "lib"   # studio venv 에 cuBLAS 가 없어 CPU 폴백(9분 영상 10분+)되는 것 방지
if _CUDA.is_dir():
    os.add_dll_directory(str(_CUDA))
    os.environ["PATH"] = str(_CUDA) + os.pathsep + os.environ["PATH"]
from stats_longform import longform_render as lr  # noqa: E402
from stats_longform import episodes_auto_ev as ev  # noqa: E402
from stats_longform import shorts_auto_ev as sa  # noqa: E402

WORK = ROOT / "work" / "stats_03_auto_ev"
OUT = ROOT / "rendered"
LONG = "stats_longform_03_auto_ev"
SHORT = "stats_short_03_auto_ev"


def dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return round(float(r.stdout.strip()), 1)


def read_script_long() -> str:
    lr.EPISODE = "04"
    from studio.pipeline import script_sidecar as _sc     # #123: 렌더가 남긴 '실제 발화 대본'을 먼저 쓴다
    for mp4 in (OUT / f"{LONG}.mp4", WORK / f"{LONG}.mp4"):
        side = _sc.read(mp4)
        if side:
            return side
    s = json.loads((WORK / "script.json").read_text(encoding="utf-8"))
    sents = []
    for c in s["chapters"]:
        sents += [lr._speak(x) for x in lr.split_sentences(c["narration"])]
    return " ".join(sents)


def read_script_short() -> str:
    lr.EPISODE = "04"
    return " ".join(lr._speak(t) for t, _ in sa.s2.BEATS)


def drop_voice(vd: Path, stem: str) -> None:
    """해당 문장 wav(+속도별 캐시)만 지워 다음 렌더에서 그 문장만 다시 합성하게 한다."""
    for p in list(vd.glob(f"{stem}.*")) + list(vd.glob(f"{stem}_48k*")):
        p.unlink(missing_ok=True)


def rerender_long(original: list[str]):
    """게이트 재시도(#110): 문제 문장만 새 읽기로 합성하고 그 챕터만 다시 렌더."""
    def _re(new_text: str, fixes: list[dict]) -> None:
        s = json.loads((WORK / "script.json").read_text(encoding="utf-8"))
        where = [(c["id"], i) for c in s["chapters"] for i in range(len(lr.split_sentences(c["narration"])))]
        if len(where) != len(original):
            raise RuntimeError(f"문장 수 불일치 {len(where)} != {len(original)} — 부분 재합성 불가")
        for f in fixes:
            cid, i = where[f["index"]]
            lr.TTS_OVERRIDE[original[f["index"]]] = f["tts"]
            drop_voice(WORK / "voice", f"{cid}_{i:03d}")
            (WORK / "chapters" / f"{cid}.mp4").unlink(missing_ok=True)
        if lr.main(["--episode", "04", "--script", str(WORK / "script.json"), "--reuse", "--skip-images", "--no-upload"]) != 0:
            raise RuntimeError("롱폼 재렌더 실패")
        for n in (f"{LONG}.mp4", f"{LONG}.srt", f"{LONG}_cuts.json"):
            shutil.copy2(WORK / n, OUT / n)
    return _re


def rerender_short():
    """게이트 재시도(#110): 문제 문장이 든 비트만 새 읽기로 다시 합성."""
    def _re(new_text: str, fixes: list[dict]) -> None:
        beats = [lr._spoken(t) for t, _ in sa.s2.BEATS]
        for f in fixes:                     # 대본 문장 → 그 문장이 든 비트 (2차 재시도는 보정된 읽기에서 찾는다)
            i = next((i for i, b in enumerate(beats) if f["old"] in lr.TTS_OVERRIDE.get(b, b)), None)
            if i is None:
                raise RuntimeError(f"비트를 찾지 못함: {f['old']}")
            lr.TTS_OVERRIDE[beats[i]] = lr.TTS_OVERRIDE.get(beats[i], beats[i]).replace(f["old"], f["tts"])
            drop_voice(sa.s2.WORK / "voice", f"b{i:02d}")
        if sa.main(["--reuse"]) != 0:
            raise RuntimeError("쇼츠 재렌더 실패")
    return _re


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)
    from ai_gateway.quality_gate import run_upload_gate
    OUT.mkdir(exist_ok=True)
    for p in sorted(WORK.glob(f"{LONG}*")):      # mp4·srt·컷·대본·썸네일 B/C 까지 한 번에 (#123)
        if p.is_file():
            shutil.copy2(p, OUT / p.name)        # 롱폼은 렌더러가 게이트 전 업로드하지 않으므로 여기서 로컬 복사
    lf, sf = OUT / f"{LONG}.mp4", OUT / f"{SHORT}.mp4"
    qc = {}
    long_text, short_text = read_script_long(), read_script_short()
    from ai_gateway.quality_gate import split_cuts
    qc["longform"] = run_upload_gate(lf, long_text, rerender_long(split_cuts(long_text)), expect="landscape", out_dir=WORK / "qc")
    qc["short"] = run_upload_gate(sf, short_text, rerender_short(), expect="portrait", out_dir=WORK / "qc")
    thumb = OUT / f"{LONG}_thumb.png"
    from studio.pipeline import script_sidecar as _sc
    thumb_extra = [p for p in (OUT / f"{LONG}_thumb_B.png", OUT / f"{LONG}_thumb_C.png",
                               OUT / f"{LONG}_thumb_variants.json") if p.exists()]
    side = [p for p in (_sc.txt_path(lf), _sc.json_path(lf), _sc.txt_path(sf), _sc.json_path(sf)) if p.exists()]
    files = [lf, sf, thumb, OUT / f"{SHORT}_meta.txt", OUT / f"{SHORT}.srt"] + thumb_extra + side
    sc = json.loads((WORK / "script.json").read_text(encoding="utf-8"))
    rep = {
        "episode": "stats_03_auto_ev", "order": "#108", "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "base_date": ev.BASE_DATE,
        "files": {"longform": str(lf), "short": str(sf), "thumb": str(thumb)},
        "duration_sec": {"longform": dur(lf), "short": dur(sf)},
        "chapters": [{"id": c["id"], "title": c["title"], "news_tag": c["news"]["tag"], "headline": c["news"]["headline"], "chars": c["chars"]} for c in sc["chapters"]],
        "quality_gate": {k: {"status": v["status"], "frames_ok": v["frames"]["ok"], "frame_problems": v["frames"]["problems"],
                             "frame_sheet": v["frames"].get("sheet"), "stt_ok": v["stt"].get("ok"), "stt_ratio": v["stt"].get("ratio"),
                             "stt_number_miss_rate": v["stt"].get("number_miss_rate"), "rerendered": v["rerendered"],
                             "error_cuts": [c["cut"] for c in v.get("error_cuts", [])], "error_cuts_path": v.get("error_cuts_path"),
                             "min_cut_similarity": v["stt"].get("min_cut_similarity"),
                             "failed_cuts": [{k_: c[k_] for k_ in ("cut", "timestamp", "similarity", "number_match", "reasons")}
                                             for c in v.get("failed_cuts", [])]}
                         for k, v in qc.items()},
        "used_numbers_derived": ev.DERIVED, "excluded": ev.EXCLUDED, "disclaimer": ev.DISCLAIMER,
        "drive_ids": {}, "drive_dir": None,
        "youtube": "not_uploaded (공개 금지 — 보고 후 메인 비서가 최종 확인하거나 private 초안만)",
        "notes": ["지시서의 '아반떼 vs 모델Y 가격표 비교표'는 모델Y 가격이 확정 수치에 없어 아반떼·투싼 가격표로 대체(모델Y 는 소비자 인용으로만)",
                  "지시서 팩트는 사용자 제공값이며 원문 기사·보고서와 별도 대조하지 않음(출처 표기만 유지)",
                  "FLUX 정지컷 배경 + 데이터 카드 (실제 공장·전시장 사진·뉴스 캡처 미사용)"],
    }
    allok = all(v["ok"] for v in qc.values())
    rep["upload_state"] = "skipped_by_flag" if a.no_upload else ("uploaded" if allok else "qc_failed_not_uploaded")
    rp = WORK / "stats_03_report.json"
    rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if allok and not a.no_upload:
        pub = lr.publish(files + [rp], upload=True)
        rep["publish"] = pub
        d = Path(pub.get("uploaded_to", ""))
        rep["drive_dir"] = str(d)
        # 드라이브 파일 ID (G: 동기화 → 폴더 메타 조회는 Drive 커넥터로 별도 확인; 로컬은 경로·크기 기록)
        rep["drive_ids"] = {f.name: {"path": str(d / f.name), "bytes": (d / f.name).stat().st_size if (d / f.name).exists() else None} for f in files}
    OUT.mkdir(exist_ok=True)
    rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "stats_03_report.json").write_text(rp.read_text(encoding="utf-8"), encoding="utf-8")
    if allok and not a.no_upload:
        lr.publish([OUT / "stats_03_report.json"], upload=True)
    print(json.dumps({"upload_state": rep["upload_state"], "gate": rep["quality_gate"]}, ensure_ascii=False, indent=1))
    return 0 if allok else 2


if __name__ == "__main__":
    sys.exit(main())
