# 299_remake_jp 결과 (2026-12-14)

| 항목 | 결과 |
|---|---|
| ① 비공개 | 롱폼 `4mU0pkq1Fz0` 공개→비공개 ok · 쇼츠 `YkypqyrvMf4` 공개→비공개 ok (`rendered/takedown_<id>_report.json`) |
| ② 앵커 제거 | `--pip-vtuber` 로만 켜짐(기본 OFF) · `ui_boxes(pip=False)` 로 자막·뉴스바 겹침 검사 유지 · `vtuber_pip=false` · 프레임 10·300·590초 `rendered/_check_299/` 앵커 없음 |
| ③ 대본 | `~니다` 28/172(16%), 연속 1, 질문 9, verdict pass · 이전은 대부분 `~습니다`. 합계 4,816자·608~609초. 끝맺음 2문장은 연속 `~니다` 방지·STT 게이트 때문에 조금 바꿈 |
| ④ 읽기 | `1.50%`→`일점오 퍼센트` · `4.00~4.25%`→`사~사점이오 퍼센트` · natural `일 점 오 퍼센트` |
| ⑤ 롱폼 | https://www.youtube.com/watch?v=cKfvzAAhlgo · 10:09 · 175MB · 1920x1080 · STT 0.971 · 숫자누락 0 · frames 문제 0 |
| ⑥ 쇼츠 | https://youtube.com/shorts/fjEilUhhkDA · 39.4초 · 1080x1920 · 컷 5 발음 선검증 통과 |
| ⑦ 고정댓글 | 쇼츠→본편 URL pinned_ok · 롱폼→`1분 요약: 쇼츠 URL` pinned_ok |
| ⑧ 남은 것 | 롱폼 오디오 심사 4/10(edge 낭독체, 성우 풀은 별도) · 트레일러 영상 선검증 frames 경고·KPI 3/5(업로드 게이트는 통과) · `test_split_long_scenes` 는 이번 변경 전부터 실패 |

원인 메모: 대본을 고친 뒤 `work/<ep>/voice/sunhi` 캐시를 비우지 않으면 옛 음성이 남는다(첫 게이트 STT 0.79). 게이트가 `1.1에서`, `십사일 기준`, `10년물`, `네 장`을 잘못 읽어 해당 문장만 고쳤다.
