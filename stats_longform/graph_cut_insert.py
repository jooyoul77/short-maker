"""issue_short 주문서 `graph_cut` → 9:16 배경 영상 삽입 브리지 (#243).

주문서(JSON)의 `graph_cut` 블록 하나로 `studio/tools/graph_cut.py`(Manim, MIT) 3초 컷을 렌더해
지정한 컷(beat)의 배경 영상으로 깔아 준다. 렌더 루프는 `shorts_02.render` 가 맡고, 이 모듈은
① 계획(어느 컷·몇 초) ② 렌더 호출 ③ 프레임 공급만 한다.

원칙(작업 지시서 #243)
- `graph_cut` 지정이 없으면 호출되지 않는다 — 기존 경로 100% 그대로.
- Manim 미설치·렌더 실패·숫자 게이트 불일치는 **전부 기존 카드로 폴백**한다(렌더 중단 금지).
  예외는 밖으로 던지지 않고 `prepare()` 가 None 을 돌려준다.
- TTS·자막·숫자 잠금 게이트·앵커는 건드리지 않는다. 이 모듈은 음성 파일을 읽지도 쓰지도 않는다.

주문서 예 (payload 안)
  "graph_cut": {"beat": 6, "title": "코스피", "subtitle": "12월 11일 마감",
                "prev": 5351.09, "close": 5064.32, "date_label": "전일",
                "source": "출처 · 연합뉴스 2026.12.11"}
  · beat: 1부터 세는 컷 번호(그 컷의 배경이 그래프 컷이 된다. 그 컷의 카드는 그리지 않는다)
  · prev·close 필수, delta·pct 는 생략하면 계산. 넣으면 계산값과 일치해야 한다(불일치 = 폴백)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("title", "subtitle", "date_label", "close_label", "prev", "close", "delta", "pct", "source", "unit")
CTA_SEC = 3.0                      # 마지막 3초는 CTA — 그래프는 그 앞까지만 깐다
MIN_BEAT_SEC = 3.0                 # 이보다 짧은 컷은 그래프를 그 길이에 맞춰 조금 빠르게 줄인다
FIT_MIN_SEC = 0.9                  # 더 줄이면 너무 빨라진다 — 이 아래로는 줄이지 않고 그대로 쓴다
FIT_HOLD_SEC = 0.15                # 마지막 장면을 보여 줄 여유
TIMEOUT = 900                      # 첫 실행은 venv 설치까지 포함될 수 있다


def log_default(m):
    print(m)


# ── 계획 ────────────────────────────────────────────────────────────────
def span(plan: dict | None, cues: list[dict], total: float | None = None,
         cta_sec: float = CTA_SEC) -> tuple[float, float] | None:
    """그래프 컷을 깔 구간(초). 컷 시작 ~ 다음 컷 시작(마지막 컷이면 +0.35초). CTA 앞에서 자른다."""
    if not plan or not cues:
        return None
    i = plan.get("beat")
    if not isinstance(i, int) or i < 0 or i >= len(cues):
        return None
    start = float(cues[i]["start"])
    end = float(cues[i + 1]["start"]) if i + 1 < len(cues) else float(cues[i]["end"]) + 0.35
    if total is not None:
        end = min(end, float(total) - float(cta_sec))
    return (start, end) if end > start + 0.05 else None


def _data_for(spec: dict, cues: list[dict] | None, beat: int | None, sub_lines, log) -> dict:
    """주문서 graph_cut 블록 → graph_cut.py 데이터. 자막 2줄과 겹치면 출처 줄을 뺀다."""
    data = {k: spec[k] for k in FIELDS if spec.get(k) is not None}
    if cues and beat is not None and data.get("source") and sub_lines is not None:
        try:
            if len(sub_lines(cues[beat]["text"])) >= 2:
                log("그래프 컷: 자막이 2줄이라 출처 줄을 뺍니다(상단 출처 배지가 대신합니다)")
                data["source"] = ""
        except Exception:      # noqa: BLE001 — 자막 계산 실패는 폴백 사유가 아니다
            pass
    return data


def _number_hint(data: dict, cues: list[dict], beat: int, log) -> None:
    """그래프 숫자가 그 컷의 대사·카드에 있는지 확인(경고만 — 막지 않는다)."""
    try:
        from ai_gateway.fact_check import extract_numbers
        c = cues[beat]
        text = " ".join([str(c.get("text") or "")] + [str(x) for x in (c.get("card") or ())])
        vals = [x["value"] for x in extract_numbers(text)]
        miss = [k for k in ("close",) if not any(abs(v - float(data[k])) < 0.005 for v in vals)]
        if miss:
            log(f"그래프 컷: '{data['title']}' 숫자가 {beat + 1}번 컷 대사·카드에 없습니다(화면에만 표시)")
    except Exception:          # noqa: BLE001
        pass


# ── 렌더 ────────────────────────────────────────────────────────────────
def python_for_manim() -> str | None:
    """Manim 이 깔린 파이썬. GRAPH_CUT_PYTHON > 격리 venv > 현재 파이썬 순."""
    env = os.environ.get("GRAPH_CUT_PYTHON")
    if env:
        return env if Path(env).is_file() else None
    for rel in ("output/graphcut_241/.venv", "output/graphcut/.venv", ".venv-graphcut"):
        base = ROOT / rel
        for sub in (("Scripts", "python.exe"), ("bin", "python")):
            cand = base.joinpath(*sub)
            if cand.is_file():
                return str(cand)
    return sys.executable


def prepare(spec: dict, cues: list[dict], work: Path, log=log_default, sub_lines=None,
            timeout: int = TIMEOUT, total: float | None = None) -> dict | None:
    """graph_cut 블록 → {"beat","mp4","duration","figures","data"} 또는 None(폴백). 예외 없음."""
    try:
        from studio.tools import graph_cut as gc
        beat = int(spec.get("beat") or 1) - 1
        if not 0 <= beat < len(cues):
            raise ValueError(f"beat {beat + 1} 이 컷 수({len(cues)}) 밖입니다")
        data = _data_for(spec, cues, beat, sub_lines, log)
        d, fig = gc.check(data)                     # 숫자 게이트 — 여기서 막히면 카드로 폴백
        _number_hint(d, cues, beat, log)
        py = python_for_manim()
        if py is None:
            raise RuntimeError("Manim 파이썬을 찾지 못했습니다(GRAPH_CUT_PYTHON 또는 격리 venv 필요)")
        out = Path(work) / "graph_cut"
        out.mkdir(parents=True, exist_ok=True)
        spec_file = out / "data.json"
        spec_file.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        argv = [str(py), str(ROOT / "studio" / "tools" / "graph_cut.py"),
                "--data", str(spec_file), "--out", str(out), "--out-name", "graph_cut"]
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env.pop("PYTHONPATH", None)
        r = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=env, timeout=timeout, shell=False)
        if r.returncode != 0:
            tail = ((r.stdout or "") + "\n" + (r.stderr or "")).strip().splitlines()
            raise RuntimeError(f"graph_cut 종료 코드 {r.returncode}: " + " / ".join(tail[-3:]))
        mp4 = out / "graph_cut.mp4"
        info = json.loads((out / "graph_cut_probe.json").read_text(encoding="utf-8-sig"))
        dur = float(info.get("duration_s") or 0)
        if not mp4.is_file():
            raise RuntimeError("graph_cut.mp4 가 없습니다")
        if dur <= 0 or dur > 3.05 or info.get("width") != 1080 or info.get("height") != 1920:
            raise RuntimeError(f"그래프 컷 규격 불일치({dur}초 {info.get('width')}x{info.get('height')})")
        sp = span({"beat": beat}, cues, total, cta_sec=CTA_SEC)      # 깔릴 구간
        avail = (sp[1] - sp[0]) if sp else float(cues[beat]["end"] - cues[beat]["start"])
        mp4, dur = fit_duration(mp4, dur, avail, log)                   # 컷이 짧으면 마지막 장면까지 보이게 줄인다
        log(f"그래프 컷: {beat + 1}번 컷 배경 · {dur:.2f}초(구간 {avail:.2f}초) · "
            f"{fig['prev']} → {fig['close']} ({fig['pct']})")
        return {"beat": beat, "mp4": mp4, "duration": dur, "figures": fig,
                "data": {k: d[k] for k in ("title", "subtitle", "prev", "close", "delta", "pct")}}
    except Exception as e:      # noqa: BLE001 — 폴백이 계약이다
        log(f"그래프 컷 생략(폴백 카드): {type(e).__name__}: {str(e)[:240]}")
        return None


def fit_duration(mp4: Path, duration: float, avail: float, log=log_default) -> tuple[Path, float]:
    """컷이 그래프보다 짧으면 setpts 로 같은 동작을 그 길이에 맞춰 줄인다(마지막 장면까지 보이게).

    avail(깔릴 구간) ≥ duration 이면 그대로. 부족분이 작으면(빠르게 줄여도 되는 범위) 줄이고,
    그보다 심하면(0.9초 미만) 줄이지 않고 그대로 쓴다 — 판단은 부르는 쪽 로그로 남긴다.
    """
    target = max(FIT_MIN_SEC, float(avail) - FIT_HOLD_SEC)
    if duration <= target + 0.05:
        if float(avail) < MIN_BEAT_SEC:
            log(f"그래프 컷: 구간이 {avail:.2f}초로 짧아 그대로 씁니다(마지막 장면 {max(0.0, avail - duration):.2f}초)")
        return mp4, round(float(duration), 3)
    factor = round(float(duration) / target, 3)
    out = Path(mp4).with_name("graph_cut_fit.mp4")
    exe = shutil.which("ffmpeg")
    if not exe:
        log("그래프 컷: ffmpeg 가 없어 길이를 줄이지 못했습니다")
        return mp4, round(float(duration), 3)
    r = subprocess.run([exe, "-y", "-v", "error", "-i", str(mp4), "-an",
                        "-filter:v", f"setpts=PTS/{factor}", "-r", "30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out.is_file():
        log(f"그래프 컷: 길이 줄이기 실패({(r.stderr or '').strip()[-120:]}) — 원본 사용")
        return mp4, round(float(duration), 3)
    got = probe_seconds(out) or target
    log(f"그래프 컷: 구간 {avail:.2f}초에 맞춰 {duration:.2f}→{got:.2f}초로 줄였습니다(마지막 장면까지)")
    return out, round(got, 3)


def probe_seconds(mp4: Path) -> float | None:
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return float((r.stdout or "").strip())
    except ValueError:
        return None


def dry_run_line(spec: dict, log=log_default) -> str:
    """--dry-run 한 줄: Manim 없이 숫자 게이트만 확인한다."""
    try:
        from studio.tools import graph_cut as gc
        d, fig = gc.check(_data_for(spec, None, None, None, log))
        return (f"[dry-run] 그래프 컷: {int(spec.get('beat') or 1)}번 컷 배경 · {gc.SECONDS}초 · "
                f"{d['title']} {fig['prev']} → {fig['close']} ({fig['pct']}) · Manim 렌더는 실행 시")
    except Exception as e:      # noqa: BLE001
        return f"[dry-run] 그래프 컷: 무효 — {e} (실행 시 카드로 폴백)"


class GraphFrames:
    """그래프 컷 mp4 → RGB 프레임 스트림(ffmpeg). 프레임이 끝나면 마지막 장면을 유지한다."""

    def __init__(self, mp4, width: int = 1080, height: int = 1920, fps: int = 30):
        self.size = (int(width), int(height))
        self.fps = int(fps)
        self.frame_bytes = self.size[0] * self.size[1] * 3
        self._i = -1
        self._last: bytes | None = None
        self._proc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-i", str(mp4), "-an", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{self.size[0]}x{self.size[1]}", "-r", str(self.fps), "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, shell=False)

    def at(self, index: int) -> bytes | None:
        index = max(0, int(index))
        while self._i < index:
            out = self._proc.stdout
            buf = out.read(self.frame_bytes) if out is not None else b""
            if not buf or len(buf) < self.frame_bytes:
                return self._last
            self._last, self._i = buf, self._i + 1
        return self._last

    def image(self, index: int) -> Image.Image | None:
        buf = self.at(index)
        return Image.frombytes("RGB", self.size, buf) if buf else None

    def close(self) -> None:
        try:
            if self._proc.stdout is not None:
                self._proc.stdout.close()
        except Exception:       # noqa: BLE001
            pass
        try:
            self._proc.kill()
        except Exception:       # noqa: BLE001
            pass
        try:
            self._proc.wait(timeout=5)
        except Exception:       # noqa: BLE001
            pass
