# 생존 신호등 (1단계 MVP)

워커·큐·dead_letter·워치독 상태를 신호등으로 보여 주는 읽기 전용 화면.

## 실행
1. `run_collector.bat` — 한 번 수집 (처음에는 `.venv` 를 이 폴더 안에만 만들고 설치). `run_collector.bat 60` 이면 60초마다 반복.
2. `run_app.bat` — http://127.0.0.1:8501 (이 PC 에서만 접속 가능)

## 지키는 규칙
- 이 폴더 밖에는 쓰지 않는다. 원본 파일은 읽기만 한다. 프로세스를 끄거나 다시 켜지 않는다. 예약 작업을 만들지 않는다. G: 큐 폴더에는 목록 조회만 한다.
- 화면에서 쓰는 것은 dead_letter 의 `확인함` 기록(data\system.db)뿐이다.
- `.env`, 키, 토큰 파일은 열지 않고, 로그 문구에서 키처럼 보이는 값은 `***` 로 가린다.

## 구성
`collector.py`(수집) · `rules.py`(R-01, R-01b, R-02, R-03, R-04, R-05, R-06, R-11) · `app.py`(화면) · `sources/`(원본별 읽기) · `config.json`(경로·기준값) · `tests/`

## 테스트
`.venv\Scripts\python.exe -m pytest tests -q`
