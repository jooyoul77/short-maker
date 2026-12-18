"""news_bridge_to_html.py(뉴스 브리지 → StoryGenNews 실렌더 HTML 시안) 가드 — 네트워크·렌더·브라우저 0."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "news_bridge_to_html.py"


def _mod():
    spec = importlib.util.spec_from_file_location("news_bridge_to_html", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _minimal_bridge():
    return {
        "schema": "shots_bridge_v1",
        "project": {
            "slug": "t_news", "title": "테스트 뉴스", "aspect": "9:16", "fps": 30, "template": "news",
            "news": {"brand": "브랜드", "kicker": "킥커", "headline": "헤드라인", "ticker": ["티커 1"], "source": "출처"},
        },
        "shots": [
            {
                "duration": 2.0, "scene": "씬", "line": "나레이션 문장입니다.",
                "still": {"assetId": "x.png"},
                "news": {"headline": "컷 헤드", "chiron": "왼쪽 · 오른쪽",
                         "stats": [{"label": "L", "value": "V", "delta": "+1%", "tone": "up"}]},
                "references": [{"slot": "S1", "kind": "scene", "id": "some_scene", "assetId": "x.png"}],
            },
        ],
    }


def test_01_keyword_chips_follow_component_rule():
    m = _mod()
    assert m.keyword_chips("왜 올랐나 · AI·반도체", "엔비디아 10%대 급등") == ["왜 올랐나", "AI·반도체"]
    assert m.keyword_chips("한국 시장", "코스피") == ["한국 시장"]
    assert m.keyword_chips("비트코인·금·원유", None) == ["비트코인·금·원유"]
    assert m.keyword_chips(None, "헤드라인만") == ["헤드라인만"]
    assert m.keyword_chips("x", "y", explicit=["하나", "둘"]) == ["하나", "둘"]


def test_02_build_props_stages_image_and_matches_contract(tmp_path):
    m = _mod()
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "some_scene.png").write_bytes(b"not-a-real-png")
    remotion = tmp_path / "remotion"
    (remotion / "src").mkdir(parents=True)
    (remotion / "src" / "index.ts").write_text("", encoding="utf-8")

    props, staged = m.build_props_from_bridge(_minimal_bridge(), [assets], remotion, out_dir=str(tmp_path))
    assert props["schema"] == "storygen_news_props_v1"
    assert props["template"] == "news"
    assert props["format"] == {"width": 1080, "height": 1920, "fps": 30, "frames": 60,
                               "duration_s": 2.0, "aspect": "9:16", "transition_frames": 8}
    shot = props["shots"][0]
    assert shot["frames"] == [0, 60]
    assert shot["keywords"] == ["왼쪽", "오른쪽"]
    assert shot["background"]["asset"] == "news_t_news/01_some_scene.png"
    assert props["assets"] == {"news_t_news/01_some_scene.png": "news_t_news/01_some_scene.png"}
    assert (remotion / "public" / "news_t_news" / "01_some_scene.png").is_file()
    assert props["audio"] == {"file": None, "muted": True}
    assert len(staged) == 1 and props["warnings"] == []


def test_03_html_keeps_keywords_and_narration_separate(tmp_path):
    m = _mod()
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "some_scene.png").write_bytes(b"x")
    remotion = tmp_path / "remotion"
    (remotion / "src").mkdir(parents=True)
    (remotion / "src" / "index.ts").write_text("", encoding="utf-8")
    props, _ = m.build_props_from_bridge(_minimal_bridge(), [assets], remotion, out_dir=str(tmp_path))
    out = tmp_path / "mock.html"
    doc = m.render_html(props, bridge=_minimal_bridge(),
                        frames=[{"frame": 30, "png": None, "fallback_png": None, "note": ""}],
                        props_path=tmp_path / "news-props.json", out_path=out, work_dir=tmp_path, frame_pos=0.5)
    assert out.is_file() and "<html" in doc
    assert "화면 키워드" not in doc or "chip" in doc
    assert 'class="chip"' in doc and "왼쪽" in doc and "오른쪽" in doc
    assert "TTS 대본" in doc              # 나레이션은 화면 자막과 분리 표시
    assert "나레이션 문장입니다." in doc
    assert "StoryGenNews" in doc
    assert "http://" not in doc and "https://" not in doc   # 외부 링크 0
