"""렌더 뒤 영상 5대 경량 사전 검증 + video_manifest.json 컷 잠금 (작업 지시서 #197 C). voice_precheck 의 자매 모듈.

5룰: container(ffprobe) · subtitle(Pillow 폭) · cuts(sha256) · sync(이미 있는 단어 타임스탬프) · frames(ffmpeg).
AI·GPU·네트워크 없음. 검사를 못 하면 막지 않는다(skipped).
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
def check_sync(words, subtitles, max_off: float = 0.2) -> dict:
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
            elif s["end"] > last + 0.5 + 0.002:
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


def _check_once(video, shots, words, srt, work, expect, probe_fn, frame_fn,
                sub_style=None) -> tuple[dict, list[int]]:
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
        for b in res["bad"]:
            failed.update(_overlapping(shots, subs[b["index"]]["start"], subs[b["index"]]["end"]))
        return res

    def sync_rule():
        res = check_sync(words, subs)
        for b in res["bad"]:
            failed.update(_overlapping(shots, b["start"], b["end"]))
        return res

    def frames_rule():
        res = (frame_fn or check_frames)(video)
        if not res.get("ok", True):
            for x in [*res.get("black", []), *res.get("freeze", [])]:
                failed.update(_overlapping(shots, x["start"], x["end"]))
        return res

    guard("container", lambda: check_container((probe_fn or probe)(video), expect))
    guard("subtitle", subtitle_rule)
    guard("cuts", cuts_rule)
    guard("sync", sync_rule)
    guard("frames", frames_rule)
    return rules, sorted(failed)


def precheck_video(video, *, shots=None, words=None, srt=None, work=None, expect="portrait", rerender=None,
                   max_rounds=2, probe_fn=None, frame_fn=None, sub_style: dict | None = None) -> dict:
    rep = {"schema": SCHEMA, "video": str(video), "ok": True, "status": "skipped", "rules": {},
           "failed_cuts": [], "rounds": 0, "reason": ""}
    try:
        limit = min(int(max_rounds), MAX_ROUNDS)
        while True:
            rep["rules"], rep["failed_cuts"] = _check_once(video, shots, words, srt, work, expect, probe_fn, frame_fn,
                                                          sub_style)
            bad = [k for k, v in rep["rules"].items() if not v.get("ok", True)]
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
        checked = any(not v.get("skipped") for v in rep["rules"].values())
        rep["status"] = "fail" if bad else "pass" if checked else "skipped"
        rep["ok"] = not bad
        rep["reason"] = f"불합격: {', '.join(bad)}" if bad else ""
    except Exception as e:  # noqa: BLE001
        rep.update({"ok": True, "status": "skipped", "reason": f"{type(e).__name__}: {str(e)[:200]}"})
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
