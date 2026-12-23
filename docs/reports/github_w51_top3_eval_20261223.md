# GitHub TOP10(12/21) 알짜 3종 평가: 포니테일 · 컨텍스트 모드 · 월드 모니터 (2026-12-24, 읽기 전용)

> 범위: README·공개 문서만 읽었다. **설치·설정 변경·벤치 실행 없음**(GPU·기존 환경 무간섭).
> 아래 수치는 각 프로젝트의 자체 주장이다. 우리 환경 실측은 없다.
> 원문 쇼츠(`esf121V0O50`)는 직접 열지 않았고, 지시문에 적힌 수치를 각 README와 대조했다.
> 같은 날 `github_top3_eval_20261223.md`(Strata·magnitude·awesome-design-md)는 이미 완료되어 있어 별도 파일로 쓴다.

## 1. 한눈 비교

| 항목 | 포니테일 (Ponytail) | 컨텍스트 모드 (Context Mode) | 월드 모니터 (World Monitor) |
|---|---|---|---|
| 저장소 | `DietrichGebert/ponytail` | `mksglu/context-mode` | `koala73/worldmonitor` |
| 정체 | AI에게 "코드를 적게 써라"를 가르치는 스킬/플러그인 | 긴 도구 출력을 로컬 DB에 두고 필요한 줄만 검색해 주는 MCP+훅 | 세계 분쟁·항로·시장·국가 위험 실시간 지도 대시보드 |
| 라이선스 | **MIT** | **Elastic License 2.0**(소스 공개, 오픈소스 아님) | 코드 **AGPL-3.0**, SDK·CLI는 MIT. 호스팅 서비스는 별도 EULA |
| 우리 적용성 | 쉬움(플러그인 2줄). 효과는 코드 작업에만 | 가능하나 훅·MCP를 건드려 **RTK·기존 훅과 겹침 위험** | 코드 도입 불필요. **화면 레퍼런스용**으로만 가치 |
| 판정 | 보류(소규모 시험 후보) | **보류**(RTK와 중복) | 레퍼런스로만 사용(캡처 규정 확인 후) |

## 2. 포니테일

- **주장(README)**: 코드 `-53%`·시간 `-41%`·비용 `-26%`·토큰 `-45%`. 위험 로직에 테스트가 붙는 비율 `68%→98%`.
- **조건**: Claude Code 전용 측정, 같은 에이전트 with/without, 39개 과제(FastAPI+React 실제 저장소 포함), Opus 5.5, 5회씩.
- **읽을 때 주의**
  - `98%`는 줄 단위 커버리지가 아니라 "위험 로직 중 테스트가 있는 비율"이다. 에이전트 테스트가 주입 버그를 잡는 비율은 `46%→66%`로 더 낮다.
  - 외부 검증은 더 보수적이다. JetBrains 블로그 실측은 과제당 약 `10%` 절감으로, 광고의 절반 수준이다. Windows에서 메시지마다 수 초 지연되는 버그도 보고됐다(2차 출처, 우리 PC 미확인).
  - 기사마다 `54%`·`22%` 등 수치와 별 수가 엇갈린다. README 원문 기준 `53%`가 맞다.
- **설치**: Claude Code는 `/plugin marketplace add DietrichGebert/ponytail` → `/plugin install ponytail@ponytail`. VS Code 전용 절차는 README에 없고, `AGENTS.md` 복사 또는 `skills/ponytail/SKILL.md` 설치 방식이다(`INSTALL.md` 미확인).
- **우리 프로젝트와의 관계**: `CLAUDE.md` 방침상 구현은 무료 5단 체인(`fallback_coder`)이 맡고 클로드는 설계·스펙·테스트 계약만 쓴다. 클로드가 쓰는 코드가 적어서 절감 폭도 작다. 반대로 "테스트 없는 위험 로직" 방지는 `tests/test_*.py` 계약 방침과 맞는다.
- **제안**: 지금은 도입하지 않는다. 해보려면 `lane_side` 별도 worktree에서 코드 레인 1건에 한해 켜고, 전후 코드 줄 수와 턴 수를 비교한다. 이때 `SKILL.md` 본문은 먼저 읽어 훅·외부 호출이 없는지 확인한다.

## 3. 컨텍스트 모드

- **주장(README)**: 10KB 이상 출력 36건 중앙값 `-99.4%`. 범주별로 샌드박스 `99.5%`, 검색 `77.2%`, 묶음 `93.1%`, 훅 리다이렉트 `99.8%`.
- **조건**: macOS arm64, 2026-11-01, "컨텍스트에 들어간 바이트 ÷ 원본 바이트". **답변 품질과 비용 절감은 측정하지 않은 값**이다. 비용 `-24.5%`·`-37.6%`는 유료 Gateway 제품에 대한 한 사용자 계정 수치다.
- **무료 vs 유료 경계**
  - 플러그인은 무료이고 "free forever"를 내세운다. 단 라이선스는 ELv2다. 호스팅 서비스로 되팔기, 라이선스 키 기능 우회, 고지 삭제는 금지다. 내부 사용은 문제없다.
  - **Context Mode Gateway**는 별도 유료 호스팅 서비스(구독)다. 이쪽에 비용 절감 주장이 붙어 있다.
- **설치가 건드리는 것**: 플러그인 설치 시 MCP 서버·훅·스킬이 같이 들어온다. Claude Code 설정의 Bash·Read deny/ask 규칙도 읽는다. 데이터는 `~/.context-mode`(SQLite FTS5)에 쌓인다. 제거는 `context-mode setup --remove`. Windows는 지원하며 Git for Windows와 Node 24.15 이상이 필요하다(요약 근거라 설치 전 재확인 필요).
- **RTK와의 차이·중복**
  - RTK(`rtk hook claude`)는 Bash 명령 **출력을 압축해서** 돌려준다(손실 요약). 컨텍스트 모드는 큰 출력을 **통째로 로컬에 보관**하고, 필요할 때 `ctx_search`로 꺼내 쓴다(원본 보존).
  - 둘 다 `PreToolUse`에서 도구 호출을 가로챈다. 같은 Bash 호출에 훅 두 개가 걸리면 순서·충돌이 불확실하다. 우리는 이미 `hard_rule_guard.py`(Bash 가드)와 RTK 훅이 있어 세 번째를 얹는 것은 위험하다.
  - 장점은 RTK가 잘라낸 정보를 나중에 되찾을 수 있다는 것이다. 다만 우리 작업은 대부분 짧은 판정형이라 필요성이 낮다.
- **제안**: 도입하지 않는다. 긴 로그를 자주 분석하는 코드 레인(예: 전체 pytest 로그)에서 문제가 생기면 그때 별도 worktree에서만 시험한다.

## 4. 월드 모니터

- **정체**: 무료로 열리는 호스팅 대시보드(worldmonitor.app) + 셀프호스팅(Docker, 자체 키 또는 Ollama).
- **무료 vs Pro 경계**
  - 무료($0, 가입 불필요): Resilience 레이어를 뺀 모든 지도 레이어, 탭 3개, 기본 갱신 주기, 캐시된 AI 브리핑, 무료 계정 알림(국가 3곳), MCP 하루 5회.
  - Pro $39.99/월·$359.99/년(개인): Resilience 레이어, 맞춤 대시보드 10개, 분석 챗, 시나리오 엔진, 항로 탐색, 위젯 빌더, 알림 연동, MCP 하루 50회. 개인 라이선스이며 REST API 키는 포함하지 않는다.
  - Pro Business $49.99/월: 상업 라이선스, CSV/JSON/PDF 내보내기. API Starter $99.99/월: REST·SDK 키.
  - 셀프호스팅은 코드가 AGPL이라 무료다. 공개 배포하며 수정하면 소스를 공개해야 한다.
- **영상 활용(합법 범위)**
  - README·`license.mdx`에는 **화면 캡처·영상 사용에 관한 조항이 없다.** EULA(`worldmonitor.app/legal/eula`)와 상표 정책은 읽지 못했다. 캡처를 영상에 쓰기 전에 이 두 문서를 먼저 확인해야 한다.
  - AGPL은 코드에 대한 것이다. 화면에 보이는 **데이터·지도 타일·뉴스 헤드라인의 권리는 별개**다(출처별 라이선스, 지도 타일 출처 표기). README의 데이터 소스 카탈로그에 출처별 "license-posture"가 있으나 읽지 못했다.
  - 이름·로고는 상표다. "공식"처럼 보이게 쓰지 않는다. 유료 채널(Pro Business 상업 라이선스 문구)과 유튜브 수익화 영상의 관계도 EULA 확인 전에는 단정하지 않는다.
- **S.6088·경제 롱폼 활용안**
  1. **레퍼런스(안전)**: 레이아웃·색·정보 위계를 참고해 우리 `stats_longform` 렌더러로 **직접 다시 그린다.** 캡처를 쓰지 않으므로 권리 문제가 없다.
  2. **직접 캡처(조건부)**: EULA와 데이터 출처 표기를 확인한 뒤에만 쓴다. 쓰게 되면 화면에 `출처: World Monitor` 와 데이터 출처를 자막으로 넣는다.
  3. **셀프호스팅 후 녹화**: AGPL 코드는 문제없지만 데이터 피드 약관은 별도라 위 2번과 같은 확인이 필요하고, GPU·디스크 부담도 있다. 지금은 비권장.
- **제안**: 1번(레퍼런스 후 자체 제작)으로 간다. 캡처 사용은 EULA 확인 뒤 주열님 판단이 필요하다.

## 5. 보너스: 우리 설정에서 빠진 알짜 팁 3개

현재 `.claude/settings.json`에는 `.env`·`kits/**` deny, 업로드·push 확인(ask), Bash 가드(PreToolUse), Stop 게이트가 이미 있다. 그 위에서 빠진 것만 꼽았다. 이 항목은 일반 베스트 프랙티스에 우리 설정을 대조한 판단이다.

1. **PostToolUse 훅으로 편집 직후 자동 검사**: `.py` 편집 뒤 `python -m py_compile` 또는 관련 테스트 1개만 돌리게 하면 깨진 코드를 같은 턴에 발견한다. 현재는 Stop 게이트(끝날 때 1회)뿐이다. 기준 문서 규칙을 어기는 편집을 막는 데도 쓸 수 있다.
2. **`SessionStart`/`PreCompact` 훅으로 핵심 규칙 재주입**: 대화가 길어져 요약되면 "렌더 전 컨펌", "업로드 1탭 컨펌" 같은 규칙이 흐려질 수 있다. 짧은 규칙 요약을 컴팩트 전후에 다시 넣으면 안전하다.
3. **반복 절차를 스킬로 승격하고 CLAUDE.md는 더 줄이기**: 현재 `CLAUDE.md`가 길다. 제품 쇼츠·롱폼처럼 특정 작업에만 필요한 절차를 `.claude/skills/`로 옮기면 매 세션의 기본 토큰이 줄고 필요할 때만 로드된다. 이미 `docs/CLAUDE_DETAIL.md`로 일부 분리한 방식과 같은 방향이다.

## 6. 종합 권고

| 대상 | 지금 할 일 |
|---|---|
| 포니테일 | 도입 보류. 원하면 코드 레인 1건 시험 |
| 컨텍스트 모드 | 도입 안 함(RTK·훅과 중복·충돌 우려) |
| 월드 모니터 | 레퍼런스로 참고, 자체 렌더로 재현. 캡처 사용은 EULA 확인 후 컨펌 |

## 7. 출처

- [Ponytail 저장소](https://github.com/DietrichGebert/ponytail) · [JetBrains 실측](https://blog.jetbrains.com/ai/2026/07/ponytail-skill-claude-tested/)
- [context-mode 저장소](https://github.com/mksglu/context-mode)
- [World Monitor 저장소](https://github.com/koala73/worldmonitor) · [license.mdx](https://raw.githubusercontent.com/koala73/worldmonitor/main/docs/license.mdx)
