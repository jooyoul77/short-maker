"""렌더 뒤 영상 5대 경량 사전 검증 + video_manifest.json 컷 잠금 (작업 지시서 #197 C). voice_precheck 의 자매 모듈.

5룰: container(ffprobe) · subtitle(Pillow 폭) · cuts(sha256) · sync(이미 있는 단어 타임스탬프) · frames(ffmpeg).
AI·GPU·네트워크 없음. 검사를 못 하면 막지 않는다(skipped).

#199: 컷 리듬·첫 3초 훅·소리 3룰 + 5대 KPI 성적표(video_kpi_report.json). 3룰·KPI 는 strict_kpi 일 때만 불합격 처리.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHEMA = "video_precheck_v1"
MANIFEST_SCHEMA = "video_manifest_v1"
MANIFEST_NAME = "video_manifest.json"
MAX_SEC = 59.0
SIZES = {"portrait": (1080, 1920), "landscape": (1920, 1080)}
SUB_STYLE = {"size": 96, "outline": 8, "shadow": 3}     # focus_short.SUB_STYLE 와 같은 값
REUSABLE = ("locked", "pass")
MAX_ROUNDS = 2

KPI_SCHEMA = "video_kpi_v1"
KPI_REPORT_NAME = "video_kpi_report.json"
VOICE_REPORT_NAME = "voice_precheck_report.json"
KPI_NAMES = ("대사·발음", "컷·신", "첫 3초 훅", "자막", "소리")
KPI_ADVISORY = frozenset({"rhythm", "hook", "sound"})          # strict_kpi 가 아니면 status·ok 에 영향 없음
CUT_RHYTHM = {"default": (2.0, 5.0), "issue": (2.0, 5.0), "product": (0.7, 3.0)}
HOOK_QUESTION = r"[?？]|왜|이유|그대로|안\s*돼|안\s*됩니다|까요|나요|줄까요|때문|모르|실수|놓치"
HOOK_NUMBER = r"\d[\d,\.]*\s*(원|배|초|%|퍼센트|명|개|만|억|조|위|년|월|일|시간|분)"


def _exec(args: list[str]):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)


# ------------------------------------------------------------------ ① 컨테이너
def probe(path, run=None) -> dict:
    out = {"ok": False, "duration": None, "width": None, "height": None, "fps": None, "has_audio": False,
           "audio_codec": None, "audio_channels": None, "error": None}
    try:
        exe = shutil.which("ffprobe") if run is None else "ffprobe"
        if not exe:
            raise FileNotFoundError("ffprobe 없음")
        r = (run or _exec)([exe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)])
        if r.returncode != 0:
            raise RuntimeError((r.stderr or "ffprobe 실패").strip()[-200:])
        data = json.loads(r.stdout or "{}")
        streams = data.get("streams") or []
        v = next((s for s in streams if s.get("codec_type") == "video"), None)
        a = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if v is None:
            raise ValueError("영상 스트림 없음")
        num, _, den = str(v.get("r_frame_rate") or "0/1").partition("/")
        out.update({"ok": True, "duration": float((data.get("format") or {}).get("duration") or v.get("duration")),
                    "width": int(v["width"]), "height": int(v["height"]),
                    "fps": round(float(num) / float(den or 1), 3) if float(den or 1) else None,
                    "has_audio": a is not None, "audio_codec": a and a.get("codec_name"),
                    "audio_channels": a and a.get("channels")})
    except Exception as e:  # noqa: BLE001 — 실패-오픈
        out["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out


def check_container(pr: dict, expect: str = "portrait", max_sec: float = MAX_SEC) -> dict:
    if not pr.get("ok"):
        return {"ok": True, "skipped": True, "items": [], "detail": pr.get("error")}
    w, h = SIZES.get(expect, SIZES["portrait"])
    items = [{"rule": "duration", "ok": pr["duration"] <= max_sec, "detail": f"{pr['duration']:.2f}s (≤{max_sec:g}s)"},
             {"rule": "resolution", "ok": (pr["width"], pr["height"]) == (w, h),
              "detail": f"{pr['width']}x{pr['height']} (기준 {w}x{h})"},
             {"rule": "audio", "ok": bool(pr["has_audio"]), "detail": pr.get("audio_codec") or "오디오 스트림 없음"}]
    return {"ok": all(i["ok"] for i in items), "skipped": False, "items": items}


# ------------------------------------------------------------------ ② 자막 폭
def _load_font(font, size: int):
    """(폰트, 대체 여부)."""
    from PIL import ImageFont
    if font is not None and hasattr(font, "getbbox"):
        return font, False
    try:
        if font is None:
            from studio.pipeline.cover import find_font
            font = find_font()
        return ImageFont.truetype(str(font), size), False
    except Exception:  # noqa: BLE001
        try:
            return ImageFont.load_default(size=size), True
        except Exception:  # noqa: BLE001
            return ImageFont.load_default(), True


def check_subtitle_fit(lines, style=None, font=None, canvas=(1080, 1920), margin=60) -> dict:
    try:
        from PIL import Image, ImageDraw
        st = {**SUB_STYLE, **(style or {})}
        f, fallback = _load_font(font, int(st["size"]))
        d = ImageDraw.Draw(Image.new("L", (8, 8)))
        limit = (canvas[0] - 2 * margin) * (1.1 if fallback else 1.0)
        edge = 2 * (st["outline"] + st["shadow"])
        bad = []
        for n, text in enumerate(lines):
            parts = re.split(r"\\N|\n", str(text))
            why, width = None, 0
            if not str(text).strip():
                why = "빈 줄"
            elif len(parts) >= 3:
                why = f"{len(parts)}줄"
            else:
                for p in parts:
                    box = d.textbbox((0, 0), p, font=f)
                    width = max(width, box[2] - box[0] + edge)
                if width > limit:
                    why = f"폭 {width:.0f}px > {limit:.0f}px (잘림)"
            if why:
                bad.append({"index": n, "text": str(text), "detail": why})
        return {"ok": not bad, "skipped": not lines, "bad": bad, "font_fallback": fallback}
    except Exception as e:  # noqa: BLE001
        return {"ok": True, "skipped": True, "bad": [], "font_fallback": True, "detail": str(e)[:200]}


# ------------------------------------------------------------------ ③ 컷 잠금
def _sha(path) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()
    except OSError:
        return None


def cut_spec_hash(shot: dict) -> str:
    spec = {k: shot.get(k) for k in ("visual", "dur", "move")}
    spec.update({"kb": shot["kb"]} if shot.get("kb") is not None
                else {"clip_in": shot.get("clip_in"), "clip_out": shot.get("clip_out")})
    if shot.get("src_sha"):            # 같은 id 의 그림 파일이 바뀌면 다시 렌더
        spec["src_sha"] = shot["src_sha"]
    raw = json.dumps(spec, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def cut_no(shot: dict, index: int) -> int:
    return int(shot.get("i", index)) + 1


def check_cut_lock(shots, seg_dir, manifest=None) -> dict:
    kept = {}
    if manifest:
        entries = manifest["cuts"] if "cuts" in manifest else manifest.values()
        kept = {int(e["cut"]): e for e in entries if e.get("status") in REUSABLE}
    cuts = []
    for k, s in enumerate(shots):
        n = cut_no(s, k)
        spec, file_hash = cut_spec_hash(s), _sha(Path(seg_dir) / f"seg_{n:03d}.mp4")
        e = kept.get(n)
        if manifest is None:
            status = "dirty"
        elif file_hash is None:
            status = "missing"
        elif e and e.get("spec_hash") == spec and e.get("file_hash") == file_hash:
            status = "locked"
        else:
            status = "dirty"
        cuts.append({"cut": n, "spec_hash": spec, "file_hash": file_hash, "status": status})
    return {"cuts": cuts, "dirty": [c["cut"] for c in cuts if c["status"] != "locked"],
            "locked": [c["cut"] for c in cuts if c["status"] == "locked"]}


def shots_from_cues(cues, visual: str = "card") -> list[dict]:
    """자막·비트 큐({text,start,end[,card]} 또는 (text,start,end)) → 세그먼트 파일 없는 렌더러용 컷 스펙 (#198)."""
    shots = []
    for i, c in enumerate(cues):
        if isinstance(c, dict):
            text, s, e, card = c.get("text"), c["start"], c["end"], c.get("card")
        else:
            text, s, e = c[:3]
            card = None
        card = "|".join(map(str, card)) if isinstance(card, (list, tuple)) else str(card or "")
        shots.append({"i": i, "start": s, "dur": round(e - s, 3), "visual": f"{visual}{i + 1}", "move": "card",
                      "kb": {"card": card, "text": str(text)}})
    return shots


def shots_from_segs(segs) -> list[dict]:
    """shorts_render plan()["segs"]({visual,start,end}) → 컷 스펙 (#198)."""
    return [{"i": i, "start": g["start"], "dur": round(g.get("dur", g["end"] - g["start"]), 3), "visual": g["visual"],
             "move": "card", "kb": {"card": json.dumps(g.get("spec") or {}, ensure_ascii=False, sort_keys=True, default=str),
                                    "text": ""}}
            for i, g in enumerate(segs)]


# ------------------------------------------------------------------ ④ 자막-음성 싱크
def check_sync(words, subtitles, max_off: float = 0.2, media=None) -> dict:
    from ai_gateway.quality_gate import _voice_continues_after
    if not words or not subtitles:
        return {"ok": True, "skipped": True, "bad": []}
    counts = [len(str(s.get("text") or "").split()) for s in subtitles]
    groups, at = [], 0
    if sum(counts) == len(words):
        for n in counts:
            groups.append(words[at:at + n])
            at += n
    else:                              # 어절 수가 다르면 단어 가운데 시각으로 배정
        groups = [[w for w in words if s["start"] <= (w["start"] + w["end"]) / 2 < s["end"]] for s in subtitles]
    bad = []
    used = {id(w) for ws in groups for w in ws}
    for n, (s, ws) in enumerate(zip(subtitles, groups)):
        why = []
        if not ws:
            why.append("블록에 해당하는 음성이 없음")
        else:
            first, last = ws[0]["start"], ws[-1]["end"]
            if abs(s["start"] - first) > max_off:
                why.append(f"자막 {s['start']:.2f}s ↔ 말 {first:.2f}s")
            if s["end"] < last - 0.02:
                why.append(f"자막 끝 {s['end']:.2f}s 뒤로 말이 {last:.2f}s 까지")
            elif s["end"] > last + 0.5 + 0.002 and _voice_continues_after(media, first, last, s["end"]) is not True:
                why.append(f"말이 {last:.2f}s 에 끝났는데 자막은 {s['end']:.2f}s 까지")
        if why:
            bad.append({"index": n, "start": s["start"], "end": s["end"], "detail": " · ".join(why)})
    for w in words:
        if id(w) not in used:
            bad.append({"index": None, "start": w["start"], "end": w["end"],
                        "detail": f"자막 밖 어절 '{w.get('word')}'"})
    return {"ok": not bad, "skipped": False, "bad": bad}


# ------------------------------------------------------------------ ⑤ 검은 화면·정지 화면
def check_frames(video, run=None, black_min: float = 0.2, still_max: float = 4.0, filter_black=None) -> dict:
    """filter_black(구간) 이 False 인 검은 구간은 무시한다(의도한 암전)."""
    out = {"black": [], "freeze": [], "ok": True, "skipped": True, "warnings": []}
    try:
        exe = shutil.which("ffmpeg") if run is None else "ffmpeg"
        if not exe:
            out["detail"] = "ffmpeg 없음"
            return out
        r = (run or _exec)([exe, "-hide_banner", "-nostats", "-i", str(video), "-an", "-vf",
                            f"blackdetect=d={black_min}:pix_th=0.10,freezedetect=n=-60dB:d=0.5", "-f", "null", "-"])
        if r.returncode != 0:
            out["detail"] = (r.stderr or "").strip()[-200:]
            return out
        err = r.stderr or ""
        black = [{"start": float(a), "end": float(b)} for a, b in
                 re.findall(r"black_start:\s*([\d.]+)\s+black_end:\s*([\d.]+)", err)]
        if filter_black:
            black = [x for x in black if filter_black(x)]
        m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
        total = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None
        freeze, start = [], None
        for kind, value in re.findall(r"freezedetect\.freeze_(start|end):\s*([\d.]+)", err):
            if kind == "start":
                start = float(value)
            elif start is not None:
                freeze.append({"start": start, "end": float(value)})
                start = None
        if start is not None and total:      # 끝까지 정지면 freeze_end 가 안 나온다
            freeze.append({"start": start, "end": total})
        still = sum(x["end"] - x["start"] for x in freeze)
        too_black = [x for x in black if x["end"] - x["start"] >= black_min - 1e-6]
        out.update({"black": black, "freeze": freeze, "still_sec": round(still, 3), "skipped": False,
                    "ok": not too_black and still <= still_max})
        if freeze and still <= still_max:
            out["warnings"].append(f"정지 화면 {still:.1f}s (≤{still_max:g}s, 정지컷은 정상)")
    except Exception as e:  # noqa: BLE001
        out["detail"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out


# ------------------------------------------------------------------ ⑥ 컷 리듬 (#199 ②)
def check_cut_rhythm(shots=None, subs=None, profile: str = "default", max_sec: float | None = None) -> dict:
    lo, hi = CUT_RHYTHM.get(profile, CUT_RHYTHM["default"])
    if max_sec is not None:
        hi = max_sec
    if shots:
        cuts = [(cut_no(s, k), float(s["start"]), float(s["dur"])) for k, s in enumerate(shots)]
    else:
        cuts = [(i + 1, float(s["start"]), float(s["end"]) - float(s["start"])) for i, s in enumerate(subs or [])]
    if not cuts:
        return {"ok": True, "skipped": True, "long": [], "short": [], "warnings": [], "detail": "컷 정보 없음"}
    long = [{"cut": n, "start": s, "dur": round(d, 3)} for n, s, d in cuts if d > hi + 1e-6]
    short = [{"cut": n, "start": s, "dur": round(d, 3)} for n, s, d in cuts if d < lo - 1e-6]
    worst = max(cuts, key=lambda c: c[2])
    avg = sum(c[2] for c in cuts) / len(cuts)
    at = f"(컷 {worst[0]})" if long else ""
    detail = f"가장 긴 컷 {worst[2]:.1f}s{at} · 평균 {avg:.1f}s"
    warnings = [f"짧은 컷 {len(short)}개(<{lo:.1f}s)"] if short else []
    return {"ok": not long, "skipped": False, "long": long, "short": short, "warnings": warnings,
            "avg_sec": round(avg, 3), "max_cut_sec": round(worst[2], 3), "count": len(cuts),
            "detail": " · ".join([detail, *warnings])}


# ------------------------------------------------------------------ ⑦ 첫 3초 훅 (#199 ③)
def check_hook(subs=None, hook_texts=None, sec: float = 3.0) -> dict:
    texts = [str(t).strip() for t in (hook_texts or []) if t and str(t).strip()]
    texts += [str(s.get("text") or "").strip() for s in (subs or []) if s.get("start", 0.0) < sec]
    texts = [t for t in texts if t]
    if not texts:
        return {"ok": True, "skipped": True, "hits": [], "text": "", "detail": "첫 3초 텍스트 없음"}
    joined = " / ".join(texts)
    hits, seen = [], set()
    for kind, pattern in (("question", HOOK_QUESTION), ("number", HOOK_NUMBER)):
        for m in re.finditer(pattern, joined):
            if (kind, m[0]) not in seen:
                seen.add((kind, m[0]))
                hits.append({"type": kind, "text": m[0]})
    detail = ("·".join(f"'{h['text']}'" for h in hits[:4]) + " 감지" if hits
              else f'첫 3초에 질문·숫자 없음: "{joined[:40]}"')
    return {"ok": bool(hits), "skipped": False, "hits": hits, "text": joined[:120], "detail": detail}


# ------------------------------------------------------------------ ⑧ 소리 (#199 ⑤)
def _db(name: str, err: str) -> float | None:
    m = re.search(name + r":\s*(-?[\d.]+|-inf)\s*dB", err)
    return None if not m else -91.0 if m[1] == "-inf" else float(m[1])


def _duration(err: str) -> float | None:
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", err)
    return (int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])) if m else None


def _silences(err: str, total: float | None) -> list[tuple[float, float]]:
    """silencedetect 로그 → [(시작, 끝)]. 끝까지 무음이면 silence_end 가 안 나와 total 로 닫는다."""
    found, start = [], None
    for kind, value in re.findall(r"silence_(start|end):\s*(-?[\d.]+)", err):
        if kind == "start":
            start = max(0.0, float(value))
        elif start is not None:
            found.append((start, float(value)))
            start = None
    if start is not None and total:
        found.append((start, total))
    return found


def _span(a: float, b: float) -> dict:
    return {"start": round(a, 3), "end": round(b, 3), "dur": round(b - a, 3)}


def _silence_head(silences: list[dict]) -> str:
    if not silences:
        return "무음 없음"
    x = silences[0]
    more = f" 외 {len(silences) - 1}곳" if len(silences) > 1 else ""
    return f"무음 {x['dur']:.1f}s({x['start']:.1f}~{x['end']:.1f}s){more}"


def _check_narration(narration, run, exe, silence_sec, silence_db, tail_allow, narration_end,
                     head_allow, end_allow) -> dict:
    """BGM 믹스 전 내레이션 wav 의 끊김 검사 (#201). 못 읽으면 skipped(실패-오픈)."""
    out = {"path": str(narration), "ok": True, "skipped": True, "silences": [], "mean_dbfs": None,
           "max_dbfs": None, "detail": "내레이션 검사 없음"}
    try:
        if not Path(narration).is_file():
            return out
        r = run([exe, "-hide_banner", "-nostats", "-i", str(narration), "-vn", "-af",
                 f"silencedetect=n={silence_db:g}dB:d={silence_sec:g},volumedetect", "-f", "null", "-"])
        err = r.stderr or ""
        mean = _db("mean_volume", err)
        if r.returncode != 0 or mean is None:
            return out
        total = _duration(err)
        end = narration_end if narration_end is not None else (total - tail_allow if total else None)
        silences = [_span(a, b) for a, b in _silences(err, total)
                    if not (b <= head_allow + 0.01 or (end is not None and a >= end - end_allow))]
        out.update({"ok": not silences, "skipped": False, "silences": silences, "mean_dbfs": mean,
                    "max_dbfs": _db("max_volume", err), "detail": "내레이션 " + _silence_head(silences)})
    except Exception as e:  # noqa: BLE001
        out["detail"] = f"내레이션 검사 없음 ({type(e).__name__})"
    return out


def check_sound(video, run=None, cuts=None, silence_sec: float = 0.5, silence_db: float = -35,
                head_allow: float = 0.5, tail_allow: float = 1.2, warn_db: float = 6.0,
                fail_db: float = 10.0, *, narration=None, narration_end: float | None = None,
                narration_head_allow: float = 0.3, narration_tail_allow: float = 0.5) -> dict:
    """최종 mp4 의 오디오만 읽는다(-vn). 렌더 없음.

    narration(믹스 전 wav)을 주면 한 번 더 재서 BGM 에 묻힌 끊김을 잡는다. out["silences"] 는 최종 트랙만,
    내레이션 구간은 out["narration"]["silences"]. narration_end = 마지막 대사가 끝나는 시각.
    """
    out = {"ok": True, "skipped": True, "silences": [], "cuts": [], "spread_db": None, "mean_dbfs": None,
           "max_dbfs": None, "warnings": [], "detail": ""}
    try:
        exe = shutil.which("ffmpeg") if run is None else "ffmpeg"
        if not exe:
            out["detail"] = "ffmpeg 없음"
            return out
        if run is None and not Path(video).is_file():
            out["detail"] = "영상 파일 없음"
            return out
        run = run or _exec
        r = run([exe, "-hide_banner", "-nostats", "-i", str(video), "-vn", "-af",
                 f"silencedetect=n={silence_db:g}dB:d={silence_sec:g},volumedetect", "-f", "null", "-"])
        err = r.stderr or ""
        mean, peak = _db("mean_volume", err), _db("max_volume", err)
        if r.returncode != 0 or mean is None:
            out["detail"] = err.strip()[-200:] or "음량 측정 실패"
            return out
        total = _duration(err) or probe(video, run).get("duration")
        silences = [_span(a, b) for a, b in _silences(err, total)
                    if not (b <= head_allow + 0.01 or (total and a >= total - tail_allow - 0.01))]
        per = []
        if cuts and len(cuts) <= 40:
            for k, s in enumerate(cuts):
                rr = run([exe, "-hide_banner", "-nostats", "-ss", f"{s['start']:.3f}", "-t", f"{s['dur']:.3f}",
                          "-i", str(video), "-vn", "-af", "volumedetect", "-f", "null", "-"])
                v = _db("mean_volume", rr.stderr or "") if rr.returncode == 0 else None
                if v is not None:
                    per.append({"cut": cut_no(s, k), "mean_dbfs": v})
        spread = round(max(c["mean_dbfs"] for c in per) - min(c["mean_dbfs"] for c in per), 2) if per else None
        warnings = []
        if spread is not None and warn_db < spread <= fail_db:
            warnings.append(f"컷 음량 편차 {spread:.1f}dB (>{warn_db:g}dB)")
        if mean < -30 or (peak is not None and peak >= -0.2):
            warnings.append(f"전체 음량 주의: 평균 {mean:.1f}dBFS · 최대 {peak}dBFS (너무 작거나 클리핑)")
        parts = [_silence_head(silences)] + ([f"편차 {spread:.1f}dB"] if spread is not None else [])
        if not silences:
            parts.append(f"{mean:.1f}dBFS")
        out.update({"ok": not silences and not (spread is not None and spread > fail_db), "skipped": False,
                    "silences": silences, "cuts": per, "spread_db": spread, "mean_dbfs": mean, "max_dbfs": peak,
                    "warnings": warnings, "detail": " · ".join(parts)})
        if narration is not None:
            nar = _check_narration(narration, run, exe, silence_sec, silence_db, tail_allow, narration_end,
                                   narration_head_allow, narration_tail_allow)
            out["narration"] = nar
            if not nar["skipped"]:
                out["ok"] = out["ok"] and nar["ok"]
                out["detail"] = f"최종 {out['detail']} · {nar['detail']}"
    except Exception as e:  # noqa: BLE001 — 실패-오픈
        out["detail"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out


# ------------------------------------------------------------------ 5대 KPI 성적표 (#199)
def load_voice_report(work) -> dict | None:
    try:
        d = json.loads((Path(work) / VOICE_REPORT_NAME).read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def kpi_report(rep: dict, *, voice: dict | None = None, strict: bool = False, shots=None) -> dict:
    """precheck_video 리포트 → ①~⑤ O/X/- 성적표. 순수 함수, 예외를 던지지 않는다."""
    rules = (rep or {}).get("rules") or {}

    def rule(name):
        r = rules.get(name)
        return r if isinstance(r, dict) and not r.get("skipped") else None

    def one_voice():
        v = voice
        if not v or v.get("status") not in ("pass", "fail") or not v.get("cuts"):
            return "-", "음성 선검증 없음", []
        if v.get("ok"):
            from studio.tools import voice_metrics as vm
            worst = v.get("worst_cer")
            return "O", "발음 통과" if worst is None else f"CER 최대 {worst:.3f} ≤ {vm.CUT_CER_MAX:.2f}", []
        failed = list(v.get("failed") or [])
        why = f"컷 {', '.join(map(str, failed))} 발음 불합격" if failed else str(v.get("reason") or "음성 불합격")
        return "X", why, failed

    def two_rhythm():
        r = rule("rhythm")
        if r is None:
            return "-", "컷 정보 없음", []
        return "O" if r.get("ok", True) else "X", str(r.get("detail") or ""), [c["cut"] for c in r.get("long") or []]

    def three_hook():
        r = rule("hook")
        if r is None:
            return "-", "첫 3초 텍스트 없음", []
        ok = r.get("ok", True)
        return "O" if ok else "X", str(r.get("detail") or ""), [] if ok else _overlapping(shots, 0.0, 3.0)

    def four_subs():
        sub, sync = rule("subtitle"), rule("sync")
        if sub is None and sync is None:
            return "-", "자막 검사 없음", []
        bad = [(n, r) for n, r in (("subtitle", sub), ("sync", sync)) if r is not None and not r.get("ok", True)]
        if not bad:
            return "O", "폭·싱크 정상" if sync is not None else "폭 정상(싱크 검사 없음)", []
        cuts = sorted({c for _, r in bad for c in r.get("cut_nos", rep.get("failed_cuts") or [])})
        name, r = bad[0]
        first = (r.get("bad") or [{}])[0]
        why = str(first.get("detail") or "불합격")
        if name == "subtitle":
            why = "자막 " + why + (f"(컷 {cuts[0]})" if cuts else "")
        return "X", why, cuts

    def five_sound():
        r = rule("sound")
        if r is None:
            return "-", "소리 검사 없음", []
        return "O" if r.get("ok", True) else "X", str(r.get("detail") or ""), list(r.get("cut_nos") or [])

    items = []
    for i, (name, fn) in enumerate(zip(KPI_NAMES, (one_voice, two_rhythm, three_hook, four_subs, five_sound)), 1):
        try:
            mark, detail, cuts = fn()
        except Exception as e:  # noqa: BLE001
            mark, detail, cuts = "-", f"{type(e).__name__}: {str(e)[:100]}", []
        items.append({"kpi": i, "name": name, "mark": mark, "detail": detail, "cuts": cuts})
    counts = {m: sum(1 for x in items if x["mark"] == m) for m in ("O", "X", "-")}
    marks = " ".join(f"{'①②③④⑤'[x['kpi'] - 1]}{x['mark']}" for x in items)
    notes = [f"{'①②③④⑤'[x['kpi'] - 1]} {x['detail']}" for x in items if x["mark"] != "O"]
    line = " · ".join([f"품질 KPI: {marks} ({counts['O']}/5)", *notes])[:200]
    return {"schema": KPI_SCHEMA, "ok": counts["X"] == 0, "counts": counts, "items": items, "line": line,
            "strict": bool(strict)}


def kpi_save(work, kpi: dict) -> Path | None:
    """work/video_kpi_report.json 원자적 저장. 못 쓰면 조용히 넘어간다."""
    if not work or not kpi:
        return None
    try:
        out = Path(work) / KPI_REPORT_NAME
        out.parent.mkdir(parents=True, exist_ok=True)
        data = {**kpi, "video": kpi.get("video"), "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        tmp = out.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, out)
        return out
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ 모으기
def _overlapping(shots, start: float, end: float) -> list[int]:
    return [cut_no(s, k) for k, s in enumerate(shots or [])
            if s.get("start", 0.0) < end - 0.05 and s.get("start", 0.0) + s.get("dur", 0.0) > start + 0.05]


def _subs(video, srt) -> list[dict]:
    from ai_gateway.quality_gate import find_srt, parse_srt
    if isinstance(srt, list):
        return srt
    p = Path(srt) if srt else find_srt(video)
    return parse_srt(p) if p and Path(p).is_file() else []


def _check_once(video, shots, words, srt, work, expect, probe_fn, frame_fn, sub_style=None, *, strict_kpi=False,
                kpi_profile="default", hook_texts=None, sound_kw=None) -> tuple[dict, list[int]]:
    rules, failed = {}, set()

    def guard(name, fn):
        try:
            rules[name] = fn()
        except Exception as e:  # noqa: BLE001 — 실패-오픈
            rules[name] = {"ok": True, "skipped": True, "detail": f"{type(e).__name__}: {str(e)[:200]}"}

    try:
        subs = _subs(video, srt)
    except Exception:  # noqa: BLE001
        subs = []

    def cuts_rule():
        seg = Path(work) / "seg" if work else None
        if not shots or seg is None or not seg.is_dir():
            return {"ok": True, "skipped": True}
        res = check_cut_lock(shots, seg, _read_manifest(work))
        gone = [c["cut"] for c in res["cuts"] if c["file_hash"] is None]
        failed.update(gone)
        return {"ok": not gone, "skipped": False, "missing": gone, **res}

    def subtitle_rule():
        res = check_subtitle_fit([s["text"] for s in subs], style=sub_style)
        nos = set()
        for b in res["bad"]:
            nos.update(_overlapping(shots, subs[b["index"]]["start"], subs[b["index"]]["end"]))
        failed.update(nos)
        res["cut_nos"] = sorted(nos)
        return res

    def sync_rule():
        res = check_sync(words, subs, media=video)
        nos = set()
        for b in res["bad"]:
            nos.update(_overlapping(shots, b["start"], b["end"]))
        failed.update(nos)
        res["cut_nos"] = sorted(nos)
        return res

    def frames_rule():
        res = (frame_fn or check_frames)(video)
        if not res.get("ok", True):
            for x in [*res.get("black", []), *res.get("freeze", [])]:
                failed.update(_overlapping(shots, x["start"], x["end"]))
        return res

    def rhythm_rule():
        res = check_cut_rhythm(shots, subs, profile=kpi_profile)
        if strict_kpi:
            failed.update(c["cut"] for c in res["long"])
        return res

    def hook_rule():
        res = check_hook(subs, hook_texts)
        if strict_kpi and not res["ok"]:
            failed.update(_overlapping(shots, 0.0, 3.0))
        return res

    def sound_rule():
        res = check_sound(video, **(sound_kw or {}))
        gaps = [*res["silences"], *(res.get("narration") or {}).get("silences", [])]
        nos = sorted({n for x in gaps for n in _overlapping(shots, x["start"], x["end"])})
        res["cut_nos"] = nos
        if strict_kpi:
            failed.update(nos)
        return res

    guard("container", lambda: check_container((probe_fn or probe)(video), expect))
    guard("subtitle", subtitle_rule)
    guard("cuts", cuts_rule)
    guard("sync", sync_rule)
    guard("frames", frames_rule)
    guard("rhythm", rhythm_rule)
    guard("hook", hook_rule)
    guard("sound", sound_rule)
    return rules, sorted(failed)


def precheck_video(video, *, shots=None, words=None, srt=None, work=None, expect="portrait", rerender=None,
                   max_rounds=2, probe_fn=None, frame_fn=None, sub_style: dict | None = None, strict_kpi: bool = False,
                   kpi_profile: str = "default", hook_texts=None, voice_report: dict | None = None,
                   sound_kw: dict | None = None) -> dict:
    rep = {"schema": SCHEMA, "video": str(video), "ok": True, "status": "skipped", "rules": {},
           "failed_cuts": [], "rounds": 0, "reason": ""}
    try:
        limit = min(int(max_rounds), MAX_ROUNDS)
        while True:
            rep["rules"], rep["failed_cuts"] = _check_once(video, shots, words, srt, work, expect, probe_fn, frame_fn,
                                                          sub_style, strict_kpi=strict_kpi,
                                                          kpi_profile=kpi_profile, hook_texts=hook_texts,
                                                          sound_kw=sound_kw)
            bad = [k for k, v in rep["rules"].items()
                   if not v.get("ok", True) and (k not in KPI_ADVISORY or strict_kpi)]
            if not bad or not rerender or not rep["failed_cuts"] or rep["rounds"] >= limit:
                break
            rep["rounds"] += 1
            try:
                res = rerender(list(rep["failed_cuts"]), rep["rounds"])
            except Exception as e:  # noqa: BLE001
                res = {"ok": False, "error": str(e)[:200]}
            if isinstance(res, dict) and res.get("ok") is False:
                rep["rerender_error"] = res.get("error")
                break
        checked = any(not v.get("skipped") for k, v in rep["rules"].items()
                      if k not in KPI_ADVISORY or strict_kpi)
        rep["status"] = "fail" if bad else "pass" if checked else "skipped"
        rep["ok"] = not bad
        rep["reason"] = f"불합격: {', '.join(bad)}" if bad else ""
    except Exception as e:  # noqa: BLE001
        rep.update({"ok": True, "status": "skipped", "reason": f"{type(e).__name__}: {str(e)[:200]}"})
    voice = voice_report if voice_report is not None else load_voice_report(work) if work else None
    kpi = kpi_report(rep, voice=voice, strict=strict_kpi, shots=shots)
    kpi["video"] = str(video)
    rep["kpi"], rep["kpi_line"] = kpi, kpi["line"]
    rep["kpi_failed_cuts"] = sorted({c for x in kpi["items"] if x["mark"] == "X" for c in x["cuts"]})
    if strict_kpi and not kpi["ok"]:
        rep.update({"ok": False, "status": "fail", "reason": "KPI 불합격: " + kpi["line"],
                    "failed_cuts": sorted(set(rep["failed_cuts"]) | set(rep["kpi_failed_cuts"]))})
    return rep


# ------------------------------------------------------------------ manifest
def _read_manifest(work) -> dict:
    try:
        m = json.loads((Path(work) / MANIFEST_NAME).read_text(encoding="utf-8-sig"))
        return m if isinstance(m, dict) and isinstance(m.get("cuts"), list) else {}
    except (OSError, ValueError, TypeError):
        return {}


def locked_cuts(work) -> dict[str, dict]:
    """재사용 가능한(통과) 컷만 {컷 번호 문자열: 항목}."""
    try:
        return {str(e["cut"]): e for e in _read_manifest(work).get("cuts", []) if e.get("status") in REUSABLE}
    except (KeyError, AttributeError, TypeError):
        return {}


def lock_and_save(work, rep: dict, shots=None, seg_dir=None, spec_only: bool = False) -> Path:
    """spec_only: 세그먼트 파일이 없는 렌더러용 — 파일 해시 없이 컷 스펙 해시만 잠근다 (#198)."""
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    seg_dir = Path(seg_dir or work / "seg")
    prev = _read_manifest(work)
    if spec_only:
        res = {"cuts": [{"cut": cut_no(s, k), "spec_hash": cut_spec_hash(s), "file_hash": None, "status": "dirty"}
                        for k, s in enumerate(shots or [])]}
    else:
        res = check_cut_lock(shots or [], seg_dir, prev or None)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for c in res["cuts"]:
        if spec_only:
            c["status"] = ("fail" if c["cut"] in rep.get("failed_cuts", [])
                           else "locked" if rep.get("status") == "pass" else "dirty")
        elif c["file_hash"] is None:
            c["status"] = "missing"
        elif c["cut"] in rep.get("failed_cuts", []):
            c["status"] = "fail"
        elif rep.get("status") == "skipped":
            c["status"] = "dirty"
        elif c["status"] != "locked":
            c["status"] = "pass"
        c["rules"] = {k: ("skipped" if v.get("skipped") else "ok" if v.get("ok", True) else "fail")
                      for k, v in rep.get("rules", {}).items()}
        c["checked_at"] = now
    video = rep.get("video")
    data = {"schema": MANIFEST_SCHEMA, "video": video, "raw_sha256": _sha(video) if video else None,
            "cuts": res["cuts"], "rounds": rep.get("rounds", 0)}
    if spec_only:
        data["mode"] = "spec"
    out = work / MANIFEST_NAME
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, out)
    return out


# ------------------------------------------------------------------ selftest · CLI
def selftest() -> bool:
    good = {"ok": True, "duration": 10.0, "width": 1080, "height": 1920, "fps": 30.0, "has_audio": True,
            "audio_codec": "aac", "audio_channels": 2, "error": None}
    clean = {"ok": True, "skipped": False, "black": [], "freeze": []}
    black = {"ok": False, "skipped": False, "black": [{"start": 0.0, "end": 1.0}], "freeze": []}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "seg").mkdir()
        shots = [{"i": i, "start": i * 1.0, "dur": 1.0, "visual": "a", "move": "zoom_in", "kb": {"z0": 1}}
                 for i in range(2)]
        for n in (1, 2):
            (work / "seg" / f"seg_{n:03d}.mp4").write_bytes(b"seg%d" % n)

        def run(pr=good, fr=clean, **kw):
            return precheck_video(work / "v.mp4", shots=shots, work=work, srt=kw.pop("srt", []),
                                  probe_fn=lambda _: pr, frame_fn=lambda _: fr, **kw)

        first = run()
        lock_and_save(work, first, shots)
        (work / "seg" / "seg_002.mp4").write_bytes(b"changed")
        calls: list = []
        looped = run(fr=black, rerender=lambda cuts, r: calls.append(r))
        long_sub = [{"start": 0.0, "end": 1.0, "text": "가" * 30}]
        results = {
            "정상 통과": first["status"] == "pass",
            "60초 fail": run({**good, "duration": 60.0})["status"] == "fail",
            "검은 화면 fail": run(fr=black)["status"] == "fail",
            "자막 폭 초과 fail": not run(srt=long_sub)["rules"]["subtitle"]["ok"],
            "바뀐 컷만 dirty": check_cut_lock(shots, work / "seg", _read_manifest(work))["dirty"] == [2],
            "2라운드 정지": calls == [1, 2] and looped["rounds"] == 2,
        }

        def snd(args):
            return subprocess.CompletedProcess(args, 0, "", "Duration: 00:00:10.00,\nsilence_start: 3\n"
                                               "silence_end: 4\nmean_volume: -16.0 dB\nmax_volume: -2.0 dB\n")

        slow = [{"i": 0, "start": 0.0, "dur": 6.2}, {"i": 1, "start": 6.2, "dur": 3.0}]
        loose = precheck_video(work / "v.mp4", shots=slow, srt=[], probe_fn=lambda _: good,
                               frame_fn=lambda _: clean, hook_texts=["이거 하나면 끝"], sound_kw={"run": snd})
        tight = precheck_video(work / "v.mp4", shots=slow, srt=[], probe_fn=lambda _: good,
                               frame_fn=lambda _: clean, hook_texts=["이거 하나면 끝"], sound_kw={"run": snd},
                               strict_kpi=True)
        results.update({
            "컷 리듬 정체 컷": not check_cut_rhythm(slow)["ok"],
            "훅 숫자 감지": check_hook(hook_texts=["1,330원"])["ok"],
            "중간 무음 fail": not check_sound(work / "v.mp4", run=snd)["ok"],
            "KPI 5항목·한 줄": len(loose["kpi"]["items"]) == 5 and loose["kpi_line"].startswith("품질 KPI:"),
            "KPI 는 기본 통과": loose["ok"] and loose["status"] == "pass",
            "strict_kpi 불합격": not tight["ok"] and tight["status"] == "fail" and 1 in tight["failed_cuts"],
        })
    for name, ok in results.items():
        print(f"  {'OK' if ok else 'NG'} {name}")
    ok = all(results.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="?")
    ap.add_argument("--cuts", help="shots JSON (목록 또는 {\"shots\": [...]})")
    ap.add_argument("--work", help="seg/·video_manifest.json 폴더")
    ap.add_argument("--expect", choices=list(SIZES), default="portrait")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if a.selftest:
        return 0 if selftest() else 1
    if not a.video:
        ap.error("영상 경로가 필요합니다")
    shots = None
    if a.cuts:
        data = json.loads(Path(a.cuts).read_text(encoding="utf-8-sig"))
        shots = data.get("shots") if isinstance(data, dict) else data
    rep = precheck_video(a.video, shots=shots, work=a.work, expect=a.expect)
    if a.work and shots:
        lock_and_save(a.work, rep, shots)
    print("RESULT " + json.dumps(rep, ensure_ascii=False, default=str))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
