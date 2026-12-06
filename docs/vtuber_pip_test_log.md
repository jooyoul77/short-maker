# Phase 81 — vtuber PIP 1분 테스트 (작업 지시서 #80)
- 산출물: shorts-queue/rendered/vtuber_1min_test.mp4 (+ vtuber_1min_test_frames/closed·half·open.png). 업로드 안 함.
- 길이 63.13초(음성 63.19초, ffprobe) / 1080x1920 30fps h264+aac / 대본 숫자 없음(일반 개념 1개: 예상과의 차이)
- PIP: 지름 360, 흰 테두리 5px, 위치 x660 y1040~1400(우측 여백 60, 자막 y≥1490 위). `python vtuber_overlay.py --vtuber-pip ...` (기본 OFF)
- 입 확인: 프레임 샘플 3장에서 closed/half/open 모양이 각각 일치, 입 크게 38.6%·반 26.8%·깜빡임 17회
- 주의: ffmpeg 9.1 aac 인코더가 48kHz 마스터 음성에서 멈춤 → 44.1kHz 로 인코딩
- 유튜브 우측 버튼 열(x≈900+)과 PIP 일부 겹칠 수 있음(여백 60px 지시 유지)
