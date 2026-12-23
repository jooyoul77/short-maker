# CLI-Anything · Forma(=Sculta) 블렌더 기능 조사 (읽기 전용)

- 조사일 2026-12-24 / 요청 #7995650544 / 설치·실행·기존 Blender 환경 변경 **없음** (GitHub API로 README·SECURITY·ROADMAP·메타만 열람)
- 출처 영상: youtube.com/shorts/FlAXIGkhP0Q (AI씬 TOP10 중 블렌더 관련만)

## 0. 먼저 바로잡을 사실
- `wrong-nebula/forma` 는 **현재 `wrong-nebula/sculta` 로 이름이 바뀐 저장소**다(forma 주소가 301 이동). 설명: "1.2MB pure-Rust 3D modeling engine for AI agents, an independent alternative to headless Blender".
- 영상의 ★8,255는 옛 수치. 지금은 ★36,732 / fork 2,819 / 열린 이슈 210 (생성 2026-12-02, 마지막 푸시 12-23).
- 영상 표현("Cycles급 렌더·물리 시뮬")은 **README·ROADMAP 으로 확인되지 않는다.** 아래 §2 참고.

## 1. CLI-Anything (HKUDS/CLI-Anything)
| 항목 | 내용 |
|---|---|
| 실체 | 소프트웨어마다 "에이전트용 CLI 하니스"를 생성/모아둔 저장소. 블렌더는 `blender/agent-harness/`(BLENDER.md, cli_anything) |
| 블렌더 방식 | **JSON 장면 기술 → `bpy` 스크립트 생성 → `blender --background --python`** 실행. 즉 우리가 이미 쓰는 headless bpy를 한 겹 감싼 래퍼 |
| 기능 범위 | 장면·오브젝트·재질(Principled)·모디파이어 8종(subsurf/mirror/array/bevel/solidify/decimate/boolean/smooth)·조명/카메라·키프레임·렌더 프리셋 7종(Cycles/EEVEE/Workbench)·undo/redo |
| 규모·신뢰 | ★75,533, Apache-2.0, 조직(HKUDS) 계정, 2026-03 생성, 이슈 446건, 최근 푸시 11-20 |
| 보안 | SECURITY.md가 스스로 "프롬프트 인젝션된 에이전트가 조작된 인자를 넘길 수 있음"을 위협으로 명시. 완화는 허용목록·`abspath` 정규화 수준. **경로 샌드박스(루트 제한)는 없음** → 에이전트가 임의 경로에 쓰기 가능 |
| 우리 대비 이점 | 거의 없음. 우리는 이미 bpy를 직접 쓰고 `3D_BUILDING_SPEC.md`/`blender-chanok-recipes` 규격이 있다. JSON 중간층은 모디파이어 8종 한도에 묶여 레시피(베벨·서브디브·어레이 조합)보다 표현력이 낮다 |
| 중복 | 높음 (headless bpy + 우리 레시피와 중복) |

## 2. Forma → Sculta (wrong-nebula/sculta)
| 항목 | 내용 |
|---|---|
| 실체 | Rust 단일 바이너리(~1.7MB, WASM ~0.8MB). **다면체 모델링 + CSG 불리언 + 간이 렌더** 엔진. CLI·MCP(도구 4개)·npm(`sculta-3d`) |
| 모델링 | `box \| bevel \| shell \| cut` 식 파이프 언어, 2D 스케치→extrude, loft/sweep/thread, 서브디브, 의미 선택자, `assert` 계약, lint |
| 렌더 | **제로 GPU 스튜디오 렌더(SSAO-lite+실루엣, 4뷰 PNG ~3ms)** — 프리뷰/블루프린트용. **Cycles급 PBR·HDRI·레이트레이싱 아님.** ROADMAP에도 "Headless PBR/EEVEE-style renderer"가 **앞으로 할 일**로 적혀 있음 |
| 물리 | 시뮬(강체·유체·천) 기능 확인 불가. 있는 것은 정적 충돌/간격 검사(`clearance`, `swing_clear`) 뿐 |
| 내보내기 | glb/gltf/obj/stl/3mf/ply/usdz/fbx/step 등 20종. `.blend` 는 **로컬 Blender 브리지(`BLENDER_BIN`)** 에 의존 — 즉 Blender 완전 대체 아님 |
| 성능 주장 | cold-start 1,307ms→15ms(77~89배), 토큰 3.5배 절감, 메모리 6~14MB. **자체 벤치(저자 수치), 제3자 검증 없음** |
| 라이선스 | **GPL-3.0** (생성물 glb/png는 영향 없음. 소스를 우리 코드에 링크·수정 배포할 때만 전염. CLI 외부 호출은 안전) |
| 신뢰성 | 개인 계정(가입 2026-02, 66 repo, 팔로워 856), 기여자 30명+(`claude` 봇 14커밋 포함 → AI 보조 개발 비중 큼), 이슈 210건. 릴리스 v0.4.7까지 SHA-256 제공, npm provenance 주장 |
| 보안 주의 | ① README에 "`sculta.cc` 등 비공식 다운로드 사이트는 무관" 경고 → **사칭/가짜 배포처 존재**, 별 수 급증 저장소라 악성 사칭 위험 높음 ② "에이전트에게 `curl … agent-setup.md` 읽고 설치하게 하라"는 안내는 **원격 문서를 에이전트가 실행하는 인젝션 경로** → 따라 하지 말 것 ③ MCP는 `--root` 지정 안 하면 파일 접근 무제한, CLI는 `--no-fs` 권장 |
| 별 급증 | 3주 만에 3.6만 ★ → 홍보·바이럴 가능성. 별 수만으로 신뢰 판단 금지 |

## 3. 3자 비교
| 기준 | 기존 Blender headless bpy / Blender MCP | CLI-Anything(blender) | Sculta(구 Forma) |
|---|---|---|---|
| 본질 | Blender 본체 전 기능 | bpy 래퍼(JSON→bpy) | 독립 Rust 모델러(Blender 불필요) |
| 설치 크기 | 약 1GB | Blender + 파이썬 패키지 | 1.7MB |
| 기동 속도 | 느림(~1.3s+) | Blender와 동일 | 수십 ms |
| 렌더 품질 | Cycles/EEVEE 최상 | Blender와 동일 | 간이 프리뷰만 |
| 재질·HDRI·PBR | 완전 | Principled 위주 | 기본 PBR 값만 glb에 담음 |
| 물리·시뮬 | 있음 | 없음(래핑 안 함) | 없음(정적 검사만) |
| 모디파이어/레시피 | 전부 | 8종 | 자체 연산 세트 |
| 우리 규격(3D_BUILDING_SPEC) 호환 | 현행 | 가능하나 이득 없음 | 규격 수치 재구현 필요 |
| 라이선스 | GPL | Apache-2.0 | GPL-3.0 |
| 보안 | 로컬 스크립트, 통제 가능 | 경로 샌드박스 없음 | `--root`/`--no-fs` 제공(옵션) |
| 성숙도 | 20년+ | 이슈 446 | 3주, 이슈 210 |

## 4. 판정
- **CLI-Anything(blender): 보류(도입 안 함).** 이미 있는 headless bpy 대비 이점이 없고 모디파이어 표현력만 줄어든다. 임의 경로 쓰기 위험도 그대로. 다른 소프트웨어용 하니스(OBS 등)가 필요해질 때만 재검토.
- **Sculta(Forma): 조건부 보류 → "격리 샌드박스 시범" 후보.** 영상의 "Cycles급" 주장은 근거 없음, 최종 렌더 용도는 불가. 다만 **초고속 블로킹/Draft(박스·불리언·창 배열의 형태 검증, glb 출력, 4뷰 PNG)** 용도로는 가치가 있다. 우리 3D 건물 작업의 "창 비율·층 Array·옥탑 구성이 맞는지" 시안 단계에서 15ms 급 반복이 가능하면 이득이다.
- 시범을 한다면(주열님 지시 시에만): ① GitHub Releases의 SHA-256 검증된 v0.4.7 바이너리만, 비공식 사이트·`curl|실행` 금지 ② 격리 폴더에서 `--no-fs` 또는 `--root` 제한, 네트워크 없이 ③ 기존 Blender 환경·`studio/.venv` 미접촉 ④ 성공 기준: `3D_BUILDING_SPEC.md` 수치대로 건물 블로킹을 만들어 glb로 Blender에 임포트했을 때 오차 없음, 시안 반복 시간이 Blender 대비 단축.
- 최종 렌더·재질·조명은 계속 Blender(Cycles/EEVEE). Sculta는 Draft 전용.

## 5. 한계
- 코드 정독·실행 검증은 하지 않음(요청 범위). 성능 수치는 저자 주장. Sculta의 PBR 재질 세부와 시뮬 부재는 README·ROADMAP 기준 판단이며, `docs/reference/` 전체는 읽지 않았다.
