# Blender 실사 프리셋 (apt_living_v4 · weathering_alley_v3 통과 수치)
Blender 5.2.6 · Cycles · OptiX. 스크립트: `scripts/mbuild_apt_living_real_v4.py`(실내), `scripts/weathering_alley_v3.py`(야외 웨더링). 1초 재사용 = 이 파일의 상수만 복사.

## 렌더·색
- Cycles 256spp(실내)/125spp(야외), `max_bounces` 12/6, adaptive threshold 0.005, GPU OPTIX.
- OIDN: `denoiser=OPENIMAGEDENOISE`, `denoising_input_passes=RGB_ALBEDO_NORMAL`, `denoising_prefilter=ACCURATE`, `denoising_use_gpu=True`.
- 뷰: `AgX` + Look `AgX - Base Contrast`, 노출 = 라이트모드값 −0.15. (5.x 는 Look 이름이 없을 수 있음 → 곡선 폴백)
- 출력: 2560×1440 PNG 16bit, compression 15.

## 조명(실내 낮)
- 벽·천장 알베도 ×0.72 (Mix MULTIPLY 노드), 햇빛(SUN) energy ×2.2 → 창가 명암 대비.
- 접촉 AO: 모든 Principled 재질의 Base Color 에 `ShaderNodeAmbientOcclusion`(Distance 0.35, samples 8) 을 Mix 0.8 로 곱함. 발광·반투명 재질은 제외.

## Compositor (5.2 API)
- RGB Curves(합성) 점: (0.22,0.17)(0.5,0.49)(0.78,0.83).
- Glare 는 속성이 아니라 **입력 소켓**: `inputs["Type"]='Fog Glow'`, Quality 'High', Threshold 1.0, Strength 0.18, Size 0.55.
- 그레인: `CompositorNodeTexture` 는 5.2 에 없음 → `ShaderNodeTexNoise`(Scale 900, Detail 0) → `ShaderNodeMix` OVERLAY Factor 0.06.
- 노드 그룹은 `sc.compositing_node_group` (구 `node_tree` 아님).

## 웨더링 바닥(야외)
- 바닥 알베도 틴트 0.11 (v2 0.38). 3단 마스크: Wet Edge(어둡게 ×0.42, 노이즈 0.30~0.46) → 젖은 콘크리트(Rough 0.45, 0.44~0.54) → 웅덩이(Rough 0.07, 0.60~0.63, 색 0.02/0.028/0.034).
- **바닥에는 Sheen 주지 않는다**(이끼 시인이 스침각에서 흰 번짐을 만듦 — 바닥이 하얗게 날아간 원인).
- 한계: 끝이 밝은 하늘이면 웅덩이/젖은 면 반사가 흰색이 됨 → 하늘 쪽 world Strength 를 낮추거나 골목 끝에 어두운 구조물 추가 필요(다음 개선).

## 조명·접지 보정 (apt_living v5, 주열님 지시 2026-12-25)
- **가짜 발광 금지**: 발광(Emission) 갓·스콘스는 반드시 짝이 되는 실제 Point/Area/Spot 광원(2700~3000K)을 같은 위치에 두고 갓의 그림자 차단(`visible_shadow=False`)을 풀어 벽·천장에 번짐과 감쇠가 생기게 한다. 광원이 없으면 Emission 0.
- **카펫 두께+Contact AO**: 카펫은 실제 두께(20~25mm)+모서리 베벨로 만들고 그 위 가구 다리는 카펫 윗면 z 에 밀착, 바닥·카펫 재질에 Distance 0.10 의 2차 AO 를 더해 다리 밑·카펫 가장자리 접촉 그림자를 강화한다.

## 물·웅덩이 셰이더 3요소 (#8048814843, `scripts/weathering_alley_v4.py` 실전 적용 2026-12-25)
Principled BSDF 하나로 물을 만든다(웅덩이 마스크 `pm` 안에서만 작동).
1. **IOR 1.33**: 바닥 재질 `IOR` 를 `pm` 으로 1.45→1.33 혼합(물 굴절률). 스침각 프레넬 반사가 물답게 강해진다.
2. **깊이별 색 흡수**: `depth` = 웅덩이 노이즈(0.62~0.74 램프). 얕은 곳 (0.045,0.060,0.060) 청록 → 깊은 곳 (0.003,0.016,0.020) 어두운 청록. 순수 검정/회색 거울 금지.
3. **흐르는 Noise Bump 잔물결**: 노이즈 Scale 38·Detail 4·Stretch (1,7,1)(골목 진행 방향으로 길게) → Bump(Distance 0.01), Strength = `pm`×0.35 로 웅덩이 안에서만. 기존 콘크리트 Bump 뒤에 체인.
- Roughness 는 기존 0.07 유지(잔물결은 노멀로만 표현). 한계: 끝이 밝은 하늘이면 여전히 흰 반사(위 '웨더링 바닥' 한계 참조).

## 화가의 빛·질감 원칙 체크 (#8049374598) — 렌더 전 자가 점검
- [ ] **빛은 한 방향·한 색온도 주광 + 반대편 약한 보색 보조광**(중간톤이 죽지 않게). 모든 방향에서 균일하게 밝히지 않는다.
- [ ] **명암 3단(밝음·중간·그림자) 안에 가장 밝은 점은 한 곳**: 시선 유도점에만 하이라이트·대비를 몰아준다.
- [ ] **질감은 '사용 흔적'으로**: 모서리 마모·접촉부 오염·얼룩 같은 큰 변화 → 중간 → 미세 노이즈 순(3스케일). 균일한 노이즈 1겹 금지.
- [ ] **그림자색은 검정이 아니라 보색 쪽으로 약간 차가운 색**, 반사광(바운스)이 닿는 면은 주변 색을 머금게 한다.
- [ ] **완벽 금지**: 평면에 미세한 높낮이·약간 틀어진 가구·먼지 같은 비대칭을 최소 1곳.
- 참고: 원 지시(#8049374598) 원문이 저장소에 없어 위 5항은 일반 회화 원칙으로 정리한 점검표다. 원문과 다르면 주열님 확인 후 교체.

## 신규 씬 제작 시 Blender 방법론 4종 (정식 경로 `studio/blender_kit/`, #8058002605)
원본 실험본 `Test/blender_lab_v2/` 는 기존 씬 호환용으로 유지. **신규 씬부터** 아래 순서로 쓴다(`from studio.blender_kit import schema, guard, judge, nodekit, log_event`).
1. **스키마** — 노드/소켓을 코드에 쓰기 전 `schema.has_socket(tree, node, socket)`·`schema.sockets(...)` 로 존재 확인(없는 소켓 추측 금지).
2. **가드** — 빌드 전 `g = guard.Guard()`(기본 `data/acceptance.yaml` 보호), 빌드 후 `guard.check_scene(측정값, g)`. 기준표가 바뀌면 자동 원복 + 실패. 기준표는 씬 작업 중 수정 금지.
3. **심판(0원)** — 렌더 후 `judge.judge_image(png, out.json)`(gemma4:12b → qwen3-vl:8b 폴백, `judge.overexposed_ratio` 로 과노출 측정값 제공). verdict `ERROR` 는 통과 아님. GPU 렌더 중엔 돌리지 않는다.
4. **nodekit** — `nodekit.use()` 후 `library.shapes`/`materials`/`scatter` 블록 임포트(Blender 파이썬 안에서만 실행, bpy 필요).
5. 끝에 `log_event("scene_build", "pass"|"fail", task_id=...)` → `logs/process_events.jsonl` (`domain: blender`).
검증: `studio\.venv\Scripts\python.exe -m pytest tests\test_blender_kit.py -q`.

## 통합 호출표: 맵 → 캐릭터 → 디테일 → 스키마/가드/2단 QA (#8058847618)
검증 완료 확장 7종은 `studio/blender_kit/data/extensions.json` 에 등록(`from studio.blender_kit import extensions as ext`; `ext.list_ext(stage)`·`ext.get(id)`·`ext.verify()`). 원본은 `Test/` 에 그대로 두며 경로만 연결한다. Blender 5.2.6 LTS, 사용자 설정 무변경(격리 설치). 기존 씬·발행 큐는 건드리지 않는다.

| 순서 | 확장 | 용도 | 호출·근거 |
|---|---|---|---|
| 1 맵 | `proggen_maps` | 가상 도시·던전·충돌체/navmesh GLB | `Test/blender_game_stack/smoke_proggen.py` → `out/procgen_maps.glb` |
| 1 맵 | `maptocity` | 실제 지도 OSM 4×4km | `src/dist/maptocity-1.0.0.zip`. **© OpenStreetMap contributors (ODbL) 출처 표기 필수** |
| 2 캐릭터 | `mpfb2` | CC0 52본 Mixamo 리그 | `sh Test/blender_game_stack/mpfb2/run.sh`, 리타게팅 `docs/mpfb2_gemx_retarget.md`(절차 설계만, 실출력 미검증) |
| 3 디테일 | `realworn` | 웅덩이·Wet film·마모 | `Test/blender_detail_pack/load_test.py` |
| 3 디테일 | `livepbr` | 870+ CC0 PBR | 같음 |
| 3 디테일 | `grit` | 트림·데칼·베벨 (43/43 PASS) | `blender_manifest.toml` 확장 |
| 3 디테일 | `open_painter` | 텍스처 페인팅 | `load_test.py` |
| 4 검증 | 스키마 → 가드 → 2단 QA | 위 "방법론 4종" + `qa_gate`(수치→스틸 심판) | `schema.has_socket` → `guard.check_scene` → `qa_gate` |

주의: GPL 코드(MPFB2·Grit·Open Painter)는 애드온 배포 시에만 영향. 외부 공개 발행은 별도 1탭 컨펌.

## 영구 규칙: 지름길·대체 금지 & 원작 1:1 대조 (주열님 승인 2026-12-25, #8060722476 `Froggie` 재발 방지)
1. **`no_substitution`**: 지시한 도구·에셋·노드(`Open Painter`, 실제 캐릭터/소품, Blender 내부 컴포지팅)를 임의로 대체(`구체 대용`, `PIL 후처리`, `Noise Texture` 땜빵)하지 않는다. 막히면 **"완료 + 한계 기재" 금지 → `FAIL(blocked)` 로 즉시 중단·보고**(reason_code `shortcut_substitution`).
2. **`ref_compare_required`**: 참고 영상/사진이 있는 작업은 **원작 최종 컷 1장 vs 내 결과물**을 나란히 붙인 비교시트(`_compare.png`)를 반드시 만든다. 스틸 단독 발송 금지. 불일치는 `ref_mismatch`.
3. 게이트: `python -m studio.blender_kit.qa_gate run 씬.blend 스틸.png --ref 원작.png --require-addon open_painter --no-pil-post`. 기록은 `logs/process_events.jsonl`(`domain: blender`). 씬에서 PIL 후처리를 썼다면 씬 커스텀 속성 `pil_post=True` 로 선언한다(숨기면 규칙 위반).

## 영구 규칙: Blender 8단계 체크포인트 (주열님 승인 2026-12-25, #8061135349)
1. 모든 신규 3D 씬은 **`1.blockout → 2.model → 3.color → 4.texture → 5.materials → 6.sky → 7.sun → 8.air`** 8단계로 분리해서 만든다. 단계 건너뛰기·합치기 금지.
2. **단계마다 스틸 1장을 텔레그램으로 발송(3줄 설명 캡션 포함)하고, 주열님 OK 가 오기 전엔 다음 단계에 들어가지 않는다.** 참고 영상이 있으면 그 스틸은 원작 비교시트(`NN_단계_compare.png`)로 보낸다(위 `ref_compare_required`).
3. 각 단계는 앞 단계 `.blend` 를 이어받되, 그 단계 범위 밖 작업(예: blockout 에서 색·질감·조명)은 하지 않는다.
4. 첫 적용: `Froggie` — `Test/blender_froggie_8step/`(스크립트 `s1_blockout.py`·`s1_compare.py`), 산출물 `D:\shorts_preview\blender_froggie_8step\`.
