# 유튜브 6편 — Blender 건물·실사 도시 기법 학습 보고서

작성: 금떵이 · 2026-12-18 (KST) · 리포 `jooyoul77/short-maker` → `docs/reports/457_youtube_6_study.md`
읽는 대상: 집 PC 클로드, 무료 LLM 체인, 다음 작업부터 이 문서를 참고하는 모든 작업자

주열님이 공유한 YouTube 영상 6편(건물 1동 디테일 ~ 실사 도시 제작)을 자막과 설명으로 읽고, **영상에서 실제로 말해진 기법**만 추리고 우리 파이프라인에 바로 쓸 수 있는 포인트를 뽑았다.

## 0. 자료 출처와 한계

- 각 영상의 YouTube 시청 페이지(`https://www.youtube.com/watch?v=<id>`)에서 제목·채널·설명·자동 자막을 `web_fetch`로 받아 읽었다. (이 환경의 `yt-dlp`는 "Sign in to confirm you're not a bot"으로 차단되어 사용하지 못했다.)
- 자막은 YouTube 자동 생성 자막이라 고유명사 표기가 틀릴 수 있다. 불확실한 이름은 "자막 표기"라고 적었다.
- **영상 화면(영상 스트림)은 직접 보지 않았다.** 자막에서 말로 설명된 내용만 근거다. 화면에만 보이는 색·수치·배치는 이 문서에 없다.
- 이 문서는 학습 정리다. 코드·레시피·큐·스크립트는 건드리지 않았다. 대기 중인 작업(`claude_task_chat_7842886759`: 건물 1동 Geometry Nodes 부품 조립)의 지시 내용과 겹치는 부분은 "적용 제안"으로만 적었다(아직 미검증).

## 1. 한눈에 보기

| # | 영상 | 채널 | 길이 | 한 줄 핵심 | 우리 적용 |
|---|---|---|---|---|---|
| 1 | [Turn a 2D Image Into a 3D Building in Blender in 1 Minute!](https://youtu.be/j-WegUytMA8) | BlenderVitals | 1:05 | 2D 입면 이미지를 loop cut + extrude로 밀어 올리고 창 영역만 metallic/저roughness 재질로 바꿔 저폴리 건물 양산 | 입면 사진에서 창 격자·돌출 위치를 읽는 참고 도면으로 사용 |
| 2 | [make a realistic city in blender in under a minute](https://youtu.be/T3bGSJObhz4) | archduchy | 0:37 | 유료 도시 생성 애드온을 edit mode에서 edge extrude로 그리고 설정 패널에서 조정 (홍보 성격) | 지불 불필요. "edit mode에서 도시 골격을 직접 그린다"는 발상만 차용(우리는 이미 OSM 발자국 사용) |
| 3 | [Blender Addons For Creating Cities in 2025](https://youtu.be/YELmzqeeSfI) | InspirationTuts | 8:53 | 도시 생성 애드온 7종 비교: 절차 생성·키트배시·노드 규칙·불완전함(쓰레기·웅덩이)·주야 전환·교통 | 유료 7종은 안 산다. 기능 아이디어(불완전함 산포, low-poly 미리보기, 주야 스위치, HDRI 없는 밤하늘)만 벤치마크로 차용 |
| 4 | [How to Make Buildings In Blender (+ Free Asset Pack)](https://youtu.be/jVEuwz1yI0A) | Max Hay | 42:55 | **1개 층만 잘 만들고 Z로 쌓는다**(80~90% 완성). 유리 = Metallic+Transparent Mix + Noise→Bump 반사 왜곡, 내부 차단 큐브, 옥탑·실외기·안테나 | 건물 1동 부품 조립의 뼈대. 초고층 반사 유리의 노이즈 노멀, 속 비침 방지, 옥탑 설비 그대로 이식 |
| 5 | [How to Make City Buildings in Blender 3D](https://youtu.be/gTXZerSGz3I) | YakovlevArt | 15:20 | 사각 프레임에 loop cut/bevel/inset/alt-extrude로 창 recess, 세로 빔·코너 기둥, emissive 창, 유리 뒤 가짜 실내 이미지 | 창틀 recess·난간/세로 프레임·기둥 부품을 만드는 절차. 창 발광에 발광 면 inset 추가 |
| 6 | [In-Depth Floor Plan Tutorial Part 1 [UPDATED 2025]](https://youtu.be/94kAIpRnhcY) | Dude Blender | 23:03 | 도면 이미지를 m 단위로 맞춰 정점 추출→벽 extrude→법선 확인→Solidify 0.15m. Apply Scale·Merge by Distance·버전 저장 | 부품 모델링 규칙(스케일 적용, 법선 일관성, Solidify Complex, 이중 정점 제거)을 스크립트 점검 항목으로 |

---

## 2. 영상별 정리

### 1) BlenderVitals — "Turn a 2D Image Into a 3D Building in Blender in 1 Minute!" (1:05, 게시 2024-01-21)

**영상에서 한 것 (자막 기준)**
- 이미지를 plane으로 import.
- loop cut으로 이미지의 큰 구역(매스)을 나누고, 그 면들을 선택해 바깥으로 extrude. 안쪽 디테일도 다시 나눠 extrude.
- 추가 loop cut으로 **창 영역**만 격리해 선택 → 새 재질(원본 건물 텍스처) 복제 → metallic 올리고 roughness 내려 **반사 유리**로.
- 공조기(air vent) 참조 이미지를 하나 모델링해 건물 이미지의 해당 위치에 배치.
- 늘어난(stretched) 텍스처는 선택해 reproject → 있는 텍스처의 자연스러운 위치에 다시 맞춤.
- 원하면 전선·배관 추가.
- 부품을 복제·회전해 건물 형태로 조립하고 변주를 만들며 **low poly 유지** → 도시 전체 가능.

**우리 파이프라인에 쓸 포인트**
- 내용 자체는 우리가 OSM 골격 위에 디테일 부품을 얹는 방향과 같은 발상이다. 다만 우리는 절차 생성으로 부품을 붙이므로, 이 영상의 유용한 점은 **"입면 사진/도면을 참고 도면으로 두고 창 위치·돌출 깊이를 읽는다"**는 태도다. 실제 건물 사진(또는 우리가 가진 elevation)에서 창 가로 개수·세로 층수·비율을 먼저 세고 부품 파라미터(층고·창폭·margin)를 정하면 "박스에 격자만 입힌" 느낌에서 벗어난다.
- 텍스처가 늘어난 면은 UV를 다시 투영(우리는 cube projection → 스케일 조정)하는 한 줄 점검을 부품 QA에 넣자.

### 2) archduchy — "make a realistic city in blender in under a minute" (0:37, 게시 2025-04-23)

**영상에서 한 것 (자막 기준)**
- 소개한 **유료 애드온 "The City Generator"**(Superhive Market)을 설치: Edit > Preferences > Add-ons > Install from Disk.
- 애드온 패널에서 "Import City Generator" 후 Tab(edit mode) → 엣지 선택 → E로 extrude 하며 도시를 그림.
- "City Generator Settings" 패널에서 모양을 바꾸고 렌더.
- 설명란에는 유료 상품 링크와 함께 불법 다운로드를 언급하는 문구가 있다. **따라 하지 않는다.**

**우리 파이프라인에 쓸 포인트**
- 37초 홍보 영상이라 기법 자체는 없다. "도시 골격을 edit mode에서 직접 그린다"는 발상은 우리의 `s1.osm_city_block`(OSM 발자국 → 압출)과 같고, 우리 쪽이 실제 좌표를 쓰므로 더 낫다. 추가 작업 없음.

### 3) InspirationTuts — "Blender Addons For Creating Cities in 2025" (8:53)

**영상에서 소개한 애드온 7종 (자막 기준, 전부 유료·제3자 애드온)**
| 시각 | 이름 | 영상에서 말한 특징 |
|---|---|---|
| 00:21 | iCity | 엣지/면으로 도시 레이아웃을 스케치하면 거리·건물로 변환. 300+ 에셋(도로 섹션 60+, 건물 프리셋 12, 절차 건물 타입 20+). 도로 폭·건물 높이·스타일 즉석 변경. **불완전함(imperfection) 시스템**: 쓰레기·낙엽·웅덩이·배수구 산포. 디테일이 많아 저사양 PC엔 무리 |
| 01:32 | City Scapes | 도시 생성기가 아니라 도시 에셋 라이브러리. 뉴욕·파리·도쿄 등 실제 도시 96종, 8K 텍스처. 드래그·드롭 kitbash. 원경 스카이라인용, 근접 촬영용은 아님 |
| 02:37 | CityBuilder 3D (Light Architect) | kitbash 방식, VFX용 건물 에셋 115종. 모던 스크래퍼·산업·사이버펑크·중세·소비에트 블록 등 테마 팩. 자동 배치(절차)는 아니고 수동 배치 |
| 03:53 | The City Generator | **Geometry Nodes 기반**. 평면에서 시작 → edit mode에서 면을 extrude하거나 엣지를 그려 거리·블록을 그리면 노드가 건물·거리·인도를 실시간으로 채움. 사이드 패널 슬라이더(밀도·높이·파사드 스타일), **low poly 미리보기 모드**. 가로등·나무, **교통 시뮬레이션**(작은 차 운행). 절차 재질과 **낮/밤 전환**, **불 켜진 창문** 스위치 |
| 05:15 | Urbaniac! Building Generator | 에셋 라이브러리+절차 건물의 하이브리드. 아무 단순한 도형이나 그리면 그 외곽선에 맞춰 실시간으로 건물로 압출. 스타일 전환(모던 유리 타워 ↔ 클래식 벽돌), 기본 색·노화(weathering) 조정. "UR launcher" 패널에서 건물 조명·낮/밤, 비·눈 효과 전역 조정. 근접용 고디테일과 원경 채움용 경량 버전 |
| 06:29 | SceneCity | 오래된(약 10년) 도시 생성기. 노드 기반 규칙·파라미터(구역, 도로 패턴, 건물 배치 방식)로 복잡한 도로망과 수만 동 건물 생성. 자체 건물·도로 부품 라이브러리 포함 |
| 07:13 | CITIGEN | 평면을 편집하면 나무·건물·신호등이 찬 도시를 실시간 생성. 기본 건물 에셋은 드론 도시 샷 같은 중거리용, 근접은 직접 만든 상세 모델을 꽂음. **환경 조명 시스템**: 절차적 낮/밤 하늘, 달을 움직이면 조명이 따라 갱신 → 밤 도시에 HDRI가 필요 없음 |

**우리 파이프라인에 쓸 포인트 (구매 없이 아이디어만)**
- 7종 모두 유료 애드온이다. 우리는 `live_macro_bridge` 레시피 블록으로 직접 만든다 — 구매 불필요.
- 차용할 기능 아이디어:
  1. **low-poly 미리보기 모드**(The City Generator): 렌더 전 100동 이상을 빠르게 훑는 모드. 우리 recipe_smoke/스틸 검수 단계에서 "프리뷰는 단순 재질, 최종만 Cycles+OptiX" 같은 옵션으로 쓸 수 있다.
  2. **불완전함 산포**(iCity): 쓰레기·낙엽·웅덩이·배수구 같은 작은 거리 디테일. 우리 `s1.osm_city_block` 아래에 도로/보도가 이미 있으니, 차량(#432) 다음으로 노면 잡물 산포 블록을 후보로.
  3. **불 켜진 창문 / 낮·밤 스위치**(The City Generator, Urbaniac): 우리는 이미 `s2.city_window_emissive`의 `lit_ratio`·`emission_strength`로 있음. 창마다 밝기 차이(켜진 창/꺼진 창/블라인드)를 늘리는 방향과 맞다.
  4. **HDRI 없는 절차 밤하늘**(CITIGEN): 우리는 Poly Haven HDRI를 설치하지만, 밤 씬에서 HDRI 의존을 줄이고 달·하늘 노드로 가는 선택지가 있다.
  5. **교통 시뮬레이션**(The City Generator): 우리 #432 차량 모델과 `s4.dolly_push`/카메라 이동과 묶을 때 참고(우선순위는 낮음).
- City Scapes·CityBuilder 3D의 96~115종 키트배시 팩은 "근접에는 부족, 원경 스카이라인용"이라는 평이 우리의 OSM 저해상도 압출 건물 포지셔닝과 같다.

### 4) Max Hay — "How to Make Buildings In Blender (+ Free Asset Pack)" (42:55, 게시 2023-07-27)

영상에서 실제로 만드는 한 동의 과정을 처음부터 끝까지 설명한다. 우리 건물 1동 부품 조립에 가장 직접적으로 쓸 수 있는 영상이다.

**핵심 기법 (자막 기준)**
1. **참고 사진**: Google 이미지에서 "Hong Kong building" 같은 실제 건물 사진을 찾아 비율 기준으로만 삼는다(how many windows side by side, how tall, 어떤 가로선). 똑같이 만들 필요는 없다.
2. **한 층만 잘 만든다**: 대부분의 건물은 같은 층이 위로 수십 번 반복되고, 꼭대기 약 10개 층과 바닥 약 10개 층만 다르다. → **층 하나를 잘 만들면 80~90% 끝**. 나머지는 상·하단 변주.
3. 큐브를 발자국 크기로 스케일 → **Apply Scale** → loop cut으로 창 개수만큼 분할(한 면 12개, 옆면 15개 식)하고 창의 가로세로 비율을 맞춤.
4. Face select에서 Alt+클릭으로 면 한 줄을 잡고 `I`로 inset(한 번 더 누르면 개별 면 inset). 더 3D로 보이게 하려면 `Alt+E` → Extrude Faces Along Normals로 창을 안쪽/바깥쪽으로 한꺼번에 밀어 넣음.
5. **재질은 사실상 두 개**:
   - 콘크리트: textures.com 같은 콘크리트 사진을 Base Color에 직결. roughness·metallic 없이도 되고, Curves나 Brightness/Contrast로 대비만 살짝 올림.
   - **반사 유리**: Principled Transmission 유리 대신 **Metallic(glossy, roughness 낮음) + Transparent를 Mix Shader로 약 50:50**. Transmission 유리는 빛을 굴절시켜 건물 안이 어그러져 보이는데 이 mix는 굴절이 없어 건물 창에 더 잘 맞는다.
   - **반사 왜곡**: Noise Texture(Scale 0.2, Object 좌표) → Bump → Metallic 셰이더의 Normal. 실제 건물 반사는 직선이 아니라 출렁이므로 이 한 줄로 유리 느낌이 산다.
6. 창 면들을 선택해 콘크리트 재질 + 새 슬롯에 유리 재질을 할당. 전체 Cube Projection UV, 스케일 업.
7. **층 쌓기**: Array 모디파이어(Z offset 1)로 건물 몸통 완성. 반복 사이에 층 하나를 Z로 2배로 키우거나 창 대신 다른 재질 패널을 끼워 단조로움을 깬다.
8. **세로 기둥/핀**: 같은 길이의 엣지를 `Shift+G > Length`로 모두 선택 → `Shift+D` → `P` Separate by Selection → 배열 모디파이어 해제 → extrude 후 `Shift+N` 법선 재계산 → `Alt+E` Extrude Along Normals → Individual Origins로 `S, Shift+Z` 두께 조정 → 앞면 뷰에서 위쪽 정점들을 건물 꼭대기까지 끌어올려 한 번에 세로 기둥을 세운다. 모서리 큰 기둥은 `Ctrl+L`로 선택 확장 후 같은 방법.
9. **수평 띠/매스 분할**: 건물 전체를 가로지르는 얇은 큐브로 몇 층마다 띠를 넣거나 상·중·하 3단으로 나눔.
10. **상단 변주**: 몸통 한 덩어리를 위로 복제 → Array를 몇 층만 남김 → 일부 층을 높이 2배 → 창 재질과 다른 패널 교차 → 꼭대기 층은 1.5배 키우고 더 밝은 콘크리트 재질.
11. **하단(기단) 변주**: 같은 요령으로 큰 세그먼트, 일부 기둥 삭제, 아래로 복제·스케일.
12. **옥탑**: `Shift+G > Coplanar`로 같은 높이의 윗면 전체 선택 → 큰 Inset → 아래로 extrude(오목한 옥상) → 실외기(AC unit: 간단한 큐브에 textures.com 공조기 사진을 UV 축소·배치), 옥탑 작은 구조물(큐브), 안테나(원기둥 + inset/extrude + bevel + mirror 반복을 쌓아 만든 것), 전선.
13. **속이 비쳐 보이는 문제**: 유리를 통해 건물이 텅 빈 게 보이면 못생긴다. → 외곽에서 1m 안쪽의 **작은 내부 큐브**를 같은 건물 재질로 넣어 빛을 막는다. 안이 살짝 보이되 끝까지 뚫려 보이지는 않는다.
14. **마무리해서 에셋으로 저장**: Object Relations > Make Single User > Object & Data(alt+D 연결 해제) → Convert to Mesh(모든 모디파이어 적용) → `Ctrl+J` Join(마지막 선택 개체가 원점) → Edit Mode `M > Merge by Distance`(층이 겹친 정점 약 17,000개 제거) → Apply Scale/Rotation → 이름 지정 → 우클릭 Mark as Asset → Preferences > File Paths > Asset Libraries 폴더에 .blend 저장.
15. 무료 Building Asset Pack을 배포(상업·개인 사용 가능, 재판매만 금지) — maxhayart.com.

**우리 파이프라인에 쓸 포인트 (건물 1동 부품 조립에 직결, 제안·미검증)**
- **반복 층 모듈 + Array/Geometry Nodes 상하단 변주**가 대기 중 작업의 "건물 1동 Geometry Nodes 부품 조립"과 정확히 같은 뼈대다. Geometry Nodes에서는 1개 층 모듈(창 recess, spandrel 띠, 멀리언)을 만들고 Instance on Points/Line으로 층고 간격 반복, 상단·하단 N개 층은 따로 만든 변주 모듈로 교체.
- **유리 셰이더**: 우리 `s2.pbr_material`/`s2.glass_acrylic` 유리가 지나치게 거울 같거나 투과로 어그러지면, Metallic(roughness↓)+Transparent Mix 50:50 + Noise(Object 좌표, scale 0.2)→Bump→Normal 조합을 1동 히어로용 프리셋으로 시도해 볼 수 있다. Cycles에서도 가볍고, 반사 왜곡으로 "살아 있는" 유리가 된다.
- **내부 차단 큐브**: 우리 OSM 압출 건물은 속이 빈 껍질이라 유리 반사를 세게 주면 안이 뚫린다. 히어로 건물 1동에 내부 축소 큐브(또는 내부 solid) 재질을 넣는 블록/파라미터를 후보로.
- **옥탑**: Coplanar 선택 → Inset → 아래로 extrude는 옥탑 난간·기계실 만드는 기본기. 실외기 큐브는 이미 우리가 가진 CC0 금속/콘크리트 텍스처와 `s2.pbr_material`로 만들 수 있다.
- **부품 조립 마감 파이프라인**: Make Single User → Convert to Mesh → Join → Merge by Distance → Apply Scale → Mark as Asset → Asset Library 폴더. 이 순서를 히어로 건물 에셋 .blend 저장 단계로 그대로 쓸 수 있다.
- Noise Object 좌표는 우리가 절차 재질에 이미 쓰는 방식과 같아서(오브젝트 좌표 기준 노이즈) 소스 변경 부담이 적다.

### 5) YakovlevArt — "How to Make City Buildings in Blender 3D" (15:20)

**핵심 기법 (자막 기준)**
- 사이버펑크 도시 배경용으로 자기가 만든 건물을 풀어 보여줌. "벽들 사이로 내려오는 빔, 전광판, 전선" 같은 greeble을 떼면 기본 구조는 "긴 사각형 + 창 + 약간의 변주"로 단순하다.
- 모델링: Plane → Tab → 위로 extrude → Ctrl+R loop cut(가로·세로) → Alt+클릭으로 루프 선택 → Ctrl+B Bevel로 창이 들어갈 면을 만든다. **창은 건물 가장자리까지 가지 않는다**(가장자리 여백, 꼭대기 여백, 바닥은 로비·상가 자리라 생각보다 여유 크게).
- 오른클릭 Subdivide → `I` 두 번(inset) → Individual Origins로 Z 스케일(창 사이 간격 만들기) → Alt+E Extrude Along Normals로 창을 안쪽으로.
- 구조 디테일: 벽 사이 세로 빔을 `Alt+E` Extrude Along Normals(Offset Even 체크로 울퉁불퉁 정리) → Ctrl+R/B → Shift+D로 Y축 복제 반복(지루한 작업이지만 "구조적 노이즈"를 줘 복잡해 보임).
- UV: Smart UV Project. 재질은 Poly Haven 애드온(유료 애드온, CC0 텍스처를 블렌더 안에서 1K/2K/4K/8K 다운로드)으로 2K 적용.
- **재질**: 금속 텍스처는 스케일을 ~10배로 키워 "불완전함" 부분만 사용, roughness에 ColorRamp를 물려 값 정리. 유리는 Glossy + Transparent. 콘크리트 유지.
- **발광**: 창/포인트 면을 X-ray에서 선택 → 약간 안쪽으로 inset/extrude → Emission 재질. Volume은 "항상 좋아 보이는 치트"로 사용.
- **유리 뒤 가짜 실내**: 실내/사무실 사진을 Bring Image로 꺼내(Cutout), 셰이더에서 Color를 Alpha에 연결해 배경 제거 → 유리 바로 뒤·조금 앞에 세워 두면 원경에서 "안에 뭔가 돌아가는" 가짜 깊이감이 생긴다.
- 무료 건물 에셋 팩(Patreon/Gumroad) 배포.

**우리 파이프라인에 쓸 포인트**
- **창 recess 절차**의 정석: loop cut → subdivide → inset ×2 → Individual Origins Z 스케일 → Extrude Along Normals. 우리 부품 조립에서 "창틀 단차"를 만들 때 이 순서가 그대로 Geometry Nodes/바이메시 손잡이로 옮겨간다.
- **에지 여백·바닥 여유(로비/상가)** — 창이 모서리까지 꽉 차면 미니어처 블록처럼 보인다. 폭·높이·하단 여백(margin) 파라미터를 건물 스타일별로 다르게 주는 근거.
- **발광 면**: 우리 `s2.city_window_emissive`는 압출 면 전체에 절차 창문 재질을 입히는 단계다. 히어로 1동에서는 창을 살짝 안쪽 면(발광 면)으로 분리해 Emission 강도를 조절하는 방식으로 확장 여지.
- **유리 뒤 가짜 실내 이미지**: 원경/히어로 컷 양쪽에 쓸 수 있으나 이미지 라이선스(CC0/자체 제작)를 먼저 확인해야 한다. 우리는 Poly Haven/ambientCG CC0만 쓴다.
- **금속·콘크리트 텍스처 스케일을 크게(반복이 보이지 않게) + roughness ColorRamp**는 `s2.pbr_material` 실사감 튜닝의 저비용 카드.
- Volume 치트는 우리 `s3.volume_fog` 블록과 같은 결.

### 6) Dude Blender — "In-Depth Floor Plan Tutorial Part 1 [UPDATED 2025]" (23:03, 게시 2025-02-05)

3부작 중 1부(벽 만들기). 2부 창·문·가구, 3부 재질·조명·렌더.

**핵심 기법 (자막 기준)**
- 평면도 이미지를 floorplans.com / houseplans.com 등에서 받고(직접 그리려면 SmartDraw, floorplanner) **미터법으로 환산**.
- 블렌더 Scene > Units를 meters로. 이미지를 드래그·드롭하면 Empty(Image)로 들어옴 → Alt+R(회전 초기화), Alt+G(원점) → 탑 뷰 → Data Properties에서 Opacity 0.25로 흐리게.
- Mesh > Plane("Walls") → N 패널에서 X, Y 실측 치수 입력 → **Ctrl+A Apply Scale(스케일 1 유지 — 모디파이어·텍스처가 스케일 값에 영향을 받음)** → Shift+S > Cursor to Selected → Set Origin to 3D Cursor → Alt+G → Edit에서 X > Only Faces(면만 삭제, 정점 4개만 남김).
- 정점을 E로 extrude하며 X/Y 제약 + 숫자 입력으로 외곽선과 내벽을 그린다.
  - 기존 엣지 위에 정점을 추가할 때는 **extrude하지 말고 Ctrl+R로 엣지를 자른다**(겹치는 이중 엣지가 생기면 나중에 문제).
  - `G G`로 엣지를 따라 정점 슬라이드(Ctrl로 그리드 스냅, Ctrl+Shift로 미세 그리드).
  - **Base Point 스냅**(이동 중 B, 4.2+): 이동할 정점의 시작점, 참조할 대상 정점을 클릭해 정확히 맞춤.
  - 이동 중 Alt를 누르면 화면 이동·확대 가능(4.2+).
  - `F`로 두 정점 사이 엣지 연결. `M > Merge by Distance`로 이중 정점 정리, Auto Merge 켬. `Shift+C` 대신 커서/원점, 중복 면(방별 겹치는 면)을 만들지 않는다(재질별로 방 면을 분리).
- 바닥은 외곽 정점에서 Shift+D → 각 방 정점 선택 후 F로 면 생성. Z-fighting 방지용으로 바닥 주변은 **구멍 뚫린 배경 평면**(면 삭제 후 E extrude + S scale; 나중에 넓힐 때는 Object 스케일이 아니라 Edit에서 외곽 엣지만 선택해 S).
- 벽 전체 선택 → `E`로 Z 압출(예: 2.3m).
- **Face Orientation 오버레이**로 앞면(파랑)/뒷면(빨강) 확인 → Shift+N으로 벽이 두께를 가져야 할 방향을 향하게 법선 정리 → Solidify 모디파이어: Simple 대신 **Complex** 모드, Thickness 0.15m(15cm). 모디파이어를 끄고(모니터 아이콘) 법선을 고친 뒤 다시 켜서 확인.
- 두께가 다른 벽은 별도 Walls 오브젝트로 분리해 Solidify 값을 따로(Solidify는 개체 하나에 한 두께).
- Ctrl+Shift+S로 파일명에 식별자 붙여 버전 저장(이력 보존).

**우리 파이프라인에 쓸 포인트**
- 이 영상은 도면에서 정확한 치수로 건물 뼈대를 만드는 절차다. 우리는 OSM 골격을 쓰지만, **히어로 건물 1동의 부품 치수**(층고 3.3m, 창 폭/간격, 기단 15cm 돌출, 벽 두께 0.15m)를 도면·실측처럼 숫자로 잡고 그 단위를 일관 적용하는 태도가 중요하다.
- **Apply Scale(스케일 1) 없이 모디파이어·인스턴스 스케일을 걸면 왜곡**될 수 있다 — Geometry Nodes 부품 조립에서도 인스턴스/Array를 걸기 전에 스케일 적용을 규칙으로.
- **법선 일관성**: Solidify·Extrude·Array가 겹칠 때 뒤집힌 면은 안쪽으로 들어가 보인다. 부품 생성 스크립트 끝에 `recalc normals(Shift+N)` 점검 또는 면 방향 통계 확인을 넣자(우리는 파이썬 bmesh로 생성하므로 normal 재계산 후 확인).
- **Z-fighting 방지용 배경 평면의 구멍** — 도로·보도 위에 바닥면을 겹쳐 깔 때 그대로 적용.
- **Merge by Distance**(이중 정점 정리)와 **버전 저장(파일명 식별자)** 습관.

---

## 3. 우리 파이프라인 적용 정리 — 건물 1동 부품 조립에 매핑

현재 상태(리포 문서 기준): `D:\tools\3d-studio`, Blender 5.2.6 LTS, `live_macro_bridge` 레시피(s1~s4 블록), OSM 여의도 발자국 압출(`s1.osm_city_block`), 창문 발광+`acg_Facade*` 2K PBR(`s2.city_window_emissive`), EEVEE 스틸 위주, 다음 단계로 Cycles+OptiX 짧은 컷과 **건물 1동 Geometry Nodes 부품 조립**. `docs/reports/453_claude_diorama_workflow.md`가 스스로 짚은 병목은 "건물 형태의 입체 디테일 부족(창틀 깊이·옥상 설비)".

| 부품/요소 | 참고 영상 | 영상에서 확인된 절차 | 우리 쪽 적용 제안(미검증) |
|---|---|---|---|
| 반복 층체 | 4 | 한 층 잘 만들고 Array Z로 쌓기, 상·하단 10%만 변주 | 층 모듈 1종 + GN Instance on Points/Array, 상·하단 변주 모듈 |
| 창 recess(창틀 단차) | 4, 5 | loop cut/subdivide → inset(개별) → Individual Origins 스케일 → Alt+E Along Normals | 부품 생성 시 창 면을 안쪽으로 밀어 넣는 깊이 파라미터(예: 0.15~0.25m) |
| 세로 멀리언·코너 기둥 | 4, 5 | 같은 길이 엣지 선택 → 분리 → extrude → 위로 늘림 / Alt+E Offset Even | 창 사이 세로 핀, 모서리 기둥 부품, 기둥 간격·두께 파라미터 |
| 기단·로비 여유 | 4, 5 | 창은 가장자리·꼭대기까지 안 감. 바닥은 로비/상가 몫으로 크게 | 하단 여백 파라미터(예: 4~6m), 기단 띠 부품 |
| 수평 띠·매스 분할 | 4 | 얇은 큐브로 몇 층마다 띠, 상·중·하 3단 | spandrel 띠 두께·간격 파라미터 |
| 유리 반사 | 4, 5 | Metallic(roughness↓)+Transparent Mix 50:50, Noise(0.2, Object)→Bump→Normal | Cycles 히어로 유리 프리셋에 반사 왜곡 노이즈. Principled Transmission 회피 |
| 유리 너머(속 비침) | 4 | 내부 축소 큐브로 빛 차단 | 내부 차단 큐브 부품/파라미터 |
| 가짜 실내 | 5 | 알파 컷아웃 실내 사진을 유리 바로 뒤에 | 라이선스 확인 후(CC0) 선택 적용 |
| 창 발광 | 5, 3 | 발광 면 inset/extrude + Emission, 낮/밤 스위치, 창마다 다름 | `s2.city_window_emissive`의 `lit_ratio`·색·강도 확장, 창별 밝기 차이 |
| 옥탑 | 4 | Coplanar 선택 → Inset → 아래로 extrude, 옥탑 구조물·안테나 | 옥탑 난간(inset) + 기계실 큐브 + 안테나 |
| 실외기 | 4 | 큐브 + 공조기 사진 텍스처(UV 축소 배치) | CC0 금속/콘크리트 PBR로 실외기 큐브 부품 |
| 마감·에셋화 | 4 | Single User → Convert to Mesh → Join → Merge by Distance → Apply Scale → Mark as Asset | 히어로 건물 .blend을 Asset Library에 저장 |
| 모델링 위생 | 6 | Apply Scale, 법선 재계산, Merge by Distance, Solidify Complex 0.15m | 부품 스크립트 생성 후 법선·이중 정점·스케일 점검 단계 |
| 도시 차원 아이디어 | 3 | low-poly 프리뷰, 불완전함 산포, HDRI 없는 절차 밤하늘, 교통 | 후순위 참고(구매 불필요) |

### 유리 재질 노드(영상 4 기준, 제안)
```
Metallic(glossy, roughness 0.03~0.1, normal ← Bump)
Transparent(백색)
Mix Shader(fac 0.5) ← 위 둘
Bump ← Noise Texture(scale 0.2, Object 좌표, Detail 기본)
```
- Principled BSDF의 Transmission 유리는 빛을 굴절시켜 건물 안이 어그러져 보인다고 영상은 말한다. 우리는 창문 발광·파사드 텍스처가 함께 가므로, 발광/텍스처는 별도 레이어로 두고 반사 레이어만 이 mix로 쓸 수 있는지 확인이 필요하다(미검증).

### 지금 하지 않은 것
- Blender 실행, 부품 스크립트 작성, 레시피 수정, 렌더, 큐 투입은 하지 않았다. 이 문서는 학습·공유용 정리다.

## 4. 확인 안 된 것 / 주의
- 영상 3(InspirationTuts)과 5(YakovlevArt)의 정확한 게시일은 시청 페이지 추출에 나오지 않아 적지 않았다. (YakovlevArt 채널 검색 결과에서 같은 제목의 "Blender 4.5" 갱신 영상이 최근에 따로 있는 것을 확인 — 링크된 영상은 그보다 오래된 15:20짜리 원본이다.)
- 영상 4가 배포하는 무료 Building Asset Pack은 "상업 사용 가능·출처 표기 불필요·재판매 금지"라고 영상에서 말한다. 쓰기 전에 배포 페이지 약관을 직접 확인할 것(우리는 아직 내려받지 않았다).
- 영상 5의 Poly Haven 애드온은 유료 애드온이라고 화면 설명에서 말한다. 우리는 애드온 없이 Poly Haven/ambientCG에서 직접 받은 2K 자산을 쓴다.
- 자동 자막 특성상 영상 3의 애드온 제작사·수치(예: CITIGEN "3~5미터") 등 일부 표기는 부정확할 수 있어 표에 그대로 옮기지 않았다.
- 적용 포인트 표의 "우리 쪽 적용 제안"은 모두 **아직 검증하지 않은 설계 아이디어**다. 실제 노드·블록 구현과 렌더 검증은 다음 작업에서 한다.
