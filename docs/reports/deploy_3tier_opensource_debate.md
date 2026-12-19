# Test → QA → Production 구조 & 오픈소스 도입 의논 (2026-12-19)

참가: **Claude(Sonnet 5.5)** · **gpt-oss-120b**(Groq, 무료 클라우드 체인) · **qwen3:14b**(Ollama 로컬, 찬성 담당) · **gemma4:12b**(Ollama 로컬, 반대 담당).
`fallback_coder` 는 코딩 에이전트라 의논용으로 쓸 수 없어, 같은 무료 체인(`studio.gemini_text.generate`)과 Ollama 에 같은 질문을 던졌다. 코드 수정 없음.

## 사실 확인 (저장소 실측)
- `.git` 3.2GB, tests 201개, `.github/`·justfile·dvc 없음. 이미 있는 것: 코드 레인 worktree(`D:\shorts-maker-code-lane`), `git_push.lock`/`CODE_LOCK`, `tools/git_push_locked.py`, `ai_gateway/quality_gate.py`, `D:\shared_assets`.
- 즉 "새 인프라"보다 **이미 있는 조각을 이름 붙여 잇는 것**이 핵심.

## 모델별 의견
| 쟁점 | gpt-oss-120b | qwen3:14b | gemma4:12b (반대역) | Claude |
|---|---|---|---|---|
| ① 코드/자산 분리 | Git+DVC+rclone, LFS는 비용·수 부담 | DVC+rclone | DVC/LFS는 1대 PC에 과잉 → 정션만 | **정션+`shared_assets`+해시 매니페스트만 Git**. DVC는 원격 저장소가 없어 이득 적음(보류), rclone은 백업용 선택 |
| ② Test→QA→Prod | self-hosted runner+Environments+just | just/invoke+worktree+runner | invoke+수동 승격, CI 최소화 | **just + worktree 2개(dev/prod) + git 태그 승격**. 러너는 2단계 보류 |
| ③ daemon·스케줄러 충돌 | GPU/파일잠금 우려 → 오프피크·저우선순위 | 리소스 경쟁·파일잠금 우려 | GPU 경합·데드락 우려 → 스케줄러 단독 | **데몬은 prod worktree 경로만 바라보게 고정**, 승격은 기존 락 + 큐 idle 일 때만 |
| 최종 | DVC+rclone+runner+just | DVC+rclone+just+worktree+runner | worktree+정션+invoke | 아래 합의안 |

### 찬반 요약
- **runner(GitHub Actions self-hosted)**: 찬성 2 / 반대 1. 우려=렌더 GPU 와 경합, 외부 트리거가 PC에서 코드 실행하는 보안면, 단일 PC 장애 시 CI도 같이 죽음. → **Phase 2 로 보류**, 먼저 로컬 `just` 로 흐름을 굳힌다.
- **DVC**: 찬성 2 / 반대 1(+Claude 반대). 원격 스토리지·캐시 이중화가 생겨 오히려 복잡. → **보류**(자산이 팀 공유가 필요해질 때 재검토).
- **Woodpecker/Docker**: 전원 비추천. Windows 11 Home 은 WSL2 의존, 1대 PC에 과함.
- **just**(단일 exe, Windows 지원) vs invoke(파이썬, 이미 venv 사용): 동률. 레시피가 대부분 pytest/파이썬 호출이라 **just 우선, 불편하면 invoke**.

## 합의안 (Phase 1 적용 기준)
1. **저장소 분리**: Git=코드·설정·문서만. 자산은 `D:\shared_assets` + 정션, Git에는 `assets.manifest.json`(경로·sha256·크기)만. pre-commit 에 "5MB 초과·`node_modules`·영상/블렌드 확장자 차단" 가드. 기존 `.git` 3.2GB 정리(`git filter-repo`)는 **히스토리 재작성이라 별도 확인 후 Phase 2**.
2. **3단 구조(집 PC 1대)**
   - **Test**: `just test` = 관련 pytest 1~2개 파일 → 필요 시 전체 + 로컬 샘플 1컷 렌더.
   - **QA**: `just qa` = 전체 pytest + `quality_gate` + 자산 매니페스트 검증 + 업로드 게이트 dry-run. 전부 PASS 여야 다음 단계.
   - **Prod**: `just promote` = QA PASS 시 태그 `prod/YYYYMMDD-N` 생성 → `D:\shorts-maker-prod`(worktree) 를 그 태그로 체크아웃. **롤백** `just rollback` = 직전 prod 태그로 체크아웃(1명령, 자산은 불변이라 영향 없음).
3. **충돌 회피**: 데몬·작업 스케줄러의 실행 경로를 **prod worktree 로 고정**(경로가 안 바뀌므로 스케줄러 재등록 불필요). 승격은 `git_push.lock` 와 같은 방식의 `promote.lock` + 큐가 idle(렌더·업로드 없음)일 때만. 개발/코드 레인은 기존 dev worktree 그대로.
4. **외부 공개 발행·결제·로그인은 기존 규칙대로 1탭 컨펌 유지**(승격 ≠ 발행).

## 예상 오류와 복구
| 오류 | 원인 | 복구 |
|---|---|---|
| 정션 끊김/자산 없음 | 드라이브·경로 변경 | `just assets-check` 가 매니페스트로 탐지 → 정션 재생성 스크립트 |
| 체크아웃 중 파일 잠김(Windows) | 데몬·렌더가 파일 점유 | idle 확인 후에만 승격, 실패 시 자동 직전 태그 복귀 |
| prod 에 `.venv`·`.env` 없음 | worktree 는 불가침 파일을 안 가져옴 | prod 는 메인 `.venv`·`.env` 를 참조(복사·커밋 금지), 승격 전 존재 검사 |
| GPU 경합 | QA 샘플 렌더 vs 실서비스 렌더 | QA 렌더는 idle 시에만, 아니면 pytest 만 |
| 승격했는데 QA 통과분과 다름 | 승격 후 수정 | 태그는 커밋 SHA 고정, `promote` 는 QA 통과 SHA 만 허용 |
| CRLF·BOM | Windows 체크아웃 | `.gitattributes` 로 UTF-8·LF 고정 |

## 다음 단계
Phase 1 지시서(코드 레인): `justfile`(test/qa/promote/rollback/assets-check) + `tools/promote.py` + `.gitignore` 5MB 가드 + 단위 테스트. 설계서·테스트 계약은 Claude, 구현은 `fallback_coder`.
