# 410 참고 영상 9e19d4ff 해부 보고

- 성공: fetch·measure·listen·시안(연출 의도) 모두 rc 0, 드라이브 회수 완료
- 35.3초 / 804x718 / 샷 1개(컷 0, 평균 컷 35.3초) — 컷 없는 단일 샷 영상
- 의도 채움 1/1(실패 0), 드라이브 파일 16개(2,786,137B)

| 항 | 내용 |
|---|---|
| ① HEAD | 시작 59d1c66 / 끝 아래 RESULT 참고 |
| ② 파일 | 리포 신규 1개 / 작업폴더 D:\cache\rv_9e19d4ff / 드라이브 shorts-queue/ref_reports/rv_9e19d4ff 16개 |
| ③ 게이트 | G1 fetch rc0 1초(fetch_local) / G2 measure rc0 37초(OCR default) / G3 listen rc0 26초 / G4 sian rc0 13초, intent 1/1, class="intent" 1, http:// 0 / G5 복사 16/16 bad 0 / G6 커밋·푸시 |
| ④ 수치 | duration 35.3, real_fps 23.9(30fps 파일), 804x718, shots.count 1, cuts 0, cuts_per_min 0.0, mean 35.3, median 35.3, first_cut_at None, text_events 5, sfx 후보 필드 없음 |
| ⑤ 소리 | listen sfx 0, 음악 present_pct 0.0(no music), LUFS/LRA 없음(loudness None) |
| ⑥ 연출 의도 | meta shots 1, filled 1, failed 0, sources content 1 / thinking 0, prompt_version p3, model qwen3-vl:8b. 샷별 source·attempts·trimmed 는 intent_analysis.json 구조가 문자열 값이라 읽지 못함(JSON 직접 확인 필요) |
| ⑦ 남은 것 | measure 경고 3건: 프레임 반복(저프레임 가능, 점프컷 놓칠 수 있음) / 전사에서 "You" 1건 제거 / voice 단계 NaN ValueError. 컷이 안 잡혀 샷 1개로 나옴 |

RESULT {"ok":true,"video":"9e19d4ff","duration":35.3,"shots":1,"cuts":0,"mean_cut":35.3,"sfx":0,"intent_filled":"1/1","intent_failed":0,"html_bytes":177678,"drive_dir":"shorts-queue/ref_reports/rv_9e19d4ff/","drive_files":16,"ocr_path":"default","measure_rc":0,"listen_rc":0,"sian_rc":0,"pytest":"n/a","report":"ok","start_head":"59d1c66","end_head":"see git log"}
