# 생존 신호등 (1단계 MVP)

워커·큐·dead_letter·워치독 상태를 신호등으로 보여 주는 읽기 전용 화면.

## 실행
1. `run_collector.bat` — 한 번 수집 (처음에는 `.venv` 를 이 폴더 안에만 만들고 설치). `run_collector.bat 60` 이면 60초마다 반복.
2. `run_app.bat` — http://127.0.0.1:8501 (이 PC 에서만 접속 가능)

## 트레이로 상주(창 없이)
1) 한 번 등록: `powershell -ExecutionPolicy Bypass -File D:\shorts-maker\control_tower_mvp\install_control_tower_task.ps1`
   확인: `Get-ScheduledTask -TaskName control-tower-mvp` · 로그 `control_tower_mvp\install_control_tower_task.log` 의 `done OK`
2) 등록 전 시험: `wscript.exe //B //Nologo D:\shorts-maker\control_tower_mvp\control_tower_hidden.vbs` (창이 뜨면 실패)
3) 트레이 메뉴: 대시보드 열기 / 지금 즉시 수집 / 재시작 / 종료. 로그: `control_tower_mvp\logs	ray.log`. 밖에서 끄기: `.venv\Scripts\python.exe tray.py --stop`
4) 제거: `Unregister-ScheduledTask -TaskName control-tower-mvp -Confirm:$false`
5) 트레이가 끄는 것은 자기가 띄운 collector·streamlit 뿐이다. 워커·다른 python 은 건드리지 않는다.

## 지키는 규칙
- 이 폴더 밖에는 쓰지 않는다. 원본 파일은 읽기만 한다. 프로세스를 끄거나 다시 켜지 않는다. 예약 작업은 만들지 않는다. 단 install_control_tower_task.ps1 은 주열님이 직접 1회 실행해 control-tower-mvp 하나만 등록한다(클로드는 실행하지 않는다). G: 큐 폴더에는 목록 조회만 한다.
- 화면에서 쓰는 것은 dead_letter 의 `확인함` 기록(data\system.db)뿐이다.
- `.env`, 키, 토큰 파일은 열지 않고, 로그 문구에서 키처럼 보이는 값은 `***` 로 가린다.

## 구성
`collector.py`(수집) · `rules.py`(R-01, R-01b, R-02, R-03, R-04, R-05, R-06, R-11) · `app.py`(화면) · `sources/`(원본별 읽기) · `config.json`(경로·기준값) · `tests/`

## 테스트
`.venv\Scripts\python.exe -m pytest tests -q`
