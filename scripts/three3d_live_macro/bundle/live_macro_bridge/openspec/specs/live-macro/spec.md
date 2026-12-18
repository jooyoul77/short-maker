# live-macro — Blender Live Macro Bridge spec (누적 정본)

범위: `D:\tools\3d-studio\live_macro_bridge\` 파일 큐 브리지, 4단계 매크로 블록,
전용 프로필 라이브 창, `--background` 분리 렌더. `short-maker` 실전 쇼츠 라인과 무관.

## REQ-LM-01 명령 실행
브리지는 inbox의 명령 JSON을 `protocol_version`·`session_id`·`seq`·`block`·
`params_schema` 검증 뒤에만 실행하며, 원시 파이썬 코드 문자열은 수신하지 않는다(SHALL NOT).

### Scenario: 미등록 블록
- GIVEN 세션 s의 scene_revision 5
- WHEN `block="s9.hack"` 또는 `block="debug.exec"` 명령
- THEN outbox 결과 `status="failed"`, `error.code="E_NO_BLOCK"`, scene_revision 불변

### Scenario: 멱등 재전송
- GIVEN 같은 id의 명령이 이미 succeeded
- WHEN 같은 id를 다시 보내면
- THEN 블록을 다시 실행하지 않고 저장된 결과를 반환, `objects_count` 불변

### Scenario: seq·세션·리비전
- `seq <= last_seq` 새 id → `E_SEQ` · `session_id` 불일치 → `E_SESSION` ·
  `expected_scene_revision` 불일치 → `E_REVISION` · stage 불일치 → `E_STAGE` ·
  스키마 위반/additionalProperties → `E_PARAMS`(경로 포함) · macro_id 누락/형식 → `E_MACRO_ID`

## REQ-LM-02 타이머·격리
GUI에서 `bpy.app.timers` 0.15초(`persistent=True`)가 1틱 1명령을 처리하며,
최상위 try/except로 타이머는 예외로 죽지 않는다. `load_post`(`@persistent`)에서
세션을 재결속하고 `is_registered` 가드로 타이머를 보장한다. 타이머 콜백에서
`bpy.ops.wm.open_mainfile`을 호출하지 않는다(SHALL NOT). undo/reset은 프로세스 재시작.

### Scenario: 블록 예외 후 다음 명령
- WHEN 블록이 예외를 던지면 THEN 그 명령만 `failed/E_BLOCK`(traceback 기록), 다음 명령은 정상 처리

## REQ-LM-03 소유권·업서트
모든 생성물(오브젝트·재질·월드·이미지·데이터)에 `lm_session/lm_block/lm_macro_id/lm_stage`를
태깅하고, 같은 (세션, 블록, macro_id) 재실행은 소유분만 정리 후 재생성한다(SHALL).

### Scenario: 3회 재실행
- WHEN 같은 macro_id의 primitive를 반복 전송하면 THEN `objects_count` 불변, `.001` 접미사 0

## REQ-LM-04 에셋 계약
매크로는 경로가 아니라 `asset_id`만 받는다. `assets/catalog.json`에서 조회하고
허용 라이선스(CC0-1.0, CC-BY-4.0)·`assets/` 루트 밖 경로·미존재는 각각
`E_ASSET`/`E_LICENSE`/`E_PATH`로 거부한다.

## REQ-LM-05 스냅샷
단계 끝 `system.snapshot`은 `snapshots/<session>/<seq:04d>_<S#>_SUCCESS.blend`를
`.tmp` 저장 → `os.replace`로 공개하고 `session.json` 스냅샷 인덱스에 기록한다.
실패 중간 상태는 스냅샷하지 않는다.

## REQ-LM-06 라이브·렌더 분리
GUI는 Solid 기본(확인용 Material Preview 전환 가능, RENDERED 뷰포트 금지).
최종 영상·스틸은 `--background` 별도 프로세스(`render_background.py`)가 `*_SUCCESS.blend`를
읽기 전용으로 렌더한다.

## REQ-LM-07 안전장치
- 블록 파일은 ≤300줄, `apply` 1개, 파일·네트워크·subprocess·eval/exec/`open()` 금지(정적 검사)
- `timeout_sec` 최대 120, 초과 시 `E_TIMEOUT`
- 중단된 processing 파일은 시작 시 `E_INTERRUPTED`로 failed 이동
- `owner.lock`으로 중복 라이브 인스턴스 소비 방지
- 모든 쓰기는 `D:\tools\3d-studio` 아래, 전용 `live/blender_profile` 사용

## REQ-LM-08 1호 씬 pilot_scale_v1
Stage1 Layout(저울·금괴3·동전5·라벨) → Stage2 PBR(Metal034·Metal009·Clay005·slate_floor) →
Stage3 AgX·HDRI(studio_small_09)·3점조명·안개·DOF·EEVEE → Stage4 카메라·프레임계약(1080×1920·30fps·1..90)·
빔 키프레임(1→57프레임 기울기 ≥10°)·카메라 궤도. 각 단계 SUCCESS 스냅샷 4개.
