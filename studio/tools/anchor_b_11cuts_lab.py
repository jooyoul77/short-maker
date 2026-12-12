"""#237 앵커 B안 강조 11컷 전체 샘플 랩 — 잠금·운영 코드 수정 없음(읽기+생성만).

--selftest / --synth / --assemble / --report / --publish / --all(synth→assemble→report)
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.tools import anchor_voice as av, anchor_emphasis as ae, anchor_v2_lock_lab as v2  # noqa: E402
from studio.tools import voice_design_lab as vd, anchor_power_lab as pl  # noqa: E402

S2_USED = True
try:
    from stats_longform import shorts_02 as s2  # noqa: E402
except Exception:  # noqa: BLE001
    S2_USED = False
    s2 = None

WORK = ROOT / "work" / "anchor_b_11cuts"
NAME = "anchor_v2_11cuts_b_emphasis"
CONTROL = "anchor_v2_11cuts_control_plain"
REPORT = ROOT / "docs" / "reviews" / "anchor_b_11cuts_report.md"
RESULT = WORK / "result.json"
DRIVE_SUB = ("rendered", "voice_design_v2_locked", "anchor_b_11cuts")
EMPHASIS = ["기준금리가", "이미", "인상", "결과가", "반영된", "점도표입니다", "올라가면", "워시", "빅스텝입니다", "물가가", "내일"]
GROUPS = ["금리", "금리", "금리", "금리", "변수1", "변수1", "변수1", "변수1", "변수2", "변수2", "안내"]
CER_MAX = 0.18


def log(m):
    print(m, flush=True)


def _beats():
    return [(c["spoken"], (g,)) for c, g in zip(v2.CUTS, GROUPS)]


def _gaps_for(beats, pauses):
    if s2 is not None:
        return s2.gaps_for(beats, pauses)
    p = pauses or {}
    ps = p.get("sentence") or p.get("base", 0.35)
    pt = p.get("topic") or ps
    return [pt if i + 1 < len(beats) and beats[i + 1][1][0] != beats[i][1][0] else ps for i in range(len(beats))]


def _norm_emph():
    beats = _beats()
    if s2 is not None:
        return s2.set_emphasis(EMPHASIS, beats) or [None] * len(beats)
    return [w if w in b[0] else None for w, b in zip(EMPHASIS, beats)]


def items():
    em = _norm_emph()
    return [{"text": c["spoken"], "out": str(WORK / "cuts" / f"anchor_b_{c['id']}.wav"), "emphasis_word": w}
            for c, w in zip(v2.CUTS, em)]


def _clean(out: str):
    p = Path(out)
    for q in (p, p.with_name(p.stem + ".raw.wav"), p.with_name(p.stem + ".emph.sha")):
        q.unlink(missing_ok=True)


def _gate(cut, wav):
    t = vd.transcribe(wav)
    heard = t.get("text", "") if t.get("ok") else ""
    j = vd.judge(cut, heard)
    f0 = None
    try:
        f0 = pl.f0_median(pl.read_wav(wav))
    except Exception:  # noqa: BLE001
        pass
    return heard, j, f0


def synth() -> dict:
    (WORK / "cuts").mkdir(parents=True, exist_ok=True)
    if not av.available() or av.locked() is None:
        res = {"ok": False, "error": "anchor_v2 사용 불가(available False 또는 locked None) — 합성하지 않음"}
        RESULT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        log(res["error"])
        return res
    its = items()
    import time
    t0 = time.time()
    r = av.batch(its, log=log)
    if r.get("engine") != "qwen3_tts_clone":
        res = {"ok": False, "error": f"engine={r.get('engine')} {str(r.get('error'))[:200]}"}
        RESULT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        log(res["error"])
        return res
    emph = {Path(e["out"]).name: e for e in (r.get("emphasis") or []) if isinstance(e, dict)}
    cuts = []
    for c, it in zip(v2.CUTS, its):
        heard, j, f0 = _gate(c, it["out"])
        cuts.append({"id": c["id"], "label": c["label"], "orig": c["orig"], "spoken": c["spoken"],
                     "emphasis_word": it["emphasis_word"], "out": it["out"], "heard": heard, "gate": j,
                     "f0_median": f0})
        e = emph.get(Path(it["out"]).name) or {}
        cuts[-1].update(applied=bool(e.get("applied")), why=e.get("why") if not e.get("applied") else None,
                        measure=e.get("measure") or {})
    bad = [i for i, c in enumerate(cuts) if not c["gate"]["pass"]][:2]
    for i in bad:                                   # 실패 컷만 1회 재합성(최대 2컷)
        log(f"재합성 {cuts[i]['id']} (CER={cuts[i]['gate']['cer']})")
        it = its[i]
        _clean(it["out"])
        rr = av.batch([it], log=log)
        if rr.get("engine") != "qwen3_tts_clone":
            continue
        e = next((x for x in (rr.get("emphasis") or []) if isinstance(x, dict)), {})
        heard, j, f0 = _gate(v2.CUTS[i], it["out"])
        cuts[i].update(heard=heard, gate=j, f0_median=f0, applied=bool(e.get("applied")),
                       why=e.get("why") if not e.get("applied") else None, measure=e.get("measure") or {},
                       resynth=True)
    cers = [c["gate"]["cer"] for c in cuts if c["gate"]["cer"] is not None]
    summary = {"applied": sum(1 for c in cuts if c["applied"]),
               "skipped": sum(1 for c in cuts if c["emphasis_word"] and not c["applied"]),
               "cer_mean": round(sum(cers) / len(cers), 4) if cers else None,
               "number_missing_cuts": [c["id"] for c in cuts if c["gate"]["number_violations"] or c["gate"]["strict_number_missing"]],
               "failed": [c["id"] for c in cuts if not c["gate"]["pass"]]}
    res = {"ok": True, "cuts": cuts, "synth": {"engine": r["engine"], "seconds": round(time.time() - t0, 1)},
           "summary": summary, "s2_used": S2_USED}
    RESULT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"synth 완료 {summary}")
    return res


def _sil(path, sec):
    v2._ff(["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{sec:.3f}", "-c:a", "pcm_s16le", str(path)])


def build(wavs, gaps, base, out_wav, out_mp3, tmp) -> dict:
    """wavs 를 트림→(base·gap 무음)→concat→loudnorm 선형→mp3."""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    parts, cut_sec = [], 0.0
    _sil(tmp / "gap_base.wav", base)
    parts.append(tmp / "gap_base.wav")
    for i, w in enumerate(wavs):
        t = tmp / f"t{i:02d}.wav"
        v2._ff(["-i", str(w), "-af", v2.TRIM_FILTER, "-ac", "1", "-ar", "24000", "-sample_fmt", "s16", str(t)])
        cut_sec += float(vd.probe(t).get("seconds") or 0)
        parts.append(t)
        if i < len(wavs) - 1:
            g = tmp / f"g{i:02d}.wav"
            _sil(g, gaps[i])
            parts.append(g)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    v2._ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "pcm_s16le", str(out_wav)])
    m = v2._loudnorm_measure(out_wav)
    ln = (f"loudnorm=I={v2.LUFS_TARGET}:TP={v2.PEAK_TP}:LRA=11:measured_I={m.get('I')}:measured_TP={m.get('TP')}:"
          f"measured_LRA={m.get('LRA')}:measured_thresh={m.get('thresh')}:offset={m.get('offset')}:linear=true")
    v2._ff(["-i", str(out_wav), "-af", ln, "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)])
    pr = vd.probe(out_mp3)
    gap_sum = round(base + sum(gaps[:len(wavs) - 1]), 3)
    return {"total_sec": pr.get("seconds"), "cuts_sec": round(cut_sec, 3), "gap_sec": gap_sum,
            "lufs": pr.get("lufs"), "peak_dbfs": pr.get("peak_dbfs"), "sample_rate": pr.get("sample_rate"),
            "channels": pr.get("channels"), "silence": v2.silence_stats(out_mp3), "measured_in": m}


def assemble() -> dict:
    res = json.loads(RESULT.read_text(encoding="utf-8"))
    if not res.get("ok"):
        raise SystemExit("result.json 합성 실패 상태 — assemble 중단")
    pauses = ae.lock_values()["pauses"]
    gaps = _gaps_for(_beats(), pauses)
    base = pauses.get("base", 0.35)
    finals = [c["out"] for c in res["cuts"]]
    raws, notes = [], []
    for c in res["cuts"]:
        p = Path(c["out"])
        raw = p.with_name(p.stem + ".raw.wav")
        if raw.is_file():
            raws.append(str(raw))
        else:
            raws.append(str(p))
            notes.append(f"{c['id']}: raw 없음 → 최종 wav 로 대체")
    a = build(finals, gaps, base, WORK / f"{NAME}.wav", WORK / f"{NAME}.mp3", WORK / "tmp_b")
    b = build(raws, gaps, base, WORK / f"{CONTROL}.wav", WORK / f"{CONTROL}.mp3", WORK / "tmp_c")
    res["assembly"] = {**a, "gaps": gaps, "base": base, "pauses": pauses, "control": b, "control_notes": notes}
    RESULT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"assemble {a['total_sec']}s LUFS {a['lufs']} peak {a['peak_dbfs']} (컷 {a['cuts_sec']} + gap {a['gap_sec']})")
    return res


def report() -> None:
    res = json.loads(RESULT.read_text(encoding="utf-8"))
    if not res.get("ok"):
        REPORT.write_text(f"# #237 B안 11컷 샘플 리포트\n\n합성 못 함: {res.get('error')}\n", encoding="utf-8")
        return
    s, a = res["summary"], res.get("assembly") or {}
    n = len(res["cuts"])
    ok = n - len(s["failed"])
    L = ["# #237 앵커 B안 강조 11컷 샘플 리포트", "",
         "## ① 요약",
         f"- 총 길이 {a.get('total_sec')}초 · LUFS {a.get('lufs')} · peak {a.get('peak_dbfs')} dBFS · "
         f"{a.get('sample_rate')}Hz · {a.get('channels')}ch",
         f"- 강조 적용 {s['applied']}/{n} (건너뜀 {s['skipped']}) · STT 통과 {ok}/{n} · CER 평균 {s['cer_mean']}",
         f"- 숫자 누락 컷: {s['number_missing_cuts'] or '없음'} · 실패 컷: {s['failed'] or '없음'}",
         f"- 합성 {res['synth']['engine']} {res['synth']['seconds']}초 · s2 사용 {res.get('s2_used')}", "",
         "## ② 컷별", "",
         "| id | label | orig | 강조어 | applied | why | 길이 전→후 | ratio | dB | 반음 | CER | 숫자누락 | heard |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in res["cuts"]:
        m, g = c["measure"], c["gate"]
        nm = len(g["number_violations"]) + len(g["strict_number_missing"])
        L.append(f"| {c['id']} | {c['label']} | {c['orig']} | {c['emphasis_word']} | {c['applied']} | {c['why'] or ''} | "
                 f"{m.get('len_before', '')}→{m.get('len_after', '')} | {m.get('ratio', '')} | {m.get('gain_db', '')} | "
                 f"{m.get('semitones', '')} | {g['cer']} | {nm} | {c['heard']} |")
    L += ["", "## ③ gap", f"- 첫 컷 앞 {a.get('base')}초 · 마지막 컷 뒤 없음", "", "| 컷 뒤 | gap(초) |", "|---|---|"]
    for c, gp in zip(res["cuts"], a.get("gaps", [])[:-1]):
        L.append(f"| {c['id']} | {gp} |")
    L += ["", "## ④ 파일",
          f"- {WORK / (NAME + '.mp3')} / .wav · 대조 {WORK / (CONTROL + '.mp3')} · {RESULT}",
          f"- 드라이브 shorts-queue/{'/'.join(DRIVE_SUB)}/",
          f"- 대조본 비고: {a.get('control_notes') or 'raw 전 컷 사용'}", "",
          "## ⑤ 못 한 것·남은 위험",
          "- 사람 귀 청취는 주열님 몫(STT·수치는 보조 지표).",
          "- 파일 자체의 STT 는 컷 단위만 했고 합본 전체 재전사는 하지 않음.", ""]
    REPORT.write_text("\n".join(L), encoding="utf-8")
    log(f"report → {REPORT}")


def publish() -> dict:
    r = vd.publish([WORK / f"{NAME}.mp3", WORK / f"{NAME}.wav", WORK / f"{CONTROL}.mp3", REPORT, RESULT], sub=DRIVE_SUB)
    log(json.dumps(r, ensure_ascii=False))
    return r


def selftest() -> bool:
    import numpy as np
    out = {}
    beats = _beats()
    out["ⓐ EMPHASIS 11·문장 포함"] = len(EMPHASIS) == 11 and all(w in c["spoken"] for w, c in zip(EMPHASIS, v2.CUTS))
    lv = ae.lock_values()
    gaps = _gaps_for(beats, lv["pauses"])
    out["ⓑ gaps_for"] = [round(g, 2) for g in gaps] == [0.6, 0.6, 0.6, 0.8, 0.6, 0.6, 0.6, 0.8, 0.6, 0.8, 0.6]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ws = []
        for i in range(3):
            w = td / f"f{i}.wav"
            t = np.arange(int(1.5 * 24000)) / 24000
            x = np.concatenate([np.zeros(6000), 0.3 * np.sin(2 * np.pi * (200 + 40 * i) * t), np.zeros(6000)])
            pl.write_wav(w, x) if hasattr(pl, "write_wav") else None
            ws.append(w)
        if not all(w.is_file() for w in ws):
            import subprocess
            for i, w in enumerate(ws):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"sine=f={200 + 40 * i}:d=1.5:r=24000", "-af", "adelay=250|250,apad=pad_dur=0.25",
                                "-ac", "1", str(w)], check=True)
        g3 = [0.6, 0.8]
        r = build(ws, g3, 0.35, td / "o.wav", td / "o.mp3", td / "t")
        out["ⓒ assemble 길이"] = abs((r["total_sec"] or 0) - (r["cuts_sec"] + 0.35 + sum(g3))) <= 0.08
        out["ⓓ mp3·LUFS −20±1"] = (td / "o.mp3").is_file() and r["lufs"] is not None and abs(r["lufs"] + 20) <= 1
        print("   측정", {k: r[k] for k in ("total_sec", "cuts_sec", "gap_sec", "lufs", "peak_dbfs")})
    out["ⓔ lock_values"] = (lv["time"], lv["gain_db"], lv["pauses"].get("base"), lv["pauses"].get("sentence"),
                           lv["pauses"].get("topic"), lv["stt_gate"].get("cer_max", CER_MAX),
                           lv["pitch_tol_semitones"] - 0.3) == (1.10, 1.5, 0.35, 0.6, 0.8, 0.18, 0.0) or \
        (lv["time"], lv["gain_db"], lv["pauses"]) == (1.10, 1.5, {"base": 0.35, "sentence": 0.6, "topic": 0.8})
    for k, v in out.items():
        print(("OK   " if v else "FAIL ") + k)
    return all(out.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    for f in ("selftest", "synth", "assemble", "report", "publish", "all"):
        ap.add_argument(f"--{f}", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ok = selftest()
        print("SELFTEST 통과" if ok else "SELFTEST 실패")
        return 0 if ok else 1
    if a.synth or a.all:
        r = synth()
        if not r.get("ok"):
            return 2
    if a.assemble or a.all:
        assemble()
    if a.report or a.all:
        report()
    if a.publish:
        publish()
    return 0


if __name__ == "__main__":
    sys.exit(main())
