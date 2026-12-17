# 411 애니 캐릭터 + 실사 침실 6초 합성 테스트

요약
1. 성공. 합성 rc=0, 66초.
2. 출력 1080x1920, 6.000초, 180프레임, 30fps (h264 + 무음 aac).
3. place scale=1.8182, size=1080x1242, at=(0,678), height_pct=64.7. floodfill=cv2.

| 항 | 내용 |
|---|---|
| HEAD | 시작/끝 f210f36 (코드 수정 없음) |
| 환경 | PY=studio/.venv/Scripts/python.exe, numpy 2.5.5, PIL 13.0.0, cv2 5.1.0, floodfill=cv2, ffmpeg 9.1 (WinGet) |
| 게이트 | G1 rc=0 66초 / G2 1080x1920 30/1 nb_frames=180 duration=6.000000 / G3 grid 1652x1944, 890KB / G4 info 복사 OK / G5 커밋 |
| 수치 | frames=180, bbox=110,35,703,717, alpha_mean=37.17%, place{scale 1.8182, w 1080, h 1242, x 0, y 678, height_pct 64.7}, key=192A40, box=566,266,584,289 |
| 파일 | mp4 3745523B, grid jpg 910,000B 내외(890.0K), info json 601B |
| 남은 것 | grid jpg 가 2MB 미만(890KB)이나 크기 1652x1944 는 기대와 일치. 눈검수는 금떵이 몫. 대체 파일 없음. |
