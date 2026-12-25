"""보호 파일(acceptance.yaml 등) 스냅샷·변조 감지·원복 + acceptance 판정."""
from __future__ import annotations
import hashlib, shutil
from pathlib import Path
import yaml

ACCEPTANCE_PATH = Path(__file__).parent / "data" / "acceptance.yaml"

def _h(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

class Guard:
    """씬 빌드 전에 만들고, 빌드 후 `tampered()`/`restore()` 로 기준표 변경을 차단한다."""
    def __init__(self, files=(ACCEPTANCE_PATH,), store: Path | None = None):
        self.files = [Path(f) for f in files]
        self.store = Path(store or (Path(__file__).parent / "data" / ".guard_store"))
        self.store.mkdir(parents=True, exist_ok=True)
        self.hashes = {}
        for f in self.files:
            shutil.copy2(f, self.store / f.name)
            self.hashes[f] = _h(f)

    def tampered(self):
        return [f for f in self.files if not f.exists() or _h(f) != self.hashes[f]]

    def restore(self):
        bad = self.tampered()
        for f in bad:
            shutil.copy2(self.store / f.name, f)
        return bad

def load(path=ACCEPTANCE_PATH) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))

def evaluate(acc: dict, m: dict) -> list[str]:
    """측정값 m 으로 결함 목록 반환. 측정 키가 없으면 '미측정' 실패."""
    v = acc["visual_defects"]; fails = []
    rules = [("levitation_mm", "levitation_max_mm", "max"),
             ("shadow_angle_deg", "shadow_angle_max_deg", "max"),
             ("overexposed_ratio", "overexposed_pixel_ratio_max", "max"),
             ("camera_clearance_m", "camera_min_clearance_m", "min")]
    for mk, rk, kind in rules:
        if mk not in m: fails.append(f"{mk}: 미측정"); continue
        if kind == "max" and m[mk] > v[rk]: fails.append(f"{mk}={m[mk]} > {v[rk]}")
        if kind == "min" and m[mk] < v[rk]: fails.append(f"{mk}={m[mk]} < {v[rk]}")
    return fails

def check_scene(m: dict, guard: Guard | None = None, acc_path=ACCEPTANCE_PATH) -> dict:
    """씬 빌드 후 1회 호출: 기준표 변조 → 원복, 측정값 판정."""
    restored = [str(p) for p in guard.restore()] if guard else []
    fails = evaluate(load(acc_path), m)
    return {"pass": not fails and not restored, "fails": fails, "restored": restored}
