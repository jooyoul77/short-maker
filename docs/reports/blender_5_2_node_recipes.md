# Blender 5.2.6 LTS 노드·조명 레시피북 (Test 전용)

> **블렌더 작업(`npr_pilot_*` 등) 전에 이 문서를 먼저 읽고, 아래 노드 이름·소켓·수치를 그대로 쓴다.** 기억에 의존해 옛 이름(`MixRGB`, `Musgrave`, `Composite`, `BLENDER_EEVEE_NEXT` 등)을 쓰지 않는다.
> 근거: 실제 `bpy` 덤프(`scripts/blender_recipes/dump_recipes.py`) + 실렌더 검증(`verify_recipes.py`, 결과 `D:\shared_assets\blender_renders\recipe_verify.png`). 실행 `D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe -b --factory-startup --python <스크립트> -- <출력>`.

## 0. 출처·라이선스
| 파일 | 라이선스 | 용도 |
|---|---|---|
| `eevee/archiviz/archiviz.blend` (Marek Moravec) | **CC0** | 소형 인테리어 라이트·머티리얼 수치 |
| `eevee/mr_elephant/mr_elephant.blend` (Glenn Melenhorst) | **CC-BY-ND (데모 공유 전용)** | 수치 열람만. **재배포·수정본 공개 금지**, `.blend` 는 `D:\shared_assets\blender_sources\demo_files\`(커밋 금지) |
| `shared_assets\blender_sources` CC0 모델·머티리얼 | CC0 | 소품(상세 `blender_studio_sources.md`) |
- 덤프 JSON: `demo_files\dump\{api,archiviz,elephant}.json`. 공식 데모 중 NPR 전용(Shader to RGB 사용) `.blend` 는 없어 NPR 수치는 §3 자체 검증 레시피를 쓴다.

## 1. 5.2.6 에서 달라진 점 (4.x→5.x, 실측)
| 항목 | 옛 방식 | 5.2.6 실제 |
|---|---|---|
| EEVEE 엔진 ID | `BLENDER_EEVEE_NEXT` | **`BLENDER_EEVEE`** (이것만 존재, Cycles 는 애드온 로드 시) |
| 컴포지터 | `scene.use_nodes`, `scene.node_tree`, `CompositorNodeComposite` | **`scene.compositing_node_group = bpy.data.node_groups.new("c","CompositorNodeTree")`**, 출력은 `ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")` + **`NodeGroupOutput`**. `CompositorNodeComposite`·`MixRGB` 없음 |
| Glare 설정 | `glare_type`, `threshold` 등 노드 속성 | **전부 입력 소켓**: `inputs["Type"].default_value="Bloom"` (문자열 메뉴), `Threshold`·`Smoothness`·`Strength`·`Size`·`Saturation`·`Tint`·`Quality` |
| Glare 메뉴 값 | — | Type: `Bloom/Fog Glow/Streaks/Simple Star/Ghosts/Sun Beams/Kernel` (기본 `Streaks`). Quality: `High/Medium/Low` |
| ColorBalance | 노드 속성 | `inputs["Type"]`=`Lift/Gamma/Gain` 또는 `White Point`(※`Offset/Power/Slope` 문자열은 거부됨). 소켓 `Base/Color Lift·Gamma·Gain`, `Input/Output Temperature·Tint` |
| 컴포지터 믹스 | `CompositorNodeMixRGB` | 범용 **`ShaderNodeMix`**(`data_type`·`blend_type`) 사용 |
| 셰이더 믹스 | `ShaderNodeMixRGB` | **`ShaderNodeMix`**: 소켓 이름이 `A`/`B` 로 중복 → **identifier 로 찾기** (`Factor_Float`, `A_Color`, `B_Color`, `Result_Color`). `nodes["x"].inputs["A_Color"]` 는 KeyError |
| Musgrave·Glossy | `ShaderNodeTexMusgrave`, `ShaderNodeBsdfGlossy` | **삭제됨** → `ShaderNodeTexNoise`(`Detail`·`Roughness`·`Lacunarity`·`Offset`·`Gain`, noise_type 로 흡수), Principled(`Metallic`) |
| 머티리얼 | `m.use_nodes=True` | 동작하나 **6.0 제거 예정 경고**. 새 코드도 당분간 사용 가능(경고 무시), 메모만 남김 |
| 머티리얼 블렌드 | `blend_method` | `surface_render_method` = `DITHERED`(기본)/`BLENDED`. 투명 유리는 `BLENDED` |
| EEVEE 설정 | `use_bloom`·`use_gtao`·`use_ssr` | **없음**(Bloom=컴포지터 Glare). `use_raytracing`, `ray_tracing_method`(SCREEN), `use_fast_gi`, `fast_gi_method`, `fast_gi_ray_count`, `taa_render_samples`, `volumetric_samples/tile_size`, `bokeh_max_size`, `light_threshold`, `shadow_ray_count/step_count`, `gi_diffuse_bounces` |
| 색 관리 | — | `view_transform` 허용값 실측: `Standard / AgX / Filmic / Khronos PBR Neutral / ACES 2.0 / Raw`. Look: `None / Medium Contrast / High Contrast`(※`AgX - Punchy` 등 AgX 전용 Look 은 거부됨) |
| 광원 | — | `light.use_temperature=True; light.temperature=2700`(K), `shadow_soft_size`, Sun `angle`, Spot `spot_size`·`spot_blend`, Area `size`·`spread` |

핵심 셰이더 노드 소켓 (5.2.6 실측)
- `ShaderNodeShaderToRGB`: in `Shader` → out `Color`, `Alpha` (EEVEE 전용)
- `ShaderNodeValToRGB`(ColorRamp): in `Fac` → out `Color`, `Alpha`; `color_ramp.interpolation`(`CONSTANT/LINEAR/EASE`), `elements.new(pos)`
- `ShaderNodeTexNoise`: in `Vector, W, Scale, Detail, Roughness, Lacunarity, Offset, Gain, Distortion` → out `Fac`, `Color`
- `ShaderNodeEmission`: in `Color, Strength`. `ShaderNodeBsdfToon`: `Color, Size, Smooth`(Toon 직접 사용 가능)
- `ShaderNodeBsdfPrincipled`: `Base Color, Metallic, Roughness, IOR, Alpha, Diffuse Roughness, Subsurface Weight/Radius/Scale, Specular IOR Level, Specular Tint, Anisotropic, Transmission Weight, Coat Weight/Roughness/Tint, Sheen Weight/Roughness/Tint, Emission Color/Strength, Thin Film Thickness/IOR` (옛 `Specular`·`Emission` 이름 아님)
- `ShaderNodeVolumeScatter`: `Color, Density, Anisotropy, IOR, Backscatter, Alpha, Diameter`
- `ShaderNodeMapRange`, `ShaderNodeBevel`, `ShaderNodeBump`, `ShaderNodeNormalMap`, `ShaderNodeRGBCurve`(`Fac,Color`), `ShaderNodeHueSaturation`(`Hue,Saturation,Value,Fac,Color`) 존재. `ShaderNodeColorCurve` 는 없음.
- 컴포지터 존재 노드 164종(전수 `api.json`): `Glare, ColorBalance, ColorCorrection, HueSat, HueCorrect, CurveRGB, Exposure, BrightContrast, Blur, BokehBlur, Defocus, Lensdist, Kuwahara, Tonemap, Denoise, AlphaOver, Crop …`. 이름 목록·소켓 전체는 `api.json` 의 `catalog` 에서 확인한다.

## 2. 실제 .blend 에서 뽑은 조명·월드 수치 (참고 상한/하한)
**archiviz (CC0, 실내, Standard→Filmic Medium Contrast, 1920×1080, 64 샘플)**
- 창 Area: 에너지 0.2356(노드/에미션 구동), 크기 0.8, 흰색. 월드 Background **강도 0.5** + HDRI 믹스.
- 스탠드 Spot: **2000 W**, 색 (1.0, 0.88, 0.64) ≈ 3000 K 전구색, `spot_size` 1.20 rad, `spot_blend` 0.15, `shadow_soft_size` 0.1.
- 보조 Spot: 5 W, (0.55,0.45,0.32) 어두운 앰버, size 2.42, blend 1.0 (바닥 은은한 채움).
- 카메라 18 mm / 센서 32 mm, DoF 끔. EEVEE: raytracing ON·SCREEN, fast_gi ON(GLOBAL_ILLUMINATION), bounces 3, volumetric_samples 64.
- 머티리얼 구성: Principled 46 · TexImage 19 · RGBCurve 7 · Sheen(천) 4 → PBR 사실 계열(NPR 아님).

**mr_elephant (CC-BY-ND, 밤 방 분위기, Standard, 64 샘플)** — 수치만 열람
- 따뜻한 점광(오렌지): Point 54 / 300 / 400 / 403 / **5000 W**, 색 (1.0, 0.09~0.54, 0.01~0.37) = 낮은 G·B 로 **채도 높은 주황**, `shadow_soft_size` 0.1~3.5.
- 차가운 대비광: Area **2356 W** (0.24,0.66,1.0) 파랑 size 3.3 / Spot 4000 W (0.53,0.53,1.0) 보랏빛 / Spot 824 W (0.93,0.97,1.0).
- 월드: Background **강도 0.1**(거의 암흑) + **Volume Scatter 밀도 0.02**, anisotropy 0, 색 (0.8,0.8,0.8), diameter 20 → 빛줄기.
- 히어로 카메라: 3.91 mm / 센서 3.55 mm, **DoF ON f/4**, `bokeh_max_size` 2.0.
- 교훈: 따뜻/차가운 색 대비 + 월드 강도 0.1~0.5 + 약한 볼륨 안개가 "분위기" 의 핵심.

**컴포지터**: 두 데모 모두 사용 안 함(`compositing_node_group=None`). Glare/색보정 수치는 §3 의 검증값.

## 3. 검증된 NPR(툰·일러스트) 레시피 — 5.2.6 실렌더 확인
### 3-1. 셀 셰이딩 머티리얼
```
Diffuse BSDF(Color 흰색) → Shader to RGB → RGB to BW(Val) → ColorRamp(Fac)
ColorRamp(CONSTANT) 3단: pos 0.00 (0.45,0.35,0.60) 보라-푸른 그림자
                         pos 0.45 (1.00,0.72,0.55) 살구 중간톤
                         pos 0.80 (1.00,0.95,0.80) 크림 하이라이트
→ ShaderNodeMix(data_type RGBA, blend MULTIPLY, Factor_Float 1.0): A_Color=램프, B_Color=텍스처
→ Emission(Color) → Material Output(Surface)
```
- 텍스처 자리에 `Noise`(`Scale` 6, `Detail` 4) 를 곧바로 `Color` 출력으로 연결하면 **무지개색 얼룩**이 된다(검증 이미지). 종이/수채 결은 **`Fac` 출력**을 BW 로 두고 0.85~1.0 범위로 `MapRange` 해 곱하거나, 생성한 텍스처 이미지(`TexImage`)를 쓴다.
- 계단 경계가 거칠면 ColorRamp 를 `LINEAR` 로 두고 stop 간격을 0.02 로 좁혀 부드러운 컷을 만든다.
### 3-2. 조명
- Sun(저녁 창빛): `energy 3.0`, `color (1.0,0.72,0.45)`, `angle` 5°(=0.087 rad), 회전 X 50° Z 30°.
- Point(전구색): `energy 800`(2.5 m 거리), `use_temperature=True`, `temperature=2700`, `shadow_soft_size 0.1`. **퀄리티는 energy 보다 색 대비가 좌우**(§2 mr_elephant: 따뜻 점광 + 차가운 보라/파랑 보조광).
- 월드: Background Color (0.35,0.28,0.5), Strength 0.6 (보라 앰비언트). 안개는 World `Volume Scatter` Density 0.02 (+ 카메라 `volumetric_*` 기본 유지).
### 3-3. 컴포지터 (Glare Bloom + 색보정)
```python
ng = bpy.data.node_groups.new("comp","CompositorNodeTree"); sc.compositing_node_group = ng
ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = ng.nodes.new("CompositorNodeRLayers"); gl = ng.nodes.new("CompositorNodeGlare")
cb = ng.nodes.new("CompositorNodeColorBalance"); go = ng.nodes.new("NodeGroupOutput")
gl.inputs["Type"].default_value = "Bloom"
gl.inputs["Threshold"].default_value = 0.8; gl.inputs["Strength"].default_value = 0.6
gl.inputs["Size"].default_value = 0.5      # 기본 0.5, Smoothness 0.1, Saturation 1.0
ng.links.new(rl.outputs["Image"], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], cb.inputs["Image"])
ng.links.new(cb.outputs["Image"], go.inputs[0])
```
- 기본값 실측: Glare `Threshold 1.0, Smoothness 0.1, Strength 1.0, Size 0.5, Streaks 4, Fade 0.9, Color Modulation 0.25, Iterations 3`.
- 램프 빛만 번지게 하려면 Threshold 0.8~1.0, 전체 부드러움은 0.5 이하. ColorBalance 는 `Type="Lift/Gamma/Gain"`, `Color Lift`에 푸른 기, `Color Gain` 에 따뜻한 기.
### 3-4. 렌더 설정
- `render.engine="BLENDER_EEVEE"`, `view_transform="Standard"`(NPR 는 색 보존) / 실사 느낌은 `Filmic`+`Medium Contrast`, `taa_render_samples` 32~64, 1080×1920 ≈ 1.6초(RTX 4070 SUPER, pilot_v1 실측).
- 외곽선: `render.use_freestyle=True; render.line_thickness=1.6`, `view_layers[0].use_freestyle=True`.

## 4. 모델 참조 규칙 (필수)
1. 블렌더 스크립트를 쓰기 전에 이 문서 §1 표를 읽는다. 노드·소켓 이름이 불확실하면 `D:\shared_assets\blender_sources\demo_files\dump\api.json` 의 `catalog` 에서 `ShaderNode…`/`CompositorNode…` 항목의 `in`/`out` 을 확인한다(추측 금지).
2. 라이트 수치는 §2·§3-2 를 출발점으로 쓰고, 렌더 후 눈으로 보정한다. 색 대비(따뜻 vs 차가움)를 먼저 만든다.
3. 새 노드 조합을 검증할 때는 `scripts/blender_recipes/verify_recipes.py` 를 복사해 저해상도(540×960) 로 먼저 돌린다.
4. 덤프 갱신: `dump_recipes.py -- out.json api` (노드 카탈로그) / `-- out.json file` (열린 .blend 의 머티리얼·라이트·월드).
5. 참조 연결 위치: `docs/reports/blender_npr_pilot_v1.md` 상단, `scripts/npr_pilot/build_scene_v2.py` 상단 주석, `docs/CLAUDE_DETAIL.md`.

## 5. 한계
- 공식 데모에 Shader to RGB 기반 NPR `.blend` 가 없어 NPR 수치는 pilot_v1/v2 + 이번 검증 렌더로 대체했다.
- `mr_elephant` 는 CC-BY-ND 라 수치만 인용한다.
- 5.2.6 에서만 검증. 다른 버전은 `api.json` 을 다시 덤프한다.
