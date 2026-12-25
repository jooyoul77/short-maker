# reason_code 표준 사전 (4단 진화 플라이휠)

`logs/process_events.jsonl` 의 `reason_code` 는 아래 16개 중 하나로 쓴다. 자유 문구는 `tools/weekly_evolution.py` 가 키워드로 가장 가까운 코드에 묶고, 못 찾으면 `unknown`.
기록: `python tools/log_event.py append ... --reason-code 403_block`

| 코드 | 1줄 정의 | 대응 스킬/게이트 |
|---|---|---|
| `403_block` | 대상 사이트가 접근·수집을 403/봇 차단으로 거부 | `studio/uploaders/` 재시도 금지, 출처 대체 (`docs/CLAUDE_DETAIL.md`) |
| `login_expired` | 로그인 풀림·2단계 인증 요구 (`needs_login`) | 업로드 게이트, 1탭 컨펌 (CLAUDE.md 자율 권한) |
| `captcha_hit` | 캡차·사람 확인 화면에 막힘 | 업로드 게이트, 수동 개입 |
| `jitter_fail` | 컷 전환·자막 타이밍 지터 검사 불합격 | `ai_gateway/jitter_check.py` |
| `audio_defect` | TTS·믹스 음성 결함(끊김·클리핑·숫자 오독) | `ai_gateway/audio_defects.py`, `tts_numbers.py`, `voice_guard.py` |
| `fact_fail` | 수치·주장 검증 실패 | `ai_gateway/fact_check.py`, `claim_check.py` (`verified_facts`) |
| `tty_locked` | 터미널/세션 점유·락 파일로 실행 불가 | 워커 락(`CODE_LOCK`, `git_push.lock`) |
| `timeout` | 시간 초과(워커 1시간 경보·4시간 하드) | `studio/worker.py run_bounded` |
| `rate_limit_429` | API 호출 한도(429)·클로드 한도 대기 | `ai_gateway/router.py` 폴백 체인 |
| `vram_oom` | GPU 메모리 부족·렌더 점유 | `ai_gateway/local_llm_guard.py` (GPU 유휴 확인) |
| `selector_miss` | 웹 UI 셀렉터 못 찾음(사이트 개편) | 업로더 셀렉터 점검 |
| `missing_report_json` | 영상 옆 `<이름>_report.json`(렌더·STT 비교 근거) 누락·깨짐 → 승인 뒤 `qc_failed` | `scripts/approved_publish.py enqueue` 사전 검사(`report_problems`) |
| `stt_number_mismatch` | STT 숫자 비교 불일치(오독·표기 차·대본 한글수사 파싱 오류 포함) | `ai_gateway/quality_gate.py` 숫자 게이트(`number_items`·`_mask_day_il`) |
| `shortcut_substitution` | 지시한 도구·에셋·노드를 임의 대체(구체 대용·`Noise` 땜빵·`PIL` 후처리)하거나 필수 애드온 미사용 → `FAIL(blocked)` | `studio/blender_kit/qa_gate.py` `--require-addon`·`--no-pil-post` |
| `ref_mismatch` | 참고 영상/사진(원작 최종 컷)과 결과물이 형태·질감에서 크게 다름 | `qa_gate.py --ref` (`_compare.png` + 비전 대조) |
| `unknown` | 위에 해당 없음 — 주간 리포트에서 재분류 대상 | `tools/weekly_evolution.py` |

## domain 표준 (성공 + 이슈 통합 추적)

`process_events.jsonl` 레코드에 선택 필드 `domain`·`status`(`ok`/`fail`/`blocked`)·`artifact`·`note`(재현 가능한 성공 요인 또는 원인 1줄)를 쓴다. 구 레코드는 `track`→`domain`, `result`→`status`(pass→ok)로 자동 환산(하위호환).

| domain | 범위 | track 환산 |
|---|---|---|
| `blog` | 초안 생성·팩트 게이트·중복 차단·`naver`/`blogger` 발행·색인 | blog |
| `youtube_econ` | 대본·음성·`jitter`/STT 숫자 게이트·시안 컨펌·`enqueue`·업로드·공개 전환 | econ |
| `youtube_livingpick` | 위와 동일(리빙픽 채널) | livingpick |
| `blender` | 3D 씬 생성·밀착/AO/조명·뭉개짐/이질감 검수·비교시트 합격 | 3d |
| `gui_infra` | `gui_agent_v1`·`Cua`/`UIA`·`worker`·`approved_publish` | infra, deskdive |

기록 예: `python tools/log_event.py append --task-id X --domain blender --stage render --status ok --artifact apt_v5 --note "Spot 광원+0mm 밀착"`
초기 시드(중복 방지): `python tools/log_event.py seed`

## 컷/복제 기준표 (`tools/weekly_evolution.py` 가 자동 표시)

| 구분 | 기준 | 표시 | 조치 |
|---|---|---|---|
| ① 복제 후보 | 주간 지표(조회)가 상위 20% 인 훅/레시피 (최소 1개) | `★복제후보` | 다음 주 주문서에 같은 훅 구조 복제 |
| ② 중단 후보 | 최근 4주 연속 조회·클릭·수익이 모두 0 인 포맷 | `✖중단후보` | 포맷 중단 검토 → 주열님 1탭 컨펌 |

지표 입력: `logs/format_metrics.jsonl` (줄마다 `{"ts","format","views","clicks","revenue"}`). 파일이 없으면 두 표는 "지표 없음"으로 표시하고 성공률·병목만 낸다.
실행: `python tools/weekly_evolution.py --days 7` (일요일 21:30 주간 결산 연동 예정)
