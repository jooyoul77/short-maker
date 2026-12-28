import json, sys
sys.path.insert(0, ".")
from tools import channel_ops as co
old = "[TEST] 20261228 클립 임시저장 점검"
new = "[TEST] 20261228 클립 고유 3129480"
r = co._clip_edit("update", {"post_id": "3129480", "spec": {"title": new, "description": new + "\n수정 #테스트 #점검", "tags": ["테스트"]}}, old)
print("update", json.dumps(r, ensure_ascii=False, default=str)[:300])
if r.get("ok"):
    r = co._clip_edit("delete", {"post_id": "3129480"}, new)
    print("delete", json.dumps(r, ensure_ascii=False, default=str)[:400])
