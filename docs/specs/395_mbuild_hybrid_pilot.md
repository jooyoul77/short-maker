# 395 MBuild식 3D 훅 + 실사 상품 컷 파일럿 (시안)

구현은 무료 모델 체인이 작성하고 클로드는 Blender 5.2 호환성만 감리한다. 발행하지 않는다.
출력: `D:\shorts_preview\test_livingpick_mbuild_v1.mp4` (1080x1920, 30fps, 약 11초, 무음).

## A. scripts/mbuild_pilot_scene.py (Blender 5.2 파이썬)
실행: `blender -b --factory-startup -P scripts/mbuild_pilot_scene.py -- --out DIR [--still N]`
- 빈 씬에서 시작. 모두 코드로 만든 오리지널 모델·그림(외부 파일·남의 캐릭터 금지).
- 디오라마 방: 바닥(나무색), 뒷벽·왼벽(크림색). 뒷벽에 비 오는 창(짙은 파랑 평면 + 흰 창틀 + 가는 빗줄기 여러 개가 프레임마다 아래로 이동).
- 빨래 건조대(가는 원기둥) 1개와 널린 옷·수건(납작한 상자, 색 4가지, 약하게 흔들림).
- 캐릭터: 3D 몸통(3등신, 니트 색 둥근 몸통·짧은 팔다리, 베벨) + 2D 머리(머리 그림을 입힌 평면, 카메라를 향한 빌보드: TRACK_TO 또는 카메라 회전 복사).
  머리 그림은 `bpy.data.images.new` 에 픽셀을 직접 칠해 만든다(투명 배경 512x512, 둥근 얼굴, 단발 머리, 눈, 볼, 입). 재질은 Emission + Transparent 를 알파로 섞는다.
  표정 2종: worried(처진 눈썹, 물결 입, 땀방울), happy(웃는 눈, 웃는 입). 75번 프레임부터 happy.
- 길이 135프레임(4.5초, 30fps). 카메라는 방 전체에서 캐릭터 쪽으로 천천히 푸시인(세로 화면, 캐릭터와 건조대가 화면 중앙 세로 55% 안에 들어온다). 위쪽 25% 는 자막 자리라 비운다.
- 조명: 따뜻한 sun + 부드러운 area. EEVEE (`scene.render.engine = "BLENDER_EEVEE"`, Blender 5.x 이름).
- Blender 5.x 에서는 `action.fcurves` 가 없다. 키프레임은 `obj.keyframe_insert` 만 쓰고 fcurves 를 직접 만지지 않는다.
- 렌더: `DIR/f_0001.png` … PNG 1080x1920. `--still N` 이면 N 프레임 1장만 `DIR/still_N.png`.

## B. scripts/mbuild_pilot_compose.py (CPython, Pillow + ffmpeg)
실행: `python scripts/mbuild_pilot_compose.py --hook DIR --photos kits/short_28_photos --out FILE.mp4`
- 임시 폴더에 전 프레임(1080x1920 PNG)을 만들고 ffmpeg(libx264, yuv420p, 30fps)로 인코딩. 임시 폴더는 끝나면 삭제.
- 구간 1: 훅 135프레임. 자막 0~74f "겨울 빨래 꿉꿉하죠?", 75~134f "방 안에 건조기 하나".
- 구간 2: 실사 사진 4컷, 각 48프레임(1.6초). (파일, 시작배율→끝배율, 초점 (x,y), 자막)
  1. c2.jpg 1.00→1.08 (0.5,0.5) "위닉스 컴팩트S 4kg"
  2. c9.jpg 1.50→1.62 (0.5,0.2) "터치 버튼으로 조작"
  3. c4.jpg 1.10→1.00 (0.5,0.5) "콘덴서 관리 필요 없음"
  4. c5.jpg 1.00→1.08 (0.5,0.5) "설명란·고정댓글 확인"
  사진은 모양을 바꾸지 않는다. 흰 배경 캔버스(1080x1920) 가운데에 폭 1080 으로 맞춰 놓고, 초점을 중심으로 확대만 한다(캔버스 밖은 흰색).
- 자막: `C:/Windows/Fonts/malgunbd.ttf` 76px, 흰 글씨 + 검은 외곽선 8px, 가로 중앙, y=360 중심. 한 줄, 마침표 없음.
