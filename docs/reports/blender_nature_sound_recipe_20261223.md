# Blender 자연경관 + 앰비언스 사운드 레시피 (0원·CC0 전용) — 2026-12-23

범위: 코지 숲길(`mbuild_cozy_forest_v1`)·리빙픽 창가 무대(`mbuild_livingpick_window_v1`)에 쓰는 기법과 출처. 수치는 이번 제작에서 쓴 시작값이며, 실제 확인 결과는 3절에 적는다.

## 1. 자연경관 리얼리즘 핵심 기법
| 요소 | 기법 | 시작값 / 요령 |
| :-- | :-- | :-- |
| 풀·나무 | `Geometry Nodes` 의 Distribute Points on Faces → Instance on Points. 풀 한 포기, 나무 3~4종을 Collection Info 로 무작위 인스턴싱 | Density 200~800/㎡, Rotation Z 랜덤 360°, Scale 0.7~1.3, 법선 방향 Align Z 는 약하게. 길·물가는 Vertex Group 마스크로 밀도 0 |
| 자연광 | `Nishita Sky`(월드 Sky Texture) | Sun Elevation 낮 15~35°(따뜻한 오후), 흐린 날 Sun Intensity 0.3~0.6 + Air/Dust 높임. Sun Rotation 으로 그림자 방향 |
| 안개 | `Volumetric`: 월드 Volume 의 Principled Volume 또는 큰 큐브(Volume Scatter) | Density 0.005~0.03, Anisotropy 0.3~0.5(빛줄기). EEVEE 는 Volume 샘플·타일 크기 올려야 매끈. 랜턴 주변 번짐은 Point Light 의 Volume 항목 |
| 수면 | Principled `IOR 1.33` + Roughness 0.02~0.08 + `Noise Texture`→`Bump`(Strength 0.05~0.2) | 잔물결은 Noise Scale 40~120, Detail 높게, Wave Texture 섞으면 흐름 느낌. Transmission 1, 바닥이 비쳐 보이게 얕게 |
| 색감 | View Transform `AgX`(5.x 기본) | Look: Medium Contrast, 채도는 후반 Color Balance 로. 숲은 녹색을 노랑 쪽으로 틀면 따뜻함(코지). Filmic 대비 하이라이트가 덜 타 |
| 렌더 | Cycles + OpenImageDenoise(빗·안개는 노이즈 많음) | 48~96 samples + 디노이즈면 검수 시트 충분 |
| 코지 연출 | 따뜻한 랜턴(2700K, 파워 200~800W 상당) vs 차가운 푸른 앰비언트 | 보색 대비가 핵심 |

## 2. 무료(0원) CC0 출처 표 — 라이선스는 받기 전 항목 페이지에서 반드시 재확인
| 출처 | 쓸 것 | 라이선스 | 비고 |
| :-- | :-- | :-- | :-- |
| Poly Haven (polyhaven.com) | HDRI·텍스처·3D 모델 | CC0 전부 | 출처 표기 불필요. API 로 일괄 내려받기 가능. 1순위 |
| ambientCG (ambientcg.com) | PBR 텍스처(흙·이끼·나무·돌), 일부 HDRI | CC0 전부 | 해상도별 zip. 2순위 |
| Freesound (freesound.org) | 빗소리·개울물·바람·풀벌레 | **항목마다 다름**(CC0 / CC-BY / CC-BY-NC) | 검색 필터 License=`Creative Commons 0` 만 사용. CC-BY 는 표기 필요, NC 는 수익 채널 금지. 다운로드엔 로그인 필요 |
| BlenderKit 무료 필터 | 모델·재질·브러시 | 무료 에셋도 `Royalty Free`·`CC0` 혼재 | CC0 필터가 있어야 안전. 애드온 로그인 필요, 상업 영상엔 항목별 라이선스 표시 확인 |
| 합성(코드 생성) | 빗·물·바람 소리 | 저작권 없음(직접 생성) | 이번 샘플은 FFmpeg `anoisesrc`+필터로 합성 → 외부 권리 문제 0 |

운영 규칙: 에셋을 쓰면 파일명·URL·라이선스·내려받은 날짜를 `ASSETS.md` 에 한 줄 기록. CC0 확인 못 한 것은 쓰지 않는다. 이번 1호기들은 외부 파일 없이 **전부 절차적 생성**이라 라이선스 부담이 없다.

## 3. 이번 제작에서 확인한 것
- **Blender 5.2.6 API 변경**: Sky Texture 의 `sky_type='NISHITA'` 는 없어졌다 → `'MULTIPLE_SCATTERING'`(= 옛 Nishita). `dust_density` → `aerosol_density`. AgX Look 이름은 `AgX - Base Contrast` 등으로 바뀌었다(`Medium Contrast` 없음).
- **Geometry Nodes 풀**: Distribute Points on Faces(Density 220/㎡) → Instance on Points(풀 한 포기 오브젝트, 스케일 0.4~0.9 랜덤, Z 회전 랜덤). 길·개울 면을 뺀 별도 메시에만 분포시켜 마스크 없이 해결. Random Value 노드는 입력이 Min/Max 이름으로 여러 개라 타입(`VALUE`/`VECTOR`)으로 골라야 한다.
- **안개**: 월드 Volume Scatter 밀도 0.045 는 화면 전체가 누렇게 먹혔고 0.012 가 적당. 랜턴(2700K급 주황, 450W 점광원)은 안개 속에서 번짐이 생겨 코지한 느낌이 난다.
- **수면**: IOR 1.33·Roughness 0.04·Noise Bump 0.12 로 만들었으나 하늘 반사가 어두워 거의 검게 보인다 → 다음엔 물 아래 바닥색과 하늘 밝기를 올려야 한다.
- **소리**: 외부 파일 없이 FFmpeg `anoisesrc`(white 고역=빗방울, pink 대역통과+tremolo=개울, brown 저역=먹먹한 비 바닥) 3겹 합성. 평균 -19.4 dB, 최대 -5.1 dB. 저작권 문제 없음. 실제 녹음 느낌이 필요하면 Freesound CC0 만 필터링해서 섞는다.
- **결과 파일**(`D:\shorts_preview\`): `mbuild_cozy_forest_v1_sheet.png`, `mbuild_cozy_forest_v1_ambience.mp4`(8초), `mbuild_livingpick_window_v1_sheet.png`. 스크립트·blend: `D:\_scratch\mbuild_forest_v1\`.
