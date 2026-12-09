"""5호기(#159) 마무리 — 품질 게이트(4프레임 + STT) → 롱폼 공개 업로드 → 롱폼 URL 을 넣은 쇼츠 메타 → 쇼츠 업로드 → 리포트.

  python -m stats_longform.finalize_auto_fomc [--no-upload]
순서: ① WORK 산출물 → rendered/ ② 롱폼 게이트 ③ 쇼츠 게이트 ④ 롱폼 메타 ⑤ 롱폼 업로드(PASS 일 때만)
      ⑥ 쇼츠 메타({LONGFORM_URL} 치환) + 쇼츠 업로드(롱폼이 공개된 경우에만) ⑦ 결과 JSON + Drive 복사
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import os  # noqa: E402
_CUDA = ROOT / "tts_venv" / "Lib" / "site-packages" / "torch" / "lib"   # studio venv 에 cuBLAS 가 없어 CPU 폴백되는 것 방지
if _CUDA.is_dir():
    os.add_dll_directory(str(_CUDA))
    os.environ["PATH"] = str(_CUDA) + os.pathsep + os.environ["PATH"]
from stats_longform import longform_render as lr  # noqa: E402
from stats_longform import episodes_auto_fomc as ev  # noqa: E402

WORK = ROOT / "work" / "stats_05_fomc"
OUT = ROOT / "rendered"
LONG = "stats_longform_05_fomc"
SHORT = "stats_short_05_fomc"
CHANNEL = "숫자로 읽는 세상"

LONG_META = """[제목]
미국 금리 4.00~4.25% 인상, 진짜 변수는 2027년 4.6% 점도표 (2026.12.10 FOMC 결과)

[설명]
2026년 12월 FOMC 결과를 숫자로 정리했습니다.

· 기준금리 4.00~4.25%로 0.25%p 인상, 위원 12명 만장일치(12 대 0)
· 2027년 말 금리 전망 중간값 4.6% (9월 4.1% → 0.5%p 상향), 0.25%p씩 두 차례 추가 인상 시사
· 점도표 18명 중 17명이 내년 두 차례 이상 인상 전망 (9명 2회·8명 3회·1명 2회 인하)
· 2028년 말 4.1%, 장기 중립금리 3.4%
· 워시 의장 "인플레이션이 지나치게 높다", PCE 항목 52%가 연 3% 초과 상승
· 마감: S&P 500 7,258.07(+0.01%)·나스닥 24,063.38(+0.16%)·다우 50,735.17(-0.01%), 10년물 4.939%(-6.88bp)
· 다음 관전 포인트: 12월 10일 22시 30분 미국 11월 CPI

차트 대응은 급락 첫 음봉에 바로 잡지 않고 RSI(14) 30 이하 + 볼린저밴드 하단 재진입 확인 후 분할,
반등 시 20일선 유지 확인입니다.

출처: 연준 FOMC 성명서·경제전망요약(2026-12-09), 연합뉴스·CNBC·Reuters(2026-12-10)
기준 시점: 2026-12-10

※ 투자 권유가 아닌 공개 자료 정리입니다. 투자 판단과 책임은 본인에게 있습니다.

[고정댓글]
출처: 연준 FOMC 성명서·경제전망요약(2026-12-09), 연합뉴스·CNBC·Reuters(2026-12-10)
기준 시점: 2026-12-10
· 기준금리 4.00~4.25% (+0.25%p, 표결 12 대 0)
· 2027년 말 전망 중간값 4.6% (9월 4.1%), 2028년 말 4.1%, 장기 중립금리 3.4%
※ 투자 권유가 아닌 정보 정리이며, 투자 판단과 책임은 본인에게 있습니다.

[해시태그]
#FOMC #미국금리 #점도표 #연준 #숫자로읽는세상
"""

SHORT_META = """[제목]
FOMC 결과 요약 | 금리 4.00~4.25%·2027년 4.6% 점도표 (2026.12.10)

[설명]
12월 FOMC 결과, 숫자로 정리했습니다.
· 기준금리 4.00~4.25% (+0.25%p, 만장일치 12 대 0)
· 2027년 말 전망 4.6% (9월 4.1% → 0.5%p 상향), 두 차례 추가 인상 시사
· 점도표 18명 중 17명 인상 전망 (9명 2회·8명 3회·1명 인하)
· 마감: S&P 500 +0.01%·나스닥 +0.16%·다우 -0.01%, 10년물 4.939%
· 다음: 12월 10일 22시 30분 미 11월 CPI

풀영상(5호기)에서 차트 대응 원칙까지 정리했습니다: {LONGFORM_URL}

출처: 연준 FOMC·경제전망요약(2026-12-09), 연합뉴스·CNBC·Reuters(2026-12-10) · 기준 2026-12-10
※ 투자 권유가 아닌 정보 정리입니다.

[고정댓글]
풀영상: {LONGFORM_URL}
출처: 연준 FOMC 성명서·경제전망요약(2026-12-09), 연합뉴스·CNBC·Reuters(2026-12-10) · 기준 2026-12-10
※ 투자 권유가 아닌 정보 정리입니다.

[해시태그]
#FOMC #미국금리 #점도표 #shorts #숫자로읽는세상
"""


def to_drive(files: list[Path]) -> dict:
    """rendered/ 의 파일을 드라이브로 복사 (.part 후 이름 바꾸기). 실패해도 예외를 올리지 않고 기록만 한다."""
    res = {}
    try:
        lr.DRIVE_OUT.mkdir(parents=True, exist_ok=True)
    except Exception as e:  # noqa: BLE001
        return {"_error": str(e)[:200]}
    for p in files:
        try:
            tmp = lr.DRIVE_OUT / (p.name + ".part")
            shutil.copy2(p, tmp)
            tmp.replace(lr.DRIVE_OUT / p.name)
            res[p.name] = (lr.DRIVE_OUT / p.name).stat().st_size
        except Exception as e:  # noqa: BLE001
            res[p.name] = f"실패: {str(e)[:120]}"
    return res


def dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True)
    return round(float(r.stdout.strip()), 1)


def read_script_long() -> str:
    lr.EPISODE = "06"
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
    lr.EPISODE = "06"
    sa = _shorts()
    return " ".join(lr._speak(t) for t, _ in sa.s2.BEATS)


def _shorts():
    """쇼츠 모듈은 shorts_02 전역을 바꾸므로 쇼츠가 있을 때만 불러온다."""
    from stats_longform import shorts_auto_fomc
    return shorts_auto_fomc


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
    lr.EPISODE = "06"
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
    lr.EPISODE = "06"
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
        sents = [(c["id"], i, lr._speak(x)) for c in s["chapters"] for i, x in enumerate(lr.split_sentences(c["narration"]))]
        where, k = [], 0                 # 게이트 컷은 줄바꿈을 공백으로 이은 대본 기준 → 여러 문장이 한 컷일 수 있다(맨 앞 문장에 매핑)
        for cut in original:
            first, acc = k, ""
            while k < len(sents) and len(acc) < len(cut):
                acc = (acc + " " + sents[k][2]).strip()
                k += 1
            if acc.replace(" ", "") != cut.replace(" ", "") or k == first:
                raise RuntimeError(f"컷↔문장 정렬 실패: {cut[:30]}")
            where.append((sents[first][0], sents[first][1], k - first))
        if k != len(sents):
            raise RuntimeError(f"문장 수 불일치 {len(sents)} 중 {k} — 부분 재합성 불가")
        for f in fixes:
            cid, i, n = where[f["index"]]
            if n != 1:
                raise RuntimeError(f"여러 문장이 한 컷인 곳은 부분 재합성 불가: {original[f['index']][:30]}")
            lr.TTS_OVERRIDE[original[f["index"]]] = f["tts"]
            drop_voice(WORK / "voice", f"{cid}_{i:03d}")
            (WORK / "chapters" / f"{cid}.mp4").unlink(missing_ok=True)
        if lr.main(["--episode", "06", "--script", str(WORK / "script.json"), "--reuse", "--skip-images", "--no-upload"]) != 0:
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


def gate_summary(v: dict) -> dict:
    stt = v.get("stt", {})
    return {"status": v["status"], "stt_ratio": stt.get("ratio"), "number_miss_rate": stt.get("number_miss_rate"),
            "failed_cuts": [{k_: c.get(k_) for k_ in ("cut", "timestamp", "similarity", "number_match", "reasons", "heard")}
                            for c in v.get("failed_cuts", [])],
            "cohere_rescue": stt.get("cohere_rescue"), "cohere_2b_rescued": stt.get("cohere_2b_rescued", v.get("cohere_2b_rescued")),
            "frames_ok": v["frames"]["ok"], "frame_problems": v["frames"]["problems"], "rerendered": v.get("rerendered"),
            "error_cuts_path": v.get("error_cuts_path")}


def upload(video: Path, meta: Path, script: Path, landscape: bool) -> dict:
    """youtube_uploader.py 를 부르고 rendered/{이름}_upload_report.json 을 읽는다."""
    cmd = [sys.executable, str(ROOT / "youtube_uploader.py"), "--video", str(video), "--meta", str(meta), "--script", str(script), "--channel", CHANNEL]
    if landscape:
        cmd.append("--qc-landscape")
    r = subprocess.run(cmd, cwd=str(ROOT))
    rp = OUT / f"{video.stem}_upload_report.json"
    d = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else {}
    return {"url": d.get("url"), "status": d.get("status"), "pinned": d.get("pinned_comment"), "exit": r.returncode, "error": d.get("error")}


def oembed(url: str | None) -> dict:
    if not url:
        return {"http": None}
    try:
        q = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe="")
        with urllib.request.urlopen(q, timeout=20) as r:
            return {"http": r.status, "title": json.loads(r.read().decode("utf-8")).get("title")}
    except urllib.error.HTTPError as e:
        return {"http": e.code}
    except Exception as e:  # noqa: BLE001
        return {"http": None, "error": str(e)[:120]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.time()
    from ai_gateway.quality_gate import run_upload_gate, split_cuts
    from studio.pipeline import script_sidecar as _sc
    OUT.mkdir(exist_ok=True)
    for p in sorted(WORK.glob(f"{LONG}*")):      # ① mp4·srt·컷·대본·썸네일 B/C·리포트까지 (#123)
        if p.is_file() and "_preview_" not in p.name:
            shutil.copy2(p, OUT / p.name)
    lf, sf = OUT / f"{LONG}.mp4", OUT / f"{SHORT}.mp4"
    has_short = sf.exists()
    long_text = read_script_long()
    qc = {"longform": run_upload_gate(lf, long_text, rerender_long(split_cuts(long_text)), expect="landscape", out_dir=WORK / "qc")}   # ②
    if has_short:                                                                                                                      # ③
        qc["short"] = run_upload_gate(sf, read_script_short(), rerender_short(), expect="portrait", out_dir=WORK / "qc")
    lf_ok = qc["longform"]["ok"]
    sf_ok = has_short and qc["short"]["ok"]
    (OUT / f"{LONG}_meta.txt").write_text(LONG_META, encoding="utf-8")                                                                  # ④
    yt = {"longform": {"url": None, "status": "not_uploaded", "pinned": None}, "short": {"url": None, "status": "not_uploaded", "pinned": None}}
    oe = {}
    if lf_ok and not a.no_upload:                                                                                                       # ⑤
        yt["longform"] = upload(lf, OUT / f"{LONG}_meta.txt", _sc.txt_path(lf), True)
        oe["longform"] = oembed(yt["longform"]["url"])
    long_url = yt["longform"].get("url")
    long_public = bool(long_url) and oe.get("longform", {}).get("http") == 200
    if sf_ok and not a.no_upload and long_public:                                                                                       # ⑥
        sm = OUT / f"{SHORT}_meta.txt"
        sm.write_text(SHORT_META.replace("{LONGFORM_URL}", long_url), encoding="utf-8")
        yt["short"] = upload(sf, sm, _sc.txt_path(sf), False)
        oe["short"] = oembed(yt["short"]["url"])
    elif sf_ok and not a.no_upload:
        yt["short"]["status"] = "held_longform_not_public"
    for k in ("longform", "short"):
        if k in oe:
            yt[k]["oembed"] = oe[k]
    files = [lf, OUT / f"{LONG}_thumb.png", OUT / f"{LONG}.srt", OUT / f"{LONG}_meta.txt"]
    files += [OUT / f"{LONG}{x}" for x in ("_thumb_B.png", "_thumb_C.png", "_thumb_variants.json", "_cuts.json", "_report.json")]
    files += [_sc.txt_path(lf), _sc.json_path(lf)]
    if sf_ok:
        files += [sf, OUT / f"{SHORT}_meta.txt", OUT / f"{SHORT}.srt", _sc.txt_path(sf), _sc.json_path(sf)]
    files = [p for p in files if p.exists()]
    drive = to_drive(files) if (lf_ok and not a.no_upload) else {}
    rep = {
        "episode": LONG, "order": "#159", "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "base_date": ev.BASE_DATE,
        "duration_sec": {"longform": dur(lf), "short": dur(sf) if has_short else None},
        "gate": {("longform" if k == "longform" else "short"): gate_summary(v) for k, v in qc.items()},
        "youtube": yt,
        "drive": [{"name": k, "bytes": v} for k, v in drive.items()],
        "elapsed_sec": round(time.time() - t0),
    }
    rp = OUT / f"{LONG}_final_report.json"
    rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    to_drive([rp]) if (lf_ok and not a.no_upload) else None
    print(json.dumps({"gate": rep["gate"], "youtube": yt}, ensure_ascii=False, indent=1))
    return 0 if (lf_ok and (sf_ok or not has_short)) else 2


if __name__ == "__main__":
    sys.exit(main())
