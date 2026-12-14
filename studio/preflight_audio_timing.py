"""#296 렌더 전 오디오 길이 사전검증 — 추정이 아니라 실제 TTS 길이를 잰다.

  python -m studio.preflight_audio_timing --script work/stats_06_jp_rates/script.json --profile longform [--mode sample] [--dry-run] [--json]

종료코드: 0 통과 · 6 범위 밖(대본 수정 필요) · 4 입력 오류 · 5 측정 불가(경고 후 진행)
목표 구간의 정본은 studio/presets/audio_targets.json. 게이트 임계값(0.18·0.80·0.20·0.65)은 건드리지 않는다.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sys
import time
import wave
from pathlib import Path
from typing import Callable

from studio.core.paths import ROOT

SCHEMA = "preflight_v1"
TARGETS_PATH = Path(__file__).with_name("presets") / "audio_targets.json"
MODES = ("auto", "cached", "sample", "full", "measured")
EXIT_OK, EXIT_FAIL, EXIT_INPUT, EXIT_UNMEASURABLE = 0, 6, 4, 5
BAND_MIN = 0.03
EDGE_MARGIN = 0.05               # auto: 추정이 min·max 의 ±5% 안이면 full 로 1회 재확인
CACHED_COVERAGE = 0.90
SAMPLE_N = 10
SHORTS_GAP_S = 0.4               # 챕터 없는 대본(쇼츠)의 문장 간 쉼 근사 — 실제 쉼은 measured 로 넘긴다
_LONGFORM_FALLBACK = {"LEAD_S": 0.8, "GAP_S": 0.4, "CH_GAP_S": 1.0}
_SENT_SPLIT = r"(?<=[.?!？])\s+"


def log(msg: str) -> None:
    print(f"[preflight] {msg}", flush=True)


def load_targets(path: Path | None = None) -> dict:
    return json.loads(Path(path or TARGETS_PATH).read_text(encoding="utf-8-sig"))["profiles"]


def layout_constants() -> dict:
    """longform_render 의 LEAD_S·GAP_S·CH_GAP_S. 무거운 모듈을 import 하지 않고 소스에서 읽는다(테스트가 import 값과 일치를 확인)."""
    try:
        src = (ROOT / "stats_longform" / "longform_render.py").read_text(encoding="utf-8")
        m = re.search(r"^GAP_S, CH_GAP_S, LEAD_S = ([\d.]+), ([\d.]+), ([\d.]+)", src, re.M)
        return {"GAP_S": float(m[1]), "CH_GAP_S": float(m[2]), "LEAD_S": float(m[3])}
    except (OSError, TypeError):
        return dict(_LONGFORM_FALLBACK)


# ---------------------------------------------------------------- 입력 해석
def split_sentences(text: str) -> list[str]:
    out = []
    for line in (text or "").split("\n"):
        out += [s.strip() for s in re.split(_SENT_SPLIT, line.strip()) if s.strip()]
    return out


def parse_input(src, name: str | None = None) -> dict:
    """{"name","chapters":[{"id","sentences":[...]}], "work": Path|None}. 입력 오류는 ValueError."""
    work = None
    if isinstance(src, (str, Path)) and not (isinstance(src, str) and "\n" in src) and Path(str(src)).suffix == ".json":
        p = Path(src)
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise ValueError(f"대본을 읽을 수 없음: {p} ({type(e).__name__})") from e
        work = p.parent
        name = name or (data.get("name") if isinstance(data, dict) else None) or p.parent.name
    else:
        data = src
    if isinstance(data, dict) and data.get("chapters"):
        chs = [{"id": c.get("id", f"ch{i + 1}"), "sentences": split_sentences(c.get("narration", ""))}
               for i, c in enumerate(data["chapters"])]
    elif isinstance(data, dict) and data.get("beats"):
        chs = [{"id": "all", "sentences": [b[0] if isinstance(b, (list, tuple)) else str(b) for b in data["beats"]]}]
    elif isinstance(data, dict) and data.get("narration"):
        chs = [{"id": "all", "sentences": split_sentences(re.sub(r"\n+", "\n", data["narration"]))}]
    elif isinstance(data, (list, tuple)):
        chs = [{"id": "all", "sentences": [str(x) for x in data if str(x).strip()]}]
    elif isinstance(data, str) and data.strip():
        chs = [{"id": "all", "sentences": split_sentences(data)}]
    else:
        raise ValueError("대본에 chapters/beats/narration 이 없음")
    if not any(c["sentences"] for c in chs):
        raise ValueError("문장이 0개")
    return {"name": name or (data.get("name") if isinstance(data, dict) else None), "chapters": chs, "work": work,
            "chaptered": isinstance(data, dict) and bool(data.get("chapters"))}


def _nchars(s: str) -> int:
    return len(re.sub(r"\s", "", s))


def default_probe(path: Path) -> float:
    path = Path(path)
    if path.suffix.lower() == ".wav":
        with wave.open(str(path)) as w:
            return w.getnframes() / w.getframerate()
    import subprocess
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, timeout=30)
    return float(r.stdout.strip())


def default_synthesize(text: str, out: Path) -> float:
    from ai_gateway import econ_voice
    r = econ_voice.speak(text, out)
    if not r.get("ok"):
        raise RuntimeError(str(r.get("error"))[:120])
    return float(r["seconds"])


# ---------------------------------------------------------------- 길이 합산
def _overhead(parsed: dict, lay: dict) -> float:
    """문장 사이 쉼·앞뒤 여백(음성 길이 제외). make_voice 와 같은 식."""
    n_sent = sum(len(c["sentences"]) for c in parsed["chapters"])
    if parsed["chaptered"]:
        n_ch = len(parsed["chapters"])
        return lay["LEAD_S"] + n_sent * lay["GAP_S"] + (n_ch - 1) * (lay["CH_GAP_S"] - lay["GAP_S"]) + 1.2
    return n_sent * SHORTS_GAP_S


def _find_wav(vd: Path, cid: str, i: int, probe) -> float | None:
    cands = sorted(vd.glob(f"{cid}_{i:03d}_48k_x*.wav")) or ([vd / f"{cid}_{i:03d}.wav"] if (vd / f"{cid}_{i:03d}.wav").exists() else [])
    if not cands:
        return None
    try:
        return float(probe(cands[0]))
    except Exception:       # noqa: BLE001
        return None


def _cached_durations(parsed: dict, root: Path, probe, engine_dir: str | None = None) -> tuple[list[list[float | None]], str]:
    work = parsed["work"] or (root / "work" / (parsed["name"] or ""))
    dirs = [work / "voice" / engine_dir] if engine_dir else [work / "voice" / "sunhi", work / "voice" / "qwen"]
    best, best_hits = None, -1
    for vd in dirs:
        if not vd.is_dir():
            continue
        rows = [[_find_wav(vd, c["id"], i, probe) for i in range(len(c["sentences"]))] for c in parsed["chapters"]]
        hits = sum(1 for r in rows for x in r if x is not None)
        if hits > best_hits:
            best, best_hits, eng = rows, hits, vd.name
    if best is None:
        return [[None] * len(c["sentences"]) for c in parsed["chapters"]], ""
    return best, {"sunhi": "edge_sunhi", "qwen": "qwen3_tts"}.get(eng, eng)


def _judge(total: float, band: tuple[float, float], prof: dict) -> tuple[str, str, bool]:
    """(verdict, reason, straddle). 밴드 전체가 범위 밖일 때만 fail."""
    lo, hi = band
    mn, mx, hard = prof["min"], prof["max"], prof.get("hard_max")
    if hard is not None and total > hard:
        return "fail", f"{total:.1f}초 — 절대 상한 {hard:g}초 초과 — 대본을 {total - hard:.1f}초 이상 줄이세요", False
    if lo > mx:
        return "fail", f"{total:.1f}초 ({mn:g}~{mx:g}초 밖) — 대본을 {lo - mx:.1f}초 이상 줄이세요", False
    if hi < mn:
        return "fail", f"{total:.1f}초 ({mn:g}~{mx:g}초 밖) — 대본을 {mn - hi:.1f}초 이상 늘리세요", False
    straddle = lo < mn or hi > mx
    return "pass", ("경계에 걸침 — full 재확인 권장" if straddle else ""), straddle


def _atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def check(script_or_order, *, profile: str, mode: str = "auto", total: float | None = None,
          spoken: Callable[[str], str] | None = None,
          synthesize: Callable[[str, Path], float] | None = None,
          probe: Callable[[Path], float] | None = None,
          root: Path | None = None, name: str | None = None, dry_run: bool = False,
          cues: list | None = None, alert: bool = False, targets_path: Path | None = None,
          work: Path | None = None) -> dict:
    """길이를 재서 preflight_v1 dict 를 돌려준다. 예외는 밖으로 던지지 않는다(입력 오류만 verdict=error)."""
    t0 = time.time()
    root = Path(root) if root else ROOT
    res: dict = {"schema": SCHEMA, "profile": profile, "mode": mode, "ok": True, "total_sec": None, "band": None,
                 "min": None, "max": None, "verdict": "unknown", "reason": "", "sentences": 0, "chars": 0,
                 "cps": None, "engine": "", "note": "", "report_path": "", "elapsed_sec": 0.0, "dry_run": bool(dry_run)}
    try:
        prof = load_targets(targets_path)[profile]
        res["min"], res["max"] = prof["min"], prof["max"]
        try:
            parsed = parse_input(script_or_order, name)
        except ValueError:
            if mode != "measured":          # 실측 총길이를 받은 경우엔 대본이 없어도 판정할 수 있다
                raise
            parsed = {"name": name, "chapters": [{"id": "all", "sentences": []}], "work": None, "chaptered": False}
        if work:
            parsed["work"] = Path(work)
            parsed["name"] = parsed["name"] or Path(work).name
    except (KeyError, ValueError, OSError) as e:
        res.update(verdict="error", ok=bool(dry_run), reason=f"입력 오류: {type(e).__name__}: {str(e)[:120]}")
        return _finish(res, None, root, t0, alert, dry_run)
    spk = spoken or _default_spoken()
    probe = probe or default_probe
    lay = layout_constants()
    sents = [s for c in parsed["chapters"] for s in c["sentences"]]
    spoken_s = [spk(s) for s in sents]
    res["sentences"], res["chars"] = len(sents), sum(_nchars(s) for s in spoken_s)
    try:
        _measure(res, parsed, spoken_s, prof, mode, total, synthesize or default_synthesize, probe, root, lay, spk)
    except Exception as e:      # noqa: BLE001  # 파이프라인을 죽이지 않는다
        res.update(verdict="unknown", reason=f"측정 불가: {type(e).__name__}: {str(e)[:120]}")
        return _finish(res, parsed, root, t0, alert, dry_run)
    verdict, reason, straddle = _judge(res["total_sec"], tuple(res["band"]), prof)
    res.update(verdict=verdict, reason=reason, recheck=("full" if straddle and res["mode"] != "full" else ""))
    if verdict == "fail" and not prof.get("block", True):
        res.update(verdict="pass", warning=reason, reason=reason)
    if cues and (res["verdict"] == "fail" or res.get("warning")):
        res["longest_cues"] = _longest(cues)
    return _finish(res, parsed, root, t0, alert, dry_run)


def _default_spoken() -> Callable[[str], str]:
    from studio import phonetic_normalizer as pn
    return pn.to_spoken


def _longest(cues: list, k: int = 3) -> list:
    rows = []
    for i, c in enumerate(cues, 1):
        try:
            rows.append({"beat": i, "sec": round(float(c["end"]) - float(c["start"]), 2),
                         "text": str(c.get("text", ""))[:30]})
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(rows, key=lambda r: -r["sec"])[:k]


def _measure(res, parsed, spoken_s, prof, mode, total, synthesize, probe, root, lay, spk) -> None:
    if mode not in MODES:
        raise ValueError(f"mode={mode}")
    over = _overhead(parsed, lay)
    if mode == "measured":
        if total is None:
            raise ValueError("measured 는 total 이 필요")
        res.update(mode="measured", total_sec=round(float(total), 2), band=[round(float(total), 2)] * 2, cps=None)
        return
    nsent = len(spoken_s)
    rows, eng = _cached_durations(parsed, root, probe)
    flat = [x for r in rows for x in r]
    hits = [x for x in flat if x is not None]
    coverage = len(hits) / max(1, nsent)
    chars = [_nchars(s) for s in spoken_s]
    if mode in ("auto", "cached") and coverage >= CACHED_COVERAGE:
        known_c = sum(c for c, d in zip(chars, flat) if d is not None)
        cps = known_c / max(1e-9, sum(hits))
        speech = sum(hits) + sum(c / cps for c, d in zip(chars, flat) if d is None)
        res.update(mode="cached", total_sec=round(speech + over, 2), band=[round(speech * 0.99 + over, 2), round(speech * 1.01 + over, 2)],
                   cps=round(cps, 3), engine=eng, note=f"기존 wav {len(hits)}/{nsent}개")
        return
    if mode == "cached":
        raise RuntimeError(f"캐시 wav 부족 {len(hits)}/{nsent}")
    try:
        if mode == "full":
            _full(res, spoken_s, synthesize, root, parsed, over)
            return
        est = _sample(res, spoken_s, chars, synthesize, root, parsed, over)
        if mode == "auto" and _near_edge(est, prof):
            log(f"추정 {est:.1f}초가 경계 ±{EDGE_MARGIN:.0%} 안 → 전 문장 합성으로 재확인")
            _full(res, spoken_s, synthesize, root, parsed, over)
    finally:
        shutil.rmtree(_tmp_dir(root, parsed), ignore_errors=True)


def _near_edge(total: float, prof: dict) -> bool:
    return any(abs(total - b) <= b * EDGE_MARGIN for b in (prof["min"], prof["max"]))


def _pick(chars: list[int], n: int = SAMPLE_N) -> list[int]:
    k = len(chars)
    if k <= n:
        return list(range(k))
    pick = {0, k // 2, k - 1} | set(sorted(range(k), key=lambda i: -chars[i])[:3])
    step = k / (n + 1)
    i = 1
    while len(pick) < n and i <= n + 1:
        pick.add(min(k - 1, int(i * step)))
        i += 1
    return sorted(pick)


def _tmp_dir(root: Path, parsed: dict) -> Path:
    d = root / "work" / (parsed["name"] or "_preflight") / "_preflight_tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sample(res, spoken_s, chars, synthesize, root, parsed, over) -> float:
    idx = _pick(chars)
    d = _tmp_dir(root, parsed)
    durs = [float(synthesize(spoken_s[i], d / f"s{i:04d}.wav")) for i in idx]
    sc = sum(chars[i] for i in idx)
    cps = sc / max(1e-9, sum(durs))
    resid = [abs(chars[i] / cps - dur) / max(dur, 1e-9) for i, dur in zip(idx, durs)]
    rel = max(BAND_MIN, sum(resid) / len(resid))
    speech = sum(chars) / cps
    res.update(mode="sample", total_sec=round(speech + over, 2),
               band=[round(speech * (1 - rel) + over, 2), round(speech * (1 + rel) + over, 2)],
               cps=round(cps, 3), engine="edge_sunhi", note=f"표본 {len(idx)}문장 · 밴드 ±{rel:.1%}")
    return res["total_sec"]


def _full(res, spoken_s, synthesize, root, parsed, over) -> None:
    d = _tmp_dir(root, parsed)
    durs = [float(synthesize(s, d / f"f{i:04d}.wav")) for i, s in enumerate(spoken_s)]
    chars = sum(_nchars(s) for s in spoken_s)
    res.update(mode="full", total_sec=round(sum(durs) + over, 2), band=[round(sum(durs) + over, 2)] * 2,
               cps=round(chars / max(1e-9, sum(durs)), 3), engine="edge_sunhi", note=f"전 문장 {len(durs)}개 합성")


def _finish(res: dict, parsed, root: Path, t0: float, alert: bool, dry_run: bool) -> dict:
    res["elapsed_sec"] = round(time.time() - t0, 1)
    res["ok"] = bool(dry_run) or res["verdict"] != "fail"
    nm = (parsed or {}).get("name")
    if nm:
        try:
            p = (parsed["work"] if parsed.get("work") else root / "work" / nm) / "preflight.json"
            _atomic_write(p, res)
            try:
                res["report_path"] = p.relative_to(root).as_posix()
            except ValueError:
                res["report_path"] = str(p)
            _atomic_write(p, res)
        except OSError:
            pass
    if alert and not dry_run and res["verdict"] == "fail":
        try:
            from studio import alerts
            alerts.record(kind="preflight_failed", subject=nm or "unknown", reason=res["reason"][:160],
                          report_path=res["report_path"], source="preflight")
        except Exception:       # noqa: BLE001
            pass
    return res


def exit_code(res: dict) -> int:
    v = res["verdict"]
    if res.get("dry_run"):
        return EXIT_OK
    return {"pass": EXIT_OK, "fail": EXIT_FAIL, "error": EXIT_INPUT}.get(v, EXIT_UNMEASURABLE)


def enforce(script_or_order, *, profile: str, no_preflight: bool = False, **kw) -> tuple[int, dict | None]:
    """진입점용: 로그 + 알림 포함. 끄면 (0, None). fail 만 6, unknown 은 경고 후 0."""
    if no_preflight or os.environ.get("SHORTS_PREFLIGHT", "1").strip() == "0":
        return 0, None
    res = check(script_or_order, profile=profile, alert=True, **kw)
    t = res["total_sec"]
    head = f"{t:.1f}초 ({res['min']:g}~{res['max']:g}초)" if t is not None else "측정 불가"
    if res["verdict"] == "fail":
        log(head + " — " + res["reason"])
        for c in res.get("longest_cues") or []:
            log(f"  비트 {c['beat']}: {c['sec']}초 · {c['text']}")
        return EXIT_FAIL, res
    if res["verdict"] in ("unknown", "error"):
        log(f"경고: {res['reason']} — 사전검증 없이 진행")
    elif res.get("warning"):
        log(f"경고: {res['warning']}")
    else:
        log(f"{head} 통과 [{res['mode']}]")
    return EXIT_OK, res


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:       # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(prog="python -m studio.preflight_audio_timing")
    ap.add_argument("--script", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--mode", default="auto", choices=MODES)
    ap.add_argument("--total", type=float, default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    res = check(a.script, profile=a.profile, mode=a.mode, total=a.total, dry_run=a.dry_run)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    t = res["total_sec"]
    if res["verdict"] == "fail":
        log(res["reason"])
    elif t is not None:
        log(f"{t:.1f}초 · 밴드 {res['band'][0]:.1f}~{res['band'][1]:.1f}초 · {res['verdict']} [{res['mode']}]")
    else:
        log(res["reason"])
    return exit_code(res)


if __name__ == "__main__":
    sys.exit(main())
