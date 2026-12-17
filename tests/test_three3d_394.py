"""#394 Three.js + Remotion 3D 경제 차트 스모크 — 계약 테스트.

node·네트워크·GPU·실제 렌더 0. 검사 대상:
  1) `scripts/three3d_smoke.py` 의 순수 함수(설치 인자·D: 강제·gl 재시도·게이트)
  2) `studio/fusion/remotion/src/three3d/*` 의 Remotion↔three 수명 규칙(검은 화면 방지)
  3) `Root.tsx` 의 `Econ3D` 등록 + 기존 `FusionVideo` 보존
  4) `studio/direct_lane.py` 직행 허용목록 + 큐 주문서 형식
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "three3d_smoke.py"
SCENE = ROOT / "studio" / "fusion" / "remotion" / "src" / "three3d" / "EconStage3D.tsx"
VIDEO = ROOT / "studio" / "fusion" / "remotion" / "src" / "three3d" / "Econ3DVideo.tsx"
DATA = ROOT / "studio" / "fusion" / "remotion" / "src" / "three3d" / "data.ts"
ROOTTSX = ROOT / "studio" / "fusion" / "remotion" / "src" / "Root.tsx"
ORDER_TEMPLATE = ROOT / "docs" / "specs" / "394_direct_smoke_order.txt"
ORDER_NAMES = ("claude_task_394_three3d_econ_smoke_direct.txt",)


def _load_script():
    assert SCRIPT.exists(), "scripts/three3d_smoke.py 가 없습니다(코더 청크 T7~T11 미적용)"
    spec = importlib.util.spec_from_file_location("three3d_smoke_394", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def smoke():
    return _load_script()


def _text(path: Path) -> str:
    assert path.exists(), f"{path.name} 가 없습니다(코더 청크 미적용)"
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- 1) 스크립트 계약
def test_script_constants(smoke):
    assert smoke.COMPOSITION == "Econ3D"
    assert (smoke.WIDTH, smoke.HEIGHT, smoke.FPS, smoke.FRAMES) == (1920, 1080, 30, 240)
    assert smoke.STILL_FRAMES == (0, 45, 120, 210)
    assert tuple(smoke.GL_MODES) == ("angle", "swangle", "off")
    assert str(smoke.CACHE_ROOT).replace("\\", "/") == "D:/cache"


def test_script_has_no_shell_true():
    src = _text(SCRIPT)
    assert "shell=True" not in src
    assert "os.system" not in src


def test_script_imports_numpy_lazily():
    src = _text(SCRIPT)
    head = src.split("def frame_stats")[0]
    assert "import numpy" not in head
    assert "import cv2" not in head


def test_task_env_pins_npm_cache_to_d(smoke):
    env = smoke.task_env({"PATH": "/usr/bin"}, cache_root=smoke.CACHE_ROOT)
    assert env["npm_config_cache"].replace("\\", "/") == "D:/cache/npm"
    assert env["TMP"].replace("\\", "/").startswith("D:/cache/")
    assert env["TEMP"].replace("\\", "/").startswith("D:/cache/")
    assert env["PATH"] == "/usr/bin"
    assert env["PYTHONUTF8"] == "1"
    assert "C:" not in env["npm_config_cache"]


def test_assert_d_drive_accepts_d_and_rejects_c(smoke):
    assert str(smoke.assert_d_drive("D:/shorts-maker")).replace("\\", "/") == "D:/shorts-maker"
    with pytest.raises(SystemExit):
        smoke.assert_d_drive("C:/Users/ohju/shorts-maker")
    with pytest.raises(SystemExit):
        smoke.assert_d_drive("/home/ohju/shorts-maker")
    assert smoke.assert_d_drive("C:/x", allow_non_d=True) == Path("C:/x")


def test_npm_install_args_are_pinned_and_not_global(smoke):
    args = smoke.npm_install_args()
    assert args[0] == "install"
    assert "three@0.187.0" in args
    assert "@types/three@0.187.0" in args
    assert "--save-exact" in args
    assert "--no-audit" in args and "--no-fund" in args
    for bad in ("-g", "--global", "install -g"):
        assert bad not in args


def test_gl_flags_map_like_gpu_py(smoke):
    assert smoke.gl_flags("angle") == ["--gl=angle"]
    assert smoke.gl_flags("swangle") == ["--gl=swangle"]
    assert smoke.gl_flags("off") == []
    with pytest.raises(ValueError):
        smoke.gl_flags("vulkan")


def test_still_and_render_args(smoke):
    still = smoke.still_args(45, "x.png")
    assert still[:2] == ["remotion", "still"], "npx remotion still 이어야 한다(그냥 npx still 은 다른 패키지가 돈다)"
    assert "src/index.ts" in still and "Econ3D" in still
    assert "--frame=45" in still
    assert "--concurrency=1" in still
    render = smoke.render_args("o.mp4", "swangle")
    assert render[:2] == ["remotion", "render"], "npx remotion render 이어야 한다"
    assert not any(a.startswith("--") for a in render[:2])
    assert "Econ3D" in render
    assert "--gl=swangle" in render
    assert "--concurrency=1" in render
    assert "--overwrite" in render and "--muted" in render
    assert "--props" not in render  # props 없음(실패 지점 최소화)


def test_plan_does_not_execute_anything(smoke):
    plan = smoke.plan()
    assert plan["task"] == "394"
    assert plan["install"][1] == "install"
    assert [p[1] for p in plan["stills"]] == ["remotion"] * 4
    assert [p[2] for p in plan["stills"]] == ["still"] * 4
    assert [p[1] for p in plan["render"]] == ["remotion"] * 3
    assert [p[2] for p in plan["render"]] == ["render"] * 3
    assert len(plan["render"]) == 3
    assert plan["cache"].replace("\\", "/") == "D:/cache"


def test_frame_stats_black_and_accent(smoke):
    np = pytest.importorskip("numpy")
    black = np.zeros((270, 480, 3), dtype=np.uint8)
    st = smoke.frame_stats(black)
    assert st["mean"] < 1 and st["std"] < 1
    assert st["gold_pct"] == 0 and st["red_pct"] == 0

    scene = np.full((270, 480, 3), 24, dtype=np.uint8)
    scene[40:80, 40:200] = (81, 196, 245)      # gold #F5C451 (BGR)
    scene[40:80, 240:320] = (79, 77, 255)      # red  #FF4D4F
    st = smoke.frame_stats(scene)
    assert st["gold_pct"] > 0.5
    assert st["red_pct"] > 0.1
    assert st["std"] >= 8


def test_gate_rejects_black_render(smoke):
    black = {"mean": 0.0, "std": 0.0, "gold_pct": 0.0, "red_pct": 0.0}
    stats = {f"f{i}.png": dict(black) for i in range(4)}
    meta = {"width": 1920, "height": 1080, "fps": 30.0, "frames": 240, "black": 0, "motion": 0.0}
    res = smoke.gate(stats, meta)
    assert res["ok"] is False
    assert res["checks"]["flat"] is False
    assert res["checks"]["accent"] is False
    assert res["checks"]["motion"] is False


def test_gate_accepts_good_render_and_catches_dims_and_black(smoke):
    good = {"mean": 34.0, "std": 41.0, "gold_pct": 0.8, "red_pct": 0.4}
    stats = {f"f{i}.png": dict(good) for i in range(4)}
    meta = {"width": 1920, "height": 1080, "fps": 30.0, "frames": 240, "black": 0, "motion": 6.2}
    res = smoke.gate(stats, meta)
    assert res["ok"] is True
    assert set(res["checks"]) == {"dims", "black", "luma", "flat", "accent", "motion"}

    assert smoke.gate(stats, {**meta, "height": 720})["ok"] is False
    assert smoke.gate(stats, {**meta, "black": 3})["ok"] is False
    assert smoke.gate(stats, {**meta, "frames": 120})["ok"] is False
    assert smoke.gate(stats, {**meta, "fps": 60.0})["ok"] is False


def test_gate_rejects_flat_gray_and_blown_out(smoke):
    flat = {"mean": 128.0, "std": 0.4, "gold_pct": 0.0, "red_pct": 0.0}
    stats = {f"f{i}.png": dict(flat) for i in range(4)}
    meta = {"width": 1920, "height": 1080, "fps": 30.0, "frames": 240, "black": 0, "motion": 5.0}
    assert smoke.gate(stats, meta)["ok"] is False
    hot = {"mean": 210.0, "std": 30.0, "gold_pct": 2.0, "red_pct": 0.0}
    stats = {f"f{i}.png": dict(hot) for i in range(4)}
    assert smoke.gate(stats, meta)["ok"] is False


def test_result_line_is_single_ascii_line(smoke):
    line = smoke.result_line({"ok": True, "task": "394", "note": "한글"})
    assert line.startswith("RESULT {")
    assert "\n" not in line
    assert line.isascii()
    body = json.loads(line[len("RESULT "):])
    assert body["ok"] is True and body["task"] == "394"


def test_script_main_signature_returns_int(smoke):
    assert callable(smoke.main)
    assert smoke.main.__code__.co_varnames[:1] == ("argv",)


# ---------------------------------------------------------------- 2) 씬 수명 규칙
def test_scene_keeps_webgl_render_deterministic():
    src = _text(SCENE)
    for must in (
        "new THREE.WebGLRenderer",
        "preserveDrawingBuffer: true",
        "delayRender(",
        "continueRender(",
        "useCurrentFrame(",
        "setPixelRatio(1)",
        "setSize(",
        "renderer.render(scene, camera)",
        "PCFSoftShadowMap",
        "SRGBColorSpace",
        "ACESFilmicToneMapping",
        "renderer.dispose()",
        "geometry.dispose()",
    ):
        assert must in src, f"씬에 '{must}' 가 없습니다"
    for banned in ("Math.random", "requestAnimationFrame", "setInterval", "Date.now", "setTimeout"):
        assert banned not in src, f"결정성 위반: {banned}"


def test_scene_uses_canvas_size_from_remotion():
    src = _text(SCENE)
    assert "useVideoConfig()" in src
    assert "canvas={ref}" in src or "ref={canvasRef}" in src
    assert "buildStage(canvas, width, height)" in src


def test_video_overlay_marks_sample_data_and_bars():
    src = _text(VIDEO)
    assert "EconStage3D" in src
    assert "AbsoluteFill" in src
    assert "오늘 종가" in src
    assert "샘플 데이터" in DATA.read_text(encoding="utf-8")
    assert "Math.random" not in src


def test_data_series_contract():
    src = _text(DATA)
    assert re.search(r"export const FPS\s*=\s*30", src)
    assert re.search(r"export const DURATION\s*=\s*240", src)
    for hexa in ("#0B1220", "#F5C451", "#FF4D4F"):
        assert hexa in src
    assert "fmt" in src


def test_no_forbidden_effect_words_in_new_sources():
    """기존 G7 규칙(sweep/scanline/flash/flare/grain/shake)을 새 파일도 지킨다."""
    for path in (SCENE, VIDEO, DATA):
        src = _text(path)
        hits = re.findall(r"sweep|scanline|flash|flare|grain|shake", src, re.I)
        assert not hits, f"{path.name} 에 금지 효과 단어: {hits}"


# ---------------------------------------------------------------- 3) Root 등록
def test_root_registers_econ3d_and_keeps_fusionvideo():
    src = _text(ROOTTSX)
    assert 'id="Econ3D"' in src
    assert 'id="FusionVideo"' in src
    assert "three3d/Econ3DVideo" in src
    assert "durationInFrames={240}" in src
    assert "fps={30}" in src


# ---------------------------------------------------------------- 4) 직행 레인·주문서
def test_direct_lane_registers_3d_smoke_script():
    from studio import direct_lane as dl

    assert "scripts/three3d_smoke.py" in dl.ALLOWED_SCRIPTS
    spec = dl.ALLOWED_SCRIPTS["scripts/three3d_smoke.py"]
    assert spec["mode"] == "file"
    assert spec["positional"] == 0
    assert set(spec["flags"]) == {"--plan", "--out-dir", "--drive-dir", "--no-drive", "--allow-non-d"}
    assert spec["flags"]["--plan"] == "bool"
    assert spec["flags"]["--drive-dir"] == "path"


def test_parse_order_min_directive():
    from studio import direct_lane as dl

    text = 'DIRECT_SCRIPT: scripts/three3d_smoke.py\nDIRECT_ARGS: ["--plan"]\nDIRECT_NAME: econ3d_394\n'
    d = dl.parse_order(text)
    assert d["script"] == "scripts/three3d_smoke.py"
    assert d["args"] == ["--plan"]
    assert d["mode"] == "file"
    with pytest.raises(ValueError):
        dl.parse_order('DIRECT_SCRIPT: scripts/three3d_smoke.py\nDIRECT_ARGS: ["--plan", "--nope"]\n')


def _direct_args(text: str) -> list:
    line = next(ln for ln in text.splitlines() if ln.startswith("DIRECT_ARGS:"))
    args = json.loads(line.split(":", 1)[1].strip())
    assert isinstance(args, list) and all(isinstance(a, str) for a in args)
    return args


def test_direct_order_template_is_valid():
    """직행 주문서 원본(단일 진실)이 큐에 그대로 넣을 수 있는 형식인지."""
    from studio import direct_lane as dl

    text = _text(ORDER_TEMPLATE)
    assert dl.is_direct_order(text) is True
    first = next(ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#"))
    assert first.strip() == "DIRECT_SCRIPT: scripts/three3d_smoke.py"
    assert "DIRECT_TIMEOUT:" in text
    args = _direct_args(text)
    assert "--drive-dir" in args
    assert any(a.endswith("/3d_exp") for a in args), "드라이브 하위 폴더는 3d_exp"
    assert "--no-drive" not in args
    assert "--plan" not in args


def test_queued_direct_order_matches_template_if_present():
    """직행 주문이 큐에 들어간 뒤에는 원본과 같은 내용이어야 한다."""
    from studio import direct_lane as dl

    template = _text(ORDER_TEMPLATE)
    for folder in ("orders", "processing", "done"):
        for name in ORDER_NAMES:
            p = ROOT / "queue" / folder / name
            if p.exists():
                text = p.read_text(encoding="utf-8-sig")
                assert dl.is_direct_order(text) is True
                assert _direct_args(text) == _direct_args(template)
