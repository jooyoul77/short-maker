# Froggie (Zha Art, WFCBZE6vrGI) 정밀 분석 + 블렌더 재현 설계표 (분석만, 렌더·코드 없음)

- 근거: 원본 1080x1920 30fps 115.5초 다운로드 → 4초 간격 29프레임 + 요소별 12장 고해상도 캡처. 산출물 `Test/blender_froggie_study/deep_analysis/` (`froggie_frames_sheet.jpg`, `overview_all.jpg`, `keyframes/`).
- 영상 성격: **튜토리얼 화면녹화**(0:00~0:02 완성본 → Part I 에셋 → 리깅 → Part II 장면). 각 요소의 "원작 방법"은 화면에 보이는 UI·자막에서 읽은 것이며, 화면에 안 보인 수치는 적지 않았다.
- 규칙: 이번 단계는 렌더·구체 대용·PIL 땜빵 없음. `no_substitution` 준수.

## ⚠ 핵심 발견 (기존 가정 정정)
1. 원작의 붓터치·툰 질감은 **Open Painter가 아니다.** 화면에 `Stylized Asset Suite Pro v4.2`(Make Material/Effects, Outline for Cylinder, Dynamic Brush Strokes, Brush Stroke Scale 5.45 / Texture Contrast 2.5 등) 패널이 반복 등장한다(0:26, 0:45, 0:55). 이건 **유료 애드온**으로 보인다. 우리 PC에 없고 라이선스도 없다.
2. 개구리는 구체가 아니라 **직접 스컬프트한 메쉬 + 페인팅**(눈 → 몸 → 사지 순서). 구체 대용은 원작과 거리가 멀다.
3. 완성 컷의 "그림 같은 느낌"의 상당 부분은 **컴포지팅(Soften·Diamond Sharpen·Glare)과 필름 그레인**이다.

## 요소별 설계표
표기: ✅ 100% 재현 가능 / ⚠ 근사(원작과 다름, 명시) / ❌ 못 함

| # | 요소 | ① 원작 방법 (화면 근거) | ② 우리 Blender 5.2.6 재현 | ③ 판정·솔직 메모 |
|---|---|---|---|---|
| 1 | 최종 완성 샷 (1:52) | 정면 중앙 개구리+통나무, 잎 전경 블러, 웜 하이라이트, 비·그레인 | 위 요소 전부 조합 + 컴포지팅 | 요소가 갖춰져야만 가능. 지금 단독 달성 ❌ |
| 2 | 나뭇잎 (0:08~0:28, 1:08) | Plane을 Edge Extrude로 윤곽 → Shader: Layer Weight(Blend 0.5)→Color Ramp(Pos 0.091)로 림 하이라이트 → 툰 셰이더. 이미지 텍스처에 **맥(vein)을 직접 그림**, 잎 뒷면 하이라이트, 나중에 Wave 모디파이어로 굽힘 | Plane+Edit Extrude, Layer Weight→Color Ramp(Constant) 림, Wave modifier, 맥은 Texture Paint(내장)로 직접 그린 PNG 또는 Gradient/Wave 노드 | 림·Wave ✅. 손으로 그린 맥은 **내장 Texture Paint로 직접 그려야** 함(자동 생성은 원작과 다른 느낌) ⚠ |
| 3 | 꽃 (0:32~0:40) | 5장 꽃잎 메쉬(빠른 모델링) → 빨강 + 중심부를 흰/베이지로 | 간단 메쉬+Emission/Toon 2색 램프 | ✅ 쉬움 |
| 4 | 통나무 (0:40~0:48) | 실린더 + 갈색 + **아웃라인(Outline for Cylinder)** + 노이즈 텍스처 + 다이내믹 브러시 스트로크 효과 | 실린더, Noise 기반 나뭇결, 아웃라인은 Solidify(뒤집힌 면)+검정 Emission 또는 Freestyle | 형태·아웃라인 ✅ / 붓터치 효과는 Stylized Asset Suite 전용 → 노이즈·텍스처 스탬프 근사 ⚠ |
| 5 | 개구리 모델 (0:48~1:04) | 카메라 앞에서 보이는 면만 모델링("off camera"), 눈 → 몸(흰/베이지) → 팔다리 순, 면 단위 단색 페인팅, 볼 홍조, 나비넥타이, 실크햇 | 직접 스컬프트/폴리곤 모델링 + 페이스 단위 단색 머티리얼 | 모델링은 **무료 에셋이 안 맞음**(원작은 자작 캐릭터). 직접 제작 필요 → 난이도 높음, 가능하나 시간 큼 ⚠ |
| 6 | 눈·액세서리 (0:56~1:01) | 흰자+큰 검정 동공+하이라이트 링, 홍조 그라데이션, 모자·넥타이 단색 | 구체 2개+단색/그라데이션 머티리얼 | ✅ |
| 7 | Rigify 리그 (1:04~1:06) | Rigify 메타리그를 빠르게 맞춰 사지 배치(몸 투명 회색 + 뼈 확인) | Blender 5.2에 Rigify 기본 포함(활성화만) | 호출 ✅. 단, 스킨 웨이트·포즈가 모델 품질에 의존. Open Painter와 무관 |
| 8 | 상단 차광판 조명 (1:16) | 장면 위에 평면(Plane)들을 얹어 빛을 좁힘(그림자 마스크) + 웜 라이트 | Plane 차광판+Spot/Sun, Cycles 또는 EEVEE | ✅ (기존 `froggie_recipe.py`의 차광판 방식과 일치) |
| 9 | 비 Noise+Floor (1:40~1:44) | Noise Texture(Scale 15.5, Detail 2) 스트레치 + Math 노드 수식(`…/-2)/-8` 식 Floor로 스텝) → 세로 빗줄기, 4D/시간으로 이동 | 동일 노드로 재현. 정확한 수식은 화면 일부만 보여 **전체 식은 미확인** → 직접 맞춰야 함 | ✅(수식 재구성 필요) |
| 10 | Compositing 노드 (1:28~1:36) | 그라데이션 마스크 + **Soften(Fac 0.223) → Diamond Sharpen(0.35) → Glare(Streaks, Threshold 1.42, Smooth 0.633, Strength 1.0)** + 그레인 | 5.2 컴포지터에 동일 노드 존재 가정(5.x 노드 이름 확인 필요) | ✅ 수치 확보. 그라데이션 마스크 세부는 미확인 |
| 11 | on twos (1:48) | 점프를 2프레임 간격 키(12fps 느낌) | Constant 보간 키 / Stepped 모디파이어 | ✅ |
| 12 | 붓터치·페인트 질감(전체) | Stylized Asset Suite Pro v4.2 (유료) | **Open Painter 호출 가능 여부: 미확인.** 헤드리스에서 쓴 적 없음. 대체는 Noise/브러시 텍스처 스탬프+컴포지팅 | ❌ 원작과 100% 동일은 불가. 근사만 가능 |

## 못 하는 것 (우회 안 함)
- 원작의 Stylized Asset Suite Pro 기능(다이내믹 브러시 스트로크, 자동 아웃라인 셰이더): **구매·설치 전에는 동일 재현 불가.**
- 원작 개구리 메쉬 그 자체: 에셋 미공개 → 같은 모양은 **직접 만들어야** 함.

## 다음 단계 질문 (3개)
1. **개구리 제작 방식**: (A) 직접 스컬프트·모델링(원작과 가까움, 시간 큼) / (B) 우리 `assets/studio_kit` 캐릭터를 3D로 새로 모델링.
2. **스타일 유지 vs 교체**: 원작 그대로(모자·나비넥타이 개구리) 따라갈지, 우리 채널 캐릭터로 바꿀지.
3. **붓터치 질감**: Stylized Asset Suite Pro 구매(유료, 금전이므로 주열님 승인 필요) / 아니면 내장 Texture Paint+노이즈 근사로 진행.
