# 작업 #432 — 도로·차량(택시·버스·승용차) CC0 3D 모델 + 도로·차선·도색 PBR 2K-JPG 집 PC 설치 보고서

작성: three3d_vehicle_fetch.py (자동 생성, 2026-12-18T18:24:31+09:00 KST) · 리포 `jooyoul77/short-maker` · 집 PC(Windows)

**결과: 성공** — 모델 팩 3개(모델 157종) + ambientCG PBR 텍스처 2K-JPG 15종, 파일 962개, 318016144 bytes(318.0 MB) 검증 통과. 소요 75.7초.

## 1. 실행 정보

| 항목 | 값 |
|---|---|
| root | `D:\tools\3d-studio` |
| 시작 HEAD | `346808c` |
| 시작/끝 | 2026-12-18T18:23:15+09:00 / 2026-12-18T18:24:31+09:00 |
| 소요 | 75.7 초 |
| Python | 3.12.10 (win32) |
| Pillow 검증 | 사용 |
| 디스크 여유(시작 시) | 286.7 GB |
| 사용자 지정 | 없음(모델 팩 3 + 텍스처 15종 전체) |

## 2. CC0 3D 모델 팩 (차량·도로)

| # | 팩 | 분류 | 출처 | 경로 | 모델(기본 포맷) | 파일 | bytes | 검증 |
|---|---|---|---|---|---|---|---|---|
| 1 | kenney_car-kit | vehicles | Kenney | `models/vehicles/kenney_car-kit` | 50종 (glb) | 259 | 14483795 | OK |
| 2 | quaternius_public-transport | vehicles | Quaternius (OpenGameArt) | `models/vehicles/quaternius_public-transport` | 12종 (fbx) | 49 | 7195918 | OK |
| 3 | kenney_city-kit-roads | roads | Kenney | `models/roads/kenney_city-kit-roads` | 95종 (glb) | 487 | 7014570 | OK |

### 상세

- **kenney_car-kit** (`models/vehicles/kenney_car-kit`) — 승용차·택시·SUV·밴·트럭·구급차·소방차·경찰차·카트·휠 파츠
  - source: https://kenney.nl/assets/car-kit · license: CC0 1.0 Universal · author: Kenney (www.kenney.nl)
  - 파일 구성: glb 50 / fbx 50 / obj 50 / blend 0 / 기타(png·mtl·txt…) 109, 총 259파일 14483795 bytes
  - zip: `_raw/kenney_car-kit/kenney_car-kit.zip` (4814237 bytes, sha256 `fac7dacac5c7874348cf19729af3ef205f3d366493edaf0a827d93f4fdf3d0c4`, status=downloaded, extracted=259, skipped=0)
  - checks: zip_testzip=True, required_members=True, license_cc0=True
  - 핵심 모델 확인: taxi, sedan, suv, van, truck, hatchback-sports
  - 모델 목록(50): ambulance, box, cone, cone-flat, debris-bolt, debris-bumper, debris-door, debris-door-window, debris-drivetrain, debris-drivetrain-axle, debris-nut, debris-plate-a, debris-plate-b, debris-plate-small-a, debris-plate-small-b, debris-spoiler-a, debris-spoiler-b, debris-tire, delivery, delivery-flat, firetruck, garbage-truck, hatchback-sports, kart-oobi, kart-oodi, kart-ooli, kart-oopi, kart-oozi, police, race, race-future, sedan, sedan-sports, suv, suv-luxury, taxi, tractor, tractor-police, tractor-shovel, truck, truck-flat, van, wheel-dark, wheel-default, wheel-racing, wheel-tractor-back, wheel-tractor-dark-back, wheel-tractor-dark-front, wheel-tractor-front, wheel-truck
- **quaternius_public-transport** (`models/vehicles/quaternius_public-transport`) — 버스·스쿨버스·택시·구급차·기차·신호등·교통표지·라바콘·자전거
  - source: https://opengameart.org/content/lowpoly-public-transport · license: CC0 1.0 Universal · author: Quaternius
  - 파일 구성: glb 0 / fbx 12 / obj 12 / blend 12 / 기타(png·mtl·txt…) 13, 총 49파일 7195918 bytes
  - zip: `_raw/quaternius_public-transport/quaternius_public-transport.zip` (1411819 bytes, sha256 `09155a7491c54e1a3db13bcc4b65d4cfb97839472858604c4a4910c65b294339`, status=downloaded, extracted=49, skipped=0)
  - checks: zip_testzip=True, required_members=True, license_cc0=True
  - 핵심 모델 확인: Bus, SchoolBus, Taxi, Ambulance, TrafficLight
  - 모델 목록(12): Ambulance, Bicycle, Bus, SchoolBus, SquareFrameBicycle, Taxi, TrafficCone, TrafficLight, TrafficSign1, TrafficSign2, TrafficSign3, Train
- **kenney_city-kit-roads** (`models/roads/kenney_city-kit-roads`) — 도로 타일(직선·커브·교차로·회전교차로·교량·횡단보도) + 신호등·표지·전신주·건설바리케이드
  - source: https://kenney.nl/assets/city-kit-roads · license: CC0 1.0 Universal · author: Kenney (www.kenney.nl)
  - 파일 구성: glb 95 / fbx 95 / obj 95 / blend 0 / 기타(png·mtl·txt…) 202, 총 487파일 7014570 bytes
  - zip: `_raw/kenney_city-kit-roads/kenney_city-kit-roads.zip` (2852289 bytes, sha256 `374a4552115cbd11b4ec5c930ee31a533562dc78a09af249a655d03f7ea3b959`, status=downloaded, extracted=487, skipped=0)
  - checks: zip_testzip=True, required_members=True, license_cc0=True
  - 핵심 모델 확인: road-straight, road-bend, road-crossroad, road-intersection, road-roundabout, traffic-light
  - 모델 목록(95): bridge-pillar, bridge-pillar-wide, construction-barrier, construction-cone, construction-fence, construction-light, dumpster, electricity-pole, electricity-pole-single, electricity-pole-wide, electricity-side, electricity-side-single, electricity-side-wide, electricity-wires, electricity-wires-wide, light-curved, light-curved-cross, light-curved-double, light-square, light-square-cross, light-square-double, road-bend, road-bend-barrier, road-bend-sidewalk, road-bend-square, road-bend-square-barrier, road-bridge, road-crossing, road-crossroad, road-crossroad-barrier, road-crossroad-line, road-crossroad-path, road-curve, road-curve-barrier, road-curve-intersection, road-curve-intersection-barrier, road-curve-pavement, road-driveway-double, road-driveway-double-barrier, road-driveway-single, road-driveway-single-barrier, road-end, road-end-barrier, road-end-round, road-end-round-barrier, road-intersection, road-intersection-barrier, road-intersection-line, road-intersection-path, road-roundabout, road-roundabout-barrier, road-side, road-side-barrier, road-side-entry, road-side-entry-barrier, road-side-exit, road-side-exit-barrier, road-sign-empty, road-sign-empty-hanging, road-sign-object-stop, road-sign-object-street, road-sign-object-warning, road-sign-stop, road-sign-street, road-sign-warning, road-slant, road-slant-barrier, road-slant-curve, road-slant-curve-barrier, road-slant-flat, road-slant-flat-curve, road-slant-flat-high, road-slant-high, road-slant-high-barrier, road-split, road-split-barrier, road-square, road-square-barrier, road-straight, road-straight-barrier, road-straight-barrier-end, road-straight-barrier-half, road-straight-half, sign-highway, sign-highway-detailed, sign-highway-wide, tile-high, tile-low, tile-slant, tile-slantHigh, traffic-light, traffic-light-hanging, traffic-light-object-hanging, traffic-light-object-horizontal, traffic-light-object-vertical

## 3. ambientCG 도로·차선·도색·고무 PBR 텍스처 2K-JPG

| # | 자산ID | 그룹 | 용도 | API 맵 | opacity | 파일 | bytes | 해상도 | 검증 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Road007 | road | 아스팔트 + 흰 중앙 점선 차선 내장 · 최다 다운로드 513,266 | color, displacement, normal, roughness | no | 10 | 26832664 | 2048x2048 | OK |
| 2 | Road011A | road | 아스팔트 + 노란 중앙 점선 + 양쪽 가장자리 노란 실선 (도로 한 판) | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 32590441 | 2048x2048 | OK |
| 3 | Road012A | road | 차선 없는 짙은 회색 깨끗한 아스팔트 (도로 바탕) · 다운로드 44,224 | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 33772922 | 2048x2048 | OK |
| 4 | Asphalt033 | road | 숯색(dark charcoal) 거친 입자 아스팔트 바탕 · 다운로드 67,180 | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 35884100 | 2048x2048 | OK |
| 5 | RoadLines023B | road_lines | 흰 중앙 점선 + 양쪽 흰 가장자리 실선 (고속도로 2차선) · opacity | color, displacement, normal, roughness, opacity, ambient-occlusion | yes | 12 | 6183538 | 2048x2048 | OK |
| 6 | RoadLines026A | road_lines | 노란 중앙 점선 + 양쪽 노란 사선(중앙분리) 표시 · opacity | color, displacement, normal, roughness, opacity, ambient-occlusion | yes | 12 | 7640356 | 2048x2048 | OK |
| 7 | RoadLines020B | road_lines | 노란 횡단보도(지브라) 줄무늬 · opacity | color, displacement, normal, roughness, opacity, ambient-occlusion | yes | 12 | 17117630 | 2048x2048 | OK |
| 8 | RoadLines016 | road_lines | 버스 아이콘 노면 표시 (버스전용차로) · opacity | color, displacement, normal, roughness, opacity | yes | 11 | 12361819 | 2048x2048 | OK |
| 9 | RoadLines031A | road_lines | 노란 직진+좌회전 화살표 · opacity | color, displacement, normal, roughness, opacity, ambient-occlusion | yes | 12 | 6774491 | 2048x2048 | OK |
| 10 | RoadLines013 | road_lines | 흰 직진 화살표 · opacity | color, displacement, normal, roughness, opacity | yes | 11 | 3980063 | 2048x2048 | OK |
| 11 | Paint004 | car_paint | 흰색 광택 도장 (reflective·shiny) · 다운로드 76,690 | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 18776130 | 2048x2048 | OK |
| 12 | Paint005 | car_paint | 검정 광택 도장 (reflective·shiny) | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 18051938 | 2048x2048 | OK |
| 13 | Paint002 | car_paint | 파랑(시안) 광택 도장 (reflective·shiny) | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 20890604 | 2048x2048 | OK |
| 14 | Paint006 | car_paint | 노랑 광택 도장 — 택시 도색 (reflective·shiny) | color, displacement, normal, roughness, ambient-occlusion | no | 11 | 17980897 | 2048x2048 | OK |
| 15 | Rubber004 | rubber | 검정 고무 (타이어·범퍼 고무) · 다운로드 172,967 | color, displacement, normal, roughness | no | 10 | 30484268 | 2048x2048 | OK |

### 상세

- **Road007** (`materials/road/acg_Road007_2K-JPG`) — maps: Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Road007 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Road007_2K-JPG/Road007_2K-JPG.zip` (26834590 bytes, sha256 `3209b2d02601be1e512f4d7ff3f338215967332e21309fd9e16a3542970ae0e4`)
  - api maps: color, displacement, normal, roughness / missing maps: none
- **Road011A** (`materials/road/acg_Road011A_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Road011A · license: CC0 1.0 Universal · raw zip: `_raw/acg_Road011A_2K-JPG/Road011A_2K-JPG.zip` (32592653 bytes, sha256 `6dc7d4a9df2e7a8b2f0b8468864834c5d7e5c24e3f99b0a1997dd24abfaa7823`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **Road012A** (`materials/road/acg_Road012A_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Road012A · license: CC0 1.0 Universal · raw zip: `_raw/acg_Road012A_2K-JPG/Road012A_2K-JPG.zip` (33774986 bytes, sha256 `705f28ccad93d963c8ab4fdc7e661ac91b0a728ca27192fc44de9f22801a3e1e`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **Asphalt033** (`materials/road/acg_Asphalt033_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Asphalt033 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Asphalt033_2K-JPG/Asphalt033_2K-JPG.zip` (35886238 bytes, sha256 `ad7193b7635b1c7e20c1b70e3d55d0cf68166dd98c7b4c43850d13ffa1ac1b42`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **RoadLines023B** (`materials/road_lines/acg_RoadLines023B_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Opacity, Roughness; opacity: yes; color 2048x2048
  - source: https://ambientcg.com/a/RoadLines023B · license: CC0 1.0 Universal · raw zip: `_raw/acg_RoadLines023B_2K-JPG/RoadLines023B_2K-JPG.zip` (6186162 bytes, sha256 `eaeb7b5226e1b33684e9c9747c87d7e271e714ff5f43978c22f16fdd0cc12c6e`)
  - api maps: color, displacement, normal, roughness, opacity, ambient-occlusion / missing maps: none
- **RoadLines026A** (`materials/road_lines/acg_RoadLines026A_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Opacity, Roughness; opacity: yes; color 2048x2048
  - source: https://ambientcg.com/a/RoadLines026A · license: CC0 1.0 Universal · raw zip: `_raw/acg_RoadLines026A_2K-JPG/RoadLines026A_2K-JPG.zip` (7642734 bytes, sha256 `1b21994042bd3325deeb7b56682aa7b3bd90b72908453f0fbd955db7a518482c`)
  - api maps: color, displacement, normal, roughness, opacity, ambient-occlusion / missing maps: none
- **RoadLines020B** (`materials/road_lines/acg_RoadLines020B_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Opacity, Roughness; opacity: yes; color 2048x2048
  - source: https://ambientcg.com/a/RoadLines020B · license: CC0 1.0 Universal · raw zip: `_raw/acg_RoadLines020B_2K-JPG/RoadLines020B_2K-JPG.zip` (17119952 bytes, sha256 `9279ac6290124fb93bfe11adbea87991656ca8c1b2e5cb0ef45a94355746e19e`)
  - api maps: color, displacement, normal, roughness, opacity, ambient-occlusion / missing maps: none
- **RoadLines016** (`materials/road_lines/acg_RoadLines016_2K-JPG`) — maps: Displacement, NormalDX, NormalGL, Opacity, Roughness; opacity: yes; color 2048x2048
  - source: https://ambientcg.com/a/RoadLines016 · license: CC0 1.0 Universal · raw zip: `_raw/acg_RoadLines016_2K-JPG/RoadLines016_2K-JPG.zip` (12364139 bytes, sha256 `04185ef47177670ffb95a75f73ba5251a2e454ca53c59dee857203da8de12012`)
  - api maps: color, displacement, normal, roughness, opacity / missing maps: none
- **RoadLines031A** (`materials/road_lines/acg_RoadLines031A_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Opacity, Roughness; opacity: yes; color 2048x2048
  - source: https://ambientcg.com/a/RoadLines031A · license: CC0 1.0 Universal · raw zip: `_raw/acg_RoadLines031A_2K-JPG/RoadLines031A_2K-JPG.zip` (6776853 bytes, sha256 `1082a6ba991c3739e005c17e762f75696afd8fa9ff5905644dc7e7837cadb300`)
  - api maps: color, displacement, normal, roughness, opacity, ambient-occlusion / missing maps: none
- **RoadLines013** (`materials/road_lines/acg_RoadLines013_2K-JPG`) — maps: Displacement, NormalDX, NormalGL, Opacity, Roughness; opacity: yes; color 2048x2048
  - source: https://ambientcg.com/a/RoadLines013 · license: CC0 1.0 Universal · raw zip: `_raw/acg_RoadLines013_2K-JPG/RoadLines013_2K-JPG.zip` (3982237 bytes, sha256 `c2c2d453ad54714ae28b2b6b7d18500a45fbe38531b68a952d1aa68c83901f0d`)
  - api maps: color, displacement, normal, roughness, opacity / missing maps: none
- **Paint004** (`materials/car_paint/acg_Paint004_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Paint004 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Paint004_2K-JPG/Paint004_2K-JPG.zip` (18778246 bytes, sha256 `939e16b5a1ac58ea869691b3d6fc8ecf8ef92c36ab8349af5a9afbf09e00c6f8`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **Paint005** (`materials/car_paint/acg_Paint005_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Paint005 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Paint005_2K-JPG/Paint005_2K-JPG.zip` (18054142 bytes, sha256 `18ae3c578011975207ffe56ef2c3b9c28aa9a5a412f5fcafcb118cb7ecc90b8b`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **Paint002** (`materials/car_paint/acg_Paint002_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Paint002 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Paint002_2K-JPG/Paint002_2K-JPG.zip` (20892752 bytes, sha256 `e2933119dc9f67145f232d1890f0fbbf63573b46a570d6b1b7e9a6f1ab5dc6d2`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **Paint006** (`materials/car_paint/acg_Paint006_2K-JPG`) — maps: AmbientOcclusion, Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Paint006 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Paint006_2K-JPG/Paint006_2K-JPG.zip` (17983149 bytes, sha256 `f7eafe329dfa037edcacb87249d3af6cad1aa46b478639f7181d9218092e9870`)
  - api maps: color, displacement, normal, roughness, ambient-occlusion / missing maps: none
- **Rubber004** (`materials/rubber/acg_Rubber004_2K-JPG`) — maps: Displacement, NormalDX, NormalGL, Roughness; opacity: no; color 2048x2048
  - source: https://ambientcg.com/a/Rubber004 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Rubber004_2K-JPG/Rubber004_2K-JPG.zip` (30486130 bytes, sha256 `dc1566f645f6ef7853bb3a3e7a15ef450edbb90cbd471c6097d44cd04521bea0`)
  - api maps: color, displacement, normal, roughness / missing maps: none

## 4. 검증 요약

- 전체 파일 수: **962** (크기 0 이하 0건, 모델/파일 시그니처 실패 0건, Pillow 실패 0건)
- zip testzip: **18/18** 통과 (이번 실행에서 새로 해제한 파일 962개)
- 모델 팩: 필수 멤버 **3/3** · License.txt CC0 문구 **3/3** · GLB 시그니처 **145/145**
- ambientCG API 크기 일치: **15/15**
- API maps 파일 존재: **15/15** 자산 (missing maps 0건)
- Opacity(데칼) 맵: **6개 자산** 보유 (API 기대 6개 자산과 일치)
- 2K 해상도(2048x2048 color): **15/15**
- 빠진 파일: **0**
- 실패 목록: 없음

## 5. 라이선스 기록 확인

- `_licenses/LICENSE_MAP.csv` — 49행 (18676 bytes, 이번 추가: 모델 팩 3행 + 텍스처 15행, 기존 31행 보존) sha256 `62b205b9c2d9b044ddf1a41a86f11f7215e9c863b807fa79541112b336ef25da`
- `_licenses/CREDITS.md` — 102줄 (8896 bytes) sha256 `0a128b5603eba9636b798775b8c4c297b854a89dc85d2b54a56770956957a374`
- `_licenses/verification_vehicle.json` — 374842 bytes
- 라이선스 페이지 스냅샷:
  - `_licenses/license_snapshots/2026-12-18_polyhaven_license.html` (66034 bytes, sha256 `1a4427ba1e29db22d8bec978db617c2540e55204d8444ef3e04986b7173fd7dd`)
  - `_licenses/license_snapshots/2026-12-18_ambientcg_license.html` (34349 bytes, sha256 `86d690c1384e979c84fcb607c66dcd4802ff75f917a2fbef1658add632d1b11b`)
  - `_licenses/license_snapshots/2026-12-18_cc0_deed.html` (31048 bytes, sha256 `4b4d86b412bb3ce57a35cc025ed999a2c6ee03f6ad9abdb46326cabd1e9a3295`, CC0 문구 확인)
  - `_licenses/license_snapshots/2026-12-18_kenney_car-kit.html` (15187 bytes, sha256 `a7a510cfa70af89486fdb62e0da5ed87efd2f68df4f86900aa9a60e55b3de094`, CC0 문구 확인)
  - `_licenses/license_snapshots/2026-12-18_quaternius_public-transport.html` (26129 bytes, sha256 `62496258bac7b4994e500a6e03e72b25cf2b1ed85e5269c9f0c86b15a9f9a7c2`, CC0 문구 확인)
  - `_licenses/license_snapshots/2026-12-18_kenney_city-kit-roads.html` (15328 bytes, sha256 `73aaf9399abc06036d015e805d807e00a5b95ca41f1de0396d047375fed99b37`, CC0 문구 확인)

## 6. live_macro_bridge `assets/catalog.json` 갱신 (build_catalog.py)

- `assets/catalog.json` — 203 assets (hdri 10, material 36, model 157), 234137 bytes, sha256 `c04afbc40590e9a01d2d70f6ebb642b5be87b62345892becace5ca874300b3d1`
- 재생성 전 assets 31개 -> 후 203개 · build_catalog.py 동기화 synced=True backup=D:\tools\3d-studio\live_macro_bridge\tools\build_catalog.py.bak_432
- 모델 항목: **157개** (팩 3개: kenney_city-kit-roads 95종, kenney_car-kit 50종, quaternius_public-transport 12종)
- 이번 텍스처 catalog 등재: **15/15** (catalog 누락 0건)

- `kenney_car-kit`: catalog 등재 50/50, 핵심 모델 6/6 OK
- `quaternius_public-transport`: catalog 등재 12/12, 핵심 모델 5/5 OK
- `kenney_city-kit-roads`: catalog 등재 95/95, 핵심 모델 6/6 OK

| catalog asset_id | maps | opacity | license |
|---|---|---|---|
| acg_Road007_2K-JPG | color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Road011A_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Road012A_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Asphalt033_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_RoadLines023B_2K-JPG | ao, color, displacement, normal, opacity, roughness | True | CC0-1.0 |
| acg_RoadLines026A_2K-JPG | ao, color, displacement, normal, opacity, roughness | True | CC0-1.0 |
| acg_RoadLines020B_2K-JPG | ao, color, displacement, normal, opacity, roughness | True | CC0-1.0 |
| acg_RoadLines016_2K-JPG | color, displacement, normal, opacity, roughness | True | CC0-1.0 |
| acg_RoadLines031A_2K-JPG | ao, color, displacement, normal, opacity, roughness | True | CC0-1.0 |
| acg_RoadLines013_2K-JPG | color, displacement, normal, opacity, roughness | True | CC0-1.0 |
| acg_Paint004_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Paint005_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Paint002_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Paint006_2K-JPG | ao, color, displacement, normal, roughness | False | CC0-1.0 |
| acg_Rubber004_2K-JPG | color, displacement, normal, roughness | False | CC0-1.0 |

## 7. 폴더 구조·경로 확인

- 모든 쓰기 경로가 `D:\tools\3d-studio` 아래인지 확인: **OK** (`C:` 미사용)
- 모델: `assets/models/vehicles/<팩>/`, `assets/models/roads/<팩>/`
- 텍스처: `assets/materials/<group>/acg_<ID>_2K-JPG/` (road · road_lines · car_paint · rubber)
- 원본 zip·API 스냅샷: `assets/_raw/<acg_id 또는 팩>/`
- 기록: `assets/_licenses/` (LICENSE_MAP.csv, CREDITS.md, verification_vehicle.json, license_snapshots)
- 결과 JSON: `out/vehicle_fetch_result.json` · 이 보고서: `out/432_vehicle_fetch_report.md`

## 8. 다음 단계 (1줄)

라이브 매크로에서 `assets/catalog.json` 의 `kind: model`(kenney_car-kit_taxi / quaternius_public-transport_Bus / kenney_city-kit-roads_road-straight 등)을 Blender 로 불러와 도로 타일 위에 차량을 배치하고, 도로·차선 데칼(opacity)·도색 PBR 을 입힌다.

RESULT {"bytes":318016144,"catalog_assets":203,"catalog_model_packs":3,"catalog_models":157,"failures":0,"files":962,"models":157,"ok":true,"opacity":6,"packs":3,"seconds":75.7,"textures":15}
