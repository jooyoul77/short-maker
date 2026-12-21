# 카메라 프리셋 0원 테스트 (2026-12-22)

- 출처: `sirioberati/ai-filmmaking-camera-control-seedance-2-5` (템플릿 139개, 클론 689MB)
- 위치: `D:\_test_camera_presets\repo` (Test 격리, Prod 무변경, 유료 API 0)
- 주의: 원본은 three.js 사전시각화 + Seedance 프롬프트 모음. 영상 생성(유료)은 쓰지 않고 **카메라 수치만** 가져와 FFmpeg/cv2로 재현.

## 0원 대표 5개

| # | 프리셋 | 용도 | 카메라 수치(원문) | 0원 재현 방법 |
|---|---|---|---|---|
| 1 | `OBJ02-OrbitHero` | 리빙픽 제품 소개 | 35mm, 180° / 6~8초, 30°/초 이하 | 2.5D 요(yaw) 스윕 + 배경 시차 (**이번에 구현**) |
| 2 | `OBJ01-PushInObject` | 리빙픽 정지 사진 반복감 해소 | 50mm, 와이드→인서트 5~7초, 이징 | 이징 줌인 (Ken Burns 확장) |
| 3 | `OBJ03-CraneUpStatue` | 리빙픽 공간·건물 컷 | 28mm, 낮게 시작해 6m 상승 6~8초 | 사진 세로 팬(아래→위) + 약한 줌아웃 |
| 4 | `CAM41-DroneOrbitHigh` | 뉴스 S1 배경 | 24mm, 180° / 8초, "날씨처럼 느리게" | 느린 요 스윕 + 블러 배경, 속도 절반 |
| 5 | `CAM17-SlowZoomIn` | 뉴스 S1 배경 | 35→85mm / 6초, 양끝 이징 | 이징 줌인(고정 삼각대) |

보류: `CAM05-DollyZoom`(깊이 분리 필요, 사진 1장으로는 부정확, 편당 1회 이하 권장).

## 테스트 클립
- `D:\shorts_preview\test_camera_preset_v1.mp4` (1080x1920, 4초, 30fps)
- 프리셋 `OBJ02-OrbitHero` 변환: yaw -11°→+11° (평균 5.5°/초, 상한 30°/초 이내), 4% 줌인, 살짝 상승, 배경 반대방향 시차.
- 스크립트: `D:\_test_camera_presets\scripts\orbit2d.py` (cv2+ffmpeg)
- 한계: 한 장짜리 평면 사진이라 진짜 3D 궤도가 아니라 "기울어지는 판" 느낌. 인물·제품이 입체로 돌아가진 않음. 실사용은 사진 여러 장 컷 전환 사이의 변주용으로 적합.
