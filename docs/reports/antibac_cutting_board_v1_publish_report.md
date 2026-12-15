[ALERT:blocked] 품질 게이트 qc_failed — STT 오인식 2컷(컷3·컷9), 업로드 안 됨

## ① 결과
- status=qc_failed · visibility=public(요청) · url=null · 고정댓글 없음(업로드 안 됨)
- 다음에 필요한 것: 주열님 판단 — (a) 컷3·컷9 TTS 재생성 후 재합성, 또는 (b) 게이트 예외 승인. 이번 지시서는 재렌더·예외 금지라 멈춤.

## ② 파일
- 영상: output/focus_short/antibac_cutting_board_v1/out/antibac_cutting_board_v1_final.mp4 · 43.13초 · 1080x1920
- 메타: docs/orders/antibac_cutting_board_v1_meta_lp24.txt
- 명령: studio\.venv\Scripts\python.exe youtube_uploader.py --video output\focus_short\antibac_cutting_board_v1\out\antibac_cutting_board_v1_final.mp4 --meta docs\orders\antibac_cutting_board_v1_meta_lp24.txt --channel "오늘의 리빙픽" --visibility public

## ③ 게이트
- qc.stt.ratio 0.948 (기준 0.8 통과) · number_miss_rate 0.0 · frames.problems 없음
- 불합격 사유(컷 단위): 컷3 "남아요"→"남습니다"(음절 0.91, CER 0.15) · 컷9 "배기도"→"색이2도"(음절 0.92, CER 0.11)
- 둘 다 mispronounced. 리포트: rendered/antibac_cutting_board_v1_upload_report.json

## ④ 남은 것
- 재생목록·AI 라벨·리틀리 [24]는 메인 담당(범위 밖). 업로드 자체가 안 됐으므로 선행 필요.

## ⑥ 다음 한 수
- 컷3(남아요)·컷9(배기도) 발음 보정(pronunciation_dict 등) 후 해당 컷 TTS 재생성·재합성 → 업로드 재시도.

## #324 시도 결과 (2026-12-15) — 업로드 안 함
[ALERT:blocked] 발음 선검증이 컷3 을 자동 재합성하며 문장을 바꿈("티피유 … 남습니다") → 규칙 1 위반이라 중단·복원
- splice 전제 OK(SENTS 12·WORDS 70=70). 두 문장(쉼표만 추가) 부분 재합성은 동작: `RESYNTH [3,9]`·fallback None·전체 재합성 아님.
- 그러나 컷3 이 `발음 선검증 실패`로 한 번 더 합성되며 tts 가 `그런데, 이 도마는 티피유 소재라 칼집이 거의 안 남습니다.` 로 자동 치환됨(자막 "남아요"와 음성 불일치). 길이 43.1→44.9초, KPI 4/5(⑤ 무음), audio-judge 4/10.
- 조치: final·report·voice_info·voice_raw 를 pre324 로 복원. 치환본은 `..._final_post324_rejected.mp4` 로 보관. 업로드 없음(qc 미실행).
- 해결 아님: 위 qc_failed 줄 유효.
- 다음 한 수: focus_short 의 발음 선검증 자동 치환(TPU→티피유·남아요→남습니다)을 이번 주문에서만 끄는 방법(또는 컷3 쉼표 변형만 허용)을 주열님이 정해 주면 재시도.

## #325 결과
- ① 결과: `status` published · `visibility` public · url https://youtube.com/shorts/bx6uPKU7V5s · 고정댓글 pinned_comment true(badge 확인 1회)
- ② 바꾼 것: `tts_text_override`(llm=False)로 LLM 문장 바꿔쓰기 차단 · `tts_resynth` 두 문장(컷3 `…안 남아요.`, 컷9 `…배기도 해요.`) 대본 그대로 · `RESYNTH [3,9]` · fallback None · precheck pass(worst_cer 0.115) · 길이 43.1 → 44.0초
- ③ 게이트: `qc.status` PASS · `stt.ratio` 0.963 · `number_miss_rate` 0.0 · `error_cuts` [] · `frames.problems` [] · kpi: 품질 KPI 4/5(⑤ 무음 0.5s(11.5~12.0s) 외 6곳·편차 9.5dB)
- ④ 남은 것: 재생목록·AI 사용 라벨·리틀리(메인 담당, 리틀리 [24]는 등록 완료)
- ⑥ 실패 없음. 전체 재합성·발음 선검증 치환 로그 없음.
