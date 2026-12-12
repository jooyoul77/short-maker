"""설정 스키마 anchor_tuning_config_v1 — 순수 표준 라이브러리(cv2·numpy 불필요)."""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = "anchor_tuning_config_v1"
ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = Path(__file__).resolve().parent / "configs"
BASE_SOURCE = "assets/anchor/anchor_real_desk_serious_9x16.png"
AUDIO = "work/anchor_b_11cuts/anchor_v2_11cuts_b_emphasis.mp3"
DURATION = 11.05
KST = timezone(timedelta(hours=9))

FACE_NUM = {  # key: (min, max, default)
    "eye_size": (0.70, 1.30, 1.0), "eye_spacing_px": (-8, 8, 0), "nose_height_px": (-8, 8, 0),
    "mouth_size": (0.80, 1.20, 1.0), "face_width": (0.96, 1.04, 1.0), "outfit_color_hue": (-60, 60, 0),
}
HAIR_STYLES = ("bob", "short", "long")
EYELID_SPEEDS = {"slow": 0.16, "normal": 0.10, "fast": 0.06}  # 닫힘 초
GAZE_TARGETS = ("front", "graph", "script")
POINT_DIRS = ("left", "right", "front")
MOTION_NUM = {"nod_strength": (0.0, 1.0, 0.3), "tilt_strength": (0.0, 1.0, 0.15)}

# 항상 미지원인 항목(엔진이 못 하는 것을 흉내 내지 않는다)
STATIC_UNSUPPORTED = [
    {"item": "lip_sync", "reason": "입 모양은 립싱크 엔진(MuseTalk 등) 담당. 2D 워프로 흉내 내지 않음"},
    {"item": "brow_expression", "reason": "눈썹 표정 변화는 사진 한 장으로 자연스럽게 못 만듦(눈썹 워프는 얼굴이 바뀌어 보임)"},
    {"item": "head_yaw_3d", "reason": "3D 고개 회전은 깊이 정보가 없어 불가(#249: 고개 흉내는 SSIM 0.687). 2D 이동·회전 0.6도까지만"},
    {"item": "hair_motion", "reason": "머리카락 흔들림은 단일 사진에서 분리 불가"},
    {"item": "weight_shift", "reason": "몸 무게중심 이동·어깨 움직임은 단일 사진에서 불가"},
]


class ConfigError(ValueError):
    pass


class ConfigExistsError(ConfigError):
    pass


class ConfigLockedError(ConfigError):
    pass


def now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(KST)).astimezone(KST).isoformat(timespec="seconds")


def default_config(name: str = "anchor_tuning_v1_base185") -> dict:
    face = {k: v[2] for k, v in FACE_NUM.items()}
    face.update({"skin_tone": 0, "hair_style": "bob"})
    return {
        "schema": SCHEMA, "name": name, "saved_at": None, "tool": "metahuman", "locked": False,
        "base": {"expression": "#185 차분·진지", "source": BASE_SOURCE, "sha256_16": None},
        "face": dict(sorted(face.items(), key=lambda kv: list(FACE_NUM).index(kv[0]) if kv[0] in FACE_NUM else 99)),
        "motion": {"blink_interval_s": 4.0, "eyelid_speed": "slow", "pupil_motion": False,
                   "gaze_target": "front", "nod_strength": 0.3, "tilt_strength": 0.15,
                   "gesture": {"enabled": False, "raise_at_s": None, "point_dir": "left", "lower_at_s": None}},
        "timeline": {"audio": AUDIO, "duration_s": DURATION, "auto": [],
                     "manual_offsets": {"gaze_s": 0.0, "blink_s": 0.0, "nod_s": 0.0},
                     "unsupported": copy.deepcopy(STATIC_UNSUPPORTED)},
        "warnings": [], "history": [],
    }


def _num(v, lo, hi, key):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ConfigError(f"{key}: 숫자여야 함({v!r})")
    if not (lo <= v <= hi):
        raise ConfigError(f"{key}: {lo}~{hi} 범위 밖({v})")


def _rel(p, key):
    s = str(p).replace("\\", "/")
    if s.startswith("/") or (len(s) > 1 and s[1] == ":"):
        raise ConfigError(f"{key}: 절대경로 금지, 상대경로만 저장({p})")


def validate(cfg: dict) -> dict:
    if cfg.get("schema") != SCHEMA:
        raise ConfigError(f"schema 가 {SCHEMA} 이어야 함")
    if not cfg.get("name"):
        raise ConfigError("name 필요")
    f, m = cfg["face"], cfg["motion"]
    for k, (lo, hi, _) in FACE_NUM.items():
        _num(f[k], lo, hi, f"face.{k}")
    if isinstance(f["skin_tone"], bool) or not isinstance(f["skin_tone"], int) or not -2 <= f["skin_tone"] <= 2:
        raise ConfigError("face.skin_tone: -2~2 정수")
    if f["hair_style"] not in HAIR_STYLES:
        raise ConfigError(f"face.hair_style: {HAIR_STYLES}")
    b = m["blink_interval_s"]
    if b is not None:
        _num(b, 3.0, 5.0, "motion.blink_interval_s")
    if m["eyelid_speed"] not in EYELID_SPEEDS:
        raise ConfigError("motion.eyelid_speed: slow|normal|fast")
    if not isinstance(m["pupil_motion"], bool):
        raise ConfigError("motion.pupil_motion: bool")
    if m["gaze_target"] not in GAZE_TARGETS:
        raise ConfigError("motion.gaze_target: front|graph|script")
    for k, (lo, hi, _) in MOTION_NUM.items():
        _num(m[k], lo, hi, f"motion.{k}")
    g = m["gesture"]
    if g.get("point_dir") not in POINT_DIRS:
        raise ConfigError("motion.gesture.point_dir: left|right|front")
    _rel(cfg["base"]["source"], "base.source")
    _rel(cfg["timeline"]["audio"], "timeline.audio")
    if "mouth" in cfg:          # #253: 선택 키(없는 #252 설정도 그대로 읽힘)
        validate_mouth(cfg["mouth"])
    validate_stage2(cfg)
    return cfg


def validate_stage2(cfg: dict) -> None:
    """#254 선택 키: timeline.blinks[{t,reason}], timeline.gaze_windows[{start,end,target,reason}], motion.gaze{front|graph|script:{dx,dy,rot,iris}}."""
    tl, m = cfg["timeline"], cfg["motion"]
    for b in tl.get("blinks", []):
        _num(b.get("t"), 0.0, 12.0, "timeline.blinks.t")
    for w in tl.get("gaze_windows", []):
        _num(w.get("start"), 0.0, 12.0, "timeline.gaze_windows.start"); _num(w.get("end"), 0.0, 12.0, "timeline.gaze_windows.end")
        if w["end"] <= w["start"] or w.get("target") not in GAZE_TARGETS:
            raise ConfigError("timeline.gaze_windows: end>start, target=front|graph|script")
    for k, v in (m.get("gaze") or {}).items():
        if k not in GAZE_TARGETS or not set(v) <= {"dx", "dy", "rot", "iris"}:
            raise ConfigError("motion.gaze: {front|graph|script: {dx,dy,rot,iris}}")
        for a, b in v.items():
            _num(b, -20.0, 20.0, f"motion.gaze.{k}.{a}")


MOUTH_DEFAULT = {"engine": "musetalk", "version": "v15", "bbox_shift": 0, "extra_margin": 10,
                 "blink_curve": True, "blink_at_s": None, "hold_s": 0.95}


def validate_mouth(m: dict) -> dict:
    if not isinstance(m, dict) or m.get("engine") != "musetalk" or m.get("version") != "v15":
        raise ConfigError("mouth: engine=musetalk, version=v15 만 지원")
    _num(m.get("bbox_shift", 0), -7, 7, "mouth.bbox_shift")
    _num(m.get("extra_margin", 10), 0, 40, "mouth.extra_margin")
    _num(m.get("hold_s", 0.95), 0.0, 3.0, "mouth.hold_s")
    if not isinstance(m.get("blink_curve", True), bool):
        raise ConfigError("mouth.blink_curve: bool")
    if m.get("blink_at_s") is not None:
        _num(m["blink_at_s"], 0.5, 10.5, "mouth.blink_at_s")
    return m


def gesture_asset_exists() -> bool:
    d = ROOT / "assets" / "anchor"
    return d.is_dir() and any(p for p in d.iterdir() if any(w in p.name.lower() for w in ("hand", "gesture", "point")))


def compute_unsupported(cfg: dict) -> list[dict]:
    out = copy.deepcopy(STATIC_UNSUPPORTED)
    hs = cfg["face"]["hair_style"]
    out.append({"item": "hair_style", "reason": ("bob=원본 사진 그대로(워프 없음), " if hs == "bob" else f"{hs}: 사진 워프 불가 → 미리보기 미반영, ")
                + "변환 스크립트의 그룹(groom) 파라미터로만 전달"})
    g = cfg["motion"]["gesture"]
    if g.get("enabled") and not gesture_asset_exists():
        out.append({"item": "gesture_asset_missing", "reason": "손 에셋이 없어 제스처는 렌더에 넣지 않음(기록만)"})
    return out


def compute_warnings(cfg: dict) -> list[str]:
    """휴리스틱(주열님 지시서 기준 임계값, 실험으로 검증된 값 아님). 저장을 막지 않고 기록만 한다."""
    f, m = cfg["face"], cfg["motion"]
    hit = []
    if f["eye_size"] <= 0.92: hit.append("눈 작게")
    if f["mouth_size"] <= 0.92: hit.append("입 작게")
    if f["skin_tone"] <= -1: hit.append("피부 차갑게")
    if f["face_width"] <= 0.97: hit.append("얼굴 좁게")
    w = []
    if len(hit) >= 3: w.append(f"늙어 보임(강한 경고): {', '.join(hit)}")
    elif len(hit) >= 2: w.append(f"늙어 보일 수 있음(주의): {', '.join(hit)}")
    if m["pupil_motion"]: w.append("눈동자 움직임은 무섭게 보일 수 있음(#중단 기준)")
    if m["blink_interval_s"] is None and not cfg["timeline"].get("blinks"): w.append("깜빡임 없음: 정지 사진처럼 보일 수 있음")
    return w


def content_sha(cfg: dict) -> str:
    c = {k: v for k, v in cfg.items() if k != "history"}
    return hashlib.sha256(json.dumps(c, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def source_sha16(cfg: dict) -> str | None:
    p = ROOT / cfg["base"]["source"]
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.is_file() else None


def finalize(cfg: dict) -> dict:
    cfg["warnings"] = compute_warnings(cfg)
    cfg["timeline"]["unsupported"] = compute_unsupported(cfg)
    cfg["base"]["sha256_16"] = source_sha16(cfg) or cfg["base"].get("sha256_16")
    return cfg


def set_value(cfg: dict, key: str, raw) -> None:
    """'eye_size'·'gesture.enabled' 같은 키로 값을 넣는다. 문자열이면 json 으로 해석 시도."""
    if isinstance(raw, str):
        try: raw = json.loads(raw)
        except ValueError: pass
    parts = key.split(".")
    if parts[0] in ("face", "motion", "timeline"):
        node = cfg[parts[0]]; parts = parts[1:]
    elif parts[0] in cfg["face"]:
        node = cfg["face"]
    elif parts[0] in cfg["motion"]:
        node = cfg["motion"]
    else:
        raise ConfigError(f"알 수 없는 키: {key}")
    for p in parts[:-1]:
        node = node[p]
    if parts[-1] not in node:
        raise ConfigError(f"알 수 없는 키: {key}")
    node[parts[-1]] = raw


def _names(directory: Path) -> dict:
    out = {}
    for p in sorted(Path(directory).glob("*.json")):
        if p.name.endswith(".example.json") or p.name.startswith("face_landmarks"):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if d.get("schema") == SCHEMA:
            out[d["name"]] = p
    return out


def _write(path: Path, cfg: dict) -> None:
    Path(path).write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_config(path) -> dict:
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate(cfg)


def save_config(cfg: dict, directory=CONFIG_DIR, filename: str | None = None, now: datetime | None = None) -> Path:
    """새 이름만 저장한다. 이미 있는 name 이면 ConfigExistsError(잠긴 파일이면 ConfigLockedError)."""
    cfg = finalize(copy.deepcopy(cfg)); validate(cfg)
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    exist = _names(directory).get(cfg["name"])
    if exist is not None:
        if json.loads(exist.read_text(encoding="utf-8")).get("locked"):
            raise ConfigLockedError(f"'{cfg['name']}' 은 잠금 상태 — 수정·덮어쓰기 불가, 새 이름으로 저장하세요")
        raise ConfigExistsError(f"'{cfg['name']}' 이름이 이미 있음 — 새 이름을 쓰세요")
    path = directory / (filename or f"{cfg['name']}.json")
    if path.exists():
        raise ConfigExistsError(f"{path.name} 파일이 이미 있음 — 새 이름을 쓰세요")
    cfg["saved_at"] = now_iso(now)
    cfg["history"] = list(cfg.get("history") or []) + [
        {"at": cfg["saved_at"], "action": "created", "name": cfg["name"], "content_sha256_16": content_sha(cfg)}]
    _write(path, cfg)
    return path


def update_config(path, changes: dict, now: datetime | None = None) -> dict:
    """기존 파일 수정. 잠긴 파일은 ConfigLockedError. changes: {'eye_size': 1.05, ...}"""
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    if cfg.get("locked"):
        raise ConfigLockedError(f"'{cfg['name']}' 은 잠금 상태 — 수정 불가 (unlock_copy 로 새 이름 사본을 만드세요)")
    for k, v in changes.items():
        set_value(cfg, k, v)
    finalize(cfg); validate(cfg)
    cfg["saved_at"] = now_iso(now)
    cfg["history"].append({"at": cfg["saved_at"], "action": "updated", "name": cfg["name"], "content_sha256_16": content_sha(cfg)})
    _write(Path(path), cfg)
    return cfg


def lock_config(path, now: datetime | None = None) -> dict:
    cfg = load_config(path)
    if not cfg["locked"]:
        cfg["locked"] = True
        cfg["history"].append({"at": now_iso(now), "action": "locked", "name": cfg["name"], "content_sha256_16": content_sha(cfg)})
        _write(Path(path), cfg)
    return cfg


def unlock_copy(path, new_name: str, directory=None, now: datetime | None = None) -> Path:
    """잠금 해제는 새 이름 사본을 만들 때만 허용(원본은 잠긴 채 유지)."""
    src = load_config(path)
    cfg = copy.deepcopy(src); cfg["name"] = new_name; cfg["locked"] = False
    cfg["history"] = list(src["history"]) + [{"at": now_iso(now), "action": "unlock_copy", "from": src["name"], "name": new_name}]
    d = Path(directory) if directory else Path(path).parent
    if new_name in _names(d):
        raise ConfigExistsError(f"'{new_name}' 이름이 이미 있음 — 새 이름을 쓰세요")
    out = d / f"{new_name}.json"
    cfg["saved_at"] = now_iso(now)
    _write(out, cfg)
    return out
