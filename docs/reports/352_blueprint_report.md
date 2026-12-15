# 352 청사진 기계 검증·설정 점검 보고 (설계 전용)

**한 줄 요약**: 청사진 기계 검증 항목은 모두 통과. 설정 파일은 읽기만 했다. `.env` 읽기 차단(deny)은 아직 적용되지 않았다.

- 시작 HEAD: `b8072ad` (main, `git pull --ff-only` → Already up to date)
- 청사진 커밋 `6cae449`: 시작 시점 최근 커밋 목록에 있음(기준 일치)
- 끝 HEAD: 이 보고서 커밋 직전 기준 `b8072ad`

## 2. 청사진 검증표 (§2 스크립트 출력)

| 항목 | 기대 | 실제 | 판정 |
|---|---|---|---|
| 청사진 크기 | — | 20,917B · 270줄 | 기준 일치 |
| 섹션 `## 0.`~`## 8.`, `### 2-1.`~`2-6.` | 누락 0 | 누락 없음 | pass |
| 6단계 산출물 8종 | 누락 0 | 누락 없음 | pass |
| 도구·모델 키워드 18종 | 누락 0 | 누락 없음 | pass |
| 토큰 3종 키워드 | 4개 | `Read(.env)`, `prompt-audit`, `exit 2`, `stop_hook_active` | pass |
| 청사진 게이트 | G1~G11 | G1~G11 | pass |
| 0-zero 항목 | 누락 0 | 누락 없음 | pass |
| 비밀값 패턴 | 0 | 0 | pass |
| 스토리보드 프레임 | 569 | 569 | pass |
| 스토리보드 컷 타입 | 4종 | cartoon_hook, documentary, compare, diagram | pass |
| 표준서(#351) 게이트 | G1~G11 | G1~G11 | pass |
| 표준서 모듈 | 12 | 12 | pass |

## 3. 토큰 절약 3종 상태표

| 항목 | 청사진 위치 | 현재 상태 | 다음 행동 |
|---|---|---|---|
| ① `.env` 읽기 차단(deny) | §4-1 | 사용자 설정 `permissions.deny` 없음 → **미적용** | 주열님이 `%USERPROFILE%\.claude\settings.json` 의 `permissions.deny` 에 3줄 추가 → `claude -p` 로 거부 확인 |
| ② `/doctor prompt-audit` | §4-2 | claude 2.1.334(기준 충족) · CLAUDE.md 4,930B | 리셋 후 대화형 창에서 1회, before/after 크기 기록 |
| ③ 테스트 훅 `exit 2` | §4-3 | 사용자 설정에 `PreToolUse` 훅 존재(내용은 읽지 않음) · 리포 설정엔 hooks 없음 | 기존 PreToolUse 와 충돌 확인 후, 1주 측정 뒤 `SHORTS_TEST_HOOK=1` 조건으로 켜기 |

## 4. 설정 파일 점검 (읽기만, 수정 0회)

| 경로 | 존재 | `permissions.deny` | `allow` 개수 | `hooks` 키 |
|---|---|---|---|---|
| `~/.claude/settings.json` | 있음 | 없음 | 11 | `PreToolUse` |
| `D:\shorts-maker\.claude\settings.json` | 있음 | 없음 | 11 | 없음 |

- 패치안 probe: `probe_ok ['Read(.env)', 'Read(*.env)', 'Read(config/telegram.json)']` (임시 폴더에만 기록, 리포 밖)
- 값·토큰은 출력하지 않았다.

## 5. 발견·어긋남

1. 브리프는 "리포 `.claude/` 폴더도 없다"고 했으나, 실제로는 `.claude/settings.json` 이 있다(allow 11, deny·hooks 없음).
2. CLAUDE.md 크기: 브리프 4,893B → 실측 **4,930B**(+37B).
3. 사용자 설정의 기존 `PreToolUse` 훅과 청사진 ③ 테스트 훅 `exit 2` 의 충돌 여부는 미확인.
4. 검증은 키워드·개수 존재 여부만 본다. 세 문서 사이의 의미 차이는 이번에 검증하지 않았다.

## 6. #353 인계 6단계

1. `studio/fusion/` 6모듈 구현
2. `preview_html.py` + vendor 3종
3. `anchor_cartoon_v1` 4포즈 알파 정리·해시 잠금
4. 배경 4장
5. 569프레임 렌더
6. `qa_351.json`·드라이브 업로드

## 7. 안 한 것

- 코드 0줄 · 이미지 0장 · 렌더 0회 · TTS 0회 · 드라이브 0회 · 업로드 0회
- 설정 파일 수정 0회 · 유료 호출 0원
- 청사진(`docs/specs/fusion_pipeline_v2_blueprint.md`) 수정 0회

RESULT {"blueprint_commit":"6cae449","check":"pass","sections":[],"stages":[],"tools":[],"token3_in_blueprint":["env_deny","prompt_audit","exit2"],"env_deny_applied":false,"gates":11,"secrets":0,"settings_found":true,"settings_modified":false,"code_lines":0,"images":0,"render":0,"drive":0,"commit":"(이 보고서 커밋 sha 는 git log -1 로 확인)"}
