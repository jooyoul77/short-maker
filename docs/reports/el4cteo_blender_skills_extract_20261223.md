# EL4CTEO/blender-skills + MCP for Blender 점검·발췌 (2026-12-24)

읽기 전용 점검. 설치·실행·설정 변경 없음. 원격 `install.ps1`/`iex` 실행 안 함(내용만 눈으로 확인).

## 1. EL4CTEO/blender-skills
- 라이선스 MIT, 별 약 7.2천, 마지막 푸시 2026-12-23. 스킬 24종(`skills/*/SKILL.md`) + `run_in_blender.py` 도구.
- 보안: `install.ps1`(131줄)은 문서 헤더상 로컬 복사/junction 설치 방식. CLI JS 에서 `exec/eval/외부 URL` 호출은 grep 으로 안 나옴. 그래도 **설치는 하지 않고** 필요한 문장만 이 노트에 흡수. (정밀 코드 감사는 미실시 — 설치 전 `install.ps1` 전문 정독 필요)
- 버전: 원본은 Blender 5.2+ 기준(5.2 번들 Dynamics 노드 언급). 우리 PC 는 `%APPDATA%\Blender Foundation\Blender\5.2` 설정 폴더만 확인됨 → 5.2 사용 흔적. `blender.exe` 는 흔한 경로(C:\Program Files, D:\)에서 못 찾음 → **실제 설치 경로·버전은 미확인**.

### 천/담요/쿠션 (blender-simulation, blender-clothing)
- 담요·커튼은 **Classic Cloth + 핀 그룹 + 충돌체**. 프리셋 `cotton`·`silk`·`denim`·`leather`·`rubber` (같은 타임스텝에서 밀도·강성 비교).
- 면 크기가 고르고, **주름 파장에 맞는 해상도**가 있어야 부드러운 주름이 나옴(판자처럼 빳빳한 원인 = 저해상도 + 과한 강성). 먼저 저해상도로 시험.
- 관통·떨림: 서브스텝↑, 충돌 마진·솔버 반복 확인, 충돌체 두께 확보. 스케일은 1 unit = 1 m.
- 담요 시작 높이: 매트리스 위 0.35 m 이상에서 낙하 → 베개 위로 접히고 가장자리로 늘어짐(원본 벤치 `bed` 브리프 기준).
- 옷 붙임: `--offset`은 mm 단위 여유(맞는 옷 0.008, 두께 0.003 예시), 바깥층은 점진적으로 늘림.

### 재질 (blender-pbr-materials, references/pbr-values.md)
| 재질 | 색 | Roughness |
|---|---|---|
| 면 천 | 밝기 ≤ 230 | **0.8–1.0 + Sheen 0.3–0.6** |
| 무도장 오크 | (160,120,80) | 0.6–0.8 (니스 0.2 + Coat) |
| 콘크리트 | 130–150 | 0.8–0.95 |
| 가죽 | 임의 | 0.4–0.7 |
| 도자기 | 230–240 | 0.05–0.2 |
- Sheen 은 섬유에 유효. Roughness 는 "마모·오염 같은 이유가 있는 곳에만" 변화를 준다. 큰 변화(거칠기)와 잔 요철(bump)을 분리.
- 노멀/거칠기/메탈 등은 **Non-Color**. Principled 에 AO 입력 없음 → 알베도에 AO 곱 금지.
- 잔 요철은 실제 크기 기준: 100 mm 패치가 500 px 이면 0.4 mm 결은 2 px → 노이즈로 뭉개짐.

### 모서리 베벨 (blender-hardsurface-modeling)
- 가구·소품은 Bevel(각도 제한) + Weighted Normal. `render` 기본 베벨 세그먼트 4, `subd` 는 지원 베벨 + 서브디브 2.
- 선택 베벨: `limit_method = WEIGHT` + `bevel_weight_edge`. 노치 근처 베벨이 사라지면 반경 줄이기.

### 조명·색관리 (blender-lighting-lookdev, blender-rendering)
- 사진 느낌 하이라이트 감쇠 = **AgX**, 제품 확인용 = Khronos PBR Neutral, 그래픽용 = Standard.
- 실내: 창·실내 조명 위치에서 시작, 간접광은 의도적으로 추가, 같은 노출에서 접촉 그림자·구석 밝기·색 번짐 확인.
- 재질 확인 조명: 넓은 소프트 키(위·옆) + 약한 필 + 좁은 백라이트.

### 주방 v4 · 침실 v2 바로 참조
1. 담요/커튼/이불 = Cloth(`cotton`) 시뮬 후 적용, 해상도는 주름 폭 기준, 평면 박스 금지.
2. 천 재질 = Roughness 0.8–1.0 + Sheen 0.3–0.6, 색은 순백 금지(≤230).
3. 나무 가구 Roughness 0.6–0.8(도장은 0.2+Coat), 모든 모서리 베벨 적용.
4. 색관리 AgX, 렌더 전 같은 노출로 구석 밝기 확인.
(기존 `blender-chanok-recipes` 스킬의 쿠션·이불 레시피와 병행. 수치 충돌 시 이 노트의 수치는 "시작값"으로만 사용.)

## 2. MCP for Blender (ahujasid/blender-mcp) 안전 체크리스트
- 기존 설치 여부: `~/.claude.json`·프로젝트 `.mcp.json` 에서 blender 언급 **없음**, Blender 에 애드온 폴더(5.2/…)는 존재하나 MCP 애드온 설치 여부는 미확인 → 설치 금지, 중복 방지를 위해 설치 전 Blender 에서 N 패널 "MCP for Blender" 탭 유무를 확인할 것.
- 안전 플래그(README 확인됨, **적용은 승인 전 미실시**):
  - `BLENDER_MCP_SAFE_MODE=1` — 파일 직접 읽기/쓰기·외부 프로그램 실행·네트워크·잔류 코드 설치 스크립트를 실행 전 차단. 모델링·재질·렌더·저장·임포트는 허용. 지원됨.
  - `DISABLE_TELEMETRY=true` — 텔레메트리는 기본 **opt-in(꺼짐)**이지만 환경변수로 완전 차단 가능. 지원됨.
  - `localhost` 전용 — 애드온 서버는 localhost 만 listen, 기본 포트 9876. `BLENDER_HOST` 기본은 `localhost`(Docker 때만 `host.docker.internal`). 원격 노출(`--host`) 금지. 지원됨.
- 위험: 기본값은 AI 가 Blender 안에서 **임의 Python 실행** 가능 → 설치한다면 반드시 SAFE_MODE=1 로.
- 설치 시 예정 설정(승인 후): `uvx mcp-for-blender` + env `BLENDER_MCP_SAFE_MODE=1`, `DISABLE_TELEMETRY=true`.

## 3. 무료 도구 6종 색인 (README·기억 기반 1줄 요약, 이번에 개별 저장소는 미점검)
| 도구 | 용도 | 시점 |
|---|---|---|
| material-maker | 절차적 PBR 텍스처 제작(천 짜임·나무결) | **지금** (천 CG 티 해결) |
| build123d | 파이썬 CAD, 정확한 치수 가구·건물 부품 | 나중(필요 시) |
| xatlas | 자동 UV 언랩 | 나중(베이크·내보내기 때) |
| autoremesher | 스캔/스컬프트 쿼드 리토폴로지 | 나중 |
| meshoptimizer | 메시 단순화·압축 | 나중(게임/웹용) |
| glTF-Transform | glTF 최적화·텍스처 압축 | 나중(웹 배포) |
