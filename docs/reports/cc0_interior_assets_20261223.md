# CC0 인테리어 에셋 후보표 (2026-12-23)

전부 CC0(상업 사용·재배포 자유, 출처 표기 불필요). 내려받기 캐시: `D:\tools\3d-studio\assets_cc0\` (저장소 밖).
v2 주방(`scripts/mbuild_apt_kitchen_real_v2.py`)에서 **사용 중**은 ✅.

## 주방용 PBR 2K (Poly Haven / ambientCG)
| 용도 | 에셋 ID | 출처 | 비고 |
|---|---|---|---|
| 세라믹 상판 ✅ | `marble_01` | Poly Haven | 채도 낮춰 화이트 세라믹 느낌 |
| 포세린 백스플래시 ✅ | `long_white_tiles` | Poly Haven | 장방형 화이트 타일 |
| 오크 우드(문·도마) ✅ | `oak_veneer_01` | Poly Haven | `wood_natural` 톤에서 하부장 |
| 오크 마루 ✅ | `wood_floor` | Poly Haven | |
| 무광 화이트 벽 ✅ | `white_plaster_02` | Poly Haven | 채도 0.08 로 탈색 |
| 스테인리스 ✅ | `Metal032` | ambientCG | 냉장고·싱크·수전·손잡이 |
| 실내 HDRI ✅ | `white_home_studio` | Poly Haven | 월드 보조광·반사 |
| 상판 대안 | `marble_tiles`, `terrazzo_tiles`, `granite_tile_03` | Poly Haven | |
| 타일 대안 | `interior_tiles`, `square_tiles_02`, `floor_tiles_06` | Poly Haven | |
| 마루 대안 | `plank_flooring_04`, `laminate_floor_02`, `herringbone_parquet` | Poly Haven | 헤링본 마루 |
| 오크 대안 | `white_oak_veneer`, `white_maple_veneer`, `oak_veneer_03` | Poly Haven | 밝은 북유럽 톤 |
| 벽 대안 | `painted_plaster_wall`, `white_plaster_rough_01`, `plastered_wall_04` | Poly Haven | |
| 금속 대안 | `Metal049A`, `Metal055A`, `Metal048A` | ambientCG | 브러시드 계열 후보 |

## 실내 HDRI 후보 (Poly Haven)
`white_home_studio`(사용), `small_empty_room_3`, `wooden_lounge`, `lythwood_lounge`, `hotel_room`, `kiara_interior`, `studio_small_03`, `photo_studio_loft_hall`

## 침실·소품 (Poly Haven 모델, 후보만 — 다음 단계)
침대·협탁·조명·화분·식기류는 Poly Haven `models`(CC0)의 `bed`/`nightstand`/`vase`/`plant` 계열을 카테고리 검색(`https://api.polyhaven.com/assets?t=models&c=furniture`)으로 고른다. 이번 v2 는 소품(꽃·접시·머그컵·도마)을 절차적으로 만들었고 모델 가져오기는 아직 안 했다.

## API
- Poly Haven: `https://api.polyhaven.com/files/<id>` → `Diffuse/Rough/nor_gl` 의 `2k.jpg.url`, HDRI 는 `hdri.2k.hdr.url`
- ambientCG: `https://ambientcg.com/get?file=<ID>_2K-JPG.zip` (Color/Roughness/NormalGL/Metalness)
