[ALERT:blocked] blogger_0800 review_failed 재차 차단(글자수 842자 + 로컬 검수 F-002 외). naver_1030 은 published 이나 URL 미기록.

# #396 2026-12-17 blog_auto 재실행 결과

## ① 결과 요약
| 슬롯 | state | URL | 글자수 | 이미지 | 키워드 | 소요 | error_code |
|---|---|---|---|---|---|---|---|
| blogger_0800 | review_failed | - | 842 | 0 | 센트비즈 | 261s (지터 0) | review_failed |
| naver_1030 | published | 비어 있음(status·ledger·published.md 모두 url 공란, verify.url=null) | 431 | 7 | 식당마스크 | 1460s (지터 21분 + 작업 200s) | (없음) |

- 재실행 때 키워드가 오전과 달라졌다(파운드환율전망→센트비즈, EM효소→식당마스크). 새 초안이 생성됐다.

## ② 차단 사유 (blogger_0800)
- `error`(#395 block_summary 로 이제 채워짐): "글자수 842자 (허용 1300~2000); F-002 ...; F-005 '표가 없습니다.'; F-006 '태그는 5개가 아닙니다.'; F-00..."(200자 절단)
- local_review(qwen3:14b, verdict=revise) rule_id: F-002(제목), F-005(표 없음), F-006(태그 5개 아님), F-007, F-008, F-041(블로거 700~1000자·쿠팡 0), M-001~M-006. 대부분 "규칙 문장을 그대로 인용"한 형태라 근거가 약해 보인다.
- 눈에 띄는 불일치: 글자수 허용 범위가 `1300~2000`으로 찍히는데 safe 정책은 400~600자 / F-041 은 700~1000자. 검수 기준 3종이 서로 어긋난다.
- 다음에 고칠 것: 블로거 슬롯의 글자수 허용 범위(1300~2000 vs 700~1000 vs safe 400~600)와, qwen3:14b 가 규칙 원문을 위반 인용으로 돌려주는 문제를 정리해야 한다.

## ③ 환경 점검 실측
- Ollama: 200. `--models`: 설치 qwen3-vl:8b, my-coder, qwen2.5-coder:14b, qwen3:14b, qwen3.5:9b, gemma4:12b / 선택 qwen3:14b (fallback:qwen3).
- Gemini: key True, probe 오류 None (모델 목록 15개).

## ④ 실행 명령
`studio\.venv\Scripts\python.exe -m blog_auto.run --slot <슬롯> --publish --force` (Git Bash 백그라운드 실행, pid 미캡처)
- blogger_0800: 11:23:45 → 11:28:07, 로그 output\blog_auto\logs\20261217_retry_blogger_0800.out.log
- naver_1030: 11:28:21 → 11:52:41, 로그 output\blog_auto\logs\20261217_retry_naver_1030.out.log
- 지시서의 PowerShell Start-Process 대신 Git Bash 로 실행했다(PowerShell 도구가 복합 명령을 막음). 인자·경로는 동일.

## ⑤ 다른 슬롯 무변경
- 실행 전: 두 슬롯 모두 review_failed(08:00 / 10:30 기록). 실행 후 status.json: blogger_0800 은 11:23 실행 값 그대로(naver 실행 뒤에도 유지), naver_1030 만 published 로 바뀜. naver_1500·naver_1930·magazine_sat 은 건드리지 않음.
- 참고: status.json 의 day=2026-12-17, updated_at=11:28:21, open_errors=[].

## ⑥ 발행 확인
- ledger 오늘 4줄: blogger_0800 failed(08:00), naver_1030 failed(10:30), blogger_0800 failed(11:23), naver_1030 published(11:28, 이미지 7).
- published.md 마지막 2줄: 12-16 투명마스크(https://blog.naver.com/ohjooyoul/224518560383), 12-17 식당마스크 의무화 주의점(URL 공란).
- git log: 07e9856 [blog_auto] 10:30 published 431자 / 736632b [ALERT:review_failed] 08:00 842자 / 437ed76 snapshot.
- naver 경고: title_topic_mismatch, 제목 핵심어 첫 문단 없음, real_photos_missing; SEO 85 pass.
- 사람이 네이버 블로그에서 12-17 글이 실제로 올라갔는지, URL 을 확인해야 한다.
