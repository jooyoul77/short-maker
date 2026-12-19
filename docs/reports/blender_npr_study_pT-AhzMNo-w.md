# 블렌더 지브리 NPR 학습: 「블렌더로 지브리 감성 만들기 [NPR]」 (하나둘딸깍, pT-AhzMNo-w)

- 영상 14분 47초 / 하울의 움직이는 성 풍 방 씬. 전체 대사: `blender_npr_study_pT-AhzMNo-w_script.txt` (faster-whisper large-v3, GPU 로컬 0원)
- 방법: yt-dlp 720p + 로컬 Whisper 대본 430줄 + 핵심 구간 프레임 확인. 1차 분류는 로컬, 기법 감수는 클로드.
- 한계: 영상 자막 번역이 일부 오인식("스무스레스"=Smooth Less/Shade Smooth, "컬러 램프" 등은 문맥 보정).

## 1. 구간 구조 (시간 → 작업)
| 시간 | 단계 | 요지 |
|---|---|---|
| 0:18~2:00 | 블록아웃 | 큐브+카메라 기준, 아치(Bridge Edge Loops·Wireframe 모디), 잔디 잎 1장 → Scatter+Texture Paint |
| 2:00~9:06 | 모델링 | 163cm 더미로 스케일, Bevel·Mirror·Subdiv·Array·Displace·Cloth(Pressure)·Curve 모디, Sculpt(얼굴), Spin |
| 9:08~9:30 | 조명 | Sun 하나, 동굴 입구로 비스듬히 들이치게 회전(살짝 걸치는 빛) |
| 9:29~10:40 | 질감 레퍼런스 | 잔디/나무/돌은 타 유튜버 기법 참고, 카메라 향하는 잎 카드(Billboard)+바람 흔들림 |
| 10:40~11:30 | **툰 셰이딩** | ColorRamp 명암 분할 + Voronoi·Noise 결합, 엣지 흰색, 외곽선 |
| 11:40~13:30 | **AI 손그림 텍스처** | GPT 프롬프트 → 이미지 생성 → 블렌더 투입, AO 연결, 직접 덧칠 |
| 13:36~14:10 | 마감 | 불꽃 Displace+Noise 그라데이션, 햇빛 텍스처, 최종 렌더 |

## 2. 대사 ↔ 기술요소 1:1 매칭 (NPR 핵심)
| # | 시간·대사 | ① 제작자가 쓴 블렌더 기능 | ② 왜 / 화면 효과 | ③ 파이썬·노드 재현 (EEVEE, 5.2) |
|---|---|---|---|---|
| 1 | 9:08 "태양을 배치해 메인 조명… 살짝 빛이 걸치는 게 예쁠 것" | Sun 라이트 1개, 입구 쪽 회전 | 단일 방향광이면 셀 경계가 한 줄로 또렷 | `light_add(SUN)`, 낮은 각도, 따뜻한 색(구현함) |
| 2 | 10:40 "툰셀은 빛과 그림자 경계를 나눠주고 색을 조절" | Diffuse→Shader to RGB→ColorRamp(Constant) | 연속 음영을 3단 셀로 | `ShaderNodeShaderToRGB`+`ShaderNodeValToRGB(CONSTANT)` (v1에 있음) |
| 3 | 10:47 "보로노이+노이즈 결합해 잎 기틈/붓 느낌" | Voronoi + Noise 텍스처를 ColorRamp 입력에 가산 | 경계가 직선이 아니라 손으로 칠한 듯 일렁 | Noise*0.22 + 음의 Voronoi Distance*0.10 을 램프 입력에 `MULTIPLY_ADD` (v2 반영) |
| 4 | 11:07 "엣지도 하얀색으로 살렸다" | Bevel 노드/Geometry 기반 엣지 마스크 → 흰색 믹스 | 모서리에 하이라이트 → 그려진 느낌 | `ShaderNodeBevel` 노멀·원 노멀 DOT → MapRange → 크림색 Mix (v2 반영) |
| 5 | 11:13 "툰 쉐이딩에서 제일 중요한 외곽선, 2D 같아요" | Freestyle 또는 Solidify 뒤집기 외곽선 | 외곽선이 2D 정체성 | Freestyle silhouette·border·crease, **검정 금지(밤티), 갈색 `(0.36,0.20,0.14)`** (영상: 검정/순백 모두 어색 → 엣지 텍스처로 해결) |
| 6 | 11:27 "베이직 이즈 베스트" | 안쪽 외곽선 과다 금지 | 선 많으면 인공적 | 외곽선은 실루엣·크리스만, 안쪽 선 생략 |
| 7 | 12:09 "앰비언트 오클루전 노드 꼭 연결" | AO 노드 × 색 | 틈·구석 그림자로 입체감 | `ShaderNodeAmbientOcclusion` Multiply (계수 0.6) (v2 반영) |
| 8 | 11:44~12:06 "GPT/파이어플라이로 지브리 텍스처 생성" | Image Texture, Save As(공유 시 중복 저장 주의) | 수채/구아슈 질감이 지브리 정체성의 대부분 | ComfyUI(Realistic Vision)로 수채 텍스처 3장 → UV 매핑 (v1에 있음) |
| 9 | 12:42~13:09 흰자/노른자 노드 + 직접 칠한 포인트 | Texture Paint, 하이라이트·그림자 손칠 | 소품의 "그려진" 디테일 | 텍스처에 하이라이트/그림자 레이어를 이미지로 굽기(향후 v3) |
| 10 | 9:53, 10:02 잎 카드 바람 흔들림 | 카메라 향하는 카드+Wave/Noise 변형 | 정적 씬에 생동감 | 5초 루프용: Wave 모디 또는 Mapping 노이즈 애니(향후) |
| 11 | 10:07 "지브리 치고 잎이 너무 선명" | 잎 색·채도 낮춤 | 채도 낮은 파스텔 | HueSaturation(채도 1.15, 명도 보정) 로 톤 맞춤 |
| 12 | 13:36 불꽃: Displace + Noise + 흰→노랑 그라데이션 | Displace 모디, ColorRamp | 발광 소재의 일렁임 | Emission+Noise→ColorRamp, 램프는 Bloom 로 처리 |
| 13 | 14:08 햇빛 텍스처, 최종 렌더 | 라이트 쿠키형 텍스처 | 창빛 무늬 | Spot/Area 앞 이미지 마스크(향후) |

## 3. 영상에서 얻은 규칙 (요약)
1. 지브리 느낌 = 셰이더 2할 + **손그림 텍스처 5할** + 외곽선·엣지 3할.
2. 외곽선은 검정/순백 금지, 엣지는 텍스처 쪽에서 살린다.
3. 램프 경계에 노이즈를 넣어야 "그린" 느낌이 난다.
4. AO 연결은 가성비 최고의 입체감.
5. 같은 이미지는 Save As 로 중복 저장 방지, 텍스처는 완성 후 복사해 쓴다(두 번 일하지 말 것).

## 4. 파일럿 반영 (v2, `scripts/npr_pilot/build_scene_v2.py`)
- 결과 `D:\shared_assets\blender_renders\npr_pilot_v1.png` (1080×1920, 64샘플, 렌더 1.7초, Blender 5.2.6 EEVEE만)
- 반영: #3 노이즈·보로노이 램프 흔들림, #4 베벨 흰 엣지, #5 갈색 외곽선 2.2px, #7 AO, 조명 면광 확대(창 큰 원 경계 완화), DoF f/1.4, 러너 색 붉은 계열 교정, 창 발광 0.8로 낮춰 랜턴이 주인공
- 남은 한계: Bloom 이 5.x 컴포지터 노드그룹이라 약하게만 적용, 외곽선 일부 얇음, 손그림 하이라이트(#9)·바람 애니(#10)는 v3.
