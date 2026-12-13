# 토큰·API 비용 과소비 & 전 구간 잠재 오류 진단 (#287)

## 1. 머리말
- 점검 시각: 2026-12-14 01:52~02:00 KST / 기준 커밋: `e5c9dd5` (main)
- 실행한 명령(읽기 전용): `git log/show/ls-files/status`, `grep`·`awk` (worker.log·blog 로그·코드), 파이썬 `-I` 로 `queue/state.json`·`rendered/**/*.json`·세션 jsonl 집계(usage 숫자만).
- 근거 파일: `output/worker/{worker.log,status.json,alerts.jsonl,telegram_unconfigured.flag,watchdog_state.json}`, `queue/state.json`, `rendered/blog_auto/*_report.json`, `rendered/*_report.json`, `output/blog_auto/logs/`, `blog_auto/state/alert_sent.json`, `install_*_task.ps1`, `blog_auto/config/blog_auto_schedule.json`, `~/.claude/projects/D--shorts-maker/*.jsonl`.
- 인용 문서(재측정 안 함): #235 `docs/reviews/claude_token_waste_audit.md`, #282 `docs/AUDIT_E2E_20261214.md`, `docs/reviews/token_saving_claude_review.md`.
- 한계: worker.log 는 12-03 부터 누적(43,615줄)이라 "최근 3일"만 따로 자르지 못한 항목은 전체 누적으로 적고 표시함.

## 2. 한 장 요약
1. **가장 큰 새는 곳**: 클로드 세션 1회당 평균 약 1.1~1.6M 토큰(아래 §A-1). 재시도 3배·병렬 8배 구조는 있으나 **최근 실측 발생은 적다** → 진짜 새는 곳은 "세션당 컨텍스트 누적"(호출당 91.5k, #235 §2-1)이다.
2. **가장 위험한 곳**: 알림이 폰에 안 간다(`telegram_unconfigured.flag` 12-12 13:31부터). dead_letter 3건·`published_pin_failed` 4건이 사람에게 닿지 않았다.
3. **오늘 바로 바꿀 것**: 텔레그램 설정(토큰·chat id 입력) — 코드 변경 없이 위험 4건이 한꺼번에 줄어든다.
4. **주열님 결정 필요**: `queue/processing/claude_task_260_*` 고아 파일 처리(보관/삭제)와 `snapshot` 이 작업트리 전체를 커밋하는 방식 유지 여부.
5. **미확인이 큰 것**: Gemini 429 실제 겹침(블로그 로그에 429 0건·로그가 12-13 14:3x 이후 테스트 실행뿐), VRAM OOM 대조(렌더 report 에 OOM 문구 없음), 네이버 복사 프로필 세션 갱신.

## 3. 표 A — 토큰 절감 포인트 TOP 5

| 순위 | 현재 구조(파일:줄·실측) | 줄이는 방법 | 절감 효과(계산) | 리스크 | 구분 |
|---|---|---|---|---|---|
| 1 | 세션당 호출 수가 큼: 12-12~14 세션 85개, 고유 message.id 호출 1,359회(중앙 14·최대 50). usage 합계 output 1.69M, cache_create 5.63M, cache_read 97.66M (본 진단 실측) | 지시서 1개=판정/수정 호출 상한 지키기(CLAUDE.md 12/18회), 지시서에 읽을 파일 범위 명시 | #235 §2-1: 호출당 91.5k × 호출 6회 감소 ≈ 55만/세션 | 얕은 조사로 품질 저하 | 승인만 필요 |
| 2 | `worker.py:1284 claude_cmd` 에 `--output-format json` 없음 → 워커에 usage 기록 0 (#235 §2-5) | 결과를 json 으로 받아 usage 를 `status.json` 에 적기 | 직접 절감 0, 이후 측정 가능(없으면 다른 항목 효과 검증 불가) | 로그 파서(`result` 필드) 수정 필요 | 승인만 필요 |
| 3 | 재시도 3배: `queue/model.py:17 MAX_ATTEMPTS=3`, `:19 RETRY_DELAYS=(60,180)`. 실측: 클로드 task 실패 로그 16건 중 최근 3일 0건(마지막 12-09 00:24) | 결정적 실패(없는 파일·권한·코드 버그)는 1회로 끝내기 | 실패 1건당 2회 절감 = 2 × 1.23M(#235 수정형) ≈ 246만. 최근 3일 발생 0 → **지금 절감 실익은 0, 예방용** | 일시 오류도 재시도 못 함 | 결정 필요(어떤 오류를 결정적으로 볼지) |
| 4 | Gemini 모델 사슬 3콜: `gemini_text.py:148 chain[:3]`, `:150 for model in chain`. 블로그 1회 최대 9콜(`draft.py:93`) | 429(PerDay) 소진 모델을 `gemini_quota.json` 처럼 기억해 건너뜀 | 소진 시 요청당 최대 2콜 절감. Gemini 는 무료 한도라 **금액 절감 아닌 한도 보호**. 실측 429 로그 0건 | 상태 파일 동시 쓰기 | 승인만 필요 |
| 5 | `voice_plan.py:111 is_ambiguous` 가 60자(`LONG_CUT=60`·`:24`)·괄호만으로 LLM 호출(token_saving 리뷰 1순위) | 규칙 기반으로 먼저 처리, 정말 애매할 때만 LLM | 컷당 1콜 → 0콜(최대 `max_calls=2`/영상) | 읽기 오류 증가 가능 | 결정 필요(품질 허용선) |

병렬 8배(`worker.py:1352 LIGHT_TASK_RE`, `:1582`): 지시서 이름에 `light|parallel|병렬|extract_sub` 포함 시 동시 최대 8세션. 실측: 12-12 이후 `queue/done` 에서 해당 이름은 **14건 중 대부분이 과거 파일**(git log --since 필터 결과 14, 구분 미검증)이라 최근 동시 실행 실제 건수는 **미확인**. 한도 사고는 12-03·12-05·12-07 3일(`5-hour limit` 9회, 마지막 12-07 00:31)이고 그 이후 0회.

## 4. 표 B — 잠재 오류·충돌 위험 TOP 5

| 순위 | 심각도 | 발생 조건 | 근거 | 해결책 | 구분 |
|---|---|---|---|---|---|
| 1 | 상 | 알림이 필요한 모든 사건(dead_letter·큐정체·needs_login·upload_failed·고정댓글 실패) | `telegram_unconfigured.flag` 12-12 13:31:29. `alerts.jsonl` 6줄뿐(마지막 12-13 10:25 queue_stall). dead_letter 알림 5건 전부 `unset` 로 파일에만 남음 | 텔레그램 토큰/chat id 설정(값은 이 문서에 쓰지 않음) | 승인만 필요(키 입력은 주열님) |
| 2 | 상 | 공개된 영상에 고정댓글이 없음(수익 링크 누락) | `rendered/*` 에 `published_pin_failed` 4건(7일 내). `youtube_uploader.py:1209 pin_outcome`. `worker.py:730` rc=2 는 `needs_login` 기록만 | 고정댓글 실패 시 알림 + 재시도 큐 | 결정 필요(자동 재시도 허용 여부) |
| 3 | 중 | 블로그 12-15 08:00 blogger 첫 자동 발행 | 12-13 `blogger_needs_setup` 알림(14:39, alert_sent.json). 12-13 리포트 5건 중 dry_run 3·review_failed 1·failed 1(`llm_unavailable`, 15:13) | 시작 전 blogger 설정 확인 | 결정 필요(08:00 시작 유지/연기) |
| 4 | 중 | 큐 파일이 processing 에 영구 잔류 | `queue/processing/claude_task_260_ref_blink_timing.txt` (state 에 항목 없음, 옛 키 archived·`payload 파일 없음`). 커밋 `ad76c0d`→`9a31880`→`98e6e0d`(12-13 09:46:59 제자리 수정) | 파일 보관 후 정리(수동) 또는 `register()` 가 processing 도 보게 수정 | 결정 필요(260 을 다시 돌릴지) |
| 5 | 중 | 워커가 작업 시작 때 `snapshot` 으로 작업트리 전체 커밋 | `worker.py:1191-1200`. 12-12 이후 snapshot 커밋 11건. 섞인 비-queue 예: `tools/pickle_invite_fix.py`, `studio/tools/video_cut_blink_analyzer.py`(+테스트), `naver_blog_poster.py`, `check/_a.png`(바이너리 750KB) | `check/` 등 산출물 제외 규칙 추가 | 승인만 필요 |

## 5. 표 C — 전수 목록

### 1-1 클로드 호출
| 항목 | 상태 | 근거 |
|---|---|---|
| 세션 수·호출 수 | 확인 | 12-12 이후 수정된 jsonl 85개, 고유 message.id 1,359회, 중앙 14, 최대 50. 합계 input 2,740 / output 1,689,397 / cache_create 5,631,836 / cache_read 97,655,085 |
| 같은 지시서가 여러 세션으로 갈린 횟수 | **미확인** | 첫 사용자 메시지에서 `작업 #번호` 추출이 79/85건 실패(본문 형식 불일치). 본문 인용 금지라 더 파지 않음 |
| worker.log 문구 횟수(누적) | 확인 | `5-hour limit` 9(마지막 12-07 00:31)·`out of usage credits` 9(같은 줄)·`claude 종료 코드` 16(마지막 12-09 00:24, 최근 3일 0)·`클로드 로그인 필요` 0·`dead_letter` 2(코드 diff 문자열뿐)·`snapshot:` 48 |
| 프로브 로그 | 확인 | `[claude] --max-turns` 0줄(캐시 후 로그 없음 또는 로그 안 남김, 구분 미확인). 워커 시작 31회(12-13 22:49 최근) → 시작마다 프로브 최대 2회 |
| attempts>=2 항목 | 확인 | state 123건(done 108·archived 10·dead_letter 3·processing 1·pending 1). attempts>=2: dead_letter 3건(attempts 3) + `direct_run_222_2_econ_kospi_1212_v3` archived(attempts 2, "payload 없음"). 전부 `lease_recoveries` 0 |
| dead_letter 3건 | 확인 | `direct_run_216_1_econ_shutdown_1212`, `direct_run_216_2_econ_kospi_1212`, `direct_run_222_1_econ_shutdown_1212_v3` — `last_error`="direct 실패(워커 로그 참고)". 이것은 `direct` 경로라 클로드 호출 아님(토큰 영향 없음, 추정) |
| 재시도·병렬 실제 횟수 | 부분 | 재시도: 최근 3일 클로드 실패 0. 병렬: §3 하단 참조(미확인) |

### 1-2 제미나이
| 항목 | 상태 | 근거 |
|---|---|---|
| 블로그 report 7일(5건) | 확인 | state: dry_run 3·review_failed 1·failed 1. `keyword_api_off` 4건, `llm_unavailable` 1건(12-13 15:13 `naver_1030`, 2.0초 만에 종료). `429` 0건. `local_review_unavailable` 0. review_model: qwen3:14b 2건 |
| 블로그 로그 429·PerDay | 확인 | `output/blog_auto/logs` 에서 0건. 로그는 12-13 14:3x~15:13 의 테스트 실행뿐 |
| 03:30·20:00 겹침 | **미확인** | 해당 시각 실행 로그 없음(레이더·리틀리 로그는 열지 않음) |
| 잡별 겹침표 | 확인(코드) | 아래 표 |
| 판정 | **(B)** 겹칠 수 있으나 증거 없음 | 429 로그 0건 |

| 잡 | 시각 | 1회 최대 콜 | 429 시 동작 |
|---|---|---|---|
| 블로그 4슬롯+토요일 | 08:00(blogger)·10:30·15:00·19:30·토 11:00 (`install_blog_auto_task.ps1:12-16`) | 초안 1+수정 2=3회×모델 3=9 + facts 2 | `llm_unavailable` → failed (사람이 알아야 함) |
| 레이더 | 03:30 | 키워드당 1콜, 하루 8건 (#282 §3) | `radar.py:258` warning 만 남기고 계속 |
| 리빙픽 헬스 | 20:00 | 1콜(`livingpick_health.py:142`) | 미확인 |
| TTS·coupang_fetch·voice_plan | 렌더 중 수시 | TTS 컷당, voice_plan 최대 2 | TTS 는 `gemini_quota.json` 으로 회피 |

19:30(윈도 10분) 블로그와 20:00 리틀리: 블로그 1회 소요 실측 로그가 테스트(2~5분대, 수 초~수 분)뿐이라 30분 초과일 **미확인**.

### 1-3 호출부 인벤토리(grep 전수, 테스트·venv·external 제외)
| 호출부 | 트리거 | 1회 최대 | 로컬 대체 |
|---|---|---|---|
| `studio/worker.py:1410` claude | 큐 지시서 | 세션 50턴 | 하 |
| `studio/worker.py:1269·1259` 프로브 | 워커 시작 | 2 | 중(캐시) |
| `studio/gemini_text.py:150` | 모든 `gemini_text.generate` 호출 | 3 HTTP | 중 |
| `blog_auto/run.py:40` | 블로그 초안·수정 | 3회×3 | 중 |
| `blog_auto/facts.py:14` | 블로그 사실 확인 | 2 | 중 |
| `blog_auto/local_review.py:13` Ollama | 블로그 검수 | 2(모델 2종) | 이미 로컬 |
| `scripts/draft_module_llm.py:274·284` | 초안 모듈 | 2(+8192 재시도) | 중 |
| `scripts/livingpick_health.py:142` | 20:00 | 1 | 상 |
| `studio/tools/coupang_fetch.py:400·414` | 상품마다 | Gemini 우선, Ollama 폴백 | 상 |
| `studio/tools/voice_plan.py:78·88·111` | 컷마다 애매할 때 | 2 | 상 |
| `studio/radar.py:28` | 03:30 키워드마다 | 1 | 중 |
| `studio/pipeline/gemini_tts.py:28` | 씬마다 | 1/씬 | 하 |
| `stats_longform/script_builder.py:19·67` | 롱폼 대본 | Ollama 우선·Gemini 마지막(키는 쿼리로 전달) | 이미 좋은 구조 |
| `scripts/collect_raw_and_brief.py:42·43` | 수집 | Ollama/Gemini | 중 |
| `video-analyzer/video_analyzer.py:30·329` | 영상 분석 | Ollama + Gemini | 중 |

### 1-4 VRAM
| 항목 | 상태 | 근거 |
|---|---|---|
| `comfy_free`(`worker.py:293`) vs `vram_guard` | 확인 | `vram_guard` 사용처: `ai_gateway/adapters/{comfyui_image,comfyui_video,tts}.py`, `stats_longform/longform_render.py`. 워커 직접 호출 없음 |
| 블로그 `review model=` 시각 대 렌더 | **미확인** | 로그에 `review model=` 줄 0건. 렌더 report 에 OOM 문구 없음(검색 안 함, 미확인 가까움) |

### 2-1 Git·큐
| 파일 | state | 실제 키 | 마지막 커밋 | 실행 가능성 |
|---|---|---|---|---|
| `processing/claude_task_260_ref_blink_timing.txt` | 항목 없음(옛 키 archived) | 지시서 확인상 `qk_6c4e9093…` | `98e6e0d` 12-13 09:46:59 | 없음(고아) |
| `processing/claude_task_287_*` | processing | 현재 실행 | `e5c9dd5` | 정상 |
| `orders/185·188·190` | archived(12-11 09:50) | — | — | 없음(죽은 페이로드) |
| `orders/288_kostat_crisis_topics` | pending(oldest 2분) | — | — | 정상 |

- 최근 3일 `snapshot:` 커밋 11건(12-14 00:43 `282`, 00:39 `321`, 12-13 23:44 `320` …).
- worker.log: `[queue] pull --ff-only 실패(작업 중이라 다음에)` 54회(전부 같은 문구)·`보정` 7(마지막 12-13 20:40:59, #276 pending→archived)·`duplicate` 20(마지막 12-13 09:16:18, #258)·`push 실패` 0·`lease 만료 복구` 0. `pull --ff-only` 는 `store.py` 의 `--rebase --autostash` 와 다른 형태 — 확인 줄은 `--ff-only`(코드 쪽 불일치는 이 진단에서 재확인 못함, 미확인).
- 판정: ① `processing/` 에 payload 만 남고 state 항목이 없으면 영원히 정리되지 않는다(현재 260 한 건). ② claim 후 상태가 안 돌아오는 항목은 현재 processing 1건(287, 정상 실행 중)뿐. ③ 큐는 지금 멈춰 있지 않다(status.json `watchdog.level: ok`, `git_error: null`).

### 2-2 프로필
| 프로필 | 쓰는 잡 | 실패 방식 | 알아차리는 경로 |
|---|---|---|---|
| 유튜브(`chrome_youtube_profile`) | 리빙픽·경제·코지·쇼츠(`youtube_uploader.py:311-327`) | 열려 있으면 `UploadError` 즉시, 재시도 없음 | 알림 0(텔레그램 미설정) |
| 네이버 | 블로그(08:00 제외)·클립 | 잠기면 복사본으로 실행(`naver_blog_poster.py:244`) | 복사본 세션 갱신 반영 **미확인** |
| 리틀리 | 20:00(`littly_sync.py:247`) | 잠금 폴백 없음, 즉시 실패 | 알림 0 |

- 로그 7일 문구 `이미 열려 있음`·`ProfileSingleton`·`복사본`·`needs_login`·`naver_profile_copy`: worker.log·blog 로그 **0건**(리포트 JSON 일부는 못 열어봄).
- 블로그 슬롯 소요: 로그가 테스트 실행(2~5분)뿐이라 실운영 소요 **미확인**.
- `naver_clip_uploader`: 자동 경로 **있음** — `worker.py:761`(`--spec`, `--publish` 없음=검수만)·`focus_short.py:1054`. #282 §2-3 "호출부 없음" 판정과 **다르다**(발행은 안 하고 검수까지만 자동).

### 2-3 영상·음성·업로드
| 항목 | 상태 | 근거 |
|---|---|---|
| 7일 report status | 확인 | published 23·qc_failed 3·pass 3·fail 2·qc_failed_not_uploaded 1·published_pin_failed 4·status 없음 10. 예: `cozy_ep06_upload_report` 12-07 14:20 None, `stats_longform_02_03_reupload` 12-07 18:06 qc_failed_not_uploaded, `stats_longform_03_auto_ev_upload` 12-07 19:28 published_pin_failed(나머지 행은 인코딩 오류로 출력 중단, **전체 목록 미확인**) |
| 업로드 타임아웃 | 확인(코드) | `worker.py:725·763` 1800초 vs `youtube_uploader.py:944` 10×3600초 |
| worker.log 문구(누적) | 확인 | `TimeoutExpired` 0·`upload_failed` 0·`qc_failed` 0·`발음` 18(`발음 선검증 실패: 컷 [4, 12]` 등)·`고정댓글` 16(대부분 TTS 대사에 포함된 단어, 실패 문구 구분 미확인)·`needs_login` 0 |
| 분류 ① 재시도로 풀림 | — | 발음 선검증 비결정(#282 A) |
| 분류 ② 사람이 손대야 함 | — | blogger 설정, 프로필 열림 |
| 분류 ③ 조용히 실패 | — | 고정댓글 실패(4건), needs_login(알림 0), dead_letter(알림 `unset`) |

### 2-4 알림
| 항목 | 상태 | 근거 |
|---|---|---|
| flag | 확인 | `telegram_unconfigured.flag` 19 bytes, mtime 12-12 13:31:29 |
| `alerts.jsonl` | 확인 | 6줄: dead_letter 5(12-12 13:31~14:45), queue_stall 1(12-13 10:25). 20줄 미만이라 전부 |
| `alert_sent.json` | 확인 | 키 1개 `2026-12-13:blogger_needs_setup`=12-13 14:39 |
| 지난 7일 사람이 몰랐을 실패 | 확인(부분) | ① 12-12 13:31 dead_letter 216_1 ② 13:32 216_2 ③ 14:45 222_1 ④ 12-13 10:25 큐 정체 36분 ⑤ `published_pin_failed` 4건(12-07 19:28 포함) ⑥ 12-13 15:13 블로그 `llm_unavailable` |

## 6. 미확인 목록
| 항목 | 이유 |
|---|---|
| 같은 지시서가 여러 세션으로 갈린 횟수 | 세션 본문 인용 금지·번호 추출 실패 |
| 12-12~14 병렬 실행 실제 수 | worker.log 에 동시 실행 구분 문구 없음, 시각 필터 미실행 |
| 03:30·20:00 Gemini 429 겹침 | 레이더·리틀리 로그 열지 않음, 블로그 로그 429 0 |
| 블로그 슬롯 실운영 소요 | 12-13 14시 이후 자동 실행 로그 없음(테스트만) |
| VRAM OOM 대조 | `review model=` 줄 없음, 렌더 OOM 검색 미실시 |
| 네이버 복사 프로필 세션 반영 | 계정·브라우저 조작 금지 |
| `pull` 형태 불일치 | 로그는 `--ff-only`, 코드 `store.py:68` 은 재확인 안 함 |
| report 전체 non-published 목록 | 출력 인코딩 오류로 중단 |
| `고정댓글` 로그 16건의 실패 여부 | TTS 대사와 구분 안 함 |

이번 진단에서 코드·설정·스케줄·계정을 바꾸지 않았다.

## 7. #290 후속 처리 (2026-12-14 08:15 KST)
- A 큐 정리: 고아 processing 260 + orders 185·188·190 을 `queue/archived/` 로 `git mv`. `state.json` 무변경(done 111·archived 10·dead_letter 3, processing 1 = 이 지시서).
- B 워치독: `finished_names`·`base_name`·`git_queue_summary` 추가, 큐 대기 0 이면 stall 안 냄, auto-restart 는 heartbeat 10분 이내면 보류. 실행 결과 `ok`(끝난 작업 파일 4개 무시: 258·299·320·321). `tests/test_worker_watchdog_290.py`·`--selftest` 통과.
- C `check/` 는 `.gitignore` 로 제외하고 `git ls-files check` 는 README 1개.
- D 고정댓글: 7일 내 4건 중 2건(`stats_longform_03_auto_ev`·`stats_longform_02_crash_1206`) `--pin-only` 시도 → 둘 다 "댓글 목록을 읽지 못함" 으로 실패, 규칙대로 중단(나머지 2건 미시도). 14일 범위는 6건. `scripts/pin_retry.py`·워커 `pin_retry_queue.jsonl` 기록 추가.
- E 블로거: 설정(`enabled`·`active_from 12-15T08:00`)·피드(25건)·HTML 가드 테스트 OK, `--preflight` 성공(`preflight OK`, 초안 URL `https://www.blogger.com/blog/post/edit/6289148162936921205/5457126489356621255`).
- F 클로드 usage: `--output-format json` 지원 시 `claude_usage.json(l)` 기록, `status.json` 에 `claude` 블록. 워커 재시작 후부터 적용.

남은 것/주열님 확인 필요:
1. 고정댓글 6건 수동 확인(영상 화면에서 댓글 목록 로드 실패 — 셀렉터 변경 또는 로그인 상태 의심).
2. 블로거 점검용 초안 1개가 편집기에 남아 있음(삭제는 주열님 판단).
3. 워커 재시작 시 F(usage) 적용, ShortsWorkerWatchdog `--auto-restart` 여부는 미확인.
