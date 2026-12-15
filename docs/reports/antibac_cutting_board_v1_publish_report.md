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
