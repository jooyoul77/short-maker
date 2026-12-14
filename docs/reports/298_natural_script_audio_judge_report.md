# #298 자연스러운 대본(어미·기승전결) + 제미나이 무료 음성 감수 — 보고서 (2026-12-14)

## ① 커밋
- `e5f0f26` docs(standards): §16 + 생성 프롬프트 ⑭~⑯
- `98b73ff` feat(script): 대본 자연스러움 검수기
- `3906cda` feat(audio): 제미나이 무료 음성 청취 감수
- (연결·픽스처) feat(pipeline) · (이 보고서) docs(reports) — `git log --oneline -6` 은 §⑪ 참고

## ② 새·수정 파일
| 경로 | 역할 | 기본값 |
|---|---|---|
| `STANDARDS.md` §16 | 어미 50%·연속 금지·4단 기승전결 규칙 | — |
| `scripts/generate_issue_script.py` | 프롬프트 ⑭~⑯, `validate(natural=True)`, `--no-natural`, 목 픽스처 어미만 수정 | 차단 ON |
| `stats_longform/script_builder.py` | `SYSTEM` 에 어미 규칙 1문장 | — |
| `studio/script_naturalness.py` (신규) | 규칙 검수 + 로컬 `gemma4` 1차(`--llm`, 수동 전용) + CLI | 파이프라인은 `llm=False` |
| `studio/audio_judge_gemini.py` (신규) | 제미나이 무료 1콜 음성 감수, 모든 실패는 skip/warn | ON(키 있을 때) |
| `stats_longform/shorts_issue_json.py` | 음성 직후 검수+감수, `naturalness.json`·`audio_judge.json` | 경고만 |
| `studio/pipeline/focus_short.py` | `info["naturalness"]`·`info["audio_judge"]` → `voice_info.json` | 경고만 |
| `stats_longform/longform_render.py` | 롱폼 대본 검수 + 앞 90초 음성 감수 | 경고만 |
| `tests/test_natural_script_judge.py` (신규) | `nat_` 17개 + `aud_` 10개 | — |
| `docs/CLAUDE_DETAIL.md` | 품질 게이트 절 1줄 | — |

## ③ 테스트
- `tests/test_natural_script_judge.py` 27개 통과, `test_generate_issue_script.py` 35개 통과(지시서의 19개는 이후 늘어난 수), `test_edge_words`·`test_phonetic_normalizer`·`test_preflight_audio_timing` 포함 5개 파일 합 159개 통과.
- 전체 `pytest tests`: **1553 통과 / 1 실패**. 실패 `tests/test_rhythm_tts80.py::test_split_long_scenes` 는 `ai_gateway.quality_gate`·`tts_numbers` 만 쓰고, 이번 변경은 `ai_gateway/` 를 한 줄도 건드리지 않았다 → 기존 실패(원인 조사는 이번 범위 밖).

## ④ 실측 (§6-1, 기대 = 실제)
| 대본 | 문장 | `~니다` | 비율 | 최대 연속 | 질문 | 판정 |
|---|---|---|---|---|---|---|
| `issue_20261213_yen_boj_part2_v4` (`YkypqyrvMf4`) | 14 | 13 | 93% | 12 | 0 | fail (CLI 종료 6) |
| `issue_20261214_japan_rates_trailer` | 7 | 5 | 71% | 4 | 0 | fail |
평균 길이·표준편차(공백 제외)도 15.5/2.1·27.9/7.5 로 지시서 값과 일치(모집단 표준편차).

## ⑤ 생성기
- `--selftest` 6케이스 모두 OK(정상·펜스·숫자 위반·trailer 정상/감사 인사 거부/cta 거부). `--dry-run` 프롬프트에 ⑭~⑯ 포함 확인(Gemini 호출 0).

## ⑥ 음성 감수 실제 1회
- 대상 `work/issue_issue_20261213_yen_boj_part2_v4/shorts/narration.wav`(가장 최근 파일), 모델 `gemini-3.8-flash`, 호출 1회.
- 결과 `status=warn`, `reason=HTTP 503`(서버 과부하), 소요 84.3초, 점수 없음. 지시대로 **재호출하지 않았다**. 다음에 필요한 것: 503 이 풀린 뒤 같은 명령 1회(`python -m studio.audio_judge_gemini --audio <wav> --work <dir> --name <이름>`).

## ⑦ 환경변수·종료코드
| 이름 | 의미 |
|---|---|
| `SHORTS_NATURAL=0` / 주문서 `natural_ok:false` | 렌더 단계 대본 검수 끄기 |
| `SHORTS_AUDIO_JUDGE=0` / 주문서 `audio_judge:false` | 음성 감수 끄기 |
| `GEMINI_AUDIO_MODEL` | 모델 목록 덮어쓰기(기본 `3.8-flash, 3.5-flash, 2.5-flash`) |
| `GEMINI_AUDIO_DAILY_MAX` | 하루 호출 상한(기본 20) |
| `OLLAMA_AUDIT_MODEL` | `--llm` 1차 감수 모델(기본 `gemma4:12b`) |
| 새 파일 | `work/<name>/naturalness.json`, `work/<name>/audio_judge.json`, `output/qc/audio_judge.jsonl`, `studio/state/gemini_audio_judge.json` |
| `script_naturalness` 종료 | 0 pass/warn · 6 fail · 5 해석 실패 · 4 파일 없음 (`--strict` 는 warn 도 6) |
| `audio_judge_gemini` 종료 | 0 ok · 6 점수 5 미만 · 5 skipped/warn · 4 오디오 없음 |

## ⑧ 렌더 단계가 경고만인 이유
렌더 시점의 주문서는 이미 승인되고 발행 슬롯이 잡힌 상태다. 코드가 그 판단을 뒤집으면 같은 날 발행이 통째로 밀린다. 그래서 막는 곳은 **생성 단계**(재생성 루프에서 고칠 수 있는 곳)뿐이고, 렌더·음성 단계는 기록과 경고로 사람이 판단할 근거만 남긴다.

## ⑨ 지시서와 달라진 점·못 한 것
- 트레일러 `TRAILER_RULES` 에 번호 ⑭ 를 따로 두지 않고(공통 ⑭ 와 번호가 겹침) 공통 ⑭~⑯ 뒤에 `※ 유입형…` 주석 1줄로 넣었다. 의미는 같다.
- 테스트 4번의 "7문장 중 3개 니다 → pass" 는 §2-2 표(30% 초과 50% 이하 = warn)와 충돌해 "fail 아님(pass 또는 warn)"으로 검증했다.
- 음성 감수 실제 청취 성공 사례는 아직 없다(503). 롱폼·제품 쇼츠 연결은 단위 테스트가 아니라 삽입 코드 리뷰 수준(렌더 실행 금지 범위).
- `queue/state.json` 은 워커가 수정 중이라 stage 하지 않았다.

## ⑩ 게이트
`CUT_CER_MAX`·`STT_MIN_RATIO`·`NUM_MISS_MAX`·`WORD_SIM_MIN`·preflight 구간 등 게이트 임계값은 건드리지 않았다.

## ⑪ git log (커밋 직전)
```
6adc992 feat(pipeline): #298 생성 재생성 루프·이슈/제품/롱폼 연결 + 픽스처
3906cda feat(audio): #298 제미나이 무료 음성 청취 감수(1콜·skip 안전)
98b73ff feat(script): #298 대본 자연스러움 검수기(규칙·gemma4 1차·CLI)
e5f0f26 docs(standards): #298 대본 말맛 규칙(어미 50%·연속 금지·4단 기승전결) + 생성 프롬프트 ⑭~⑯
(+ docs(reports) 커밋)
```
