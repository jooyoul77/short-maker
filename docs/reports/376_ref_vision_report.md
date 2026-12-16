# #376 로컬 qwen3-vl:8b 키프레임 Vision 연동 보고

1. Vision 연동 동작함: 샘플 1편에서 `quality.vision = {model: qwen3-vl:8b, frames: 4}`, 컷 intent·차용 note 가 요약 표에 반영됨.
2. 신규 테스트 15개(파라미터 포함 16 케이스) + 회귀(373·374·375·queue_store) 88개 전부 통과.
3. 샘플 실측 1건 성공(rc 0, 약 5분): `sG5qgb42a1I` 「다이소 바세린 샀다가…」 54초, 후보 1·분석 1·실패 0.

## 6필드
- 시작 HEAD `a90659a` / 끝 HEAD: 커밋 SHA 는 push 로그 참조
- 파일/작성자: 설계서·테스트·지시서 T1~T20·F1~F7 = 클로드 / `studio/ref_vision.py`(신규)·`studio/ref_analyze.py` 변경 = 무료 체인 코더
- Ollama: 처음엔 VL 모델 없음 → `ollama pull qwen3-vl:8b` 성공(6.2GB)
- 코더 제공자: openrouter/meta/muse-ember-1.1:free 등(로그 `data/ref_vision_coder/coder_log_376.txt`)
- 코더 실행: 1차 T1~T20 중 성공 T2,T4,T5,T6,T7,T16,T18,T19,T20(rc0) 및 파일 반영된 T1,T3(턴 상한으로 rc1이나 파일은 생성됨). T8~T15·T17 은 2차에 재호출(8턴), T8,T10,T12,T13 성공.
  T9·T11·T14·T15·T17 은 수리 지시서 F1~F7 로 재호출.
- 코더 문제: (a) `_parse_json` 이 백틱을 잃어 `endswith("")` 로 끝 3글자 잘림 → F1 로 고침 (b) `keyframe_times`·`subtitles_by_ts` 가 edit 반복으로 각 7~8회 중복 삽입, F5 가 normalize_axes 에 `}` 하나 더 붙임.
- 클로드 직접 수정(구현 로직 0줄, 기계적 정리): 중복 정의 13개를 AST 스크립트(`data/ref_vision_coder/dedupe.py`)로 첫 정의만 남기고 삭제, `ref_analyze.py` 450행 `}}`→`}` 1글자 수정. `claude_code_lines: 1`(구문 오타 1글자) + 삭제 스크립트.

## 게이트
| G | 결과 |
|---|---|
| G0 | 구현 로직 직접 작성 0줄(위 정리 제외). 클로드 턴 목표 초과 가능(코더 재호출 반복) |
| G1 | 위 코더 실행 요약 참조(청크 전부 성공은 아님, 수리 7회) |
| G2 | 88 passed |
| G3 | `--dry-run` 에 `"vision": true` + qwen3-vl 스텝, `--no-vision` 은 qwen 문구 0 |
| G4 | pull 후 `ollama list` 에 qwen3-vl:8b 있음, 실측에서 실제 응답(frames 4) |
| G5 | 위 샘플 실측 성공, `out/ref_summary_latest.md` + 드라이브 사본(5.6K) 갱신 |
| G6 | `$TEMP/ref_analyze_*` 잔존 0 + 통합 테스트가 kf 삭제 검증 |
| G7 | 요약 첫 블록: 컷 intent `상하단 분할 텍스트 레이아웃 · 정적 프레임`, 차용 note `댓글 화면 차용 — 회사 이름 놀라움 강조` 등(타임라인표 반영) |
| G8 | `studio/ref_batch.py` 등 읽기 전용 파일 diff 0, data/out 미스테이징 |
| G9 | 본 문서 |

## 관찰
- 실측 4프레임: 8장 요청 중 일부 프레임이 모델 응답 실패로 빠짐(폴백 정상 동작). 자막은 이 영상에 시간 비례 매핑이 비어 `-`.
- 다음 후보: 코더의 edit 중복 삽입 방지(성공 판정 후 done 강제), Vision 응답 실패율 측정.

RESULT {"ok": true, "task": 376, "tests": "88 passed", "sample": "sG5qgb42a1I", "vision_frames": 4, "claude_code_lines": 1}
