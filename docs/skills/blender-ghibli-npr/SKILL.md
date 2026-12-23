---
name: blender-ghibli-npr
description: 지브리풍 NPR(툰 셀·외곽선·따뜻한 조명·Bloom) 블렌더 장면 경량 규칙. 아치 뼈대 건물, 툰 셰이딩, 카메라까지. 3D 건물 수치는 3D_BUILDING_SPEC.md 가 우선.
---

# blender-ghibli-npr (경량판)

> 대상 Blender 5.2.6, 렌더 EEVEE. 노드 이름·속성은 `bpy` 로 한 번 확인하고 쓴다.
> 창 비율·층 Array·점검표는 `3D_BUILDING_SPEC.md` 가 단일 규격. 이 문서는 룩(look)만 다룬다.

## 1. 기본 설정
- 엔진 EEVEE, 색 관리 View Transform `Standard`(Filmic/AgX 는 셀 색이 탁해진다), Look `None`.
- 해상도 1080x1920(쇼츠), 샘플 64 이하, 모션블러 끔.
- 월드 배경은 하늘색→연노랑 그라데이션(Gradient Texture → Background).

## 2. 아치 뼈대
- 기둥·벽은 박스 한 칸을 만들고 **Array**(오프셋 상대, 층수는 규격 문서 값)로 반복.
- 아치 창: 사각 구멍 Boolean(Difference) + 윗단에 반원 실린더(세그먼트 24, 반지름=창폭/2) Boolean.
- 아치 둘레는 **Bevel** 모디파이어(세그먼트 2, 폭 0.02)로 모서리 하이라이트를 만든다.
- 모디파이어 순서: Array → Boolean → Bevel → Weighted Normal. Boolean 도구 오브젝트는 `display_type='WIRE'`·렌더 숨김.

## 3. 툰 셀 셰이더 (노드)
1. `Diffuse BSDF`(또는 Principled, Specular 0) → `Shader to RGB`(EEVEE 전용)
2. → `Color Ramp`, 보간 `Constant`, 정지점 2~3개(그림자 0.0 / 중간 0.45 / 밝음 0.8)
3. Color Ramp 색: 그림자는 채도 낮은 보라·남색, 밝음은 크림색(순백 금지).
4. 출력 → `Emission` 또는 `Material Output`.
- 재질은 건물 벽 / 지붕 / 창 / 식물 4~6개로 줄인다. 텍스처는 쓰지 않고 색 램프만 쓴다.

## 4. 외곽선
- 기본: **Solidify** 모디파이어(두께 -0.015, Flip Normals) + 검정 Emission 재질, 재질 설정 `Backface Culling` 켬.
- 선 굵기는 오브젝트 크기에 비례해 조정. 배경 산은 선을 얇게(0.006) 또는 생략.
- 대안: Freestyle(Render → Freestyle). 느리고 영상 흔들림이 있어 기본은 Solidify.

## 5. 조명
- 태양 1개: 에너지 3, 색 따뜻한 크림(1.0, 0.92, 0.78), 각도 40~55°, 그림자 부드럽게(각 반경 3°).
- 필 라이트: 하늘색 Area 조명 약하게(에너지 모자라면 월드 강도로 보강).
- 창은 `Emission`(주황, 강도 4~6)로 저녁 느낌을 준다.

## 6. 카메라
- 렌즈 35~50mm, 살짝 올려다보는 각도(2~5°). 쇼츠는 세로 구도, 건물이 화면 하단 2/3.
- 느린 푸시인(Z 이동 또는 FOV 변화)만 쓴다. 급한 회전·흔들림 금지(STANDARDS.md 컷 기준 준수).
- 피사계 심도는 약하게(f/8 이상) 또는 끔.

## 7. Bloom
- EEVEE Next(4.2+)에는 Render 탭 Bloom 이 없다 → **Compositor `Glare`** 노드, 타입 `Bloom`, 임계값 0.8, 크기 6~8, 믹스 -0.7(은은하게).
- 창·가로등 Emission 에만 걸리도록 임계값을 높게 둔다. 전체가 뿌옇게 되면 임계값을 올린다.

## 8. 점검표
- [ ] View Transform Standard · 셀 단계 3 이하
- [ ] 외곽선이 보이는 쪽 면 안으로 새지 않는다(Backface Culling)
- [ ] 창 Emission 만 번진다 · 하늘 하이라이트 과다 없음
- [ ] 3D_BUILDING_SPEC.md 점검표 통과
- [ ] 프리뷰 1프레임 렌더 후 `D:\shorts_preview\` 확인

## 9. 나무·덤불 붓터치 3단 톤 + 구멍 뚫기 (trungduyng, #7999866283)
- 잎 덩어리는 붓터치 알파 카드 + `Data Transfer`(Face Corner 커스텀 법선, 숨긴 돔 타원체 → 카드) + `Standard` 색 관리.
- 톤 3단: 하이라이트 연두 / 미드 초록 / 깊은 암부(AO). 카드 PNG(`tone3`)와 재질(`SUN_RAMP`, Constant ColorRamp)이 같은 파스텔 햇빛 색온도를 쓴다.
- `⑥ 葉に穴を開ける`: 덩어리를 꽉 막지 않는다(`punch_holes`, 구멍 약 16%). 하늘·햇빛이 소녀 뒤/옆으로 비친다.
- 소녀·나무·덤불 모두 `tone=True` 로 같은 램프를 공유한다. 검수는 `ghibli_card_npr_v2` 스틸 먼저, 이상 시 mp4 스킵.
