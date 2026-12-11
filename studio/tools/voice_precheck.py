"""음량·무음 정리와 영상 렌더 전에 voice_raw.wav 를 컷별로 STT 검사한다 (작업 지시서 #184, 3단).

통과 컷은 해시로 잠그고(voice_manifest.json + voice_cuts/), 실패 컷만 다시 합성한다.
STT 를 못 돌리는 환경이면 status="skipped" 로 통과시킨다(업로드 게이트가 최종 그물).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import wave
from array import array
from pathlib import Path

from studio.tools import script_pronounce_guard as guard
from studio.tools import voice_metrics as vm
from studio.tools import voice_plan as vp

SCHEMA = "voice_precheck_v1"
CER_MAX = vm.CUT_CER_MAX
MIN_SECONDS, MAX_LEAD, MAX_TAIL, MAX_CLIP = 0.3, 1.2, 1.5, 0.001
GAP_SEC = 0.12
HINT_TERMS = ("퍼센트", "기가바이트", "테라바이트", "금융위원회", "금융감독원", "한국은행", "연방준비제도",
              "기획재정부", "공정거래위원회", "이티에프", "에이아이", "아이알피", "지디피", "에프오엠씨")


def cut_hash(text: str, speaker: str, instruct: str, engine: str = "qwen3_tts") -> str:
    return hashlib.sha256("\x00".join((text, speaker, instruct, engine)).encode("utf-8")).hexdigest()[:12]


def _voice(order: dict | None) -> tuple[str, str]:
    order = order or {}
    return order.get("speaker") or vp.DEFAULT_SPEAKER, order.get("tts_instruct") or vp.DEFAULT_INSTRUCT


def audio_health(wav, max_tail_silence: float = MAX_TAIL) -> dict:
    """파일 전체의 길이·앞뒤 무음·클리핑. 읽지 못하면 ok=None."""
    out = {"seconds": None, "lead_silence": None, "tail_silence": None, "peak_dbfs": None,
           "clip_ratio": None, "ok": None, "reasons": []}
    try:
        with wave.open(str(wav)) as w:
            rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
            data = w.readframes(w.getnframes())
        if width != 2:
            raise ValueError("16bit PCM 아님")
    except Exception as e:  # noqa: BLE001
        probe = shutil.which("ffprobe")
        if probe:
            p = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)],
                               capture_output=True, text=True)
            try:
                out["seconds"] = round(float(p.stdout.strip()), 3)
            except ValueError:
                pass
        out["reasons"] = [f"wav 분석 불가: {str(e)[:80]}"]
        return out
    x = array("h", data)
    sec = len(x) / ch / rate
    limit = 328                                     # -40 dBFS
    first = next((i for i, v in enumerate(x) if abs(v) > limit), None)
    last = next((i for i in range(len(x) - 1, -1, -1) if abs(x[i]) > limit), None)
    peak = max((abs(v) for v in x), default=0)
    lead = sec if first is None else first / ch / rate
    tail = sec if last is None else (len(x) - 1 - last) / ch / rate
    clip = sum(1 for v in x if v >= 32767 or v <= -32767) / max(1, len(x))
    reasons = []
    if sec < MIN_SECONDS:
        reasons.append(f"길이 {sec:.2f}s < {MIN_SECONDS}s")
    if lead > MAX_LEAD:
        reasons.append(f"앞 무음 {lead:.2f}s > {MAX_LEAD}s")
    if tail > max_tail_silence:
        reasons.append(f"뒤 무음 {tail:.2f}s > {max_tail_silence}s")
    if clip > MAX_CLIP:
        reasons.append(f"클리핑 {clip:.2%}")
    out.update({"seconds": round(sec, 3), "lead_silence": round(lead, 3), "tail_silence": round(tail, 3),
                "peak_dbfs": round(20 * math.log10(max(peak, 1) / 32768), 2), "clip_ratio": round(clip, 5),
                "ok": not reasons, "reasons": reasons})
    return out


def _comparable(text: str) -> str:
    """대본·STT 양쪽에 같은 정규화를 적용해 발음 형태끼리 비교한다."""
    from studio.pipeline.number_ko import apply_pronunciation
    return vp.rule_spoken(apply_pronunciation(apply_pronunciation(text), "stt_equiv"))


def compare_form(text: str) -> str:
    """선검증의 최종 비교 표준형 (업로드 게이트도 같은 함수를 쓴다, #197)."""
    from ai_gateway.quality_gate import _canon
    return _canon(_comparable(text))


def _hint(plan: dict) -> str:
    spoken = " ".join(c["spoken"] for c in plan["cuts"])
    return " ".join(["경제 뉴스 아나운서", *(t for t in HINT_TERMS if t in spoken)])[:200]


def _default_transcribe(raw, prompt=None):
    from ai_gateway import kinetic_subs as ks
    return ks.transcribe_words(raw, model_size="small", prompt=prompt)   # script 금지: 정렬 교정이 뭉개짐을 지운다


def _listen(raw, transcribe, hint: str) -> list[dict]:
    fn = transcribe or _default_transcribe
    try:
        words = fn(raw, prompt=hint)
    except TypeError:
        words = fn(raw)
    if words is None:
        raise RuntimeError("STT 결과 없음")
    return list(words)


def precheck_voice(raw, plan: dict, *, transcribe=None, speaker: str | None = None, instruct: str | None = None,
                   work=None, max_tail_silence: float = MAX_TAIL, critical_terms=None) -> dict:
    speaker = speaker or vp.DEFAULT_SPEAKER
    instruct = instruct or vp.DEFAULT_INSTRUCT
    rep = {"schema": SCHEMA, "ok": True, "status": "skipped", "reason": "", "raw": str(raw), "audio": {},
           "cuts": [], "failed": [], "worst_cer": None, "cached": False, "words": []}
    try:
        rep["audio"] = audio_health(raw, max_tail_silence)
        words = _listen(raw, transcribe, _hint(plan))
        from ai_gateway.quality_gate import _assign, _canon, _heard_numbers, _merge_split_numbers
        merged = _merge_split_numbers(words)
        exp = [_comparable(c["spoken"]) for c in plan["cuts"]]
        canon = [compare_form(c["spoken"]) for c in plan["cuts"]]
        groups: list[list[dict]] = [[] for _ in exp]
        for w, i in zip(merged, _assign([_comparable(w["word"]) for w in merged], canon)):
            groups[i].append(w)
        said = [" ".join(w["word"] for w in ws) for ws in groups]
        normed = [_comparable(x) for x in said]
        for i, (c, e, ec, ws) in enumerate(zip(plan["cuts"], exp, canon, groups)):
            heard, hn = said[i], normed[i]
            cer = vm.jamo_cer(ec, compare_form(heard))
            lost, _, rounded = vm.match_values(list(_heard_numbers(e)[0].elements()), _heard_numbers(hn)[0])
            # '물기 하나'·'한 번' 같은 관용 표현은 수량이 아니다 — 화면에 숫자가 없으면 10 미만은 글자 비교에 맡긴다
            digits = bool(re.search(r"\d", c["display"]))
            missing = [f"{v:g}" for v in lost if digits or v >= 10 or v != int(v)]
            dates = guard.verify_dates_preserved(c["display"], hn)["missing"]
            near = _canon(" ".join(normed[max(0, i - 1):i + 2]))
            critical = vm.without_reported(
                vm.critical_violations(c["display"], c["spoken"], hn, extra=critical_terms, context=near),
                [float(x) for x in missing])
            if not heard or missing or dates or critical:
                status = "fail"
            elif cer <= CER_MAX:
                status = "pass"
            else:               # 어절 수까지 다르면 컷 경계를 믿을 수 없다 → 실패로 치지 않는다
                status = "unknown" if len(hn.split()) != len(e.split()) else "fail"
            rep["cuts"].append({"cut": c["cut"], "display": c["display"], "spoken": c["spoken"],
                                "hash": cut_hash(c["spoken"], speaker, instruct), "status": status,
                                "cer": round(cer, 3), "heard": heard, "missing_numbers": missing,
                                "missing_dates": dates, "critical": critical,
                                "critical_worst": max((v["cer"] for v in critical), default=None),
                                "span": [ws[0]["start"], ws[-1]["end"]] if ws else None})
            if rounded:
                rep["cuts"][-1]["rounded_numbers"] = [f"{w:g}→{h:g}" for w, h in rounded]
        rep["words"] = words
    except Exception as e:  # noqa: BLE001 — 실패-오픈: 검사를 못 하면 막지 않는다
        rep["cuts"] = []
        rep["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
        return _save_report(rep, work)
    _judge(rep)
    return _save_report(rep, work)


def _judge(rep: dict) -> None:
    rep["failed"] = [c["cut"] for c in rep["cuts"] if c["status"] == "fail"]
    rep["worst_cer"] = max((c["cer"] for c in rep["cuts"]), default=None)
    broken = rep["audio"].get("ok") is False
    rep["ok"] = not rep["failed"] and not broken
    rep["status"] = "pass" if rep["ok"] else "fail"
    rep["reason"] = "; ".join(([f"컷 {rep['failed']} 발음 불합격"] if rep["failed"] else [])
                              + (rep["audio"]["reasons"] if broken else []))


def _save_report(rep: dict, work) -> dict:
    if work:
        Path(work).mkdir(parents=True, exist_ok=True)
        (Path(work) / "voice_precheck_report.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def _sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lock_and_save(work, report: dict, plan: dict) -> Path:
    """voice_manifest.json 저장 + 통과 컷의 음성 조각을 voice_cuts/ 에 자른다."""
    work = Path(work)
    (work / "voice_cuts").mkdir(parents=True, exist_ok=True)
    try:
        with wave.open(report["raw"]) as w:
            params, data = w.getparams(), w.readframes(w.getnframes())
    except Exception:  # noqa: BLE001
        params, data = None, b""
    cuts = report["cuts"]
    entries = []
    for i, c in enumerate(cuts):
        e = {"cut": c["cut"], "hash": c["hash"], "status": c["status"], "cer": c["cer"], "wav": None,
             "critical": c.get("critical", []), "critical_worst": c.get("critical_worst")}
        prev = cuts[i - 1]["span"] if i else None
        nxt = cuts[i + 1]["span"] if i + 1 < len(cuts) else None
        if params and c["status"] == "pass" and c["span"] and (not i or prev) and (i + 1 == len(cuts) or nxt):
            size = params.sampwidth * params.nchannels
            # 경계 = 앞 문장 끝과 다음 문장 시작의 가운데 (splice_sentences 와 같게)
            a = int((prev[1] + c["span"][0]) / 2 * params.framerate) * size if prev else 0
            b = int((c["span"][1] + nxt[0]) / 2 * params.framerate) * size if nxt else len(data)
            part = data[a:b]
            if part:
                name = f"voice_cuts/cut_{c['cut']:02d}_{c['hash']}.wav"
                with wave.open(str(work / name), "wb") as w:
                    w.setparams(params)
                    w.writeframes(part)
                e.update({"wav": name, "frames": len(part) // size})
        entries.append(e)
    out = work / "voice_manifest.json"
    out.write_text(json.dumps({"schema": "voice_manifest_v1", "raw_sha256": _sha(report["raw"]) if params else None,
                               "cuts": entries}, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def _manifest(work) -> dict:
    try:
        return json.loads((Path(work) / "voice_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def locked_report(work, raw, plan: dict, order: dict | None = None) -> dict | None:
    """모든 컷 해시가 통과 목록에 있고 raw 가 그때 그 파일이면 STT 를 다시 돌리지 않는다."""
    m = _manifest(work)
    speaker, instruct = _voice(order)
    passed = {c["hash"]: c for c in m.get("cuts", []) if c["status"] == "pass"}
    want = [cut_hash(c["spoken"], speaker, instruct) for c in plan["cuts"]]
    if not want or set(want) - set(passed) or not Path(raw).exists() or m.get("raw_sha256") != _sha(raw):
        return None
    return {"schema": SCHEMA, "ok": True, "status": "pass", "reason": "잠금", "raw": str(raw), "audio": {},
            "cuts": [{"critical": [], "critical_worst": None, **passed[h], "display": c["display"], "spoken": c["spoken"]} for h, c in zip(want, plan["cuts"])],
            "failed": [], "worst_cer": max(passed[h]["cer"] for h in want), "cached": True, "words": []}


def assemble_from_lock(raw, plan: dict, order: dict, work, *, speak=None) -> bool:
    """잠긴 조각은 그대로 두고 바뀐 컷만 합성해 raw 를 다시 만든다. 조건이 안 맞으면 False (전체 재합성)."""
    work = Path(work)
    speaker, instruct = _voice(order)
    passed = {c["hash"]: c for c in _manifest(work).get("cuts", []) if c.get("wav")}
    want = [cut_hash(c["spoken"], speaker, instruct) for c in plan["cuts"]]
    if not any(h in passed for h in want):
        return False
    if speak is None:
        from studio.pipeline.focus_short import _speak_order as speak
    parts, params = [], None
    try:
        for c, h in zip(plan["cuts"], want):
            if h in passed:
                src = work / passed[h]["wav"]
            else:
                src = work / f"resynth_cut_{c['cut']:02d}.wav"
                if not speak(c["spoken"], src, order).get("ok"):
                    return False
            with wave.open(str(src)) as w:
                p = (w.getnchannels(), w.getsampwidth(), w.getframerate())
                if h in passed and w.getnframes() != passed[h]["frames"]:
                    return False
                if params and p != params:
                    return False
                params = p
                parts.append(w.readframes(w.getnframes()))
    except (OSError, wave.Error, EOFError):
        return False
    gap = bytes(int(params[2] * GAP_SEC) * params[0] * params[1])
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(params[0])
        w.setsampwidth(params[1])
        w.setframerate(params[2])
        w.writeframes(gap.join(parts))
    return True


def _variant(text: str, attempt: int) -> str:
    """같은 문장을 문장 수 그대로 다르게 읽히기: 1차 쉼표, 2차 띄어 읽기."""
    from studio.pipeline.number_ko import respace_tts_text
    pause = r"(?<![,.!?？])\s+"
    if attempt > 1:
        spaced = respace_tts_text(text)
        return spaced if spaced != text else re.sub(pause, ", ", text)
    return re.sub(pause, ", ", text, count=1)


def splice_failed(raw, plan: dict, failed: list[int], order: dict, work, *, attempts: int = 2, speak=None,
                  transcribe=None, report: dict | None = None) -> dict:
    """실패 컷만 다시 합성해 끼우고 다시 검사한다. 이미 통과한 컷의 판정은 바꾸지 않는다."""
    from ai_gateway import kinetic_subs as ks
    from studio.pipeline.focus_short import splice_sentences
    speaker, instruct = _voice(order)
    kw = {"transcribe": transcribe, "speaker": speaker, "instruct": instruct, "work": work,
          "critical_terms": order.get("critical_terms")}
    rep = report or precheck_voice(raw, plan, **kw)
    # splice_sentences 는 문장부호로만 나누므로 끝 부호를 붙여 컷 번호와 맞춘다
    old_text = " ".join(c["spoken"] if re.search(r"[.!?？]$", c["spoken"]) else c["spoken"] + "."
                        for c in plan["cuts"])
    for attempt in range(1, attempts + 1):
        if rep["status"] != "fail" or not failed:
            break
        fixes = [{"index": n - 1, "tts": _variant(plan["cuts"][n - 1]["spoken"], attempt)} for n in failed]
        if not splice_sentences(Path(raw), old_text, fixes, order, Path(work),
                                words=ks.align_to_script(rep["words"], old_text), speak=speak):
            break
        new = precheck_voice(raw, plan, **kw)
        if new["status"] == "skipped":
            rep["reason"] = "재검사 불가: " + new["reason"]
            break
        for i, c in enumerate(rep["cuts"]):
            if c["status"] == "pass":
                new["cuts"][i] = {**new["cuts"][i], "status": "pass", "cer": c["cer"],
                                  "critical": c.get("critical", []), "critical_worst": c.get("critical_worst")}
        _judge(new)
        rep = _save_report(new, work)
        failed = rep["failed"]
    return rep
