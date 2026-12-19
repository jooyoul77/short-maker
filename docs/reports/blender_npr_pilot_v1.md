# 블렌더 지브리 NPR 파일럿 v1 (Test 전용)
> **먼저 읽기: `docs/reports/blender_5_2_node_recipes.md` (5.2.6 검증된 노드·조명 레시피). 옛 노드 이름 금지.**

- 결과물: `D:\shared_assets\blender_renders\npr_pilot_v1.png` (1080×1920)
- 스크립트: `scripts/npr_pilot/gen_tex.py`(ComfyUI 텍스처), `scripts/npr_pilot/build_scene.py`(씬·렌더)
- 실행: `blender -b --python scripts/npr_pilot/build_scene.py -- 출력.png 64`

## 구성
- 소품(CC0): wooden_table_02, Lantern_01(+glass), antique_ceramic_vase_01 + 절차 생성 머그·테이블 러너·창.
- 텍스처: ComfyUI(Realistic Vision 5.1, 768², 28 step)로 수채화풍 wood/wall/fabric 3장 생성 → UV 매핑(MIRROR, 채도 1.15). 저장 `blender_renders/npr_tex/`.
- NPR 셰이더(EEVEE): Diffuse → Shader to RGB → RGB to BW → ColorRamp(CONSTANT 3단: 그림자 보라-푸른 / 중간 살구 / 하이라이트 크림) → Multiply(텍스처) → Emission 출력.
- 외곽선: Freestyle(silhouette·border·crease, 갈색 1.8px).
- 조명: 주황 Sun(저녁 창빛) + 창 Area + 랜턴 주황 Point + 발광 유리 + 월드 보라 톤·Volume Scatter 안개. DoF f/2.4.
- Bloom: 5.x 컴포지터 Glare(노드 그룹) 시도 코드 포함(`bloom ok/skip` 로그 확인).

## 렌더 시간
- 1080×1920, 64샘플, RTX 4070 SUPER: **약 1.6초** (텍스처 3장 생성 약 1분 미만).

## 느낌 (자체 평가)
- 합격선에 가까움: 3단 셀 음영의 보라 그림자·크림 하이라이트, 수채화 결, 외곽선, 따뜻한 랜턴빛이 지브리 배경 톤에 근접.
- 아쉬운 점: ①벽에 Area/Sun 의 큰 원형 경계가 보임 ②테이블 러너(천) 색이 푸르게 쏠림 ③DoF 효과가 약함 ④하이라이트 단이 거의 안 보여 입체감이 평평함 ⑤Bloom 적용 여부 미확인.
- 다음(v2) 제안: 벽 라이트 Area 의 소프트 컷 제거, 러너 색 보정, 램프 Bloom·DoF 강화, 눈으로 합격 시 카메라 미세 이동+랜턴 깜빡임 5초 루프.
