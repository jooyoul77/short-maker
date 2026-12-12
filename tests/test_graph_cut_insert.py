"""#243 그래프 컷 삽입 브리지 — 구간·폴백·프레임 공급·렌더 루프 통합(manim 없이 검증)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from stats_longform import graph_cut_insert as gci  # noqa: E402
from stats_longform import shorts_02 as s2  # noqa: E402

CUES = [{"text": "어제 코스피가 5.36% 빠졌습니다", "card": ("검은 금요일", "-5.36%", "12월 11일"),
         "start": 0.2, "end": 3.2},
        {"text": "하루 만에 이만큼 빠졌습니다", "card": ("마감", "5,064.32", "전일 대비 286.77p"),
         "start": 3.55, "end": 6.6},
        {"text": "환율은 1,327.7원입니다", "card": ("원 달러", "1,327.7원", "전일비 6.5원"),
         "start": 6.95, "end": 10.0}]
SPEC = {"beat": 2, "title": "코스피", "subtitle": "12월 11일 마감", "prev": 5351.09, "close": 5064.32,
        "date_label": "전일", "source": "출처 · 연합뉴스 2026.12.11"}


def _has_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _make_graph_mp4(path: Path, seconds: float = 2.9, color: str = "0x00FF00") -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c={color}:s=1080x1920:r=30:d={seconds}",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", str(path)], check=True)
    return path


def _pixel(mp4: Path, t: float, xy=(540, 1245)) -> tuple:
    from PIL import Image
    out = mp4.parent / f"probe_{t}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(mp4), "-frames:v", "1", str(out)],
                   check=True)
    return Image.open(out).convert("RGB").getpixel(xy)


def _is_graph_green(px) -> bool:
    return px[1] > 200 and px[0] < 60 and px[2] < 60


# ── 구간 ────────────────────────────────────────────────────────────────
def test_span_uses_beat_start_to_next_start():
    assert gci.span({"beat": 1}, CUES, 13.5) == (3.55, 6.95)


def test_span_last_beat_extends_but_stops_before_cta():
    assert gci.span({"beat": 2}, CUES, 13.5) == (6.95, 10.35)
    assert gci.span({"beat": 2}, CUES, 11.0) == (6.95, 8.0)      # CTA 3초 앞에서 자른다


@pytest.mark.parametrize("plan", [None, {}, {"beat": 9}, {"beat": -1}, {"beat": "1"}])
def test_span_rejects_bad_plan(plan):
    assert gci.span(plan, CUES, 13.5) is None


# ── 폴백(렌더 중단 금지) ──────────────────────────────────────────────────
def test_prepare_falls_back_without_manim_python(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAPH_CUT_PYTHON", str(tmp_path / "no-such-python"))
    lines = []
    assert gci.prepare(SPEC, CUES, tmp_path, log=lines.append) is None
    assert any("폴백" in m for m in lines)


def test_prepare_falls_back_on_bad_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("GRAPH_CUT_PYTHON", str(tmp_path / "no-such-python"))
    bad = {**SPEC, "pct": -1.0}
    lines = []
    assert gci.prepare(bad, CUES, tmp_path, log=lines.append) is None
    assert any("숫자 불일치" in m for m in lines)


def test_prepare_falls_back_when_beat_out_of_range(tmp_path):
    assert gci.prepare({**SPEC, "beat": 7}, CUES, tmp_path, log=lambda m: None) is None


def _fake_render(monkeypatch, tmp_path, *, seconds=2.9, width=1080, height=1920, rc=0):
    """Manim 대신 graph_cut.py 실행을 흉내낸다(출력 mp4 + probe json)."""
    def fake_run(argv, **kw):
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        (out / "graph_cut.mp4").write_bytes(b"\x00" * 1024)
        (out / "graph_cut_probe.json").write_text(json.dumps(
            {"duration_s": seconds, "width": width, "height": height}), encoding="utf-8")
        return subprocess.CompletedProcess(argv, rc, stdout="VERDICT PASS", stderr="")
    monkeypatch.setattr(gci, "python_for_manim", lambda: sys.executable)
    monkeypatch.setattr(gci.subprocess, "run", fake_run)
    return tmp_path


def test_prepare_success_returns_plan(tmp_path, monkeypatch):
    _fake_render(monkeypatch, tmp_path)
    lines = []
    plan = gci.prepare(SPEC, CUES, tmp_path, log=lines.append)
    assert plan and plan["beat"] == 1 and plan["duration"] == 2.9
    assert plan["figures"]["pct"] == "-5.36%" and Path(plan["mp4"]).is_file()
    assert any("2번 컷 배경" in m for m in lines)


def test_prepare_falls_back_when_duration_too_long(tmp_path, monkeypatch):
    _fake_render(monkeypatch, tmp_path, seconds=3.4)
    assert gci.prepare(SPEC, CUES, tmp_path, log=lambda m: None) is None


def test_prepare_falls_back_on_render_error(tmp_path, monkeypatch):
    _fake_render(monkeypatch, tmp_path, rc=1)
    lines = []
    assert gci.prepare(SPEC, CUES, tmp_path, log=lines.append) is None
    assert any("종료 코드" in m for m in lines)


def test_prepare_drops_source_when_subtitle_wraps(tmp_path, monkeypatch):
    _fake_render(monkeypatch, tmp_path)
    plan = gci.prepare(SPEC, CUES, tmp_path, log=lambda m: None, sub_lines=lambda t: ["가", "나"])
    spec_file = tmp_path / "graph_cut" / "data.json"
    assert plan and json.loads(spec_file.read_text(encoding="utf-8"))["source"] == ""


def test_dry_run_line_ok_and_bad():
    assert "2번 컷" in gci.dry_run_line(SPEC)
    assert "무효" in gci.dry_run_line({**SPEC, "pct": -1.0})


# ── 프레임 공급 ───────────────────────────────────────────────────────────
@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg 없음")
def test_graph_frames_reads_and_holds_last(tmp_path):
    mp4 = _make_graph_mp4(tmp_path / "g.mp4", 1.0)
    g = gci.GraphFrames(mp4)
    try:
        first = g.image(0)
        assert first is not None and first.size == (1080, 1920)
        assert _is_graph_green(first.convert("RGB").getpixel((540, 960)))
        last = g.at(120)                                                   # 스트림 끝 → 마지막 프레임 유지
        assert last is not None and last == g.at(300)
    finally:
        g.close()


# ── 렌더 루프 통합 (짧은 영상으로 비용을 줄인다) ───────────────────────────
SHORT_CUES = [{"text": "어제 코스피가 5.36% 빠졌습니다", "card": ("검은 금요일", "-5.36%", "12월 11일"),
               "start": 0.2, "end": 1.2},
              {"text": "하루 만에 이만큼 빠졌습니다", "card": ("마감", "5,064.32", "전일 대비 286.77p"),
               "start": 1.55, "end": 2.8},
              {"text": "환율은 1,327.7원입니다", "card": ("원 달러", "1,327.7원", "전일비 6.5원"),
               "start": 3.15, "end": 4.2}]


def _setup(monkeypatch, tmp_path, graph=None):
    monkeypatch.setattr(s2, "WORK", tmp_path)
    monkeypatch.setattr(s2, "HOOK", ["코스피 -5.36%", "환율 1,327.7원"])
    monkeypatch.setattr(s2, "CTA", "월요일 개장, 숫자로 다시 정리합니다")
    monkeypatch.setattr(s2, "TEASER", None)
    monkeypatch.setattr(s2, "SRC_BADGE", "출처 · 연합뉴스")
    monkeypatch.setattr(s2, "CLOSE_BLOCK", False)
    monkeypatch.setattr(s2, "CTA_SEC", 0.5)
    monkeypatch.setattr(s2, "BEATS", [(c["text"], c["card"]) for c in SHORT_CUES])
    monkeypatch.setattr(s2, "GRAPH", graph)
    from PIL import Image
    return Image.new("RGB", (1080, 1920), (9, 18, 42)), {"cues": SHORT_CUES, "total": 4.5, "narration": Path("/dev/null")}


def _need_font():
    try:
        s2.font(20, "bold")
    except Exception as e:      # noqa: BLE001 — 폰트 없는 환경(CI 리눅스)에서는 건너뛴다
        pytest.skip(f"한글 폰트 없음: {e}")


@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg 없음")
def test_render_inserts_graph_at_beat(tmp_path, monkeypatch):
    _need_font()
    mp4 = _make_graph_mp4(tmp_path / "g.mp4")
    bg, v = _setup(monkeypatch, tmp_path, {"beat": 1, "mp4": mp4, "duration": 2.9})
    out = tmp_path / "silent.mp4"
    s2.render(v, bg, out)
    assert not _is_graph_green(_pixel(out, 0.6))         # 1번 컷은 기존 배경+카드
    assert _is_graph_green(_pixel(out, 2.0))             # 2번 컷은 그래프 컷
    assert _is_graph_green(_pixel(out, 3.0))             # 컷 끝까지 유지
    assert not _is_graph_green(_pixel(out, 3.6))         # 다음 컷은 다시 기존 경로


@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg 없음")
def test_render_without_graph_never_touches_bridge(tmp_path, monkeypatch):
    _need_font()

    def boom(*a, **kw):
        raise AssertionError("graph_cut 없이 브리지를 부르면 안 된다")
    monkeypatch.setattr(gci, "span", boom)
    bg, v = _setup(monkeypatch, tmp_path, None)
    out = tmp_path / "silent.mp4"
    s2.render(v, bg, out)
    assert out.is_file() and out.stat().st_size > 0


@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg 없음")
def test_render_survives_broken_graph(tmp_path, monkeypatch):
    _need_font()
    bg, v = _setup(monkeypatch, tmp_path, {"beat": 1, "mp4": tmp_path / "missing.mp4", "duration": 2.9})
    out = tmp_path / "silent.mp4"
    s2.render(v, bg, out)                                # 예외 없이 기존 경로로 렌더
    assert out.is_file() and out.stat().st_size > 0
    assert not _is_graph_green(_pixel(out, 2.0))


# ── 컷이 짧을 때: 마지막 장면까지 보이도록 줄인다(#244 지적) ───────────────────
@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg 없음")
def test_fit_duration_shortens_when_cut_is_tight(tmp_path):
    mp4 = _make_graph_mp4(tmp_path / "g.mp4")
    out, dur = gci.fit_duration(mp4, 2.933, 2.64, log=lambda m: None)
    assert out.name == "graph_cut_fit.mp4" and 2.3 <= dur <= 2.7
    assert abs((gci.probe_seconds(out) or 0) - dur) < 0.1


@pytest.mark.skipif(not _has_ffmpeg(), reason="ffmpeg 없음")
def test_fit_duration_keeps_when_span_is_long(tmp_path):
    mp4 = _make_graph_mp4(tmp_path / "g.mp4")
    out, dur = gci.fit_duration(mp4, 2.933, 5.0, log=lambda m: None)
    assert out == mp4 and dur == 2.933


def test_prepare_fits_to_tight_beat(tmp_path, monkeypatch):
    """구간 2.0초짜리 컷이면 그래프를 줄여서라도 마지막 장면까지 보여 준다."""
    if not _has_ffmpeg():
        pytest.skip("ffmpeg 없음")
    real_run = subprocess.run

    def fake_run(argv, **kw):                    # Manim 대신 실제 2.9초 mp4 를 만들어 둔다
        if not any("graph_cut.py" in str(a) for a in argv):   # ffmpeg·ffprobe 는 진짜로 부른다
            return real_run(argv, **kw)
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        _make_graph_mp4(out / "graph_cut.mp4")
        (out / "graph_cut_probe.json").write_text(json.dumps(
            {"duration_s": 2.933, "width": 1080, "height": 1920}), encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, stdout="VERDICT PASS", stderr="")
    monkeypatch.setattr(gci, "python_for_manim", lambda: sys.executable)
    monkeypatch.setattr(gci.subprocess, "run", fake_run)
    tight = [{"text": "가", "card": ("a", "b", "c"), "start": 0.2, "end": 1.2},
             {"text": "나", "card": ("a", "b", "c"), "start": 1.5, "end": 2.0},
             {"text": "다", "card": ("a", "b", "c"), "start": 3.5, "end": 4.5}]
    plan = gci.prepare({**SPEC, "beat": 2}, tight, tmp_path, log=lambda m: None)
    assert plan and Path(plan["mp4"]).name == "graph_cut_fit.mp4" and plan["duration"] < 2.9
