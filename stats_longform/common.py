"""숫자로 읽는 세상 (stats_longform) — 공통: 경로·팔레트·폰트·숫자 검증·TTS 읽기 정규화.

네트워크·GPU 를 쓰지 않는다 (selftest 에서 그대로 import).
"""
from __future__ import annotations

import json
import os
import re
import string
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:          # studio.* 재사용 (align 의 넷플릭스 자막 분할, guards 의 금지어·제목 점수)
    sys.path.insert(0, str(ROOT))

EPISODES = HERE / "episodes"
OUT = ROOT / "output" / "stats_longform"

W, H, FPS = 1920, 1080, 30

# --------------------------------------------------------------------- 팔레트 (네이비/골드, 강조색 최대 2개: 골드 + 코랄)
PAL = {
    "navy": (9, 18, 42), "navy2": (17, 30, 63), "panel": (14, 25, 54), "grid": (46, 62, 102),
    "gold": (232, 184, 74), "gold2": (245, 215, 142), "white": (244, 246, 251), "muted": (128, 143, 178),
    "coral": (255, 107, 107), "ink": (6, 10, 24),
}


def color(name_or_rgb) -> tuple:
    return PAL[name_or_rgb] if isinstance(name_or_rgb, str) else tuple(name_or_rgb)


# --------------------------------------------------------------------- 폰트 (Windows 기본: 맑은 고딕 / Noto Sans KR VF)
FONT_DIRS = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
             Path.home() / "AppData/Local/Microsoft/Windows/Fonts"]


def _font_path(*names: str) -> Path | None:
    for d in FONT_DIRS:
        for n in names:
            p = d / n
            if p.exists():
                return p
    return None


@lru_cache(maxsize=64)
def font(size: int, weight: str = "bold"):
    """weight: regular | bold | black. Pretendard 가 깔려 있으면 우선."""
    from PIL import ImageFont
    pre = {"regular": "Pretendard-Regular.otf", "bold": "Pretendard-Bold.otf", "black": "Pretendard-Black.otf"}[weight]
    p = _font_path(pre)
    if p:
        return ImageFont.truetype(str(p), size)
    if weight == "black":
        vf = _font_path("NotoSansKR-VF.ttf")
        if vf:
            f = ImageFont.truetype(str(vf), size)
            try:
                f.set_variation_by_axes([900])
                return f
            except Exception:
                pass
    p = _font_path("malgun.ttf" if weight == "regular" else "malgunbd.ttf")
    if not p:
        raise FileNotFoundError("한글 폰트(맑은 고딕)를 찾지 못했습니다.")
    return ImageFont.truetype(str(p), size)


# --------------------------------------------------------------------- 에피소드 / 경로
def episode_dir(ep: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", ep):
        raise ValueError(f"에피소드 이름은 영문 소문자·숫자·_- 만: {ep!r}")
    return EPISODES / ep


def load_episode(ep: str) -> dict:
    return json.loads((episode_dir(ep) / "episode.json").read_text(encoding="utf-8"))


def script_path(ep: str) -> Path:
    return episode_dir(ep) / "script.json"


def load_script(ep: str) -> dict:
    return json.loads(script_path(ep).read_text(encoding="utf-8"))


def work_dir(ep: str) -> Path:
    d = OUT / ep
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_queue() -> Path | None:
    """shorts-queue 폴더 (worker 와 같은 규칙: SHORTS_QUEUE → G: 우선 '내 드라이브/shorts-queue')."""
    try:
        from studio.worker import find_queue as fq
        return fq(None)
    except Exception:
        pass
    cands = [Path(os.environ["SHORTS_QUEUE"])] if os.environ.get("SHORTS_QUEUE") else []
    for c in string.ascii_uppercase:
        for par in ("내 드라이브", "My Drive"):
            cands.append(Path(f"{c}:/") / par / "shorts-queue")
    return next((c for c in cands if c.is_dir()), None)


def ffmpeg_bin(name: str = "ffmpeg") -> str:
    import shutil
    p = shutil.which(name)
    if p:
        return p
    try:
        from studio.pipeline import ffmpeg as ff
        ff.ensure_tools()           # winget 설치 경로를 PATH 에 붙인다
        p = shutil.which(name)
    except Exception:
        pass
    if not p:
        raise FileNotFoundError(f"{name} 를 찾지 못했습니다 (winget install Gyan.FFmpeg).")
    return p


# --------------------------------------------------------------------- 숫자 검증 (사실 조작 방지)
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?(?:억|만)?")


def numbers_in(text: str) -> list[str]:
    return NUM_RE.findall(text)


def bad_numbers(text: str, allowed: list[str]) -> list[str]:
    """대본 속 숫자 중 허용 목록(사실·파생값·연도·순서)에 없는 것. '4억 9,700만' 은 '4억','9,700만' 둘 다 허용돼야 통과."""
    ok = set(allowed)
    return [n for n in numbers_in(text) if n not in ok]   # '10만' 처럼 억/만 붙은 값은 명시적으로 허용된 것만


# --------------------------------------------------------------------- TTS 읽기 정규화
_DIG = "영일이삼사오육칠팔구"


def _sino(n: int) -> str:
    if n == 0:
        return "영"
    t, o = divmod(n, 10)
    return ((_DIG[t] if t > 1 else "") + "십" if t else "") + (_DIG[o] if o else "")


ECON_TTS_SPEED = 1.17   # 작업 지시서 #91: 경제 채널 말속도 1.15~1.2배 (1.2 초과 금지 → 뭉개짐 방지)


def econ_atempo() -> str:
    """ffmpeg -af 에 붙이는 말속도 필터. 1.2 초과로 못 올리게 클램프."""
    return f"atempo={min(max(ECON_TTS_SPEED, 1.0), 1.2):.2f}"


ANCHOR_V2_TTS_SPEED = 1.0          # 작업 지시서 #213: anchor_v2 참조 복제는 배속하지 않는다(무음 트림만)
ANCHOR_V2_ENGINES = ("qwen3_tts_clone",)
EDGE_SUNHI_ENGINE = "edge_sunhi"          # #267: 경제 채널 기본 성우(rate +15% 안에 속도 반영)
NO_SPEEDUP_ENGINES = (EDGE_SUNHI_ENGINE, "qwen3_tts_clone")


def tts_speed(engine: str | None = None) -> float:
    """문장 wav 에 걸 말속도. NO_SPEEDUP_ENGINES(edge_sunhi·anchor_v2 복제)는 항상 1.0(ECON_TTS_SPEED 무시, #267).
    그 외(소희·폴백·미지정)는 ECON_TTS_SPEED 환경변수(1.0~1.2 클램프) 또는 ECON_TTS_SPEED(1.17)."""
    import os
    raw = (os.environ.get("ECON_TTS_SPEED") or "").strip()
    if engine in NO_SPEEDUP_ENGINES:
        if raw:
            print(f"[tts_speed] ECON_TTS_SPEED={raw} 무시 — {engine} 은 1.0배속", flush=True)
        return 1.0
    if raw:
        try:
            return min(max(float(raw), 1.0), 1.2)
        except ValueError:
            pass
    return ECON_TTS_SPEED


def atempo_for(engine: str | None = None) -> str:
    """tts_speed(engine) 를 ffmpeg 필터 문자열로. 1.0 이면 `atempo=1.00`(호출부에서 생략 판단)."""
    return f"atempo={tts_speed(engine):.2f}"


def tts_text(text: str, *, natural: bool = False) -> str:
    """화면 자막용 문장 → 읽기용(작업 지시서 #80). 숫자는 전부 한글로(3.5% → 삼점오 퍼센트), 자막은 원문 그대로 둔다.

    시각(1시~12시)은 한자어로 읽으면 '이시' 로 들리므로 먼저 고유어 수사로 바꾼다(작업 지시서 #195).
    """
    from ai_gateway.tts_numbers import to_spoken
    from studio.pipeline.number_ko import apply_pronunciation      # 작업 지시서 #110: 발음 사전
    from studio.tools.script_pronounce_guard import read_clock_hours  # 작업 지시서 #195: 두 시·열두 시
    base = to_spoken(read_clock_hours(apply_pronunciation(text)), natural=natural)
    from studio import phonetic_normalizer as pn                     # #296: spoken_fix·가운뎃점·표준 발음(mode=off 면 그대로)
    return pn.finish_spoken(text, base)


def nchars(text: str) -> int:
    return len(re.sub(r"\s", "", text))


def has_english(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]{2,}", text))
