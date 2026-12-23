# trungduyng (Trung Duy Nguyen) 애니/지브리 Blender 파이프라인 분석 (2026-12-24)

## 수집 결과 (정직 보고)
- 채널: `https://www.youtube.com/@trungduyng` + Substack `https://trungduyng.substack.com` (글 7편, 아래 §0).
- 방법: yt-dlp **메타데이터 + 영어 자동자막만**(영상 다운로드 없음), Substack 본문 2편. Blender·GPU·렌더·유료 구매 없음.
- 채널 목록: `/videos` 약 45편 + `/shorts`(Arcane 9부작 등) — 대부분 타임랩스·UE5 풀프로세스(수 시간 무편집)로 **음성 해설 없음**. 해설이 있는 **튜토리얼은 8편**이고 그중 **자막 확보 6편**, 자막 없음 2편(구름·Anime Shader Practice).
- **한계(중요)**: 화면에서만 보이는 슬라이더 값은 자막·글에 없다. 수치가 확인된 곳만 "확인", 나머지는 "미확인". **구름(`Rtn0UxiZNNI`)은 자막이 없어 노드 수치 미확인** — 구름은 §3 에서 Lightning Boy Studio 방식으로 보강하되 별도 출처 표시. **하늘 그라데이션·햇빛 색 수치도 이 채널엔 없다**(기존 `blender-ghibli-npr` 값 사용).
- 자막은 음성 인식이라 오인식 가능(예: "real our instant" = Realize Instances, "mass" = mask, "cycle" = Cycles).

## 0. 채널 지도 (튜토리얼만)
| 영상/글 | 날짜 | 주제 | 자막 | 비고 |
|---|---|---|---|---|
| `52sTppv7Y-E` Anime Tree Tutorial (1118s) | 2024-07 | 빌보드 카드+파티클 덤불 | ✅ | Substack "Anime Foliage Pipeline" 과 동일. 선행 검증 5단계(#7999819268)의 원본 |
| `M4kMri55rdE` Anime Grass Tutorial (1108s) | 2024-11 | 구버전 잔디(GN+버텍스 마스크+법선 전이) | ✅ | Substack "Anime Grass Tutorial" |
| `3F5qaLC8TRY` Anime Grass **2026 Update** (2024s) | 2026 | **신버전 잔디** Scatter on Surface(Blender 5.x), 법선맵, 라티스 마스크 | ✅ | **최신·최우선** |
| `cDWnrVxoWhU` Best Foliage Wind (SpeedTree→Blender) (1329s) | 2025 | SpeedTree 나무+PC2 바람 | ✅ | 유료 SpeedTree($19/월, 10일 체험) |
| `H9bllVqVaaE` Anime Billboard Foliage + Speedtree (2325s) | 2025 | SpeedTree 잎 메시에서 빌보드 방출(**Mesh to Points**) | ✅(해설 앞부분만) | 타임랩스 |
| `zw-46PxRdVk` 3D Anime Character (773s) | 2024-09 | 캐릭터 셀 셰이더+Solidify 외곽선+Mixamo/AccuRig | ✅ | |
| `Rtn0UxiZNNI` Anime Fluffy Cloud (1208s) | 2025 | 구름 | ❌ 자막 없음 | **수치 미확인** |
| `x5uhNsPACLA` Anime Shader Practice (1812s) | — | 셰이더 연습 | ❌ | 미확인 |
| 그 외 | — | Ponyo·Marnie·Ronin·Cat on roof 타임랩스, UE5 풀프로세스, Arcane 환경(9부작), 3D 챌린지 | 해설 없음/미분석 | 튜토리얼 값 없음 |

## 1. 나무/덤불 — 빌보드 카드 5단계 (확인 수치)
공통 전제: Eevee, **Render > Color Management > View Transform = Standard**, **World Background Strength = 0**, 카메라는 **높은 초점거리(망원)**(수치 미언급).

| 단계 | 정확한 설정 | 근거 |
|---|---|---|
| ① 카메라 향하는 카드 | Plane(잎 크기로 축소·Apply Scale) + Geometry Nodes: 렌더 카메라의 회전을 카드에 복사 | 영상 |
| ② 덤불 | Emitter = **Cube(이름 Emitter)** + Apply + **Subdivide** + Shade Smooth(**구 금지, 분포 불균일**). Particle System: Type **Hair**, Hair Length **0**, Render As **Object**, Scale **1**, Scale Randomness **0.2**(저자값), Advanced ✔ + Rotation ✔, Orientation Axis **None**. 카드에 **Particle Instance** 모디파이어: Object=Emitter, Create Instances > **Size** ✔, **Amount 0.03**(저자값, 큰 Emitter 는 더 높게), Axis **Y**. Emitter 는 숨기되 삭제 금지, 별도 컬렉션 | 영상+글 |
| ③ 법선 전이 | 덤불에 **Data Transfer**: Source=Emitter, **Object Transformation 해제**, **Face Corner Data ✔ > Custom Normal**, (4.1 이전) **Auto Smooth 켜기**. 부풀리기는 별도 간단 GN(Scale Elements, 값 미언급) | 영상 |
| ④ 셰이더 | 라이트 **Sun**(세기↓, 회전으로 하이라이트·그림자 고르게). **Diffuse BSDF**(Principled 삭제) → **Shader to RGB → Color Ramp**. 알파: 붓터치 텍스처 + **Transparent BSDF + Mix Shader**, 재질 **Blend Mode·Shadow Mode = Alpha Clip**. 값(명암): Render 에서 **Ambient Occlusion ✔** → AO 노드 × 색(**Mix Color Multiply**), 세기는 **Math Power**. (선택) Goo Engine AO 추가 레이어. 그라데이션: **Gradient Texture**, 매핑을 **라이트 오브젝트 변환**에 연결(덤불을 돌려도 같은 방향) → 색에 Multiply | 영상 |
| ⑤ 나무 형태 | 덤불 복제 후 수동 배치, 크기·회전·잎 개수를 다르게 | 영상 |

부가 효과
- **바람(가짜)**: 덤불 1개에 GN 구성(잎 회전=작게 + 가지 회전=크게, 노이즈 텍스처가 세기·스케일·속도 제어) → 나머지 덤불 선택 후 원본 → 모디파이어 펼침 > **Copy to Selected**. 값 미확인.
- **낙엽**: 나무 안에 Plane + Particle System, 잎 모델을 파티클 오브젝트로, 크기·회전 랜덤, 나무 재질 재사용(UV 확인), **Wind Force + Turbulence**.
- **큰 나무/숲/구름**: 산·덩어리 전체를 Emitter 로 쓰고 알파 카드를 생성(저자: 산을 Emitter 로 써 구름·원경 숲에도 사용, 원경은 Lightning Boy Studio 방식 권장).
- **구멍 뚫기(`⑥ 葉に穴を開ける`)**: 이 채널 자막에는 **없음**. 우리 쪽 구현(`blender-ghibli-npr` §잎 덩어리: `punch_holes` 약 16%)을 유지하고 근거를 이 채널로 오기하지 않는다. 채널 쪽 근사 수단은 Amount(0.03)·Scale Randomness(0.2) 조절로 카드 밀도를 낮추는 것.

## 2. 나무 — SpeedTree 변형 (유료, 참고용)
- SpeedTree $19/월(10일 체험, 학습판은 내보내기 불가). **구매 금지 범위 → 우리는 사용하지 않음.** 개념만 흡수:
  - 잎 메시 **Double-sided 필수**(법선 전이용), FBX 메시 + **PC2 캐시**(바람), Blender 에서 부위마다 **Mesh Cache 모디파이어(PC2)**. 바람은 루프 가능.
  - 법선 전이: 헬퍼 **구 몇 개를 하나로 합쳐** 잎에 **Data Transfer**(스택 **맨 마지막**, 구 삭제 금지). 샘플 나무 재사용 시엔 구 1개로 충분.
  - 셰이더: Diffuse→Shader to RGB→Color Ramp, **Hue/Saturation**(램프 뒤, 색 빠른 조정), 알파는 Transparent BSDF+Mix Shader, AO 는 Color Ramp 로 세기 조정 후 Multiply, 법선맵은 **Non-Color**. **Backface Culling(영상은 "back face coloring") 켜기**.
  - 배경은 **정지 이미지 평면**(Emission 에 연결, Base Color 검정), 카메라 **좁은 시야각(망원)**, 햇빛은 **화면을 가로지르게** 한 방향에서.
- **개선판(`H9bllVqVaaE`)**: 잎 메시에서 빌보드를 방출할 때 **Distribute Points on Faces 금지**(잎이 늘고 줄 때 면적이 바뀌어 밀도가 깜빡임) → **Mesh to Points** 사용(밀도가 면적과 무관). 이 노드 선택이 핵심.

## 3. 잔디/낙엽/바람 — GN 2버전
### 3-A. 신버전(2026 Update, Blender 5.x) — **권장**
1. 지면: Subdivide(Ctrl+2) 언덕 + **Apply Scale/Transform**. 잔디 1포기: 저폴리, **양면**(면 복제 Shift+D → `Alt+S` 약간 밀기 → `Alt+N` 뒤집기). 루트 피벗을 월드 원점에, Apply.
2. 법선: 잔디에 **Data Transfer**(Source=Plane, **Face Corner Data > Custom Normal**) → Apply 후 Plane 삭제 → 평평한 붓터치 셰이딩.
3. **Scatter on Surface**(5.x 신규 모디파이어): Instance=잔디 오브젝트(스포이트), **Density 300**(언덕 기준), Transform > Randomize ✔, 스케일 랜덤 약간, **Rotation Z = 360°**.
4. 셰이더: **Diffuse → Shader to RGB → Color Ramp**, 지면·잔디 재질 공유 후 분리. 선택 라이트 Sun, Eevee.
5. **세부는 법선맵(성능↑)**: 고해상도 변위 메시를 **Cycles 로 Normal 베이크(Selected to Active)** → 이미지(**Non-Color**) → **Normal Map 노드를 World Space**. 텍스처 좌표는 **Object** + Empty(큐브) 지정(= 오브젝트 공간 텍스처, 지면을 옮겨도 패턴 고정). 지면 음영(Tangent Space 법선맵)을 **Mix Color Linear Light** 로 합침. 블러 흉내: **Mix Color(Linear Light) + Noise Texture(스케일 약 20,000)**, 색(Color)에 연결·Factor 에 연결 금지.
6. **바람 = Scatter on Surface 내부 GN 수정**: 모디파이어 그룹 열기 → **Instance on Points 의 Rotation 입력**에 **Rotate Rotation** 삽입. 바람 2층: **큰 바람 흐름 + 바람 노이즈**(설명란 프로젝트 파일). 방향: **Quaternion 화살표 Empty + Object Info**(회전시키는 만큼 기울고, 기울면 법선이 변해 색도 변함).
7. **마스크**: 지면에 Color Attribute `grass`(검정 시작) → 버텍스 페인트(흰색=자람) → Scatter 의 Distribution 마스크로 지정. 재질 분리는 **Color Attribute 노드 + Mix Color**. 단, 섀이더에서 쓰려면 **Realize Instances** 가 필요해 **삼각형 10만+ (끄면 약 1천)** → 폐기.
8. **성능 해법(핵심)**: 마스크를 **텍스처로 베이크**(1K 이하, Cycles Emit 베이크, UV: 위에서 보기 `Numpad7` → **Project from View (Bounds)**) → 그라스 인스턴스는 **라티스(Lattice Deform Selected, 지면에 자동 맞춤)를 텍스처 좌표 오브젝트**로 사용. 매핑 **Location 0.5 / Scale 0.5** 를 라티스 좌표에 넣어 정렬(Unreal 랜드스케이프 방식). 인스턴스 유지 → 삼각형 약 1천, 잔디 **밀도 1000도 가벼움**. 단점: 마스크 변경 시 재베이크.
9. 가장자리: 마스크를 바람에 곱하는 입력 **`wind edge`**(기본 1, 범위 0~1, Vector Math Multiply) 추가, 램프로 대비↑(약 0.5), 지면 밖 잔디는 안 흔들리게(너무 풀면 오류). 가장자리 잔디 **스케일도 마스크로 축소**(`scale` 필드).
10. 꽃: Scatter on Surface 복제 → Collection 모드 → Density 약 **50**, 바람 설정은 복제 시 그대로 따라감. 노란 꽃을 더 자주: 같은 인스턴스를 **Shift+D 로 복제해 가중**.

### 3-B. 구버전(2024-11, Substack)
- 지면 Plane + **Color Attribute 마스크**(흰색=자람). GN: **Distribute Points on Faces → Instance on Points(Collection) → Realize Instances**(→ 성능 문제), **Align Euler to Vector**, **Random Value→Rotate Instances Z 최대 3.14**, 스케일 랜덤, **Named Attribute(마스크) × 스케일**(검정은 0), 선택 Set Position.
- 법선 전이: 지면 복제 → 구름(Cloud) 변위 텍스처로 Z 변위한 **디테일 메시** → 잔디에 **Data Transfer**(Face Corner > Custom Normals, **모디파이어 스택 맨 마지막**, 디테일 메시 숨김·삭제 금지). 팁: 디테일 메시에 Data Transfer(Color, Face Corner)로 마스크 동기화.
- 셰이더: **Backface Culling ON, 그림자 캐스트 끔**, Mix Color 로 두 녹색(변위 텍스처 마스크), 흙길 색 + Attribute 마스크, 값: Diffuse→Shader to RGB→Color Ramp(반전)→Mix Color. 바람: 인스턴스별 상수 회전 + 노이즈로 세기·스케일·속도, 느린 큰 파동+빠른 잔노이즈를 **Vector Math Add**, 파동 패턴을 **Store Named Attribute** 로 저장해 셰이더에서 **약간 어두운 색**으로 반영, Group Input 에 Value 를 노출.
- 성능 팁: 밀도 × 카메라 거리 그라데이션, 원경은 **카메라를 향하는 2D 빌보드 잔디**.

## 4. 하늘/구름/햇빛/색감 (이 채널에서 확인되는 것만)
| 항목 | 확인 값 | 출처 |
|---|---|---|
| 색 관리 | **View Transform = Standard** (3개 튜토리얼 공통) | 영상·글 |
| 월드 | Background Strength **0**(배경이 조명에 영향 없게) | 나무 글 |
| 라이트 | **Sun** 1개, 세기·각도(Angle)↑ 소폭, 화면을 가로지르는 방향(수치 미언급) | 나무·잔디 |
| 셀 셰이딩 | Diffuse → Shader to RGB → Color Ramp(값 램프 Constant 권장은 캐릭터편) | 전 편 |
| 명암 | AO ✔ + **Math Power** 로 세기, 방향성 **Gradient**(라이트 오브젝트 매핑) | 나무 |
| 색 선택 | "애니 색을 보려면 애니 레퍼런스(토토로 스틸 등)를 보고 램프를 고른다" | 나무 |
| 구름 | **미확인(자막 없음)**. 저자는 구름에도 "산=Emitter + 알파 카드" 를 사용, 원경은 Lightning Boy Studio 방식 권장 | 나무 글 |
| 하늘 그라데이션 | 이 채널엔 수치 없음 → `blender-ghibli-npr` §1(하늘색→연노랑) | — |

## 5. 캐릭터 셀 셰이더 + 외곽선 (확인 수치)
- 색: 텍스처 → Hue/Saturation/Brightness 보정. 값: **Diffuse → Shader to RGB → Color Ramp(Constant, 날카로운 그림자) → Mix Color 로 텍스처와 혼합**(그림자 색·불투명도 조절).
- 외곽선: **Solidify**(두께 **음수**, **Flip Normals ✔**), 검정 재질 + **Backface Culling ON**, Solidify **Material Offset = 1**(2번째 재질이 외곽선). 얇게: 재질을 알파 블렌드로 + 알파 조절.
- **Blender 4.2 이후**: 영상은 "render method 를 **Blended** 로"(캐릭터편). 나무편의 **Blend Mode = Alpha Clip** 은 4.2+ 에서 **Render Method = Dithered**(+ 하단 옵션)로 대체. 아래 §6.
- 캐릭터 입수: XNALara/XPS(DeviantArt) → XNALara Mesh 애드온(학습용만, 상업 금지 경고) → Alt+P Clear Parent → FBX → **Mixamo**(턱·손목·팔꿈치·무릎·사타구니 마커) 또는 **AccuRig→ActorCore**(Ctrl+L Copy Animation Data). **저작권 때문에 우리는 사용하지 않는다**(자체 에셋/Tripo 변환만 검토).
- 군중: 걷는 캐릭터를 **곡선 위에 흩뿌리는 GN**(이미 애니메이션 포함, 출처 Cartesian Caramel 영상).

## 6. Blender 4.2+ 호환 변환표
(채널 영상은 구버전 UI 기준이므로 아래는 변환 가이드 — **채널이 말한 것은 "Blended" 한 줄뿐**, 나머지는 Blender 공식 4.2 변경에 근거한 우리 쪽 매핑. 실제 속성명은 `bpy` 로 1회 확인 후 사용.)

| 채널 영상(구) | Blender 4.2+ (EEVEE Next) | 비고 |
|---|---|---|
| Material **Blend Mode = Alpha Clip** | **Render Method = Dithered** + Alpha 임계는 Math(Greater Than)/Mix Shader 로 노드에서 처리 | 잎 카드. `blend_method` 속성 폐기→`surface_render_method` |
| **Shadow Mode = Alpha Clip** | 별도 설정 없음(Dithered 면 그림자도 디더). 그림자만 끄려면 **Light Path > Is Shadow Ray** 로 분기 | 잔디 "그림자 캐스트 끔"의 대체 |
| Blend Mode = **Alpha Blend**(외곽선 연하게) | **Render Method = Blended** | 영상이 직접 언급 |
| **Backface Culling** | 유지(재질 설정). 4.2 에선 Camera/Shadow/Light-probe 별도 | 외곽선 Solidify 필수 |
| **Auto Smooth**(Data > Normals) | **4.1+ 삭제**(항상 Custom Normal 사용 가능; 필요하면 *Smooth by Angle* 모디파이어) | Data Transfer Custom Normal 은 그대로 동작 |
| Particle System(Hair→Object) | 유지(파티클 시스템은 존치)이나 **Scatter on Surface(5.x)·GN 대체 권장** | 구버전 덤불은 파티클 |
| Ambient Occlusion(Render 속성) | EEVEE Next: **AO 노드 + Horizon Scan / Fast GI** 로 변경 | Render>AO 체크박스 없음 → 노드 값 보정 필요 |
| Shader to RGB | EEVEE Next 에서도 지원(Cycles 불가) | 그대로 |
| Soft shadow 등 Eevee Legacy 옵션 | 라이트별 Shadow 설정/Virtual Shadow Maps | 수치 재조정 |

## 7. 중복 방지·상호 참조
- **`blender-chanok-recipes`**: 쿠션·베벨 등 **오브젝트 모델링 레시피** → 이 스킬과 겹치지 않음. 본 스킬은 **식생·NPR 셰이더 전용**.
- **`blender-wisefrog-recipes`**(`docs/reports/wisefrog_blender_recipes_20261223.md`): 천·Shrinkwrap·Lattice 모델링 팁. 본 스킬의 라티스는 **마스크 좌표 정렬용**이라 용도가 다르다(두 문서 교차 참조만).
- **`blender-ghibli-npr`**(`docs/skills/blender-ghibli-npr/SKILL.md`): 툰셀·외곽선·조명·하늘 **룩 규칙**. 하늘·햇빛 수치는 그쪽이 우선, 식생 만들기는 이 스킬이 우선.
- 외곽선 두께(−0.015)·톤 3단·`punch_holes` 16% 는 우리 쪽 값이며 **채널 값이 아니다**.

## 8. 미확인·후속 과제
1. 구름 튜토리얼(`Rtn0UxiZNNI`)·Anime Shader Practice: 자막 없음 → Whisper 로컬 전사가 필요하면 후속(GPU 유휴 확인 후).
2. 바람 GN 노드 수치(노이즈 스케일·속도): 프로젝트 파일(설명란, Gumroad/Patreon)에만 있음 → **유료 파일 구매 금지**라 미확인.
3. 하늘 그라데이션·구름 노드 수치: 채널 근거 없음.
4. 4.2+ 변환표 중 "채널이 직접 말하지 않은" 행은 렌더 전 `bpy` 로 속성명 1회 확인.

Sources: Substack `anime-grass-tutorial-blender`, `tutorial-blender-anime-foliage-pipeline`, 채널 영상 `3F5qaLC8TRY`·`52sTppv7Y-E`·`cDWnrVxoWhU`·`H9bllVqVaaE`·`zw-46PxRdVk`·`M4kMri55rdE`(영어 자동자막).
