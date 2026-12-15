"""스토리보드 잠금: 스펙 원본은 건드리지 않고 복사본의 status/id 만 바꾸고 sha256 을 남긴다."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256_file(p: str | Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p: str | Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def lock(src: str | Path, out: str | Path, new_id: str = "fusion_351") -> str:
    sb = load(src)
    sb["status"] = "locked"
    sb["id"] = new_id
    o = Path(out)
    o.parent.mkdir(parents=True, exist_ok=True)
    o.write_text(json.dumps(sb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return sha256_file(o)


def check(sb: dict) -> list[str]:
    """구조 계약 위반 목록(빈 리스트=통과)."""
    errs: list[str] = []
    cuts = sb.get("cuts", [])
    total = sb["format"]["frames"]
    if not cuts:
        return ["cuts 없음"]
    if cuts[0]["type"] != "cartoon_hook" or cuts[0]["id"] != "C1":
        errs.append("첫 컷이 C1 cartoon_hook 아님")
    if cuts[-1]["type"] != "diagram" or cuts[-1]["id"] != "C4":
        errs.append("마지막 컷이 C4 diagram 아님")
    if cuts[0]["frames"][0] != 0 or cuts[-1]["frames"][1] != total:
        errs.append("컷 프레임 합이 전체와 안 맞음")
    for a, b in zip(cuts, cuts[1:]):
        if a["frames"][1] != b["frames"][0]:
            errs.append(f"{a['id']}→{b['id']} 프레임 끊김")
    chain = next((e for e in cuts[-1]["elements"] if e["id"] == "chain"), None)
    if not chain or not any("?" in n["label"] for n in chain["nodes"]):
        errs.append("C4 '?' 노드 없음")
    c3 = cuts[2]
    rows = [e for e in c3["elements"] if e["id"].startswith("row")]
    if len(rows) != 2:
        errs.append("C3 비교표 2행 아님")
    if sb["format"]["transition"].get("white_flash"):
        errs.append("white_flash true")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--id", default="fusion_351")
    a = ap.parse_args()
    h = lock(a.lock, a.out, a.id)
    errs = check(load(a.out))
    print(f"sha256 {h}")
    for e in errs:
        print("FAIL", e)
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
