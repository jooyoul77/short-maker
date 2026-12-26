"""1회성: 야간 점검 핵심 5줄을 텔레그램 OPS 방에 발송(스케줄러 08:00 에서 호출)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import event_router

LINES = [
    "표 이미지: 단어 단위 열 폭 보장·줄바꿈 수정(가성비·확인완료·1,500W 정상), pytest 통과",
    "pickle 알림: 로그 안 남던 2경로(실행 전 종료·재귀 가드)에 skip 로그 추가",
    ".gitignore: output/ 이미 제외라 추가 불필요, scratch_muse/ 는 폴더 없음",
    "유튜브 추적: data/raw 스냅샷 12-09 1건뿐, 스케줄러 등록 없음 → 매일 누적 안 됨",
    "빈 칸: youtube_raw 일일 등록 / infra-tech-kr 조회 지표 / 전환 로그 — docs/reports/overnight_audit_20261227.md",
]
event_router.emit_event("ops", "overnight_audit_20261227", LINES, topic="ops", wait=True)
