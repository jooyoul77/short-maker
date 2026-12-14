# 음성·길이·자막 사전 방어(Shift-Left) 설계 — #296 (2026-12-14)

설계·감리 문서이며 규칙 문서가 아니다. 규칙은 `CLAUDE.md`·`BRAND_DESIGN_SYSTEM.md`·`STANDARDS.md`가 정본이고 여기서는 고치지 않는다.

## 1. 요약
1. 지금은 영상을 다 만든 뒤(렌더 30분 후) 게이트가 길이·발음·자막을 잰다.
2. 앞으로는 재료(TTS 오디오·발음 표기)를 렌더 전에 먼저 확정한다.
3. 표기(display)와 소리(spoken)를 분리한 정규화기를 한 곳에 둔다(`studio/phonetic_normalizer.py`).
4. 길이는 글자수 추정이 아니라 실제 TTS 길이로 렌더 전에 잰다(`studio/preflight_audio_timing.py`).
5. 자막 시각은 STT 추정 대신 Edge TTS 단어 경계를 쓴다(`studio/pipeline/edge_words.py`).
6. 게이트 임계값(0.18·0.80·0.20·0.65)은 그대로다. 새 장치는 게이트를 대신하지 않는다.
7. 숫자·단위·사실은 어떤 경우에도 사전 통과가 없다.
8. 모두 기본 ON이며 `--no-preflight`·환경변수로 즉시 끈다.
9. 워커는 고치지 않는다(진입점 3곳만 연결, §6).
10. 새 종료코드 `6`은 "길이 범위 밖(대본 수정 필요)".

## 2. 증상과 비용(실측)
출처: `docs/reports/293_japan_econ_report.md`, 코드 파일:행.
- **#293 본편**: 1920×1080 · **599.5초** · 4,750자. 렌더 후 게이트에서 불합격 컷 **5개**(11·24·164·39·72) → `qc_failed`, 업로드 0. 전체 STT 유사도 **0.967** — 평균은 통과, 컷에서 실패.
- **72번 컷**: 대본 `빚으로` → STT `비대로`. 발음 문제가 아니라 표기와 소리가 같은 문자열로 비교된 결과다(대본이 `빚으로`라 TTS가 `비츠로`/`비대로`로 흐르고, 게이트는 같은 글자를 기대한다).
- `stats_longform/shorts_render.py`(DEPRECATED) `MIN_SEC, MAX_SEC = 30.0, 45.0` — 길이는 렌더 뒤 `verify()`(`duration_sec`)에서만 확인.
- `stats_longform/longform_render.py:639-640` `PREVIEW_CPS = 6.5`·`LONGFORM_MIN_SEC = 600` — 긴 영상 여부를 글자수/CPS 추정(`:738`)으로 판단. 600초 경계에서 오차가 곧 사고.
- `stats_longform/shorts_issue_json.py:21,64-69` `CPS = 6.5`·`TRAILER_TARGET = (28.0, 42.0)` — 드라이런은 추정, `make_voice()`(`:272`)는 실측인데 둘을 비교하는 곳이 없다.
- **2026-12-14 실측**: `work/stats_06_jp_rates` 최종 리포트 `duration_sec` = 601.1초(보고서 인용 599.5초와 1.6초 차). 상세는 `docs/reports/296_shift_left_audio_report.md`.

## 3. 원인 4개
1. **사후 검증** — 길이·발음·자막 판정이 모두 렌더 이후(`ai_gateway/quality_gate.run_upload_gate`, `verify`).
2. **길이를 글자수로 추정** — `est_sec = chars / 6.5`(`longform_render.py:738`, `shorts_issue_json.py:65`). 숫자·영문·쉼이 많으면 오차가 커진다.
3. **표기와 발음의 혼용** — 화면 자막(display)·TTS 입력(spoken)·게이트 비교문(`_canon`)이 같은 문자열을 공유. 규칙이 `number_ko`·`script_pronounce_guard`·`pronunciation_dict` 세 곳에 흩어져 있다.
4. **판정을 STT에 의존** — BGM·억양·연음에서 Whisper가 다른 글자를 적으면 발음이 정상이어도 불합격. 컷 경계도 STT 단어 시각에 기댄다.

## 4. Shift-Left 원칙
1. 재료(길이·발음)를 렌더 전에 확정한다.
2. 렌더는 확정된 재료를 그대로 쓴다.
3. 검증은 "확인"만 한다.
4. 검증이 잡는 것은 기계 결함(프레임·믹스·자막 넘침)뿐이어야 한다.

## 5. 데이터 흐름
```
대본(display) ──phonetic_normalizer.to_spoken_with_map──▶ (spoken, map)
     │                                                        │
     │                                                  edge_tts stream
     │                                                        ├─ audio.mp3
     │                                                        └─ WordBoundary[] ─▶ .words.json
     │                                                                              │
     ├──────────── preflight_audio_timing (spoken) ── total_sec ± band ──▶ pass/block
     │                                                                              │
SRT(display + map로 계산한 시각) ◀── align(aligner="edge_words") ◀────────────────┘
     │
렌더 → 업로드 게이트(스크립트 = spoken 그대로) → 통과/기록
```

## 6. 3모듈 규격
| 모듈 | 공개 함수 | 입출력 | 종료코드 | 남기는 파일 | 환경변수 |
|---|---|---|---|---|---|
| `studio/phonetic_normalizer.py` | `to_spoken`·`to_spoken_with_map`·`to_gate`·`verify`·`apply_standard_pronunciation` | display → spoken/map (`phonetic_v1`) | – | – | `SHORTS_PHONETIC_MODE=off\|safe\|full` |
| `studio/preflight_audio_timing.py` | `check(...)` / CLI | 대본·프로필 → `preflight_v1` | 0 통과·6 범위 밖·4 입력 오류·5 측정 불가 | `work/<name>/preflight.json` | `SHORTS_PREFLIGHT=0` |
| `studio/pipeline/edge_words.py` | `synth_with_words`·`retime`·`chunk_spans` | text → mp3 + `edge_words_v1` | – | `<wav>.words.json` | `SHORTS_EDGE_WORDS=1` |

스키마 예시:
```json
{"schema":"phonetic_v1","display":"12월 11일","spoken":"시비월 시바일","mode":"full",
 "tokens":[{"src":[0,7],"out":[0,7],"kind":"date"}],"warnings":[]}
{"schema":"preflight_v1","profile":"longform","mode":"sample","ok":true,"total_sec":612.4,"band":[596.1,628.7],
 "min":600.0,"max":900.0,"verdict":"pass","reason":"","sentences":123,"chars":4750,"cps":6.41}
{"schema":"edge_words_v1","voice":"ko-KR-SunHiNeural","rate":"+15%","pitch":"+3Hz","text_sha1":"…","duration_ms":12340,
 "words":[{"text":"백육십일","start_ms":120,"end_ms":610}]}
```
워커(`studio/worker.py`)를 직접 고치지 않는 근거: 워커는 `longform_render`·`shorts_issue_json`·`focus_short` 진입점을 부르므로 연결이 자동 적용된다. 워커를 고치면 턴·리스크만 늘고 얻는 것이 없다.

## 7. 게이트와의 관계
| 항목 | 사전 통과 | 게이트 |
|---|---|---|
| 길이 범위 | 렌더 전 차단(fail만) | 변경 없음 |
| 발음 규칙(사전·G2P) 적용 | 렌더 전 확정 | 변경 없음 |
| 숫자·단위·사실 | **없음** | 그대로 전수 검사 |
| STT 컷 CER 0.18·유사도 0.80·숫자 누락 0.20·단어 유사 0.65 | – | 그대로 |
| 환각 의심 분류 | 기록 중심. 재분류는 `mispronounced` 단독 사유일 때만, 영상당 상한 있음(2차) | – |

## 8. 실패 시 행동
| 코드 | 뜻 |
|---|---|
| 0 | 통과 |
| 6 | 길이 범위 밖 — 대본 수정 필요(`longform_render`의 3=미리보기 필요·4=팩트/겹침과 분리) |
| 4 | 입력·스키마 오류 |
| 5 | 측정 불가(경고 후 진행) |
알림: `kind="preflight_failed"`(`studio/alerts.py`), `fail`일 때만 1회.

## 9. 도입·롤백
기본 ON. 끄기: `--no-preflight`·`SHORTS_PREFLIGHT=0`, `SHORTS_PHONETIC_MODE=off|safe|full`, `SHORTS_EDGE_WORDS=0`. 사전 `spoken_fix`는 파일 한 줄 삭제로 되돌린다. 코드 롤백은 커밋 단위 `git revert`.

## 10. 남은 위험
1. `full` 연음 모드의 음색 회귀(A/B 수치는 보고서).
2. Edge 경계와 문장 분할이 어긋날 때(10% 초과 시 기존 정렬기로 폴백).
3. 롱폼 상한 900초는 새 기준(기존엔 하한만).
4. 턴 안에서 실측을 못 돌린 항목은 보고서 §9에 적는다.
