# 작업 #431 — 고층 빌딩 외벽(Facade) CC0 PBR 텍스처 2K-JPG 6종 집 PC 설치 보고서

작성: three3d_facade_fetch.py (자동 생성, 2026-12-18T18:09:05+09:00 KST) · 리포 `jooyoul77/short-maker` · 집 PC(Windows)

**결과: 성공** — 자산 6종(ambientCG Facade 2K-JPG), 파일 71개, 81328919 bytes(81.3 MB) 검증 통과. 소요 21.4초.

## 1. 실행 정보

| 항목 | 값 |
|---|---|
| root | `D:\tools\3d-studio` |
| 시작 HEAD | `1ba1c96` |
| 시작/끝 | 2026-12-18T18:08:43+09:00 / 2026-12-18T18:09:05+09:00 |
| 소요 | 21.4 초 |
| Python | 3.12.10 (win32) |
| Pillow 검증 | 사용 |
| 디스크 여유(시작 시) | 286.9 GB |
| 사용자 지정 | 없음(전체 6종) |

## 2. 선정 목록 (ambientCG API 실제 확인)

| # | 자산ID | 이름 | 용도 | API 맵 | zip bytes |
|---|---|---|---|---|---|
| 1 | Facade001 | Facade 001 | 반사 유리 커튼월(주간) · 최다 다운로드(104,587) | color, displacement, normal, roughness, metalness | 5544569 |
| 2 | Facade006 | Facade 006 | 그리드 커튼월 유리창(주간) · 다운로드 64,755 | color, displacement, normal, roughness, metalness | 5816784 |
| 3 | Facade009 | Facade 009 | 야간 발광 창문 유리 커튼월(emission + metalness) · 다운로드 52,499 | color, displacement, normal, roughness, emission, metalness | 12374575 |
| 4 | Facade017 | Facade 017 | 야간 스카이스크래퍼 불 켜진 창문(emission) · 다운로드 63,755 | color, displacement, normal, roughness, emission | 20506926 |
| 5 | Facade018A | Facade 018 A | 오피스 빌딩 콘크리트 프레임 외벽 + 유리(emission, AO, metalness) · 다운로드 57,193 | color, displacement, normal, roughness, emission, ambient-occlusion, metalness | 22986584 |
| 6 | Facade021A | Facade 021 A | 현대 모던 스카이스크래퍼 수직 핀 + 유리(emission, AO, metalness) · 최신 인기(2026-12-07, 8,896) | color, displacement, normal, roughness, emission, ambient-occlusion, metalness | 14113149 |

## 3. 자산별 설치 결과

| # | 자산ID | 경로 | 파일 | bytes | 해상도 | emission | 검증 |
|---|---|---|---|---|---|---|---|
| 1 | Facade001 | `materials/facade/acg_Facade001_2K-JPG` | 11 | 5542401 | 2048x2048 | no | OK |
| 2 | Facade006 | `materials/facade/acg_Facade006_2K-JPG` | 11 | 5814696 | 2048x2048 | no | OK |
| 3 | Facade009 | `materials/facade/acg_Facade009_2K-JPG` | 12 | 12372223 | 2048x2048 | yes | OK |
| 4 | Facade017 | `materials/facade/acg_Facade017_2K-JPG` | 11 | 20504906 | 2048x2048 | yes | OK |
| 5 | Facade018A | `materials/facade/acg_Facade018A_2K-JPG` | 13 | 22984046 | 2048x2048 | yes | OK |
| 6 | Facade021A | `materials/facade/acg_Facade021A_2K-JPG` | 13 | 14110647 | 2048x2048 | yes | OK |

### 상세

- **Facade001** (`materials/facade/acg_Facade001_2K-JPG`) — maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; emission: no; color 2048x2048
  - source: https://ambientcg.com/a/Facade001 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Facade001_2K-JPG/Facade001_2K-JPG.zip` (5544569 bytes, sha256 `ab67c6632740268ef336eebc24bee0ec128f2cf2d60889ddeb495f3f67397636`)
  - api maps: color, displacement, normal, roughness, metalness / missing maps: none
- **Facade006** (`materials/facade/acg_Facade006_2K-JPG`) — maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; emission: no; color 2048x2048
  - source: https://ambientcg.com/a/Facade006 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Facade006_2K-JPG/Facade006_2K-JPG.zip` (5816784 bytes, sha256 `ec17fb47c7983bb0b0075ed2762c9e68662cc8ec5e5e01b806033c41153f6a12`)
  - api maps: color, displacement, normal, roughness, metalness / missing maps: none
- **Facade009** (`materials/facade/acg_Facade009_2K-JPG`) — maps: Displacement, Emission, Metalness, NormalDX, NormalGL, Roughness; emission: yes; color 2048x2048
  - source: https://ambientcg.com/a/Facade009 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Facade009_2K-JPG/Facade009_2K-JPG.zip` (12374575 bytes, sha256 `37ac14e10297982845f5ec074920dbbb8a96ad45cf64b2d8a477b6d60435f4eb`)
  - api maps: color, displacement, normal, roughness, emission, metalness / missing maps: none
- **Facade017** (`materials/facade/acg_Facade017_2K-JPG`) — maps: Displacement, Emission, NormalDX, NormalGL, Roughness; emission: yes; color 2048x2048
  - source: https://ambientcg.com/a/Facade017 · license: CC0 1.0 Universal · raw zip: `_raw/acg_Facade017_2K-JPG/Facade017_2K-JPG.zip` (20506926 bytes, sha256 `3589cadbc6a33a388b66d4a1eab631893cbfa898ca8b5ead92d20ca203218c4f`)
  - api maps: color, displacement, normal, roughness, emission / missing maps: none
- **Facade018A** (`materials/facade/acg_Facade018A_2K-JPG`) — maps: AmbientOcclusion, Displacement, Emission, Metalness, NormalDX, NormalGL, Roughness; emission: yes; color 2048x2048
  - source: https://ambientcg.com/a/Facade018A · license: CC0 1.0 Universal · raw zip: `_raw/acg_Facade018A_2K-JPG/Facade018A_2K-JPG.zip` (22986584 bytes, sha256 `8cee41a9b44f031bdfb1820e8824ca90d9d329256fb1e0267d12b8dd61aedf0b`)
  - api maps: color, displacement, normal, roughness, emission, ambient-occlusion, metalness / missing maps: none
- **Facade021A** (`materials/facade/acg_Facade021A_2K-JPG`) — maps: AmbientOcclusion, Displacement, Emission, Metalness, NormalDX, NormalGL, Roughness; emission: yes; color 2048x2048
  - source: https://ambientcg.com/a/Facade021A · license: CC0 1.0 Universal · raw zip: `_raw/acg_Facade021A_2K-JPG/Facade021A_2K-JPG.zip` (14113149 bytes, sha256 `1719280dec8672c4da27746573e9b3dd91cb1243ce60adfd42773a7c29775938`)
  - api maps: color, displacement, normal, roughness, emission, ambient-occlusion, metalness / missing maps: none

## 4. 검증 요약

- 전체 파일 수: **71** (크기 0 이하 0건, 시그니처 실패 0건, Pillow 실패 0건)
- zip testzip: **6/6** 통과 (이번 실행에서 새로 해제한 파일 71개)
- ambientCG API 크기 일치: **6/6**
- API maps 파일 존재: **6/6** 자산 (missing maps 0건)
- emission 맵: **4개 자산** 보유 (API emission 기대 4개 자산과 일치)
- 2K 해상도(2048x2048 color): **6/6**
- 빠진 파일: **0**
- 실패 목록: 없음

## 5. 라이선스 기록 확인

- `_licenses/LICENSE_MAP.csv` — 31행 (10713 bytes, 이번 facade 6행 추가, 기존 25행 보존) sha256 `0718f9cabacd9bffff0167e23562d93fb06a5dd0a924edf7b52070e5c9e982b2`
- `_licenses/CREDITS.md` — 66줄 (5393 bytes) sha256 `bf5ec0bab87588a432abb7100cb0d3e3b6706958b7cdc56b4e0543519a322afb`
- `_licenses/verification_facade.json` — 38836 bytes
- 라이선스 페이지 스냅샷:
  - `_licenses/license_snapshots/2026-12-18_polyhaven_license.html` (66034 bytes, sha256 `1a4427ba1e29db22d8bec978db617c2540e55204d8444ef3e04986b7173fd7dd`)
  - `_licenses/license_snapshots/2026-12-18_ambientcg_license.html` (34349 bytes, sha256 `86d690c1384e979c84fcb607c66dcd4802ff75f917a2fbef1658add632d1b11b`)

## 6. live_macro_bridge `assets/catalog.json` 갱신 (build_catalog.py)

- `assets/catalog.json` — 31 assets (hdri 10, material 21), 37712 bytes, sha256 `28ca6809a625dbb4f0f95cff788cef3626087d6746e7da78267f7cbdc5dabe99`
- facade 자산 catalog 등재: **6/6** (emission 보유 4개)
- catalog 재생성 전 assets 25개 -> 후 31개
- build_catalog.py 동기화: synced=True, backup=D:\tools\3d-studio\live_macro_bridge\tools\build_catalog.py.bak_431

| catalog asset_id | maps | emission | has_metalness | has_ao |
|---|---|---|---|---|
| acg_Facade001_2K-JPG | color, displacement, metalness, normal, roughness | - | True | False |
| acg_Facade006_2K-JPG | color, displacement, metalness, normal, roughness | - | True | False |
| acg_Facade009_2K-JPG | color, displacement, emission, metalness, normal, roughness | Facade009_2K-JPG_Emission.jpg | True | False |
| acg_Facade017_2K-JPG | color, displacement, emission, normal, roughness | Facade017_2K-JPG_Emission.jpg | False | False |
| acg_Facade018A_2K-JPG | ao, color, displacement, emission, metalness, normal, roughness | Facade018A_2K-JPG_Emission.jpg | True | True |
| acg_Facade021A_2K-JPG | ao, color, displacement, emission, metalness, normal, roughness | Facade021A_2K-JPG_Emission.jpg | True | True |

## 7. 폴더 구조·경로 확인

- 모든 쓰기 경로가 `D:\tools\3d-studio` 아래인지 확인: **OK** (`C:` 미사용)
- 설치 경로: `assets/materials/facade/acg_<ID>_2K-JPG/` (6폴더)
- 원본 zip·API 스냅샷: `assets/_raw/acg_<ID>_2K-JPG/` (6개 zip)
- 기록: `assets/_licenses/` (LICENSE_MAP.csv, CREDITS.md, verification_facade.json, license_snapshots)
- 결과 JSON: `out/facade_fetch_result.json` · 이 보고서: `out/431_facade_fetch_report.md`

## 8. 다음 단계 (1줄)

라이브 매크로 `s2.pbr_material` 에 facade 자산(야간은 emission 맵)을 배선해 고층 빌딩 씬 야간/주간 스틸로 확인.

RESULT {"assets":6,"bytes":81328919,"catalog_assets":31,"catalog_emission":4,"catalog_facade":6,"emission":4,"failures":0,"files":71,"ok":true,"seconds":21.4}
