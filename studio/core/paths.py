"""kit별 경로 규칙을 한 곳에 모은다 (스펙 §3-1).

프로젝트 루트는 이 파일에서 한 번만 계산한다.
studio/core/paths.py -> parents[2] == 프로젝트 루트 (예: C:\\shorts-maker)
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / "studio"
STATE = STUDIO / "state"
INPUT = ROOT / "input"
TOOLS = ROOT / "tools"
PRESETS = ROOT / "presets"
DEFAULT_SCRIPT = ROOT / "script.json"

_KIT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def check_kit_name(kit: str) -> str:
    """킷 이름은 ASCII 소문자/숫자/-/_ 만 (파일명에 한글 금지, 스펙 §3-4)."""
    if not _KIT_RE.match(kit):
        raise ValueError(f"킷 이름은 영문 소문자·숫자·-·_ 만 쓸 수 있습니다: {kit!r}")
    return kit


class KitPaths:
    def __init__(self, kit: str):
        self.kit = check_kit_name(kit)
        self.kit_dir = ROOT / "kits" / kit
        self.project = self.kit_dir / "project.json"
        self.project_bak = self.kit_dir / "project.json.bak"
        self.notes = self.kit_dir / "notes.md"

        self.assets = ROOT / "assets" / kit
        self.img = self.assets / "img"
        self.tts = self.assets / "tts"
        self.bgm = self.assets / "bgm"
        self.narration_wav = self.tts / "narration.wav"

        self.out = ROOT / "output" / kit
        self.i2v = self.out / "i2v"
        self.segments = self.out / "segments"
        self.concat_txt = self.segments / "concat.txt"
        self.proxy = self.out / "proxy"
        self.subtitles = self.out / "subtitles"
        self.ass = self.subtitles / "final.ass"
        self.base = self.out / "base.mp4"
        self.final = self.out / "final.mp4"
        self.report = self.out / "report.json"
        self.align_report = self.out / "align-report.txt"
        self.logs = self.out / "logs"

    def ensure_dirs(self) -> None:
        for d in (self.kit_dir, self.img, self.tts, self.bgm, self.i2v, self.segments,
                  self.proxy, self.subtitles, self.logs, STATE):
            d.mkdir(parents=True, exist_ok=True)

    # --- 경로 표기 -------------------------------------------------------
    @staticmethod
    def rel(p: Path | str) -> str:
        """프로젝트 루트 기준 상대경로, '/' 구분자 (project.json·FFmpeg 필터용)."""
        p = Path(p)
        try:
            return p.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return p.as_posix()

    @staticmethod
    def abs(rel: str) -> Path:
        return ROOT / rel

    def scene_image(self, scene_id: str) -> Path:
        return self.img / f"{scene_id}.png"

    def scene_clip(self, scene_id: str) -> Path:
        return self.i2v / f"{scene_id}.mp4"

    def narration_mp3(self, nid: str) -> Path:
        return self.tts / f"{nid}.mp3"

    def narration_scene_wav(self, nid: str) -> Path:
        return self.tts / f"{nid}.wav"

    def segment(self, index: int) -> Path:
        return self.segments / f"seg_{index:03d}.mp4"
