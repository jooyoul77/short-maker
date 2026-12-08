"""4호기(#128) 마무리 — Phase 95 품질 게이트(4프레임 + Whisper STT) → 통과 시에만 드라이브 업로드 → stats_04_report.json.

  python -m stats_longform.finalize_auto_tax [--no-upload]
쇼츠 mp4 가 없으면 쇼츠 게이트를 건너뛴다(shorts="skipped"). 유튜브 업로드는 youtube_uploader.py 로 따로 한다.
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
from stats_longform import episodes_auto_tax as ev  # noqa: E402

WORK = ROOT / "work" / "stats_04_solo_tax"
OUT = ROOT / "rendered"
LONG = "stats_longform_04_solo_yearend_tax"
SHORT = "stats_short_04_solo_yearend_tax"


def _shorts():
    """쇼츠 모듈은 shorts_02 전역을 바꾸므로 쇼츠가 있을 때만 불러온다."""
    from stats_longform import shorts_auto_tax
    return shorts_auto_tax


def to_drive(files: list[Path]) -> Path:
    """rendered/ 의 파일을 드라이브로만 복사 (.part 후 이름 바꾸기)."""
    lr.DRIVE_OUT.mkdir(parents=True, exist_ok=True)
    for p in files:
        tmp = lr.DRIVE_OUT / (p.name + ".part")
        shutil.copy2(p, tmp)
        tmp.replace(lr.DRIVE_OUT / p.name)
    return lr.DRIVE_OUT


def dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return round(float(r.stdout.strip()), 1)


def read_script_long() -> str:
    lr.EPISODE = "05"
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
    lr.EPISODE = "05"
    sa = _shorts()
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
        if lr.main(["--episode", "05", "--script", str(WORK / "script.json"), "--reuse", "--skip-images", "--no-upload"]) != 0:
            raise RuntimeError("롱폼 재렌더 실패")
        for n in (f"{LONG}.mp4", f"{LONG}.srt", f"{LONG}_cuts.json", f"{LONG}.script.txt", f"{LONG}_script.json"):
            shutil.copy2(WORK / n, OUT / n)
    return _re


def rerender_short():
    """게이트 재시도(#110): 문제 문장이 든 비트만 새 읽기로 다시 합성."""
    def _re(new_text: str, fixes: list[dict]) -> None:
        sa = _shorts()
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
    for p in sorted(WORK.glob(f"{LONG}*")):      # mp4·srt·컷·대본·썸네일 B/C·리포트까지 한 번에 (#123)
        if p.is_file() and "_preview_" not in p.name:
            shutil.copy2(p, OUT / p.name)
    lf, sf = OUT / f"{LONG}.mp4", OUT / f"{SHORT}.mp4"
    has_short = sf.exists()
    from ai_gateway.quality_gate import split_cuts
    from studio.pipeline import script_sidecar as _sc
    qc = {}
    long_text = read_script_long()
    qc["longform"] = run_upload_gate(lf, long_text, rerender_long(split_cuts(long_text)), expect="landscape", out_dir=WORK / "qc")
    if has_short:
        qc["short"] = run_upload_gate(sf, read_script_short(), rerender_short(), expect="portrait", out_dir=WORK / "qc")
    thumb = OUT / f"{LONG}_thumb.png"
    files = [lf, thumb, OUT / f"{LONG}.srt"]
    files += [OUT / f"{LONG}{x}" for x in ("_thumb_B.png", "_thumb_C.png", "_thumb_variants.json", "_cuts.json", "_report.json")]
    files += [_sc.txt_path(lf), _sc.json_path(lf)]
    if has_short and qc["short"]["ok"]:
        files += [sf, OUT / f"{SHORT}_meta.txt", OUT / f"{SHORT}.srt", _sc.txt_path(sf), _sc.json_path(sf)]
    files = [p for p in files if p.exists()]
    sc = json.loads((WORK / "script.json").read_text(encoding="utf-8"))
    rep = {
        "episode": "stats_04_solo_tax", "order": "#128", "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "base_date": ev.BASE_DATE,
        "files": {"longform": str(lf), "short": str(sf) if has_short else None, "thumb": str(thumb)},
        "duration_sec": {"longform": dur(lf), "short": dur(sf) if has_short else None},
        "shorts": "rendered" if has_short else "skipped",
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
        "youtube": "별도 업로드 (youtube_uploader.py → *_upload_report.json)",
        "notes": ["수치는 지시서 #128 확정값. 국세청 페이지에서 연금 한도·세율 구간만 확인(2025년 귀속 표기), 나머지는 확인 불가",
                  "고향사랑 10만 원 초과 구간 공제율은 언급 생략", "FLUX 정지컷 배경 + 데이터 카드"],
    }
    lf_ok = qc["longform"]["ok"]
    allok = all(v["ok"] for v in qc.values())
    rep["upload_state"] = "skipped_by_flag" if a.no_upload else ("uploaded" if allok else ("uploaded_longform_only" if lf_ok else "qc_failed_not_uploaded"))
    rp = WORK / "stats_04_report.json"
    if lf_ok and not a.no_upload:
        d = to_drive(files)
        rep["drive_dir"] = str(d)
        rep["drive_ids"] = {f.name: {"path": str(d / f.name), "bytes": (d / f.name).stat().st_size} for f in files}
    rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.copy2(rp, OUT / rp.name)
    if lf_ok and not a.no_upload:
        to_drive([OUT / rp.name])
    print(json.dumps({"upload_state": rep["upload_state"], "gate": rep["quality_gate"]}, ensure_ascii=False, indent=1))
    return 0 if allok else 2


if __name__ == "__main__":
    sys.exit(main())
