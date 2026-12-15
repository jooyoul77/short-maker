# #346 shot-director + Three.js 스킬 14종 설치 보고서

## 1. HEAD
- 시작 HEAD `d870330c7ce1994626b3d3cae1a337a68126f9f2` (pull --ff-only: Already up to date)
- 끝 HEAD: 아래 RESULT 의 commit 참고(보고서 커밋 직후 값). 시작 시 트리 clean.

## 2. 설치 표 (경로 `%USERPROFILE%\.claude\skills\`)
클론 HEAD: cinematic-skills `0e5b3fe575740cd022d9ffdec7b7568684c885a5` · threejs-skills `0e181866f095b5f06d005133876e926515390d95`

| 이름 | SKILL.md bytes | sha256(12) | 파일 수 | 라이선스 | desc bytes |
|---|---|---|---|---|---|
| shot-director | 7016 | c47525f6c0a4 | 9 | MIT | 628 |
| threejs-animation | 21367 | 0ab1b79cb977 | 1 | MIT | 241 |
| threejs-asset-pipeline | 18013 | 25ca0a26ce01 | 1 | MIT | 298 |
| threejs-fundamentals | 23598 | cb6a0db8f05b | 1 | MIT | 300 |
| threejs-geometry | 25372 | c29c1568cb56 | 1 | MIT | 293 |
| threejs-interaction | 22313 | 46f60f3235aa | 1 | MIT | 282 |
| threejs-lighting | 23467 | f12faf79625a | 1 | MIT | 263 |
| threejs-loaders | 22165 | ddf6ed2d7dfc | 1 | MIT | 292 |
| threejs-materials | 26722 | 7d17cefac801 | 1 | MIT | 281 |
| threejs-performance | 25315 | dacbf6a43ed2 | 1 | MIT | 300 |
| threejs-postprocessing | 27097 | 0063f5f544215 | 1 | MIT | 295 |
| threejs-react-three-fiber | 30002 | 07c0f09516df | 1 | MIT | 278 |
| threejs-shaders | 26503 | 8dc55ed6cc34 | 1 | MIT | 298 |
| threejs-textures | 22589 | 43b4fde95cf9 | 1 | MIT | 294 |

shot-director 의 references 8개 파일도 bytes·sha256 모두 §1-4 기대값과 일치. MIT 고지는 `~/.claude/backup-346/LICENSE_*.txt` 에 보관.

## 3. 검증
- skills_before 31 → skills_after 45 (+14).
- 14개 전부 bytes·sha256 일치(all_match yes). CRLF 발생 없음(보정 불필요).
- 프론트매터 `name:` = 폴더명 14/14 일치.
- `.bak346` 생성 없음(충돌 없었음).

## 4. 스모크
- skill_smoke: rc 0, 4초. 출력 원문: `shot-director, threejs-animation, threejs-asset-pipeline, threejs-fundamentals, threejs-geometry, threejs-interaction, threejs-lighting, threejs-loaders, threejs-materials, threejs-performance, threejs-postprocessing, threejs-react-three-fiber, threejs-shaders, threejs-textures` (14개 전부 노출)
- worker_smoke: ok, rc 0, 3초. (참고: 이 워크스페이스는 trust dialog 미수락이라 settings.json 의 permissions.allow 11개가 무시된다는 경고가 나왔다.)

## 5. 토큰
- 새 스킬 description 합 4,343 bytes(≈1,086토큰)/세션 (shot-director 628 + threejs 3,715).
- 영상 3D 배경에 안 쓰일 수 있는 3종: react-three-fiber 278 · interaction 282 · asset-pipeline 298.
- 끄는 법: `mv ~/.claude/skills/threejs-react-three-fiber ~/.claude/skills/threejs-react-three-fiber.off`

## 6. 쓰는 법
- 영상 기획 지시서 맨 위에 `shot-director 로 6층 샷리스트 먼저 쓰고 그다음 코드` 한 줄.
- three.js 예제는 r186 기준(`three@0.186`, `Clock`→`Timer`, `RGBELoader`→`HDRLoader`). 기존 코드·CDN 핀과 버전이 다르면 맞출 것.
- 스킬은 집 PC 클로드(`claude` CLI·워커)에만 있고 금떵이(피클) 쪽에는 없다.
- `still-to-film`(29파일/968KB, torch·transformers·Node·hyperframes 필요)은 설치하지 않았다. 설치 여부는 주열님 결정.

## 7. 안 건드린 것 · 미확인 · 다음
- 안 건드림: apple-design·diagram-design·last30days·graph·map-route·minimal-graphics·gortex-*·studio/·queue/·CLAUDE.md·AGENTS.md. 렌더·업로드·npx/pip/npm 0회.
- 미확인: 실제 영상 기획 세션에서 shot-director 가 자동 로드되는지(지연 로드).
- 시작 시 skills 개수가 문서 예상(21+7=28)과 달리 31이었다(기존 폴더 3개 추가 존재, 변경 없음).
- 다음 턴: 다음 영상 지시서에 shot-director 한 줄을 넣어 실사용 확인.

RESULT {"cinematic":{"head":"0e5b3fe5…","skill":"shot-director","skill_md":"ok","bytes":7016,"sha256":"c47525f6…","files":9},"threejs":{"head":"0e181866…","skills":13,"all_match":"yes","mismatch":[],"desc_bytes":3715},"skills":{"before":31,"after":45,"delta":14,"bak346":"none"},"smoke":{"skill":"ok","skill_sec":4,"worker":"ok","worker_sec":3},"report":"ok","commit":"(커밋 후 git log 참고)"}
