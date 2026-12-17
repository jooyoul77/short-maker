# #394 Three.js + Remotion 3D 경제 차트 스모크 (`Econ3D`)

목적: `studio/fusion/remotion`(Remotion 4.0.550)에 **Three.js 실시간 3D 무대** 1개(`Econ3D`)를 이식하고,
집 PC 헤드리스 크롬(RTX 4070)에서 **검은 화면·떨림 없이** 8초 MP4 + 스틸컷 4장이 실제로 나오는지 확인한다.
성격은 **실험**이다 — 방송 품질 완성본이 아니라 "우리 렌더 환경에서 WebGL 3D 가 통과하는가"를 재는 스모크다.

- 설계·검수·테스트 계약: 클로드(이 문서 + `tests/test_three3d_394.py` + `docs/specs/394_coder_tasks/*.txt`)
- 구현: `python -m studio.fallback_coder` 무료 5단 체인(청크당 1회, `--cloud-first`)
- 실행: 직행 스크립트 레인 `DIRECT_SCRIPT: scripts/three3d_smoke.py` (**클로드·무료 LLM 호출 0원** 구간)
- 설치 위치: **`D:\` 드라이브만** (주열님 지시 2026-12-17). `C:\` 사용 금지.

## 1. 왜 `@remotion/three` 가 아니라 순수 `three` 인가

| 후보 | 판정 | 이유 |
|---|---|---|
| `@remotion/three` (+ `@react-three/fiber`, `@react-three/drei`) | ✗ | 버전 3중 결합(remotion 4.0.550 ↔ R3F 8.x ↔ three 0.1xx). 하나만 어긋나도 `tsc`·번들 전체가 깨지고, 우리 `FusionVideo`(569프레임 방송 렌더)를 같이 위험에 넣는다. |
| **순수 `three` + `<canvas>` 수동 제어** | ✓ | 의존성 `three` + `@types/three` 2개뿐. Remotion 은 프레임마다 `useCurrentFrame()` 을 주고 우리가 `renderer.render()` 1회만 부르면 된다. 실패 지점이 적고, 실험 코드가 `src/three3d/` 안에 격리된다. |
| CSS 3D / SVG 가짜 3D | ✗ | 이 실험의 질문(WebGL 헤드리스 렌더)에 답하지 못한다. |

`remotion`·`@remotion/cli`·`react` 버전은 **손대지 않는다**(`package.json` 의 기존 고정값 유지). 추가만 한다:
`three@0.187.0`(`dependencies`), `@types/three@0.187.0`(`devDependencies`) — `--save-exact`.

## 2. 프레임 계약

| 항목 | 값 |
|---|---|
| 컴포지션 id | `Econ3D` (기존 `FusionVideo` 는 그대로 둔다) |
| 크기·fps | 1920×1080 · 30fps |
| 길이 | **240프레임 = 8.0초** |
| props | **없음**(`defaultProps` 없이 `data.ts` 상수만 사용) — CLI 실패 지점을 줄인다 |
| 결정성 | `Math.random`·`Date.now`·`requestAnimationFrame`·`setInterval` **금지**. 모든 애니메이션은 `frame` 의 함수 |
| 폰트 | `"Malgun Gothic", "Noto Sans KR", sans-serif` (집 PC = Windows 시스템 폰트). `public/fonts` 는 gitignore 이므로 **의존 금지** |

## 3. 파일 지도

| 경로 | 역할 |
|---|---|
| `studio/fusion/remotion/src/three3d/data.ts` | 팔레트·시리즈·길이 상수(단일 진실) |
| `studio/fusion/remotion/src/three3d/EconStage3D.tsx` | `<canvas>` + `WebGLRenderer` + 씬 구성 + 프레임별 `draw()` |
| `studio/fusion/remotion/src/three3d/Econ3DVideo.tsx` | `AbsoluteFill` 무대 위 2D 오버레이(태그·제목·종가 카드·샘플 표기) |
| `studio/fusion/remotion/src/Root.tsx` | `Econ3D` 컴포지션 등록(3줄 추가) |
| `scripts/three3d_smoke.py` | 설치(D:) → `tsc --noEmit` → 스틸 4장 → 렌더 → 게이트 → 드라이브 복사 → `RESULT` 1줄 |
| `studio/direct_lane.py` | `ALLOWED_SCRIPTS["scripts/three3d_smoke.py"]` 등록(0원 직행) |
| `tests/test_three3d_394.py` | 계약 테스트(node·네트워크 0) |

## 4. 씬 사양 (경제 뉴스 톤 = 다크 방송국 무대)

브랜드 락(`#392` 경제 = 네이비 `#0B1220` / 골드 `#F5C451` / 레드 `#FF4D4F`)을 그대로 쓴다.

- 배경 `#0B1220`, 안개(fog) 18~46 으로 뒤를 눌러 숫자만 뜨게.
- 바닥: 60×60 평면(`#141C2B`, `roughness 0.75`), 그림자 받음. 그 위 옅은 격자(투명도 0.35).
- 기둥 8개(최근 8거래일): `BoxGeometry(0.85, 1, 0.85)` 를 `scale.y` 로 키운다.
  높이 매핑 `h = 1.5 + (v - 1340) * 5/16` → 1,350 → 4.63 / 1,356 → 6.50.
  마지막 기둥만 레드 `#FF4D4F`(상승 강조), 나머지는 골드 `#F5C451`.
  금속도 0.55 · 거칠기 0.32 · `emissive` 같은 색(강도 0.35).
- 숫자 라벨: 기둥마다 `CanvasTexture` 스프라이트(`1,350` 형식, 512×192 캔버스, 골드 글자).
  마지막 라벨은 `1,356원` 으로 크게. 기둥 꼭대기 + 0.75 위를 따라간다.
- 조명: `AmbientLight(0x8899bb, 0.55)` + `DirectionalLight(0xfff2d6, 2.4)`(위치 7,13,9, 그림자 1024)
  + 마지막 기둥 위 `PointLight(#FF4D4F, 20, 18, 2)`. `shadowMap = PCFSoftShadowMap`,
  `toneMapping = ACESFilmicToneMapping`, `outputColorSpace = SRGBColorSpace`.
- 카메라: 42° 원근, 위치를 프레임 0→240 에 걸쳐 (9.2, 6.8, 15.2) → (6.4, 4.6, 12.6) 로 천천히 밀고,
  `lookAt(0, 3.1, 0)`. 궤도 성분은 `sin(t*PI) * 0.8` 정도만(떨림 방지 = 완만한 단조 이동).
- 애니메이션: 기둥 성장(각 기둥 6프레임 간격, 45프레임 동안 ease-out), 라벨 페이드(60프레임부터 18프레임),
  마지막 기둥 강조 펄스(170프레임부터, `emissiveIntensity 1.6±0.4`, 주기 6프레임).
- 2D 오버레이(내용은 `data.ts` 상수): 좌상단 태그 `숫자로 읽는 세상`,
  제목 `원/달러, 8거래일`, 우하단 종가 카드 `1,356원` + `▲ 6원`,
  좌하단 **`샘플 데이터 · 실측 아님 · 3D 실험 #394`**.

> 샘플 수치(`SERIES`)는 1,350 → 1,356 사이의 **실험용 가짜 값**이다. 화면에 "실측 아님"을 반드시 남긴다.

## 5. Remotion ↔ three 수명 규칙 (깨지면 검은 화면)

1. `delayRender("econ3d")` 를 `useState(() => delayRender(...))` 로 **렌더 본문에서 1회** 잡는다.
2. `useEffect` #1: `canvas` 로 `WebGLRenderer({canvas, antialias:true, preserveDrawingBuffer:true, alpha:false})`
   → `setPixelRatio(1)` → `setSize(width, height, false)` → 씬 조립. cleanup 에서 `renderer.dispose()` +
   `scene.traverse(dispose geometry/material/texture)`.
3. `useEffect` #2(`[frame]`): `stage.draw(frame)` **직후** `continueRender(handle)`.
4. `requestAnimationFrame` 금지 — Remotion 이 프레임을 밀어 준다. 스스로 돌리면 렌더가 멈춘다.
5. 캔버스 CSS 크기 = `width/height` props 그대로(레터박스·스케일 왜곡 방지).

## 6. 렌더 경로 (집 PC)

```bat
cd /d D:\shorts-maker
set npm_config_cache=D:\cache\npm
set TMP=D:\cache\tmp
studio\.venv\Scripts\python.exe scripts\three3d_smoke.py --drive-dir "G:/내 드라이브/shorts-queue/3d_exp"
```

`scripts/three3d_smoke.py` 가 순서대로:

1. **D: 강제**: 저장소 루트·`node_modules`·npm 캐시가 모두 `D:\` 인지 확인. 하나라도 `C:\` 면 **즉시 실패**(exit 3).
2. `npm install --no-audit --no-fund --save-exact three@0.187.0 @types/three@0.187.0`
   (`cwd = studio/fusion/remotion`, `npm_config_cache=D:\cache\npm`, `TMP/TEMP=D:\cache\tmp`).
   크롬 헤드리스 셸도 `node_modules/.remotion`(= D:)로만 받는다.
3. `npx tsc --noEmit` (기존 `FusionVideo` 포함 전체 프로젝트 — 하나라도 깨지면 실패).
4. 스틸 4장: `npx remotion still src/index.ts Econ3D <png> --frame=0|45|120|210 --concurrency=1`.
5. 렌더: `npx remotion render src/index.ts Econ3D <mp4> --concurrency=1 --muted --codec=h264 --overwrite`,
   GL 은 `--gl=angle` → `--gl=swangle` → (플래그 없음) 순서로 재시도(기존 `studio/fusion/gpu.py` 규칙과 동일).
   **`--concurrency=1` 고정** — WebGL 컨텍스트를 여러 탭이 동시에 잡으면 검은 화면·컨텍스트 손실이 난다.
6. 게이트 N1~N6(§7) → 드라이브 복사 → `RESULT {…}` 1줄.

산출물(로컬): `out/three3d/394/econ3d_394.mp4`, `out/three3d/394/econ3d_394_f{000,045,120,210}.png`,
`out/three3d/394/econ3d_394_result.json`.
산출물(드라이브): `G:\내 드라이브\shorts-queue\3d_exp\` 같은 이름 그대로.

## 7. 게이트 (이 실험 전용, 기존 G1~G13 과 별개)

기존 `G5`(밀도 18%)는 **밝은 방송 화면** 기준이라 다크 3D 무대에 그대로 쓰면 정상 렌더도 떨어진다.
그래서 이 실험은 "검은 화면·정지 화면"만 잡는 자체 게이트를 쓴다.

| id | 검사 | 통과 조건 |
|---|---|---|
| N1 | dims | `1920x1080`, `30/1`, 프레임 수 **240±1** |
| N2 | black | `blackdetect=d=0.1:pix_th=0.03` 구간 **0개** |
| N3 | luma | 스틸 4장 평균 밝기 `10 ≤ mean ≤ 150` |
| N4 | flat | 스틸 4장 표준편차 `std ≥ 8` (단색·검은 화면 배제) |
| N5 | accent | 골드(`#F5C451`) + 레드(`#FF4D4F`) 근접 픽셀 비율 **최대 ≥ 0.2%** |
| N6 | motion | 프레임 0 ↔ 45 평균 절대차 `≥ 1.0` (정지 화면 배제) |

색 근접 판정은 BGR 각 채널 ±26. `cv2` 가 없으면 ffmpeg `signalstats` 로 N3·N4 만 대신하고 `RESULT.gate.mode` 에 적는다.

## 8. 실패 시 판단 순서

1. `tsc` 오류 → 코더 청크를 고친다(코드 직접 타이핑 금지, §0).
2. `--gl=angle` 에서 검은 화면인데 `swangle` 에서 통과 → **GPU 가속 실패**로 기록하고 통과로 인정(느리지만 정상). `RESULT.gl` 에 실제 모드.
3. 세 모드 모두 검은 화면 → `renderer.render` 누락 / `continueRender` 누락 / 캔버스 크기 0 중 하나다. 스틸 1장(`--frame=120`)만 다시 떠서 좁힌다.
4. `npm install` 이 `C:\` 를 쓰려 하면 즉시 중단(주열님 지시 위반). `npm_config_cache`·`TMP`·`TEMP` 를 env 로 고정한다.

## 9. 롤백

`git revert <보고서 sha>` — 실험 코드는 `src/three3d/`·`scripts/three3d_smoke.py`·`tests/test_three3d_394.py`·
`docs/specs/394_*` 에만 있고 기존 `FusionVideo` 경로는 건드리지 않는다(`Root.tsx` 3줄 추가뿐).

## 10. 실주행 기록 (2026-12-17 1차)

- `npm install`(D:\cache\npm) 과 `tsc --noEmit` 은 **통과**했다.
- 스틸 단계에서 실패: 명령이 `npx still ...` 으로 나가 npm 의 `still` 패키지가 돌았다(`Missing required arguments: o`).
  Remotion CLI 는 **`npx remotion still|render`** 이다. 이 실수는 `still_args`/`render_args` 에 `remotion` 토큰이 빠진 설계 누락이었고,
  1차 테스트가 `still[0] == "still"` 만 봐서 놓쳤다. → T13 청크로 고치고 테스트를 `[:2] == ["remotion","still"]` 로 조인다.
- 교훈: 외부 CLI 인자 계약은 **바이너리 이름까지** 테스트로 고정한다.

## 11. 다음 확장 1줄 메모

`오늘의 리빙픽` 3D 세트장은 이 `EconStage3D` 골격(평면 바닥 + 박스 소품 + 스프라이트 라벨 + 단조 카메라)에
Blockbench `.glb` 로더를 붙이면 그대로 확장된다 — 단 `.glb` 는 3~12MB 이므로 `public/`(gitignore)에 두고
`staticFile()` 로 읽어야 저장소가 무거워지지 않는다.

## 12. 결과 (실측, 2026-12-17)

| 항목 | 값 |
|---|---|
| 렌더 | `econ3d_394.mp4` 3,085,287B · 1920×1080 · 30fps · **240프레임(=8.0s)** · h264 |
| GL | **`--gl=angle` 1회 시도로 통과**(GPU/ANGLE-D3D11). swangle·플래그없음 재시도 불필요 |
| 게이트 | N1~N6 6/6 통과 · blackdetect **0구간** · 프레임0↔45 평균차 14.3 |
| 속도 | 설치(캐시 후) 1.0s · 스틸 4장+렌더 포함 전체 **약 48~51초** |
| 프레임 안정 | 240프레임 연속 diff 평균 0.286·최대 0.913, **0 diff 프레임 없음**(떨림·정지 없음) |
| 설치 위치 | `D:\shorts-maker` · `npm_config_cache=D:\cache\npm` · `D:\cache\tmp` |
| 스틸 | `_f000/_f045/_f120/_f210.png` 190~237KB (3차 기준) |

**구도 3회 반복**: 1차는 오른쪽 기둥·라벨 화면 밖 + 카드 겹침 → 2차 카메라 후퇴·라벨 축소·엇갈이 →
3차 차트 좌측 정렬 + 카드 패널(`rgba(11,18,32,0.82)`). 3차에서 겹침 0.

**비용**: 구현·수정 5회 모두 무료 체인(`fallback_coder`). 클로드 직접 구현 0줄.
직행 레인은 구동 중 워커에서 아직 라우팅되지 않아(#392 와 동일) 주문을 클로드가 집었다 — 워커 주문 6건 합계 **$1.09**
(구현 7턴 $0.21 · 1차 스모크 3턴 $0.15 · T14 실패 2턴 $0.13 · T13+스모크 6턴 $0.18 · T14a/b+스모크 12턴 $0.24 · T15+스모크 7턴 $0.18).
모두 오케스트레이션 턴이고, 코드는 무료 체인이 썼다.

