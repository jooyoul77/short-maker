import json, sys
sys.path.insert(0, ".")
from tools import channel_ops as co
T = "[TEST] 20261228 클립 임시저장 점검"
spec = {"video": "D:/shorts-maker/rendered/vtuber_overlay_test_v2_9x16.mp4", "title": T, "description": T + "\n테스트 설명 #테스트 #점검", "tags": ["테스트", "점검"], "skip_qa": True, "category1": "리빙, 홈", "category2": "리빙, 홈"}
r = co.dispatch("naver_clip", "create", {"spec": spec}, T, dry_run=False)
print(json.dumps(r, ensure_ascii=False, default=str)[:1200])
