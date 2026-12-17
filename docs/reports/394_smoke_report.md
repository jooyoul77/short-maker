# 394 스모크 리포트 (3차)
- 3차: 종가 카드 패널 적용 (차트 좌측 정렬, 카드 배경 패널)
- 렌더 성공, 게이트 6/6 통과, 드라이브 파일 5개 업로드
- T15 rc=0, pytest 25 passed

## 상세
- grep 확인: lookAt(1.9, 3.5, 0)=2, "18.0"=2, rgba(11, 18, 32, 0.82)=1, fontSize: 100=1
- RESULT: ok=true, task=394, gl=angle (gl_attempts 1), render_seconds=48.1, seconds=49.6
- mp4: econ3d_394.mp4 3,085,287 bytes (sha256 4b85d5c5c144e413), 1920x1080, 240프레임, 30fps, motion 14.297, black 0
- 스틸: f000 190,050 / f045 198,370 / f120 226,934 / f210 237,432 bytes
- gate.checks: accent, black, dims, flat, luma, motion 모두 true
- drive_files: econ3d_394.mp4, econ3d_394_f000.png, f045.png, f120.png, f210.png
- tsc_ok=true, drive_error 없음
