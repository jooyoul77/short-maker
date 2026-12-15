"""배경 플레이트 4장 생성(ComfyUI) + 캐릭터 잠금 대조 → manifest.json."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

from PIL import Image

CHAIN = ("z_image_turbo", "flux2_klein_4b", "flux1_schnell")
ROOT = Path(__file__).resolve().parents[2]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pick_model() -> dict:
    from ai_gateway import registry
    inst = {m["id"]: m for m in registry.detect_installed()}
    for mid in CHAIN:
        m = inst.get(mid)
        if m and m.get("installed") and m.get("commercial_ok"):
            return m
    raise RuntimeError("설치된 상업 사용 가능 이미지 모델 없음")


def ensure_comfy(base_url: str, wait_sec: int = 120):
    from ai_gateway.adapters.comfyui_image import ComfyImageAdapter
    ad = ComfyImageAdapter(base_url=base_url)
    if ad.is_up():
        return ad
    subprocess.Popen(["cmd", "/c", "start", "", "/min", str(ROOT / "5_start_comfyui.bat")])
    t0 = time.time()
    while time.time() - t0 < wait_sec:
        if ad.is_up():
            return ad
        time.sleep(3)
    raise RuntimeError("ComfyUI 기동 실패")


def plates(sb: dict, out_dir: Path) -> dict:
    from ai_gateway import registry
    from ai_gateway.adapters.base import ImageRequest
    out_dir.mkdir(parents=True, exist_ok=True)
    ad = ensure_comfy(registry.COMFY_URL)
    model = pick_model()
    items = []
    for a in sb["assets"]:
        if not a["id"].startswith("plate_"):
            continue
        dest = out_dir / f"{a['id']}.png"
        raw = out_dir / f"{a['id']}_raw.png"
        res = None
        for _ in range(2):  # 실패 장은 1회만 재시도
            req = ImageRequest(model=model["id"], prompt=a["prompt_en"], seed=a["seed"],
                               width=1344, height=768, steps=8, out_path=str(raw))
            res = ad.generate(model, req)
            if res.ok:
                break
        if not res or not res.ok:
            raise RuntimeError(f"{a['id']} 생성 실패: {res.error if res else '?'}")
        Image.open(raw).convert("RGB").resize((1920, 1080), Image.LANCZOS).save(dest)
        raw.unlink(missing_ok=True)
        items.append({"key": a["id"], "file": dest.name, "sha256": _sha(dest), "seed": a["seed"],
                      "prompt": a["prompt_en"], "w": 1920})
    return {"schema": "assets_v1", "model": model["id"], "items": items}


def character_lock(lock_json: Path, dest_dir: Path) -> dict:
    lock = json.loads(lock_json.read_text(encoding="utf-8"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    seen, bad = [], []
    for pose, info in lock["poses"].items():
        src = ROOT / info["file"]
        if _sha(src) != info["sha256"]:
            bad.append(pose)
        (dest_dir / f"{pose}.png").write_bytes(src.read_bytes())
        seen.append(pose)
    if bad:
        raise RuntimeError(f"앵커 해시 불일치: {bad}")
    return {"version": lock["version"], "lock": str(lock_json.relative_to(ROOT)).replace("\\", "/"),
            "poses_seen": seen, "hash_match": True,
            "pose_fallback": {"emphasis": "explain", "idle_blink": "squish0.98"}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sb", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--anchor-dest", required=True)
    ap.add_argument("--skip-plates", action="store_true")
    a = ap.parse_args()
    sb = json.loads(Path(a.sb).read_text(encoding="utf-8"))
    out = Path(a.out)
    man_p = out / "manifest.json"
    if a.skip_plates and man_p.exists():
        man = json.loads(man_p.read_text(encoding="utf-8"))
    else:
        man = plates(sb, out)
    man["character"] = character_lock(ROOT / "assets/anchor_cartoon_v1/anchor_cartoon_v1.json", Path(a.anchor_dest))
    man_p.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"plates={len(man['items'])} model={man['model']} anchor_match={man['character']['hash_match']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
