# 작업 #429 — 경제 3D CC0 1차 에셋 번들 집 PC 설치 보고서

작성: three3d_assets_fetch.py (자동 생성, 2026-12-18T16:51:31+09:00 KST) · 리포 `jooyoul77/short-maker` · 집 PC(Windows)

**결과: 성공** — 자산 20종(ambientCG PBR 10 · Poly Haven 텍스처 5 · Poly Haven HDRI 5), 파일 142개, 400568227 bytes(400.6 MB) 검증 통과. 소요 61.7초.

## 1. 실행 정보

| 항목 | 값 |
|---|---|
| root | `D:\tools\3d-studio` |
| 시작 HEAD | `bc3f8e7` |
| 시작/끝 | 2026-12-18T16:50:30+09:00 / 2026-12-18T16:51:31+09:00 |
| 소요 | 61.7 초 |
| Python | 3.12.10 (win32) |
| Pillow 검증 | 사용 |
| 디스크 여유(시작 시) | 287.4 GB |
| 사용자 지정 | `--only` 없음(전체 20종) |

## 2. 자산별 결과

| # | 자산ID | 출처 | 경로 | 파일 | bytes | 검증 | 비고 |
|---|---|---|---|---|---|---|---|
| 1 | Metal034 | ambientCG | `materials/gold/acg_Metal034_2K-JPG` | 11 | 8748817 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 baede071b0300f0e... |
| 2 | Metal048A | ambientCG | `materials/gold/acg_Metal048A_2K-JPG` | 11 | 6438699 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 9de59c0c606592aa... |
| 3 | Metal042A | ambientCG | `materials/gold/acg_Metal042A_2K-JPG` | 11 | 9436344 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 bc0b44566026271d... |
| 4 | Metal007 | ambientCG | `materials/gold/acg_Metal007_2K-JPG` | 11 | 16977152 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 172d573a1c4ca919... |
| 5 | Metal009 | ambientCG | `materials/metal_silver/acg_Metal009_2K-JPG` | 11 | 16658047 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 6f79f53d5073e657... |
| 6 | Metal049A | ambientCG | `materials/metal_silver/acg_Metal049A_2K-JPG` | 11 | 7186768 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 7c9da1f87d9c2230... |
| 7 | Metal038 | ambientCG | `materials/metal_silver/acg_Metal038_2K-JPG` | 11 | 18285481 | OK | maps: Displacement, Metalness, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 9c4cd701a53ea208... |
| 8 | Marble016 | ambientCG | `materials/stone_dark/acg_Marble016_2K-JPG` | 10 | 11921320 | OK | maps: Displacement, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 da551007da2ad2cc... |
| 9 | Clay005 | ambientCG | `materials/paper_clay/acg_Clay005_2K-JPG` | 10 | 27911654 | OK | maps: Displacement, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 722355473b7ab1fe... |
| 10 | Paper001 | ambientCG | `materials/paper_clay/acg_Paper001_2K-JPG` | 10 | 16199706 | OK | maps: Displacement, NormalDX, NormalGL, Roughness; zip downloaded; raw sha256 21b3b955d9cd8bd6... |
| 11 | slate_floor | Poly Haven | `materials/stone_dark/ph_slate_floor_2K` | 5 | 21676069 | OK | bundle: 1 .blend + 4 textures; size_m: 2.29, 2.29; authors Dimitrios Savva |
| 12 | slab_tiles | Poly Haven | `materials/stone_dark/ph_slab_tiles_2K` | 5 | 17151648 | OK | bundle: 1 .blend + 4 textures; size_m: 2.37, 2.37; authors Dario Barresi; Dimitrios Savva |
| 13 | asphalt_02 | Poly Haven | `materials/concrete_asphalt/ph_asphalt_02_2K` | 5 | 23707555 | OK | bundle: 1 .blend + 4 textures; size_m: 3, 3; authors Rob Tuytel |
| 14 | concrete_floor_worn_001 | Poly Haven | `materials/concrete_asphalt/ph_concrete_floor_worn_001_2K` | 5 | 19490850 | OK | bundle: 1 .blend + 4 textures; size_m: 3, 3; authors Dimitrios Savva; Rico Cilliers |
| 15 | white_plaster_02 | Poly Haven | `materials/paper_clay/ph_white_plaster_02_2K` | 5 | 20864070 | OK | bundle: 1 .blend + 4 textures; size_m: 1, 1; authors Rob Tuytel |
| 16 | studio_small_09 | Poly Haven | `hdri/studio/{ph_studio_small_09_4K.hdr, ph_studio_small_09_2K.hdr}` | 2 | 30983847 | OK | 4K + 2K hdr; 4K 4096x2048; authors Sergej Majboroda |
| 17 | monochrome_studio_02 | Poly Haven | `hdri/studio/{ph_monochrome_studio_02_4K.hdr, ph_monochrome_studio_02_2K.hdr}` | 2 | 31506106 | OK | 4K + 2K hdr; 4K 4096x2048; authors Grzegorz Wronkowski |
| 18 | shanghai_bund | Poly Haven | `hdri/city_night/{ph_shanghai_bund_4K.hdr, ph_shanghai_bund_2K.hdr}` | 2 | 31968128 | OK | 4K + 2K hdr; 4K 4096x2048; authors Greg Zaal |
| 19 | hansaplatz | Poly Haven | `hdri/city_night/{ph_hansaplatz_4K.hdr, ph_hansaplatz_2K.hdr}` | 2 | 33847514 | OK | 4K + 2K hdr; 4K 4096x2048; authors Greg Zaal |
| 20 | wide_street_01 | Poly Haven | `hdri/city_day/{ph_wide_street_01_4K.hdr, ph_wide_street_01_2K.hdr}` | 2 | 29608452 | OK | 4K + 2K hdr; 4K 4096x2048; authors Sergej Majboroda |

## 3. 검증 요약

- 전체 파일 수: **142** (그중 크기 0 이하 0건, 시그니처 실패 0건, Pillow 실패 0건)
- zip testzip: **10/10** 통과 (이번 실행에서 새로 해제한 파일 107개)
- Poly Haven API md5 일치: **35/35** 파일
- ambientCG API 크기 일치: **10/10**
- 빠진 파일: **0**
- 실패 목록: 없음

## 4. 라이선스 기록 확인

- `_licenses/LICENSE_MAP.csv` — 25행 (8164 bytes) sha256 `b631a41c1e28c59d0ec355f002322f6858987d079868016d6a76c535e517de9c`
- `_licenses/CREDITS.md` — 60줄 (4725 bytes) sha256 `51a404e0a92c69d73fa6f947bf946fcf8e1b9a60911e5615d23523d92a8231f6`
- 스냅샷:
  - `_licenses/license_snapshots/2026-12-18_polyhaven_license.html` (66034 bytes, sha256 `1a4427ba1e29db22d8bec978db617c2540e55204d8444ef3e04986b7173fd7dd`)
  - `_licenses/license_snapshots/2026-12-18_ambientcg_license.html` (34349 bytes, sha256 `86d690c1384e979c84fcb607c66dcd4802ff75f917a2fbef1658add632d1b11b`)
- `_licenses/verification.json` — _licenses/verification.json (76591 bytes)

### LICENSE_MAP.csv 전체

````csv
path,asset_id,source,source_url,license,license_url,author,resolution,format,download_date,used_in,file_count,total_bytes,raw_archive,raw_sha256,notes
materials/gold/acg_Metal034_2K-JPG,Metal034,ambientCG,https://ambientcg.com/a/Metal034,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,8748817,_raw/acg_Metal034_2K-JPG/Metal034_2K-JPG.zip,baede071b0300f0e2d698fa8e122a3e76909389b48d61e34d1a5c8ae7cf2b2c9,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/gold/acg_Metal048A_2K-JPG,Metal048A,ambientCG,https://ambientcg.com/a/Metal048A,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,6438699,_raw/acg_Metal048A_2K-JPG/Metal048A_2K-JPG.zip,9de59c0c606592aa8ae13f35bf298cd9ff24efa08f72852e499208139cead1ec,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/gold/acg_Metal042A_2K-JPG,Metal042A,ambientCG,https://ambientcg.com/a/Metal042A,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,9436344,_raw/acg_Metal042A_2K-JPG/Metal042A_2K-JPG.zip,bc0b44566026271d4b162252186d051425f5ec3d5b04e61196788f99f6f90f2d,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/gold/acg_Metal007_2K-JPG,Metal007,ambientCG,https://ambientcg.com/a/Metal007,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,16977152,_raw/acg_Metal007_2K-JPG/Metal007_2K-JPG.zip,172d573a1c4ca919ae52cc83f015194ea829e8fa209d72e4b011ae6a26615d22,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/metal_silver/acg_Metal009_2K-JPG,Metal009,ambientCG,https://ambientcg.com/a/Metal009,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,16658047,_raw/acg_Metal009_2K-JPG/Metal009_2K-JPG.zip,6f79f53d5073e65707c5765316fa9257f4604e1790093be5a51ed8226761a7f0,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/metal_silver/acg_Metal049A_2K-JPG,Metal049A,ambientCG,https://ambientcg.com/a/Metal049A,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,7186768,_raw/acg_Metal049A_2K-JPG/Metal049A_2K-JPG.zip,7c9da1f87d9c22306587e428db740e9db7119817af67d04d3b68cd33776511b2,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/metal_silver/acg_Metal038_2K-JPG,Metal038,ambientCG,https://ambientcg.com/a/Metal038,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,11,18285481,_raw/acg_Metal038_2K-JPG/Metal038_2K-JPG.zip,9c4cd701a53ea208decbc160bcae71e204f6d518e442f6dfcf9d4c9e2af712bf,"maps: Displacement, Metalness, NormalDX, NormalGL, Roughness"
materials/stone_dark/acg_Marble016_2K-JPG,Marble016,ambientCG,https://ambientcg.com/a/Marble016,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,10,11921320,_raw/acg_Marble016_2K-JPG/Marble016_2K-JPG.zip,da551007da2ad2ccd4f18b5b28b93b52e853651b826347729f313c42b06357c3,"maps: Displacement, NormalDX, NormalGL, Roughness"
materials/paper_clay/acg_Clay005_2K-JPG,Clay005,ambientCG,https://ambientcg.com/a/Clay005,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,10,27911654,_raw/acg_Clay005_2K-JPG/Clay005_2K-JPG.zip,722355473b7ab1fe6e0182c6061c79c5ecf2c246a3c8510d9bafa6567e674e0e,"maps: Displacement, NormalDX, NormalGL, Roughness"
materials/paper_clay/acg_Paper001_2K-JPG,Paper001,ambientCG,https://ambientcg.com/a/Paper001,CC0 1.0 Universal,https://ambientcg.com/license,ambientCG,2K,JPG ZIP (PBR maps + .blend),2026-12-18,,10,16199706,_raw/acg_Paper001_2K-JPG/Paper001_2K-JPG.zip,21b3b955d9cd8bd6c83ebac6a71f7dcbaea819d28b6a0f82a1a3805f67793dcb,"maps: Displacement, NormalDX, NormalGL, Roughness"
materials/stone_dark/ph_slate_floor_2K,slate_floor,Poly Haven,https://polyhaven.com/a/slate_floor,CC0 1.0 Universal,https://polyhaven.com/license,Dimitrios Savva,2K,Blend + textures (bundle),2026-12-18,,5,21676069,,,"bundle: 1 .blend + 4 textures; size_m: 2.29, 2.29"
materials/stone_dark/ph_slab_tiles_2K,slab_tiles,Poly Haven,https://polyhaven.com/a/slab_tiles,CC0 1.0 Universal,https://polyhaven.com/license,Dario Barresi; Dimitrios Savva,2K,Blend + textures (bundle),2026-12-18,,5,17151648,,,"bundle: 1 .blend + 4 textures; size_m: 2.37, 2.37"
materials/concrete_asphalt/ph_asphalt_02_2K,asphalt_02,Poly Haven,https://polyhaven.com/a/asphalt_02,CC0 1.0 Universal,https://polyhaven.com/license,Rob Tuytel,2K,Blend + textures (bundle),2026-12-18,,5,23707555,,,"bundle: 1 .blend + 4 textures; size_m: 3, 3"
materials/concrete_asphalt/ph_concrete_floor_worn_001_2K,concrete_floor_worn_001,Poly Haven,https://polyhaven.com/a/concrete_floor_worn_001,CC0 1.0 Universal,https://polyhaven.com/license,Dimitrios Savva; Rico Cilliers,2K,Blend + textures (bundle),2026-12-18,,5,19490850,,,"bundle: 1 .blend + 4 textures; size_m: 3, 3"
materials/paper_clay/ph_white_plaster_02_2K,white_plaster_02,Poly Haven,https://polyhaven.com/a/white_plaster_02,CC0 1.0 Universal,https://polyhaven.com/license,Rob Tuytel,2K,Blend + textures (bundle),2026-12-18,,5,20864070,,,"bundle: 1 .blend + 4 textures; size_m: 1, 1"
hdri/studio/ph_studio_small_09_4K.hdr,studio_small_09,Poly Haven,https://polyhaven.com/a/studio_small_09,CC0 1.0 Universal,https://polyhaven.com/license,Sergej Majboroda,4K,HDR (.hdr),2026-12-18,,1,24670900,,71a876b4315e691cc095e7340228dc9bc48417c26a681b4fc30938161fc85e39,4096x2048 px
hdri/studio/ph_studio_small_09_2K.hdr,studio_small_09,Poly Haven,https://polyhaven.com/a/studio_small_09,CC0 1.0 Universal,https://polyhaven.com/license,Sergej Majboroda,2K,HDR (.hdr),2026-12-18,,1,6312947,,36724313c0fc66dab126ff90f081b85a0b1ef47be65eda1417bd20b033f0573f,2048x1024 px
hdri/studio/ph_monochrome_studio_02_4K.hdr,monochrome_studio_02,Poly Haven,https://polyhaven.com/a/monochrome_studio_02,CC0 1.0 Universal,https://polyhaven.com/license,Grzegorz Wronkowski,4K,HDR (.hdr),2026-12-18,,1,25277429,,acc750cae12bcee94909c3cd8f36e76261a061bc54a40b3f793f3fa5656bf953,4096x2048 px
hdri/studio/ph_monochrome_studio_02_2K.hdr,monochrome_studio_02,Poly Haven,https://polyhaven.com/a/monochrome_studio_02,CC0 1.0 Universal,https://polyhaven.com/license,Grzegorz Wronkowski,2K,HDR (.hdr),2026-12-18,,1,6228677,,d0b4d290fafd689e018ccaedb5f74f0954f5862c6face8baa3100eee93f34a76,2048x1024 px
hdri/city_night/ph_shanghai_bund_4K.hdr,shanghai_bund,Poly Haven,https://polyhaven.com/a/shanghai_bund,CC0 1.0 Universal,https://polyhaven.com/license,Greg Zaal,4K,HDR (.hdr),2026-12-18,,1,25500375,,2e72825fd2502ae649f59035ecc9887c7d217dfe1a32e7915146d587fa2816e3,4096x2048 px
hdri/city_night/ph_shanghai_bund_2K.hdr,shanghai_bund,Poly Haven,https://polyhaven.com/a/shanghai_bund,CC0 1.0 Universal,https://polyhaven.com/license,Greg Zaal,2K,HDR (.hdr),2026-12-18,,1,6467753,,ed4be21489e86a915bc872072e7e6d83c163a2d2fbb1c260979f7b9224a3322b,2048x1024 px
hdri/city_night/ph_hansaplatz_4K.hdr,hansaplatz,Poly Haven,https://polyhaven.com/a/hansaplatz,CC0 1.0 Universal,https://polyhaven.com/license,Greg Zaal,4K,HDR (.hdr),2026-12-18,,1,26997130,,7043cd522c012bbe5dfa5e5c8a404c756926625589293af0dc1187067f09ec47,4096x2048 px
hdri/city_night/ph_hansaplatz_2K.hdr,hansaplatz,Poly Haven,https://polyhaven.com/a/hansaplatz,CC0 1.0 Universal,https://polyhaven.com/license,Greg Zaal,2K,HDR (.hdr),2026-12-18,,1,6850384,,d925897393361826cf2c2d72ea2b617512f36f3d730ef33227aba7edcc7a5d20,2048x1024 px
hdri/city_day/ph_wide_street_01_4K.hdr,wide_street_01,Poly Haven,https://polyhaven.com/a/wide_street_01,CC0 1.0 Universal,https://polyhaven.com/license,Sergej Majboroda,4K,HDR (.hdr),2026-12-18,,1,23774400,,f1588af2830c794690fdb49bbf593e9d75596ff6f3baa150852738fde58d07f9,4096x2048 px
hdri/city_day/ph_wide_street_01_2K.hdr,wide_street_01,Poly Haven,https://polyhaven.com/a/wide_street_01,CC0 1.0 Universal,https://polyhaven.com/license,Sergej Majboroda,2K,HDR (.hdr),2026-12-18,,1,5834052,,fd1d60b212dea726d27fdb6265d82b69eff0a40470e80fb180658f118ac40f86,2048x1024 px
````

### CREDITS.md 전체

````markdown
# 3D 스튜디오 에셋 라이선스 기록 (CREDITS)

- 최종 갱신: 2026-12-18 (KST)
- 위치: `D:\tools\3d-studio\assets\_licenses\`
- 모든 자산은 **CC0 1.0 Universal** — 상업적 이용(유튜브 수익화 포함) 가능, 출처 표기 의무 없음, 원본 재배포 가능.
- 아래 목록은 `LICENSE_MAP.csv` 와 같은 내용이며, 자산별 출처·작성자·라이선스 페이지를 남겨 둔 기록입니다.

## 1. CC0 — ambientCG (출처 표기 불필요, 권장 문구 있음)

라이선스: https://ambientcg.com/license  ·  권장 문구: `Created using <asset name> from ambientCG.com, licensed under the Creative Commons CC0 1.0 Universal License.`

| 자산ID | 이름 | 해상도 | 경로 | 출처URL |
|---|---|---|---|---|
| Metal034 | Metal034 | 2K | `materials/gold/acg_Metal034_2K-JPG` | https://ambientcg.com/a/Metal034 |
| Metal048A | Metal048A | 2K | `materials/gold/acg_Metal048A_2K-JPG` | https://ambientcg.com/a/Metal048A |
| Metal042A | Metal042A | 2K | `materials/gold/acg_Metal042A_2K-JPG` | https://ambientcg.com/a/Metal042A |
| Metal007 | Metal007 | 2K | `materials/gold/acg_Metal007_2K-JPG` | https://ambientcg.com/a/Metal007 |
| Metal009 | Metal009 | 2K | `materials/metal_silver/acg_Metal009_2K-JPG` | https://ambientcg.com/a/Metal009 |
| Metal049A | Metal049A | 2K | `materials/metal_silver/acg_Metal049A_2K-JPG` | https://ambientcg.com/a/Metal049A |
| Metal038 | Metal038 | 2K | `materials/metal_silver/acg_Metal038_2K-JPG` | https://ambientcg.com/a/Metal038 |
| Marble016 | Marble016 | 2K | `materials/stone_dark/acg_Marble016_2K-JPG` | https://ambientcg.com/a/Marble016 |
| Clay005 | Clay005 | 2K | `materials/paper_clay/acg_Clay005_2K-JPG` | https://ambientcg.com/a/Clay005 |
| Paper001 | Paper001 | 2K | `materials/paper_clay/acg_Paper001_2K-JPG` | https://ambientcg.com/a/Paper001 |

## 2. CC0 — Poly Haven (출처 표기 불필요)

라이선스: https://polyhaven.com/license  ·  사이트 전체 자산 CC0 (텍스처·HDRI·모델).

| 자산ID | 해상도 | 경로 | 작성자 | 출처URL |
|---|---|---|---|---|
| slate_floor | 2K | `materials/stone_dark/ph_slate_floor_2K` | Dimitrios Savva | https://polyhaven.com/a/slate_floor |
| slab_tiles | 2K | `materials/stone_dark/ph_slab_tiles_2K` | Dario Barresi; Dimitrios Savva | https://polyhaven.com/a/slab_tiles |
| asphalt_02 | 2K | `materials/concrete_asphalt/ph_asphalt_02_2K` | Rob Tuytel | https://polyhaven.com/a/asphalt_02 |
| concrete_floor_worn_001 | 2K | `materials/concrete_asphalt/ph_concrete_floor_worn_001_2K` | Dimitrios Savva; Rico Cilliers | https://polyhaven.com/a/concrete_floor_worn_001 |
| white_plaster_02 | 2K | `materials/paper_clay/ph_white_plaster_02_2K` | Rob Tuytel | https://polyhaven.com/a/white_plaster_02 |
| studio_small_09 | 4K | `hdri/studio/ph_studio_small_09_4K.hdr` | Sergej Majboroda | https://polyhaven.com/a/studio_small_09 |
| studio_small_09 | 2K | `hdri/studio/ph_studio_small_09_2K.hdr` | Sergej Majboroda | https://polyhaven.com/a/studio_small_09 |
| monochrome_studio_02 | 4K | `hdri/studio/ph_monochrome_studio_02_4K.hdr` | Grzegorz Wronkowski | https://polyhaven.com/a/monochrome_studio_02 |
| monochrome_studio_02 | 2K | `hdri/studio/ph_monochrome_studio_02_2K.hdr` | Grzegorz Wronkowski | https://polyhaven.com/a/monochrome_studio_02 |
| shanghai_bund | 4K | `hdri/city_night/ph_shanghai_bund_4K.hdr` | Greg Zaal | https://polyhaven.com/a/shanghai_bund |
| shanghai_bund | 2K | `hdri/city_night/ph_shanghai_bund_2K.hdr` | Greg Zaal | https://polyhaven.com/a/shanghai_bund |
| hansaplatz | 4K | `hdri/city_night/ph_hansaplatz_4K.hdr` | Greg Zaal | https://polyhaven.com/a/hansaplatz |
| hansaplatz | 2K | `hdri/city_night/ph_hansaplatz_2K.hdr` | Greg Zaal | https://polyhaven.com/a/hansaplatz |
| wide_street_01 | 4K | `hdri/city_day/ph_wide_street_01_4K.hdr` | Sergej Majboroda | https://polyhaven.com/a/wide_street_01 |
| wide_street_01 | 2K | `hdri/city_day/ph_wide_street_01_2K.hdr` | Sergej Majboroda | https://polyhaven.com/a/wide_street_01 |

## 3. CC BY 4.0 — 출처 표기 필수 (2차 도입 예정, 현재 없음)

2차(Sketchfab CC-BY 소품)를 받을 때 아래 템플릿 형식으로 이 파일에 추가합니다:

```
이 영상에는 다음 CC BY 4.0 자산이 사용되었습니다.
- "<모델명>" by <제작자> — <Sketchfab URL>
```

## 4. 라이선스 페이지 스냅샷

- `license_snapshots/2026-12-18_polyhaven_license.html` — https://polyhaven.com/license (2026-12-18, 66034 bytes, sha256 `1a4427ba1e29db22...`)
- `license_snapshots/2026-12-18_ambientcg_license.html` — https://ambientcg.com/license (2026-12-18, 34349 bytes, sha256 `86d690c1384e979c...`)
````

## 5. 폴더 구조·경로 확인

- 모든 쓰기 경로가 `D:\tools\3d-studio` 아래인지 확인: **OK** (`C:` 미사용)
- `assets/materials/<group>/...` (PBR 15종), `assets/hdri/<group>/...` (HDRI 10파일), `assets/_raw/` (원본 zip·API JSON), `assets/_licenses/` (기록)
- 원본 zip 보관: `assets/_raw/acg_<ID>_2K-JPG/` (10개)

## 6. 참고·주의

- 카탈로그 5-3 1차 목록은 HDRI 5종을 **4K hdr** 로 적고 있고, 지시서 요약은 "2K HDRI 4종" 이라 둘 중 어느 쪽이든 충족되도록 HDRI 5종의 **4K + 2K .hdr 를 모두** 받았습니다(파일 10개).
- ambientCG 는 공식 체크섬을 제공하지 않아 API 가 알려 준 크기, zip `testzip()`, zip CRC 해제 일치, 파일 시그니처, Pillow 디코드로 검증했습니다.
- Poly Haven 은 파일 API 의 `size`·`md5` 를 그대로 대조했습니다.
- 다운로드일 기준 라이선스 페이지 스냅샷을 `_licenses/license_snapshots/` 에 저장했습니다.

## 7. 다음 단계 (1줄)

2차: Sketchfab CC-BY 4.0 금융 소품(Fine Gold Bar·Money Set·Calculator 등) glTF/GLB 도입 + CREDITS.md CC-BY 절 추가.

RESULT {"acg":10,"assets":20,"bytes":400568227,"csv_rows":25,"failures":0,"files":142,"ok":true,"ph_hdri":5,"ph_tex":5,"seconds":61.7}
