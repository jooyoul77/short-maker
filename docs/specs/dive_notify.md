# dive_notify — 다이브 실행 결과를 텔레그램으로 알림 (주열님 2026-12-31 "내가 제어하기 힘들 때가 있어서")

## 목적
`dive_do.run_steps` 결과(성공·실패·안전 정지)를 **짧은 한국어 요약**으로 만들어 텔레그램으로 보낸다. PC 앞에 없어도 진행·실패를 알 수 있게 한다. 알림은 읽기 전용 정보이며 발행·승인이 아니다.

## 재사용
- 전송: `scripts/send_preview_tg.py "캡션" [파일...]` (기존, subprocess, `CREATE_NO_WINDOW`). 새 전송 코드를 만들지 않는다.

## 순수 함수 — `Test/gui_agent_v1/dive_notify.py`
- `mask(text) -> str`: 이메일(`@` 포함 토큰)과 11자리 이상 숫자열을 `***` 로 바꾼다.
- `format_report(name, result, max_lines=8) -> str`: 한국어 요약 문자열.
  - 첫 줄: 성공 `✅ 다이브 <name>: 완료 (N단계)`, 실패 `❌ 다이브 <name>: <failed_at>단계 실패`, 안전 정지 `⛔ 다이브 <name>: 안전 정지 - <reason>`, 검증 문제(`problems`) `⚠️ 다이브 <name>: 실행 전 차단` 뒤에 문제 목록.
  - 이어서 trace 항목을 `N. op 결과(시도수)` 한 줄씩(실패 항목은 `- error` 포함). `max_lines` 를 넘으면 마지막에 `… 외 K줄`.
  - 전체에 `mask` 를 적용한다. 줄 하나는 120자로 자른다.
- `notify(text, sender=None) -> bool`: `sender(text)` 로 보내고 성공이면 True. `sender` 가 None 이면 기본 전송기(`send_preview_tg.py` subprocess, 저장소 루트 = 이 파일 기준 `parents[2]`)를 지연 생성해 쓴다. 전송 중 예외·실패는 삼키고 False(알림 실패가 본 작업을 망치지 않는다).

## dive_do 연결
- `dive_do` CLI 에 `--notify` 옵션: 실행 결과를 `format_report(스텝파일 이름, result)` 로 만들어 `notify` 한다. 이 연결은 이번 요구에 포함하지 않는다(별도 단계). 이 설계서의 구현 범위는 `dive_notify.py` 하나와 그 CLI(`python dive_notify.py --result 결과.json --name 이름 [--send]`)이다. `--send` 가 없으면 요약만 print.

## 개선 1 — 글자 전용 전송 (2026-12-31: send_preview_tg 는 파일이 없으면 텔레그램 전송을 안 함)
- `default_sender(text, send_text=None, read_env=None) -> bool`: 기본 전송기. `send_text`(기본 `telegram_notify.send_text`)와 `read_env`(기본 `telegram_notify._read_env`)는 지연 import(저장소 `tools/` 를 sys.path 에 추가: 이 파일 기준 `parents[2]/"tools"`). 방 번호 = `read_env()` 의 `TG_TOPIC_PICKLE_CLAUDE` 가 숫자 문자열이면 그 정수, 아니면 `TG_TOPIC_PREVIEW` 가 숫자면 그것, 둘 다 아니면 None. `send_text(text, thread_id=방번호)` 의 결과를 bool 로 반환. 예외는 False.
- `notify(text, sender=None)`: sender 가 None 이면 `default_sender` 를 쓴다(기존 `send_preview_tg.py` subprocess 방식 폐기).
