# Test→QA→Prod (Phase 1). 설계: docs/reports/deploy_3tier_opensource_debate.md
set shell := ["powershell.exe", "-NoLogo", "-Command"]
py := "D:/shorts-maker/studio/.venv/Scripts/python.exe"

# 관련 테스트 1~2개: just test tests/test_x.py
test *files:
    {{py}} -m pytest {{files}} -q

# 전체 pytest + 5MB 가드 → 전부 통과하면 QA 통과 기록(승격 허용 조건)
qa:
    D:/tools/gitleaks/gitleaks.exe detect --source . --no-git --redact --no-banner -c .gitleaks.toml
    {{py}} -m ruff check .
    {{py}} tools/promote.py size-guard
    {{py}} -m pytest tests -q -n 6
    {{py}} -m sm.cli.main mark test pass
    {{py}} -m sm.cli.main qa
    {{py}} tools/promote.py qa-pass

# 자산 정션(D:\shared_assets) 연결
link-assets:
    {{py}} tools/promote.py link-assets

assets-check:
    {{py}} tools/promote.py status

# QA 통과 sha 만, 큐 idle + promote.lock 일 때만 prod 태그 승격
promote:
    {{py}} tools/promote.py promote

rollback:
    {{py}} tools/promote.py rollback

# Test→Prod 승격 한 줄(QA 통과·겹침·유휴 검사 → 태그 → main 빨리감기 → QA 폴더 동기화 → 필요 시 워커 재기동). `just ship -- --dry-run` 은 판단만.
ship *ARGS:
    {{py}} tools/ship.py {{ARGS}}

# 로컬 Remotion 샘플 1편 렌더 + 품질 게이트(외부 발행 없음)
sample:
    {{py}} -m sm.cli.main sample

state:
    {{py}} -m sm.cli.main state
