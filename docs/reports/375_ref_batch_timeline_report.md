# 375 ref_batch 타임라인표 보고

1. 길이 필터(15~120s, 경계 포함)와 후보 확장(50건 조회 → 부족하면 200건 1회 재조회)이 동작한다.
2. 신규 테스트 15개 + 회귀(374·373·queue_store) 합계 72개 통과.
3. 샘플 실측 1건 성공(rc 0, 57초). 다만 그 영상은 자막·차용 자료가 없는 저신뢰 분석이라 표 칸 대부분이 `-` 이다.

## ① HEAD
시작 `d7cfdd7`(pull 후 `c8d742e` 까지 진행) → 끝: 커밋 SHA 는 git log 참조.

## ② 파일
| 파일 | 작성 |
|---|---|
| docs/specs/375_ref_batch_timeline_design.md, 375_coder_tasks/T1~T11·T6a/b·T7a/b·F1~F3, tests/test_ref_batch_375.py | 클로드 |
| tests/test_ref_batch_374.py (키 집합에 `"duration"` 1줄) | 클로드 |
| studio/ref_batch.py | 코더(무료 체인) |

## ⑤⑧ 코더 실행 (제공자: openrouter/meta/muse-ember-1.1:free, `--cloud-first`)
| 청크 | 결과 | 비고 |
|---|---|---|
| T1 candidates | 적용됨 | 4번 edit 후 `done` 못 불러 "턴 상한 5" |
| T2 pick | 적용됨 | 같음 |
| T3 select_targets | ok | 상수 4개는 T1 에서 먼저 추가(pick 기본값 때문) |
| T4 clip/num/hit | ok | |
| T5 brief/timeline_rows | 적용됨 | 재호출로 중복 생성 |
| T6 / T7 (원안) | 실패 | "JSON 형식 3턴 연속 실패" → 함수 1개씩 T6a·6b·7a·7b 로 쪼갬 |
| T6a·6b·7a·7b·T8 | 적용됨(중복·깨진 줄 포함) | 첫 시도는 내 "read 금지" 문구 탓에 파일 경로를 잘못 지어냄 |
| T9 render_summary | 3회 시도, 매번 삽입(총 4벌) | 중복 |
| T10 main_args / T11 main_select | ok (3턴) | |
| F1(T9 재시도)·F2(None+None)·F3(stress 리스트) | 수리 ok | |
11/11 이 아님: 약한 무료 모델이 `done` 을 거의 안 부르고, 긴 JSON 은 깨진다. 코더 호출 약 22회(상한 30 이내).

## ⑦ 클로드 턴
약 14턴(목표 8·하드 10 초과). 원인은 코더 청크 실패 재시도.

## 게이트
| G | 결과 |
|---|---|
| G0 | 클로드가 쓴 구현 줄 0. 단 코더가 만든 **중복 블록·깨진 한 줄을 삭제만** 했다(`_brief`/`_timeline_rows` 사본 1벌, `_row_*` 사본, `render_summary` 표 3벌 18줄, `\n` 이 글자로 들어간 줄 1줄). `claude_code_lines: 0` (삭제만) |
| G1 | 위 표 |
| G2 | 72 passed |
| G3 | dry-run rc 0, 3건 계획 |
| G4 | 없는 RADAR_DB: rc 0, 계획 0건 |
| G5 | `--min-duration 30 --max-duration 130` rc 0, 후보가 달라짐 |
| G6 | 성공: `VNlnKVMtLnM` 36초, 57초, rc 0, 분석 1·실패 0, 드라이브 `ref_reports/ref_summary_latest.md` 갱신 |
| G7 | 아래 인용 |
| G8 | 바뀐 파일은 목록 안. ref_db/ref_analyze/radar_db diff 0. `queue/state.json` 은 스테이징 안 함 |
| G9 | 표 헤더 5열 그대로, 행 ≤8, `👉` 줄 있음 |

## G7 첫 레코드 블록
```
## 1. Tu Chawal ki Hai Bori #cat #songs #studymusic
- `VNlnKVMtLnM` · 조회 115,637회 · 36.0초
- 훅: scene - "-" (-s)
- 컷/전환: 컷 9 · 전환 4 · 줌 0 · SFX 0
- 성우: -/- · - wpm · -
- 규칙: 휴지 직후 컷
- 차용 자료: -

| 시간(초) | 화면·대비 구성 | 실제 자막·강조 | 차용 이미지/자료 + 왜 썼는지(이유) | 사운드·호흡 |
|---|---|---|---|---|
| 0.0~3.1 | 컷:hook · 컷:evidence | - | - | bgm:calm |
| 3.1~6.6 | 컷:hook · 컷:evidence | - | - | bgm:calm |
...(8행)
- 👉 Remotion 적용 포인트: 훅=scene("-", 0.0s) · 권장 블록=- · 핵심 패턴=휴지 직후 컷
```

## 알려진 한계 / 다음
- 컷 행이 pad 0.25s 때문에 이웃 컷 role 을 같이 표시한다(`컷:hook · 컷:evidence`). 필요하면 pad 를 줄인다.
- 자막·차용 이유 열의 실제 내용은 발화·차용 자료가 있는 영상으로 한 번 더 확인해야 한다(이번 샘플은 비어 있음).
- 코더 지시서는 "한 함수·한 edit·마지막에 done" 으로 더 작게, 그리고 `read 금지` 문구는 쓰지 말 것.
