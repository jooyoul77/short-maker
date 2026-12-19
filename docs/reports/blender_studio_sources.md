# 블렌더 스튜디오 소스 수집 보고서 (리빙픽 미니어처·뉴스/코지 스튜디오)

작성 2026-12-19 · 수집 스크립트 `scripts/blender_sources_fetch.py` · 저장 `D:\shared_assets\blender_sources\` (`manifest.json` 에 전체 목록)

## 요약
- 자동 수집 88종, 약 549 MB, 전부 **CC0** (Poly Haven 모델 60 · Poly Haven 텍스처 12 · ambientCG 16 / 1K).
- 모델은 `.blend`(1K 텍스처 포함) — 블렌더 Append/Link 로 바로 사용. 텍스처는 Diffuse·NormalGL·Rough(·ARM) 또는 ambientCG 1K-JPG 풀 세트.
- 중복 제외: `D:\tools\3d-studio\assets`(도시·도로·차량·파사드 PBR·HDRI 위주)와 이름이 겹치면 건너뜀. 이번 수집은 **실내 가구·생활소품·인테리어 재질** 중심이라 겹침 없음.
- 라이선스: CC0 (https://polyhaven.com/license , https://ambientcg.com/license). 크레딧 불필요, 상업 이용 가능.

## 미수집(수동·제약) 항목
| 출처 | 상태 | 비고 |
|---|---|---|
| Kenney (furniture-kit·food-kit·mini/blocky-characters 등, CC0) | 자동 실패 | kenney.nl 다운로드 링크가 스크립트 접근 불가(403/동적 링크). 브라우저에서 수동 다운로드 후 `blender_sources\kenney\` 에 저장 권장 |
| Mixamo (캐릭터·애니메이션) | 보류 | Adobe 로그인 필요 → 계정 로그인 항목이라 1탭 컨펌 대상. 라이선스는 로열티 프리(CC0 아님) |
| Blender Extensions (Rigify는 내장, MPFB는 `D:\tools\3d-studio\mpfb` 에 이미 있음) | 기존 보유 | 캐릭터 베이스는 MPFB(CC0 출력) 사용 권장 |

## 용도 분류
- 거실·침실 가구(소파·의자·테이블·침대·서랍·선반): 미니어처 이층집 인테리어
- 조명·시계·액자·거울·꽃병·화분·책: 코지 로파이/뉴스 스튜디오 데코
- 식기·음식: 주방·카페 장면
- 텍스처(나무·바닥·직물·벽·타일·가죽·벽돌): 미니어처 벽·바닥·가구 재질

## 목록
| 구분 | 출처 | ID | 이름 | 분류 | 라이선스 | 경로 | MB |
|---|---|---|---|---|---|---|---|
| model | Poly Haven | potted_plant_02 | Potted Plant 02 | decorative | CC0 | `models/potted_plant_02` | 28.1 |
| model | Poly Haven | marble_bust_01 | Marble Bust 01 | decorative | CC0 | `models/marble_bust_01` | 15.0 |
| model | Poly Haven | potted_plant_04 | Potted Plant 04 | decorative | CC0 | `models/potted_plant_04` | 3.0 |
| model | Poly Haven | sofa_02 | Sofa 02 | furniture | CC0 | `models/sofa_02` | 1.6 |
| model | Poly Haven | celandine_01 | Celandine 01 | flowers | CC0 | `models/celandine_01` | 2.7 |
| model | Poly Haven | decorative_book_set_01 | Decorative Book Set 01 | decorative | CC0 | `models/decorative_book_set_01` | 63.7 |
| model | Poly Haven | Lantern_01 | Lantern 01 | lighting | CC0 | `models/Lantern_01` | 14.2 |
| model | Poly Haven | potted_plant_01 | Potted Plant 01 | decorative | CC0 | `models/potted_plant_01` | 22.6 |
| model | Poly Haven | dandelion_01 | Dandelion 01 | flowers | CC0 | `models/dandelion_01` | 3.5 |
| model | Poly Haven | wooden_table_02 | Wooden Table 02 | furniture | CC0 | `models/wooden_table_02` | 1.7 |
| model | Poly Haven | wine_bottles_01 | Wine Bottles 01 | dishes | CC0 | `models/wine_bottles_01` | 10.3 |
| model | Poly Haven | food_apple_01 | Food Apple 01 | food | CC0 | `models/food_apple_01` | 1.4 |
| model | Poly Haven | sofa_03 | Sofa 03 | furniture | CC0 | `models/sofa_03` | 1.4 |
| model | Poly Haven | chess_set | Chess Set | decorative | CC0 | `models/chess_set` | 35.3 |
| model | Poly Haven | concrete_cat_statue | Concrete Cat Statue | decorative | CC0 | `models/concrete_cat_statue` | 4.3 |
| model | Poly Haven | tea_set_01 | Tea Set 01 | dishes | CC0 | `models/tea_set_01` | 3.6 |
| model | Poly Haven | horse_statue_01 | Horse Statue 01 | decorative | CC0 | `models/horse_statue_01` | 3.9 |
| model | Poly Haven | modern_arm_chair_01 | Modern Arm Chair 01 | furniture | CC0 | `models/modern_arm_chair_01` | 12.2 |
| model | Poly Haven | rubber_duck_toy | Rubber Duck Toy | decorative | CC0 | `models/rubber_duck_toy` | 1.1 |
| model | Poly Haven | Sofa_01 | Sofa 01 | furniture | CC0 | `models/Sofa_01` | 2.0 |
| model | Poly Haven | fancy_picture_frame_01 | Fancy Picture Frame 01 | decorative | CC0 | `models/fancy_picture_frame_01` | 4.3 |
| model | Poly Haven | book_encyclopedia_set_01 | Book Encyclopedia Set 01 | decorative | CC0 | `models/book_encyclopedia_set_01` | 4.0 |
| model | Poly Haven | alarm_clock_01 | Alarm Clock 01 | decorative | CC0 | `models/alarm_clock_01` | 2.7 |
| model | Poly Haven | shrub_sorrel_01 | Shrub Sorrel 01 | flowers | CC0 | `models/shrub_sorrel_01` | 2.1 |
| model | Poly Haven | round_wooden_table_01 | Round Wooden Table 01 | furniture | CC0 | `models/round_wooden_table_01` | 2.5 |
| model | Poly Haven | GothicCabinet_01 | Gothic Cabinet 01 | furniture | CC0 | `models/GothicCabinet_01` | 2.1 |
| model | Poly Haven | CoffeeCart_01 | Coffee Cart 01 | appliances | CC0 | `models/CoffeeCart_01` | 5.4 |
| model | Poly Haven | outdoor_table_chair_set_01 | Outdoor Table Chair Set 01 | furniture | CC0 | `models/outdoor_table_chair_set_01` | 18.7 |
| model | Poly Haven | treasure_chest | Treasure Chest | decorative | CC0 | `models/treasure_chest` | 6.8 |
| model | Poly Haven | GreenChair_01 | Green Chair 01 | furniture | CC0 | `models/GreenChair_01` | 1.9 |
| model | Poly Haven | ClassicConsole_01 | Classic Console 01 | furniture | CC0 | `models/ClassicConsole_01` | 2.3 |
| model | Poly Haven | GothicCommode_01 | Gothic Commode 01 | furniture | CC0 | `models/GothicCommode_01` | 1.5 |
| model | Poly Haven | Chandelier_03 | Chandelier 03 | lighting | CC0 | `models/Chandelier_03` | 3.6 |
| model | Poly Haven | GothicBed_01 | Gothic Bed 01 | furniture | CC0 | `models/GothicBed_01` | 2.5 |
| model | Poly Haven | Chandelier_01 | Chandelier 01 | lighting | CC0 | `models/Chandelier_01` | 3.1 |
| model | Poly Haven | WoodenTable_01 | Wooden Table 01 | furniture | CC0 | `models/WoodenTable_01` | 1.6 |
| model | Poly Haven | Ottoman_01 | Ottoman 01 | furniture | CC0 | `models/Ottoman_01` | 2.6 |
| model | Poly Haven | plastic_monobloc_chair_01 | Plastic Monobloc Chair 01 | furniture | CC0 | `models/plastic_monobloc_chair_01` | 3.2 |
| model | Poly Haven | ornate_mirror_01 | Ornate Mirror 01 | decorative | CC0 | `models/ornate_mirror_01` | 1.3 |
| model | Poly Haven | ArmChair_01 | Arm Chair 01 | furniture | CC0 | `models/ArmChair_01` | 2.7 |
| model | Poly Haven | steel_frame_shelves_01 | Steel Frame Shelves 01 | furniture | CC0 | `models/steel_frame_shelves_01` | 2.4 |
| model | Poly Haven | WetFloorSign_01 | Wet Floor Sign 01 | office | CC0 | `models/WetFloorSign_01` | 0.7 |
| model | Poly Haven | wooden_picnic_table | Wooden Picnic Table | furniture | CC0 | `models/wooden_picnic_table` | 22.4 |
| model | Poly Haven | Rockingchair_01 | Rockingchair 01 | furniture | CC0 | `models/Rockingchair_01` | 2.0 |
| model | Poly Haven | boombox | Boombox | appliances | CC0 | `models/boombox` | 4.4 |
| model | Poly Haven | modern_ceiling_lamp_01 | Modern Ceiling Lamp 01 | lighting | CC0 | `models/modern_ceiling_lamp_01` | 1.1 |
| model | Poly Haven | brass_candleholders | Brass Candleholders | decorative | CC0 | `models/brass_candleholders` | 25.4 |
| model | Poly Haven | vintage_grandfather_clock_01 | Vintage Grandfather Clock 01 | decorative | CC0 | `models/vintage_grandfather_clock_01` | 3.4 |
| model | Poly Haven | security_camera_01 | Security Camera 01 | appliances | CC0 | `models/security_camera_01` | 2.8 |
| model | Poly Haven | fancy_picture_frame_02 | Fancy Picture Frame 02 | decorative | CC0 | `models/fancy_picture_frame_02` | 5.6 |
| model | Poly Haven | SchoolChair_01 | School Chair 01 | furniture | CC0 | `models/SchoolChair_01` | 2.3 |
| model | Poly Haven | coffee_table_round_01 | Coffee Table Round 01 | furniture | CC0 | `models/coffee_table_round_01` | 2.8 |
| model | Poly Haven | vintage_wooden_drawer_01 | Vintage Wooden Drawer 01 | furniture | CC0 | `models/vintage_wooden_drawer_01` | 2.8 |
| model | Poly Haven | brass_vase_03 | Brass Vase 03 | decorative | CC0 | `models/brass_vase_03` | 3.0 |
| model | Poly Haven | brass_goblets | Brass Goblets | dishes | CC0 | `models/brass_goblets` | 6.3 |
| model | Poly Haven | exterior_aircon_unit | Exterior Aircon Unit | appliances | CC0 | `models/exterior_aircon_unit` | 11.4 |
| model | Poly Haven | stone_fire_pit | Stone Fire Pit | furniture | CC0 | `models/stone_fire_pit` | 4.1 |
| model | Poly Haven | antique_ceramic_vase_01 | Antique Ceramic Vase 01 | decorative | CC0 | `models/antique_ceramic_vase_01` | 0.9 |
| model | Poly Haven | mid_century_lounge_chair | Mid Century Lounge Chair | furniture | CC0 | `models/mid_century_lounge_chair` | 3.1 |
| model | Poly Haven | shrub_01 | Shrub 01 | flowers | CC0 | `models/shrub_01` | 10.1 |
| texture | Poly Haven | plywood | Plywood | wood | CC0 | `materials/ph_plywood_1K` | 3.2 |
| texture | Poly Haven | laminate_floor_02 | Laminate Floor 02 | floor/wood | CC0 | `materials/ph_laminate_floor_02_1K` | 2.4 |
| texture | Poly Haven | wood_table_001 | Wood Table 001 | wood | CC0 | `materials/ph_wood_table_001_1K` | 0.7 |
| texture | Poly Haven | beige_wall_001 | Beige Wall 001 | plaster/wall | CC0 | `materials/ph_beige_wall_001_1K` | 0.4 |
| texture | Poly Haven | oak_veneer_01 | Oak Veneer 01 | wood | CC0 | `materials/ph_oak_veneer_01_1K` | 3.0 |
| texture | Poly Haven | wood_table_worn | Wood Table Worn | wood | CC0 | `materials/ph_wood_table_worn_1K` | 2.9 |
| texture | Poly Haven | fabric_pattern_07 | Fabric Pattern 07 | fabric | CC0 | `materials/ph_fabric_pattern_07_1K` | 1.5 |
| texture | Poly Haven | painted_plaster_wall | Painted Plaster Wall | wall | CC0 | `materials/ph_painted_plaster_wall_1K` | 2.5 |
| texture | Poly Haven | marble_01 | Marble 01 | floor/wall | CC0 | `materials/ph_marble_01_1K` | 0.6 |
| texture | Poly Haven | metal_plate | Metal Plate | floor | CC0 | `materials/ph_metal_plate_1K` | 3.2 |
| texture | Poly Haven | weathered_brown_planks | Weathered Brown Planks | floor/wall/wood | CC0 | `materials/ph_weathered_brown_planks_1K` | 0.9 |
| texture | Poly Haven | wood_floor | Wood Floor | floor/wood | CC0 | `materials/ph_wood_floor_1K` | 2.1 |
| texture | Poly Haven | wood_cabinet_worn_long | Wood Cabinet Worn Long | floor/wall/wood | CC0 | `materials/ph_wood_cabinet_worn_long_1K` | 1.6 |
| texture | Poly Haven | leather_red_02 | Leather Red 02 | fabric | CC0 | `materials/ph_leather_red_02_1K` | 2.9 |
| texture | ambientCG | Wood099 | Wood 099 | Wood | CC0 | `materials/acg_Wood099_1K` | 2.9 |
| texture | ambientCG | Wood098 | Wood 098 | Wood | CC0 | `materials/acg_Wood098_1K` | 4.4 |
| texture | ambientCG | Fabric087 | Fabric 087 | Fabric | CC0 | `materials/acg_Fabric087_1K` | 10.1 |
| texture | ambientCG | Fabric086 | Fabric 086 | Fabric | CC0 | `materials/acg_Fabric086_1K` | 7.7 |
| texture | ambientCG | Plaster001 | Plaster 001 | Plaster | CC0 | `materials/acg_Plaster001_1K` | 7.4 |
| texture | ambientCG | Plaster007 | Plaster 007 | Plaster | CC0 | `materials/acg_Plaster007_1K` | 8.1 |
| texture | ambientCG | Tiles141 | Tiles 141 | Tiles | CC0 | `materials/acg_Tiles141_1K` | 5.0 |
| texture | ambientCG | Tiles143 | Tiles 143 | Tiles | CC0 | `materials/acg_Tiles143_1K` | 5.1 |
| texture | ambientCG | Carpet016 | Carpet 016 | Carpet | CC0 | `materials/acg_Carpet016_1K` | 9.4 |
| texture | ambientCG | Carpet012 | Carpet 012 | Carpet | CC0 | `materials/acg_Carpet012_1K` | 10.9 |
| texture | ambientCG | Leather037 | Leather 037 | Leather | CC0 | `materials/acg_Leather037_1K` | 7.3 |
| texture | ambientCG | Leather038 | Leather 038 | Leather | CC0 | `materials/acg_Leather038_1K` | 6.5 |
| texture | ambientCG | Bricks113A | Bricks 113 A | Bricks | CC0 | `materials/acg_Bricks113A_1K` | 7.8 |
| texture | ambientCG | Bricks105 | Bricks 105 | Bricks | CC0 | `materials/acg_Bricks105_1K` | 4.8 |
