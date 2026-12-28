# 블렌더 AI 무료 MCP·스킬 10개(+1) 도입 판정 (2026-12-28, 읽기·비교 전용)

출처: 블루오울 「블렌더 AI 무료 MCP · 스킬 10개」(youtu.be/Ih4laibSwOo). 설치·기존 코드 수정 없음.
후보 레포는 이번에 직접 열람하지 않았다. 아래는 주문서에 적힌 설명과 기존 보고서(`docs/reports/blender_cli_forma_eval_20261223.md`, `el4cteo_blender_skills_extract_20261223.md`, `docs/notes/blender_reference_backlog.md`)만 근거로 한다.

## 현재 환경 (확인)
- Blender **5.2.6** (`D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe`), 기본 실행은 `--background --python` 헤드리스.
- `studio/blender_kit`: schema·guard·judge·nodekit·extensions·qa_gate 등 4종 방법론. 5.2.6 노드 스키마(Geometry 264·Shader 99)는 이미 추출됨.
- 무인 배치 파이프라인이라, 대화형으로 열린 Blender 를 소켓으로 조종하는 MCP 는 효용이 낮다.

## 판정표
| # | 후보 | 판정 | 1줄 이유 | 라이선스 · Windows 주의 |
|---|---|---|---|---|
| 1 | ahujasid/mcp-for-blender | **패스** | 대화형 소켓 MCP 라 무인 배치에 안 맞고, 기능은 우리 headless bpy + 노드 스키마가 이미 대체한다 | GPL-3.0(코드 흡수 금지) · 임의 코드 실행 포트가 열린다 |
| 2 | EL4CTEO/rust-blender-mcp | **보류** | 배치 200개·롤백·뷰포트 이미지 피드백은 `judge`·`qa_gate` 보강에 쓸 만하다. 다만 MCP 구조라 지금 필요하진 않다 | Apache-2.0 · Rust 바이너리·소켓은 Windows 방화벽·백신 확인이 필요하다. 아이디어(롤백·이미지 피드백)만 이식 검토 |
| 3 | mifsopo1/MifBlender | **패스** | 서버가 비오픈이라 감사할 수 없고, 도구 741개는 우리 스키마에 과하다 | 애드온 MIT / 서버 비공개 · 블랙박스 바이너리 실행은 불가침 정책과 충돌 |
| 4 | ifBars/blender-agent-studio | **보류** | 5.2 LTS 대응은 좋지만 에이전트 UI 계층이라 `studio/worker` 와 역할이 겹친다. 핵심 아이디어만 확인한다 | MIT · 우리 5.2.6 과 호환된다. 설치 전 코드 정독 필요 |
| 5 | Prithvi-Web/cinematic-city-blender | **즉시 도입(기법만)** | 에셋 0개 절차형 도시·재질 49개·소품 35개는 3D 건물 규격과 직접 맞는다. 이미 백로그에 이식 후보 3종(색 랜덤화·안개 후처리·타일 픽셀 QA)을 올려 두었다 | MIT · macOS/Blender 5.3 기준이라 **통째 사용 금지**. 5.2.6 에서 검증하면서 선별 이식하고 `3D_BUILDING_SPEC.md` 수치를 우선한다 |
| 6 | HKUDS/CLI-Anything | **패스** | JSON→bpy→headless 래퍼라 우리가 이미 쓰는 경로를 한 겹 더 감쌀 뿐이다. 12-24 보고서 결론과 같다 | Apache-2.0 · CP949 인코딩 문제(우리는 UTF-8 고정), 5.2 MP4 출력 주의, 보안 문서가 프롬프트 인젝션을 위협으로 명시 |
| 7 | TiElixir/blender-anything | **보류** | 폰 영상으로 실측 3D 를 만들면 실제 매장·소품 복원에 쓸 수 있다. 지금 주문서에는 쓸 곳이 없다 | MIT · 사진측량·GPU 의존이라 렌더 유휴 때만 쓴다. 의존성이 무겁다 |
| 8 | Bochyn/LiDAR-to-CAD | **패스** | LiDAR 스캔→CAD 는 우리 쇼츠 3D 용도(스타일 건물·소품)와 맞지 않는다 | MIT · LiDAR 장비와 CAD 도구가 필요하다 |
| 9 | CharlieDreemur/Anyone3D | **패스** | 이미지→3D 생성인데 고품질은 유료를 권장한다. "무료 1순위" 원칙과 충돌하고, 품질은 기존 무료 체인으로 충분하다 | MIT · 무료 구간은 품질이 낮다. 유료 API 는 금전 컨펌 대상 |
| 10 | voyager-so/physika | **보류** | Jolt 물리는 담요·낙하 소품 등 시뮬을 Blender 밖에서 빠르게 돌릴 때 후보다. 현재 Blender 내장 Cloth/Dynamics 로 충분하다 | MIT/Apache 와 **GPL-3.0 혼재** → 어느 부분이 GPL 인지 확인 전에는 코드 흡수 금지 |
| 11 | manfye/blender-film-making | **보류** | 헤드리스 3D 단편 구성 방식은 `cozy_lofi` 류 장면 파이프라인과 비교할 가치가 있다. 구조 참고만 한다 | MIT · 헤드리스라 Windows 에서 호환성이 좋은 편이지만 5.2.6 검증 전이다 |

## 결론
- **즉시 도입**: 5번 1건(기법 이식만, 통째 설치 아님). 설치·실행 변경은 없고 `docs/notes/blender_reference_backlog.md` 의 이식 후보 3종을 이어서 진행한다.
- **보류(필요가 생기면)**: 2, 4, 7, 10, 11. 다음 정독 순서는 2번(롤백·이미지 피드백 아이디어) → 11번(헤드리스 구성).
- **패스**: 1, 3, 6, 8, 9.
- MCP 계열(1~4)을 안 쓰는 근본 이유: 무인 배치(`--background`)가 기준이고, 소켓 서버는 보안 면(인젝션·원격 실행)만 늘린다.

## 한계 (정직하게)
- 11개 레포의 README·라이선스·최신 상태를 이번에 직접 확인하지 않았다. 주문서 설명과 과거 보고서에 의존한 1차 판정이다. 도입 전에는 해당 레포를 정독해야 한다.
- 초안 표는 `free_chain`(gemini)이 만들었으나 4번 행에서 응답이 잘렸다. 1~3행은 초안을 보정해 썼고, 4~11행은 직접 작성했다.
