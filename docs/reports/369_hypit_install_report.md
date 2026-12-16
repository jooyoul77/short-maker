# 369 hypit 설치 보고

**3줄 요약**
1. `hypit` 스킬을 전역 설치했다(`~\.claude\skills\hypit`). `@hypit/hypit` 실행 파일은 0.3.8.
2. `doctor` 는 hypit 프로젝트가 없어 오류를 냈다(프로젝트 생성은 금지라 하지 않음). 유료·로그인 호출 0회.
3. 가이드 `docs/guides/hypit_reference_workflow.md` 와 이 보고서를 작성했다. skills.sh 의 Snyk 평가는 High Risk(4건)였다.

HEAD: 시작 `1a19737` / 끝은 푸시 후 RESULT 참고

## 환경
| 항목 | 값 |
|---|---|
| node | v24.14.0 (22.20 이상, 통과) |
| npm / npx | 11.9.0 / 11.9.0 |
| pnpm | 없음 |
| python | 3.14.3 (hypit 런타임 요구 3.10–3.13 밖) |
| uv | 0.13.15 |
| ffmpeg | 9.1-full_build |

## 설치 결과
- 명령: `npx -y skills@latest add hypit-ai/hypit -g -a claude-code -s hypit -y` → `✓ hypit (copied) → ~\.claude\skills\hypit`, "Installation complete".
- `skills list -g`: hypit, Agents: Claude Code, Source: hypit-ai/hypit.
- 파일: `SKILL.md`(28.7K), `agents/`, `references/`.
- lock(`~/.agents/.skill-lock.json`): commit `11ddf34c5a5f20cc17e82e9277fc879d2c371fd3`, skillFolderHash `c5354b5a893fe5704da4ed765c4e0006efa3e067`, installedAt 2026-12-16T04:28:51Z.
- 보안 평가(설치 화면): Gen Safe · Socket 0 alerts · **Snyk FAIL/HIGH (4 issues)**. 상세 https://skills.sh/hypit-ai/hypit/hypit/security/snyk — 사용 전 검토 필요. `--json`·`--no-telemetry` 는 쓰지 않았다.

## 실행 파일 확인 (`D:\hypit-lab`)
- `npx -y @hypit/hypit@latest --version` → `0.3.8`
- `doctor` → `CLI_ERROR No Hypit project was found; run inside a package.json with hypit.project set to true, or pass --project <directory>`. `doctor --help` 로 `--runtime/--project/--endpoint` 옵션 확인. 프로젝트 생성은 금지라 넘어감.
- 로그인·HypiHub·API 키: **미설정**, 입력 요구 화면 없었음.
- `D:\hypit-lab`: 빈 폴더(0 용량, 파일 없음). 저장소에 커밋 안 함.

## 건드리지 않은 것
- `studio/`·`STANDARDS.md`·`cozy_lofi/`·`ai_gateway/` 변경 0 (아래 `git status --short` 확인, 새 파일 2건뿐).
- `data/reference_db/` 미생성. 영상 생성·수집·다운로드 없음.

## 가이드 목차 확인
- [x] 연결 흐름(§2)
- [x] `reference_db_v1` 스키마(§3)
- [x] `media_slots`(§5)
- [x] 발성(§6)
- [x] 효과·모션(§7)

## 실패·우회
설치 실패 없음. `doctor` 오류는 위와 같고 우회하지 않았다. 가이드의 실제 분석 부분은 "미검증"(영상 1편도 돌리지 않음).

## 다음에 할 일
- 수집기·검증기·`media_slots` 렌더러(`#370`).
- 필요하면 Python 3.13 이하 환경에서 `hypit` 프로젝트를 만들어 `doctor` 재실행.

RESULT: ok (skill_installed=true, hypit_version=0.3.8, paid_calls=0, touched_pipeline=false)
