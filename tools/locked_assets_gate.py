"""locked_assets 검증기 (#8065319076 코드화). 확정(잠금) 컷·자산이 리빌드/수정 중 누락·변경되면 FAIL.
locked_assets.json 형식:
  {"project": "일본국방비_v4b",
   "locked": [{"id": "cut03", "path": "cuts/cut03.mp4", "sha256": "..."}],
   "must_contain": [{"file": "script.txt", "text": "다카이치"}]}   # path 는 json 위치 기준 상대경로
사용:
  python tools/locked_assets_gate.py lock  <프로젝트폴더> id=상대경로 ...   # 잠금 파일 생성/갱신
  python tools/locked_assets_gate.py check <프로젝트폴더 | locked_assets.json>  # FAIL 이면 종료코드 1
"""
import hashlib, json, sys
from pathlib import Path

NAME = "locked_assets.json"


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _json_path(p):
    p = Path(p)
    return p / NAME if p.is_dir() else p


def lock(project_dir, items):
    """items: {id: 상대경로}. 현재 파일 해시로 잠금 항목을 만들거나 갱신한다."""
    jp = _json_path(project_dir)
    data = json.loads(jp.read_text(encoding="utf-8")) if jp.exists() else {"project": jp.parent.name, "locked": []}
    cur = {e["id"]: e for e in data.get("locked", [])}
    for i, rel in items.items():
        cur[i] = {"id": i, "path": rel, "sha256": sha256_of(jp.parent / rel)}
    data["locked"] = list(cur.values())
    jp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return jp


def check(path):
    """-> {"verdict": PASS|FAIL, "missing": [id], "changed": [id], "text_missing": [...], "errors": [...]}"""
    jp = _json_path(path)
    res = {"verdict": "PASS", "missing": [], "changed": [], "text_missing": [], "errors": []}
    if not jp.exists():
        res["errors"].append(f"{NAME} 없음: {jp}")
        res["verdict"] = "FAIL"
        return res
    data = json.loads(jp.read_text(encoding="utf-8"))
    base = jp.parent
    for e in data.get("locked", []):
        f = base / e["path"]
        if not f.is_file():
            res["missing"].append(e["id"])
        elif sha256_of(f) != e["sha256"]:
            res["changed"].append(e["id"])
    for m in data.get("must_contain", []):
        f = base / m["file"]
        txt = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
        if m["text"] not in txt:
            res["text_missing"].append(f'{m["file"]}:{m["text"]}')
    if res["missing"] or res["changed"] or res["text_missing"] or res["errors"]:
        res["verdict"] = "FAIL"
    return res


def main(argv):
    if len(argv) >= 2 and argv[0] == "lock":
        items = dict(a.split("=", 1) for a in argv[2:])
        print("잠금 저장:", lock(argv[1], items))
        return 0
    if len(argv) == 2 and argv[0] == "check":
        r = check(argv[1])
        print(r["verdict"])
        for k, label in (("missing", "누락"), ("changed", "변경"), ("text_missing", "필수문구 누락"), ("errors", "오류")):
            for x in r[k]:
                print(f"  {label}: {x}")
        return 0 if r["verdict"] == "PASS" else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
