"""[TEST] 임시저장 create→draft_update→draft_delete 라이브 실기. mode=draft 전용, 공개 0."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import naver_blog_ops as ops
T = "[TEST] 20261228 E2E"
EXTRA = {"mode": "safe", "tags": ["테스트"], "category": "◆ 살림·주방·해외꿀템", "category_no": "11", "images": ["D:/shorts-maker/.tmp_cars.png"]}
base = {"title": T, "body": "E2E 임시저장 테스트 본문입니다.\n{{img:0}}", **EXTRA}
upd = {**base, "body": "E2E 임시저장 수정본 본문입니다.\n{{img:0}}"}
step = sys.argv[1]
if step == "create": r = ops.create(base, dry_run=False, mode="draft")
elif step == "update": r = ops.draft_update(upd, T, dry_run=False)
elif step == "delete": r = ops.draft_delete(T, dry_run=False)
print(step, json.dumps(r, ensure_ascii=False, default=str))
sys.exit(0 if r.get("ok") else 1)
