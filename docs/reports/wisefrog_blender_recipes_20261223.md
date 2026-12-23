# WiseFrog (@WiseFrog-x7l) 블렌더 레시피 분석 (2026-12-24 작성)

## 수집 결과 (정직 보고)
- 채널: `https://www.youtube.com/channel/UCw0oJ0ooX-r-nafpDhQAh6w` (`@WiseFrog-x7l`). yt-dlp 메타·자동자막만 사용, 영상 파일 다운로드 없음, Blender·GPU 미사용.
- 스캔: `/shorts` 95편 + `/videos` 1편 = **96편**. 자동자막(영어) 확보 **86편**, 자막 없음 10편(제목만 확인, 수치 미확인 — 아래 §9).
- 차녹(`chanok_blender_recipes_20261223.md`)과 달리 **음성 해설이 있어 수치가 자막에 남는다.** 아래 수치는 모두 자막 원문 기준(자막 인식 오류가 의심되는 곳은 `?` 표시). 자막에 없는 값은 추측하지 않았다.
- 원본 URL: `https://www.youtube.com/shorts/<ID>` (롱폼 `watch?v=<ID>`).
- 한계: 자막은 음성만이라 화면에서만 보이는 슬라이더 값은 빠져 있을 수 있다. 렌더 전 1컷 시험 필수.

## 1. 천 (Cloth) — 최우선
| 레시피 | 정확한 순서·수치 | 쓰임새 | 원본 |
|---|---|---|---|
| **식탁보 ①** (핵심) | 테이블 `Physics > Collision` → 천 Edit Mode `A`, 우클릭 `Subdivide` 몇 번 → `Physics > Cloth`, **Quality Steps ↑**(수치 미언급) → `Collisions > Self Collision` ON, **Distance 아주 낮게** → Bake → Play | 주방·거실 식탁 | LWt88zvLx74 |
| **식탁보 ②** (마무리 포함) | Plane → Edit Mode Subdivide 몇 번 → Cloth → Self Collision ON → 테이블 Collision → Play → 마음에 들면 Pause 후 **Cloth modifier Apply** → 뒤에 **Subdivision + Solidify** 추가 | 식탁보 최종 형태 고정 | S-bWPsNMWt4 |
| **침대 담요** | Plane 스케일 → Subdivide 몇 번 → 침대 Collision → Cloth, **Quality Steps = 10** → **Shrinking Factor = 0.2**(Shape) → Self Collision ON → Play → Pause → Apply | 침실 침구 | zWNZ9MN2tGQ |
| **베개/쿠션** (압력식) | 대상 Collision → Cube를 X로 납작하게 스케일 → Loop Cut + Subdivide → Cloth, **Vertex Mass 낮게**, Pressure **= 8** → Bake → Subdivide(Subsurf) + Shade Smooth | 침실 베개·쿠션 | zvdQnlN5H5s |
| **티셔츠/의류** | Cube 스케일(Apply) → 가로·세로 Loop Cut 각 3 → 윗면 `Alt+E` Extrude Along Normals → 윗·아랫면 삭제, `K` 나이프로 목 구멍 → 행어(Cube→`M` Merge at Center + Mirror + Skin, `Ctrl+A` 스케일 축소)에 Collision → 셔츠 `Ctrl+2` → Cloth **Quality Steps = 10**, Self Collision ON + **Distance 낮게**, **Shrinking Factor = 0.2** → Play | 침실·욕실 수건·가운 | pReTTH-ZMmE |
| **깃발·커튼 흔들림** | Subdivide 몇 번 → 고정할 버텍스를 **Vertex Group**에 할당 → Cloth **Preset = Cotton**, Shape > **Pin Group = 그 그룹** → Force Field **Wind: Strength = 1000, Noise = 0.5** → Bake | 커튼 상단 고정(레일), 창가 바람 | uwhuWh-Sjhw |
| **녹는 치즈(얇은 천 응용)** | Plane Subdivide → **Solidify**(두께 조절) → Cloth → 아래 물체 Collision → Bake | 주방 음식(패티 위 치즈) | 00mwi7Mp_jk, bl3u-b6t7PA |
| 농구 그물 늘리기 | Lattice(UV·W = 7) + Vertex Group → Lattice modifier(Vertex Group 지정) | 소품 변형 | ze4-mnKde80 |
| 자막 없음(제목만) | "I Didn't Know Cloth Physics Could Do This", "Why Your Physics Simulations Look Fake" | 수치 미확인 | CCuwLeZIuvA, _pCADBTaJrM |

**공통 패턴**: 대상 `Collision` → 천 메시 **Subdivide로 면 확보** → `Cloth`(Quality Steps 10) → **Self Collision ON + 낮은 Distance** → Bake/Play → 만족하면 Pause → **Apply** → Subsurf(+Solidify).

## 2. 액체·시뮬 (Quick Liquid / Rigid Body / Dynamic Paint)
| 레시피 | 수치·순서 | 쓰임새 | 원본 |
|---|---|---|---|
| 케첩·글레이즈 흘러내림 | 작은 Sphere를 시작점 키프레임(`I`) → 끝점 키프레임 → `F3 > Quick Liquid` → 도메인 큐브를 대상 크기에 맞춤 → Physics **Resolution = 64**, **Cache Type = All** → Sphere **Flow Behavior = Inflow** → 대상 **Effector(Collision)** → Bake | 주방 소스·케이크 | x-RfewFysxM, 1sutM_o7ydU, KuaOtIeJT-o |
| 감자튀김 채우기 | 상자 Rigid Body **Passive, Margin 1 mm** → 튀김 1개 **Capsule, Margin 1 mm** → 전부 선택 `F3 > Copy from Active` → Play | 주방 소품 쌓기 | W5-FxP0x5bs |
| 물 파문 | Plane Subdivide → **Dynamic Paint = Canvas, Surface Type = Waves** → Sphere **Dynamic Paint = Brush** → Play | 욕실·주방 물 | uoO0lBTBFdc |
| 털/퍼 | Sphere Smooth → Particles **Hair** → Advanced + Hair Dynamics, **Quality Steps = 10**, Structure **Stiffness = 2**, Brownian 약간 ↑, Children **Interpolate** → Bake | 러그·털 소품 | GCPkSEbVnEQ |
| 바다 | Plane + **Ocean modifier**, Scale ≈ **1.5**, Choppiness 약간 ↑, **Foam ON**, 머티리얼(진한 파랑, Roughness ↓, Transmission ↑, Attribute `foam` → ColorRamp → Emission) | 배경 | DOpGMlNGRa0 |

## 3. 모디파이어·오브젝트 배치 (가구·소품 직접 해당)
| 레시피 | 수치·순서 | 쓰임새 | 원본 |
|---|---|---|---|
| **책장 책 채우기** | 책 1권 Array X offset → 같은 모디파이어 복제해 **Z**(2D 격자) → 둘 다 Apply → Edit `A`, `P > By Loose Parts` → Origin to Geometry → `F3 > Randomize Transform`(Y 회전·Y 위치만) | 거실 책장 | UityX4JiD1o |
| **벽돌/타일 벽** | Array 수평 + 복제 Array **Z** → Edit `A` → Mesh > Transform > **Randomize**(양 최소) → **Bevel**로 줄눈 → 한 줄 걸러 오프셋 | 욕실 타일·벽 | OgDyNV38IZo |
| 레일/울타리/커브 따라 배열 | Array(Relative Offset) + **Curve modifier** → Path 점 이동 → Array Count 증가 | 난간·침목 | -53XHzuUinA, afUeiN_nNY0 |
| 울타리 | Cube 양면 삭제 → X 스케일·45° 회전·복제 → **Bridge Edge Loops(Cuts 3)** → Array **Merge ON**(안 붙으면 Distance ↑) → +Array +Subsurf | 베란다 난간 | hLG56lyHw9Q |
| 난간 | `E` 위로 → 면 분리(`P > Selection`) → **Skin modifier**(두께는 `Ctrl+A`) | 베란다·계단 난간 | BkQYLxt6j80 |
| 계단 | Cube → 모서리 `Ctrl+B` → Segments = **계단 수** → Profile **Custom > Steps** | 복도 | IivgxLnSEVA |
| 파이프 | Cube → `M` Merge at Center → 버텍스 Extrude → `Ctrl+Shift+B` 코너 → Convert > **Curve** → Geometry > Bevel > **Depth** ↑ → Shade Smooth | 욕실 배관 | CkS5z96N3cc |
| 병·와인잔류 | Cube → `M` Merge → 레퍼런스 윤곽 따라 Extrude → **Spin 360°** → `Ctrl+2` | 주방 병·컵(체스 폰도 동일) | XplZvYsRNSU, bCmViJtVejo |
| 머그잔 | Cylinder(`G Z 1`, Origin to 3D Cursor) → 윗면 Inset 후 삭제 → **Grid Fill** → Extrude 안쪽 → Loop Cut + Bevel → 손잡이 `E` + **Bridge(Cuts↑)** → `Ctrl+3` + 모서리 지지 Loop | 주방 머그 | ffDbEUVhoMU (조회 33.6만) |
| 주사위 | Cube Loop Cut **4**/면 → 면 선택 → Inset 2회 → **Poke Faces**(Offset ↓) | 소품 | BL-B2ghNnnw |
| 언덕/지형 | Plane Subdivide **Cuts = 30** → Displace(Texture **Clouds, Size ≈ 1.3**) → `Ctrl+2` → Shade Auto Smooth | 외경·화분 흙 | ZFj_f6-E5S4 |
| 스타일 바위 | UV Sphere Smooth → Subsurf 2개(**4**, **1**) → Displace **Strength 0.05**, Texture **Voronoi F1F2**, ColorRamp | 정원 | t8cuByoXcfU |
| 휘핑크림 | Extra Objects 애드온 > Curve > Spiral(**Archimedean**) → Vertices **10** → 별 모양 스케일 → Geometry > Bevel | 주방 베이커리 | g22SC1uihlc |
| 다이아몬드 패턴 | `Alt+Z` X-ray → 면 Poke → `Alt+J` Tris to Quads → `I` Inset(개별) → `Alt+S` Shrink/Fatten | 캔·쿠션 퀼팅 무늬 | b56rxNwnv6A |
| 원형 구멍 | Bevel(`Ctrl+B`,`V`) **Segments 5, Shape 0.1** 또는 **LoopTools Circle**(Booleans 금지) | 싱크대·욕실 구멍 | Dz7k70FLJGQ, eWJ7NST4Xf8, TGL3ID_c-d8 |
| 통나무 쌓기 | Edit > `N` > **Correct Face Attributes** | 소품 | a-OlMPAB0Lw |

## 4. 래핑·변형 (이미지/로고/패턴을 곡면에 붙이기)
| 레시피 | 수치·순서 | 쓰임새 | 원본 |
|---|---|---|---|
| **Shrinkwrap 부착** | 이미지 plane Subdivide 몇 번 → **Shrinkwrap**(Snap Mode **Above Surface**), Target = 대상, **Offset** 조절 | 캔 라벨, 벽 액자·포스터 곡면, 로고 | i3nwqPNsprA, NomhbuiO1lM, gADhWdxOslg, CdHfvsvwYXk |
| **Lattice 덮기** | Lattice **W = 1, UV = 30~35**를 대상 아래 → 대상 Subdivide(Simple) → Lattice modifier → 부모(`Ctrl+P` Lattice Deform) → Lattice에 Shrinkwrap(Target=올릴 물체), Snap Target Face + Align Rotation | 물체를 다른 물체 표면에 눕히기(이불 대신 빠른 안착) | 59lczw7BCaw, QgWqbrFipAM |
| Lattice 변형 | Lattice **UV = 4, W = 6** → 안쪽 버텍스 스케일 2회 → 부모 | 소품 부풀리기 | tqOa0MNeCO4 |
| 스냅 정렬 | 바닥 면 → `Shift+S` Cursor to Selected → Set Origin to 3D Cursor → 자석 **Face Project + Align Rotation to Target** | 가구 벽면 맞춤 | JlrT5gxqybs |
| 구멍에 맞춰 넣기 | Origin to Center of Mass → 구멍 면 Cursor to Selected → Selection to Cursor | 싱크볼·세면대 | qdLziqnOsLk |

## 5. 편집 단축키·토폴로지
| 팁 | 키/수치 |
|---|---|
| Bevel 컨트롤 | `Ctrl+B`, 휠=Segments, `V`=버텍스, `C`=Clamp Overlap, `P`/`B`=Profile |
| 베벨 겹침 | 적용 후 Miter Outer = **Arc** (zxz7aQIZcTc) |
| Loop Cut 모양 복사 | `Ctrl+R` → 우클릭 전 `E`/`F` (I5kYzo_i6T8) |
| 서브디비전 | `Ctrl+1/2/3` (F3pjg_FPuiE) |
| 크리스 | `Shift+E` (2U2imkJbNts) |
| 평탄화 | `S` `Z` `0` (zfYYnF5fhmk) |
| 조인/잇기 | `J`(F 아님), `Alt+J` Tris→Quads, `Ctrl+J`+Bridge Edge Loops (BEeqbqt_fnk, r2cDIvbZRsg, 7dZ6XzzTy_k) |
| 선택 | `L` Linked, `Ctrl+Num+/-` 확장, 분리 `P > Loose Parts` (d8xrhJFcFnc, ooKX256_RzY) |
| Extrude | `Alt+E > Manifold`로 불필요 루프 제거 (d9B5lWY5ggQ), `Ctrl+RMB` 커서까지 |
| 엉망 메시 | LoopTools **Curve**, Sculpt Smooth(Surface, Topology) , Dyntopo → **QuadriFlow** (6guaScHhJXs, hmFSDKhc1fk, lfFLeWdSgs0) |
| 사각형 방향 | Poke Faces → Tris to Quads (q2OA1uKt3kc) |
| Grid Fill | 빈 면 채우기 (PvkJaSiBnPc) |

## 6. 재질·조명·카메라 (장면 세팅)
| 레시피 | 수치·순서 | 원본 |
|---|---|---|
| 텍스처 일괄 | **Node Wrangler**: Principled 선택 → `Ctrl+Shift+T` → 맵 전부 선택 | AI1-KweoRFo |
| 머티리얼 복사 | 대상들 선택 → 원본 마지막 → `Ctrl+L > Link Materials` | v7b51utMfWs |
| 랜덤 회전/위치 | Object > Transform > **Randomize Transform**(Z 회전 범위) | wS5oBi233EI |
| 라이트 조준 | Track To 제약(Target=대상, 정밀하면 **Empty**) / 라이트 전체 선택 후 `Shift+T` | EGWZ3IHJrpA, MjzWU3DH67M, 6X8pLdovCy8 |
| 카메라 | Track To / `0` 후 `Shift+~` 플라이, `Num .` 포커스, `Shift+C` | B3JlWVabsRw, hWSUFwJ2-as, SuH69jfrX3c |
| 뷰포트 | Viewport Shading > Random + **Cavity** | Jfj-mK7lJr0 |
| 시작 파일 | 큐브 삭제 후 File > Defaults > Save Startup File | VPxk_GYvTJU |
| 리깅 | Rigify > Human Meta-Rig → Generate → Automatic Weights | ufQjlveMuEw |

## 7. 기존 `blender-chanok-recipes` 와의 관계
- **쿠션**: 차녹 = Subdivide 20 / Pressure 3 / Gravity 0 (큐브 기반), WiseFrog = 납작 Cube + Pressure **8**·Vertex Mass 낮게(베개). 둘 다 압력식. 베개·쿠션 둘 다 만들 때 둘을 비교해 1컷 시험.
- **담요/천**: 차녹 값은 표준 권장값(미확인)이었으나 WiseFrog에서 **Quality Steps 10 / Shrinking 0.2 / Self-Collision ON + 낮은 Distance** 가 확인됨 → 차녹 스킬의 담요 값(`quality=8`)보다 우선.
- 상호 참조는 `.claude/skills/blender-wisefrog-recipes/SKILL.md` 상단과 `blender-chanok-recipes` 끝에 표시.

## 8. 핵심 TOP 10
1. 식탁보: Collision → Subdivide → Cloth(Quality ↑) → Self-Collision(Distance 낮게) → Bake → Apply → Subsurf+Solidify
2. 침대 담요: Quality Steps 10, Shrinking 0.2, Self-Collision
3. 베개: Cube 납작 + Pressure 8
4. 티셔츠/가운: Quality 10, Shrinking 0.2, 행어 Collision
5. 커튼/깃발: Cotton + Pin Group + Wind(Strength 1000, Noise 0.5)
6. 책장 책 채우기: Array X·Z → Loose Parts → Randomize Transform
7. 타일·벽돌 벽: Array 2축 + Randomize + Bevel 줄눈
8. Shrinkwrap(Above Surface + Offset): 곡면에 라벨·액자 부착
9. 병·컵: Merge→윤곽 Extrude→Spin 360° (머그 = Cylinder + Grid Fill + Bridge)
10. 구멍: Booleans 대신 LoopTools Circle / Bevel(Segments 5, Shape 0.1)

## 9. 자막 없음 10편 (수치 미확인)
_pCADBTaJrM(시뮬이 가짜로 보이는 이유), oHxM9zXBM1o(파이프), CCuwLeZIuvA(천 물리), omEUeVHM6JM(기어), tm7HbgEqPKI(풀), V5-pTziHqBI(케이블), VKLNPI_LpQg(베벨 겹침 1키), _9VEGop85Jc(텍스처 Extrude), 2PZ6l_0MUcY(이상 지오메트리), kfmpXX-onGw(20초 모델링). 영상 프레임 판독으로 후속 확인.
