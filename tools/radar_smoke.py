"""radar_batch 스모크 1키워드(실제 YouTube search 100 units + Gemini 1회 + 자막 1개) + 하루 1회 가드 확인.
테스트가 오늘 03:30 정식 실행을 막지 않도록 끝나면 studio/state/radar_daily.json 을 지운다."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from studio import radar_batch  # noqa: E402

KW = "다이소 꿀템"      # 다이소 꿀템
t0 = time.time()
rc1 = radar_batch.main(["--only", KW, "--force", "--no-channels", "--transcripts", "1"])
print(f"[smoke] 1차(--force) rc={rc1} {time.time() - t0:.0f}s", flush=True)
q = json.loads(radar_batch.QUOTA.read_text(encoding="utf-8")) if radar_batch.QUOTA.exists() else {}
print(f"[smoke] quota after: {q}", flush=True)
rc2 = radar_batch.main(["--only", KW, "--no-channels", "--transcripts", "1"])
q2 = json.loads(radar_batch.QUOTA.read_text(encoding="utf-8")) if radar_batch.QUOTA.exists() else {}
print(f"[smoke] 2차(가드) rc={rc2} units 변화 없음={q.get('units') == q2.get('units')}", flush=True)
radar_batch.DAILY.unlink(missing_ok=True)
print("[smoke] radar_daily.json 삭제(정식 03:30 실행을 막지 않도록)", flush=True)
sys.exit(0 if rc1 in (0, 1) and rc2 == 0 else 1)
