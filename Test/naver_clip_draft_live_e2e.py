"""[TEST] 클립 임시저장 draft 수정→삭제 라이브 실기(공개 0). 사용: python Test/naver_clip_draft_live_e2e.py update|delete <draft_id>"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import channel_ops  # noqa: E402

T = "[TEST] 20261228 클립 임시저장 점검"
step, did = sys.argv[1], sys.argv[2]
if not T.startswith("[TEST]"):
    raise SystemExit("TEST 제목만 허용")
if step == "update":
    spec = {"title": T, "description": T + "\n수정된 테스트 설명입니다. #테스트 #점검 #수정", "tags": ["테스트", "점검", "수정"]}
    r = channel_ops._clip_edit("update", {"post_id": did, "spec": spec}, T)
else:
    r = channel_ops._clip_edit("delete", {"post_id": did}, T)
print(step, json.dumps(r, ensure_ascii=False, default=str)[:900])
sys.exit(0 if r.get("ok") else 1)
