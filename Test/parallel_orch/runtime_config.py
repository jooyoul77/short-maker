"""W1: runtime_config 로더·검증·동적 한도 컨트롤러 (Test계 격리, 운영 코드 미접촉)."""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

HARD_CAP = 10
DEFAULTS = {"side_max": 4, "gpu_max": 1, "phone_max": 1}
DEFAULT_PATH = Path(__file__).with_name("runtime_config.json")


class ConfigError(ValueError):
    pass


def _check_int(key: str, v) -> int:
    if isinstance(v, bool) or not isinstance(v, int):
        raise ConfigError(f"{key}: 정수만 허용")
    if not 1 <= v <= HARD_CAP:
        raise ConfigError(f"{key}: 1..{HARD_CAP} 범위 밖 ({v})")
    return v


def validate(patch: dict) -> dict:
    """알 수 없는 키·범위 밖·음수는 거부(조용한 보정 없음)."""
    if not isinstance(patch, dict):
        raise ConfigError("객체(JSON dict)여야 함")
    unknown = set(patch) - set(DEFAULTS)
    if unknown:
        raise ConfigError(f"알 수 없는 키: {sorted(unknown)}")
    return {k: _check_int(k, v) for k, v in patch.items()}


def clamp(v: int) -> int:
    return max(1, min(HARD_CAP, int(v)))


class RuntimeController:
    """매 호출마다 파일을 재읽기. 하향=즉시, 상향=호출당 1슬롯씩."""

    def __init__(self, path: Path | str = DEFAULT_PATH):
        self.path = Path(path)
        self._mu = threading.Lock()
        self._effective: int | None = None
        self._last_good = dict(DEFAULTS)

    def read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            cfg = {**DEFAULTS, **validate(data)}
            self._last_good = cfg
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            pass  # 파싱·검증 실패 → 직전 유효값 유지
        return dict(self._last_good)

    def write(self, patch: dict) -> dict:
        clean = validate(patch)
        with self._mu:
            cfg = {**self.read(), **clean}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            self._last_good = cfg
        return cfg

    def effective_side_max(self) -> int:
        """디스패치 직전 호출. target<eff → 즉시 target, target>eff → eff+1."""
        with self._mu:
            target = self.read()["side_max"]
            if self._effective is None or target < self._effective:
                self._effective = target
            elif target > self._effective:
                self._effective += 1
            return self._effective

    def snapshot(self) -> dict:
        cfg = self.read()
        return {**cfg, "side_effective": self._effective if self._effective is not None else cfg["side_max"], "hard_cap": HARD_CAP}
