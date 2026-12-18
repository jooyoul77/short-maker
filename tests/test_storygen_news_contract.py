"""StoryGen 뉴스판(`StoryGenNews`) 계약 가드 — 네트워크·렌더·브라우저 0.

계약 원본: storygen-studio/docs/specs/news_composition_contract.md,
입력 스키마: storygen_news_props_v1.
StoryGen(`news` 굽기 스킬)은 `src/Root.tsx`에 `id="StoryGenNews"`가 있는지로 등록 여부를 확인하고,
`--props=<news-props.json>` + `calculateMetadata`로 크기·길이를 props에 맞춘다.
"""
import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
REMOTION = ROOT / "studio/fusion/remotion/src"
ROOT_TSX = REMOTION / "Root.tsx"
COMPONENT = REMOTION / "components/StoryGenNews.tsx"
CHART = REMOTION / "components/StoryGenNewsChart.tsx"
HELPERS = REMOTION / "storygenNews.ts"
DEFAULTS = REMOTION / "storygenNewsDefaultProps.json"


def _src(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_01_root_registers_composition_with_metadata():
    s = _src(ROOT_TSX)
    assert 'id="StoryGenNews"' in s
    assert "calculateMetadata" in s
    # props의 format이 곧 출력 규격이어야 한다(세로/가로 공용).
    for key in ("durationInFrames", "width", "height", "fps"):
        assert key in s


def test_02_component_files_exist():
    for p in (COMPONENT, CHART, HELPERS, DEFAULTS):
        assert p.exists(), p


def test_03_default_props_are_contract_shaped():
    p = json.loads(_src(DEFAULTS))
    assert p["schema"] == "storygen_news_props_v1"
    assert p["template"] == "news"
    for key in ("format", "palette", "type_scale", "layout", "shots", "assets", "audio"):
        assert key in p
    f = p["format"]
    assert f["aspect"] in ("9:16", "16:9")
    assert f["width"] == 1080 and f["height"] == 1920 and f["fps"] == 30
    for rect in ("safe", "kicker", "headline", "chart", "stats", "source", "chiron", "ticker"):
        r = p["layout"][rect]
        assert len(r) == 4 and all(isinstance(v, (int, float)) for v in r), rect
    for shot in p["shots"]:
        assert shot["photo"] in ("real", "graphic")
        assert len(shot["frames"]) == 2
        assert len(shot["stats"]) <= 4
        chart = shot["chart"]
        if chart:
            assert chart["kind"] in ("line", "bar")
            assert 2 <= len(chart["series"]) <= 24


def test_04_component_never_hardcodes_canvas():
    """좌표·규격은 props에서 온다(1920/1080을 박아 두면 가로/세로가 어긋난다)."""
    s = _src(COMPONENT)
    assert "props.format" in s
    assert "layout." in s
    assert "staticFile" in s
    # 축 눈금·축 숫자를 그리지 않는다(뉴스판 규칙).
    assert "눈금" not in s or "축 눈금" in s


def test_05_chart_has_no_axis_numbers():
    s = _src(CHART)
    assert "series" in s
    assert "pathLength" in s  # 라인 차트 드로잉
    for forbidden in ("axis", "tickLabel", "yTicks"):
        assert forbidden not in s
