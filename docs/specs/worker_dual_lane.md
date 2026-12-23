# 워커 2트랙 병렬 (lane_main / lane_side)

상태: 라우터·타임아웃 헬퍼만 구현(`studio/lane_router.py`). 실전 워커 연동은 옵트인(미적용, pid 25752 무중단).

## 레인
- `lane_main`: `D:\shorts-maker` 코드·렌더·`blog_auto`·git commit/push. 동시 1건 직렬, git 락(`gitlock`) 유지.
- `lane_side`: `D:\roblox-deck-survival\`, `D:\shorts_preview\` 단일 HTML 시안, `docs/`, 읽기 전용 진단·조사. `lane_main` 과 동시 실행.

## 자동 분기 (`lane_router.route`)
1. main 신호(실전 경로·git·커밋·렌더·발행·`blog_auto`)가 있으면 무조건 `lane_main` (`[독립]` 보다 우선).
2. `[독립]` 태그, 또는 본문 경로가 전부 side 경로면 `lane_side`.
3. 모호·경로 없음 → `lane_main`.

## 공통 안전장치
- 태스크 하드 타임아웃 기본 25분(`WORKER_TASK_TIMEOUT_SEC`). 초과 시 `timeout` 기록 + 텔레그램 1줄 경보(`studio/queue/notify.send`) 후 다음 건 진행 (`run_with_timeout`). 자식 프로세스 트리 종료는 기존 `worker.run_bounded` 담당.
- `quota_park` 상태는 두 레인이 공유(기존 `studio/quota_park.py`, 레인별 분리 없음).

## 연동 계획 (후속, 워커 재기동 시점)
`worker.lane_of` 위에 `lane_router.route` 를 호출해 side 면 `HEAVY_LOCK` 대신 별도 `SIDE_LOCK` 을 쓴다. 기존 heavy/code/light 락은 그대로.

테스트: `tests/test_lane_router.py`
