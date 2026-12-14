# #296 Shift-Left 음성·길이·자막 사전 방어 — 보고서 (2026-12-14)

## ① 커밋
- a657f48 docs(arch) 설계 문서
- bd257c5 feat(voice) phonetic_normalizer + 발음 사전 (경로 정정: `facts/pronunciation_dict.json` 은 없음, 정본은 `studio/pipeline/pronunciation_dict.json` 하나)
- b043b05 feat(preflight) 길이 사전검증 + 3개 진입점 연결 + `preflight_failed` 알림
- 5344847 feat(align) Edge 단어경계(1차)
- 이번 실행: 기본 모드 `safe` 하향, `--no-preflight` 호출 호환 수정, 문서·보고서

## ② 새·수정 파일
신규: `docs/architecture/AUDIO_PRONUNCIATION_SHIFT_LEFT_20261214.md`, `studio/phonetic_normalizer.py`, `studio/preflight_audio_timing.py`, `studio/presets/audio_targets.json`, `studio/pipeline/edge_words.py`, `tests/test_phonetic_normalizer.py`, `tests/test_preflight_audio_timing.py`, `tests/test_edge_words.py`, 이 보고서.
수정: `voice_plan.py`(r3 위임), `stats_longform/common.py`(tts_text 위임), `pronunciation_dict.json`, `tts.py`(capture_words), `align.py`(edge_words), `longform_render.py`·`shorts_issue_json.py`·`focus_short.py`(preflight 삽입), `alerts.py`, `tests/test_alert_295.py`, `docs/CLAUDE_DETAIL.md`.

## ③ 테스트
- 관련 8개 파일 205개 통과(기본 `safe` 로 바꾼 뒤 재확인).
- 전체 `pytest tests`: 1526 통과·1 실패. 실패 `test_rhythm_tts80::test_split_long_scenes` 는 #296 이전 커밋(4b55cb7)에서도 똑같이 실패 → **기존 실패**, 이번 변경과 무관.
- 중간에 이번 변경이 만든 실패 2건을 찾아 고침: ① `test_195_clock_hours...` — `full` 연음이 `시한입니다→시하닙니다` 로 바꿈 → 기본값을 `safe` 로 내림. ② `test_issue_subs_anchor_pauses` — render_all 호출에 `preflight=` 를 항상 넘겨 스텁이 깨짐 → `--no-preflight` 일 때만 넘기게 수정.

## ④ §5-1 길이 예측 (work/stats_06_jp_rates, 실제 599.5초, 렌더 안 함)
| 모드 | 예측 | 오차 | 목표 | 소요 |
|---|---|---|---|---|
| cached | 601.08초 (밴드 595.8~606.4) | +0.26% | ±1% 달성 | 0.3초 |
| sample | 619.07초 (밴드 592.2~646.0, ±4.9%) | +3.3% | ±3% **미달** | 15.4초 |
원인: 표본 10문장 CPS(6.94) 가 전체 평균(7.18)보다 낮음. 밴드는 실제값을 포함한다. 억지 보정·밴드 조작 안 함. 둘 다 경계(600) 근처라 `full` 재확인 권장이 정상 동작으로 표시됨.

## ⑤ §5-2 이슈 쇼츠
`--dry-run` 정상(예상 30.0초, 렌더 없음). 연결 경로(`make_voice` 직후 measured 검사)는 단위 테스트로 확인.

## ⑥ §5-3 발음 A/B
**못 했음.** 원인: Edge 합성+whisper 받아쓰기 10문장 비교를 이번 실행에서 돌리지 않음. 다음에 필요한 것: `work/296_ab/` 에서 off/safe/full 비교. 그때까지 `full` 이 안전하다는 증거가 없어 기본값을 `safe` 로 둠.

## ⑦ 기본값 결정
`SHORTS_PHONETIC_MODE` 기본 `safe`(`full` 은 기존 테스트와 충돌·A/B 미실시). 끄기: `--no-preflight`·`SHORTS_PREFLIGHT=0`·`SHORTS_EDGE_WORDS` 미설정.

## ⑧ 게이트
`CUT_CER_MAX`·`STT_MIN_RATIO`·`NUM_MISS_MAX`·`WORD_SIM_MIN` 임계값 변경 없음. `quality_gate.py` 무변경.

## ⑨ 다음 실행으로 넘김
- §4-3 STT 환각 3분류(`audio_stt_audit` 파라미터·`stt_suspects.jsonl`) — 미구현.
- §5-3 발음 A/B, `full` 판단.
- `sample` 모드의 CPS 적합 개선(긴 문장 가중).
- 4-4 알림 화이트리스트·테스트는 b043b05 에서 완료.

## ⑩ preflight_failed 알림
`studio/alerts.py` 화이트리스트에 추가, `tests/test_alert_295.py` 에 1개 추가(기존 유지), 통과.
