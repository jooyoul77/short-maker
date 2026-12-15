# #345 Gortex 연동 + deep-research + 애니메이션 3종 보고서

실행: 2026-12-15 (집 PC, Windows). 리포 코드 0줄 · 렌더 0회 · 업로드 0회 · `pip`/`npm` 설치 0회 · `queue/` add 0회.

## 1. HEAD
- 시작 `087d1a6a7091d771e8e30b9d0cfc573eab67faa9` (`git pull --ff-only` = Already up to date, 트리: `?? kits/` 뿐)
- 끝: 커밋 `docs(345): Gortex 연동 + deep-research·애니메이션 3종 스킬 설치 보고서` (sha 는 RESULT 줄·`git log` 참고)

## 2. Gortex 설치
- `gortex version` → `gortex v0.64.13+d98824b` (commit d98824b, built 2026-12-09T00:52:05Z, go1.27.3, windows/amd64)
- exe: `C:\Users\ohjoo\AppData\Local\Programs\gortex\gortex.exe` · **330,849,792 bytes(316 MB, 폴더 전체)** · 설치 **39초**(zip 다운로드+sha256 검증 ok+사용자 PATH 추가)
- installer 끝에 `daemon status` 가 소켓 오류를 낸 것은 데몬이 아직 안 떠서 나온 정상 메시지.
- `install --dry-run` 계획: `"path"` 45건. 실제 결과 **43 created · 2 merged**(지시서 실측 47 과 약간 다름).
- 최종 플래그: `gortex install --agents=claude-code --no-hooks --no-claude-md`
- `doctor`: `$BK/doctor1.json`(백업 폴더)에 저장. claude-code 감지·`.mcp.json` 은 리포 안 init 전이라 missing 으로 표시됨.
- `telemetry status`: disabled (default), 전송 endpoint 없음.

## 3. Claude Code 연동
- MCP 키: 지시서 가정(`~/.claude.json`)과 달리 **`~/.claude/.claude.json` 의 `mcpServers` = `['gortex']`** 에 등록됨(`~/.claude.json` 의 mcpServers 는 `[]`). 데몬 시작 전 `claude mcp list` 는 gortex `Failed to connect`, 데몬 기동 후 정상 동작은 새 세션에서 확인 필요(미확인).
- 스킬 **21** · 명령 **20** · 서브에이전트 **2** · `settings.json` allow **11** — 기대와 일치.
- `~/.claude/CLAUDE.md` = 8 bytes(`@RTK.md`) 그대로, `gortex` 문자열 0건 → **지시문 꺼짐 확인**.
- 훅: 설치 안 함(`--no-hooks`). `~/.claude/settings.json` 에 hooks 키가 있으나 설치 전부터 있던 기존 항목이며 gortex 훅 아님(내용 미출력·미수정). 

## 4. daemon · track · init
- daemon: pid 39100, `state ready (warmup 0s)`
- `gortex track 'D:\shorts-maker'` → **20초**. `gortex status`: `shorts-maker (1426 files, 32831 nodes, 123786 edges)`
- `init` 플래그: `--yes --agents=claude-code --no-hooks --no-skills --lsp-build-trust off`
- 리포에 생긴 것: `.claude/settings.json`(permissions 11) · `.gortex/`(자체 `.gitignore`). `.mcp.json` 은 `skip`(user scope 등록) → **없음**. `CLAUDE.md`·`AGENTS.md` **무변경**(`gortex_init_guidance.diff` = 0줄, 복원 불필요).

## 5. 간섭 점검
- `studio/` 변경 **0**
- `.git/hooks`: sample 외 훅 없음. `githook status` → `post-commit exists: false, managed: false`
- `git pull --ff-only` → `Already up to date.`
- **스모크: `claude -p "ok" --max-turns 1` exit 0 · 4초 → worker_smoke ok.** 단 출력에 `Ignoring 11 permissions.allow entries from .claude/settings.json: this workspace has not been trusted` 경고가 나왔다(리포 안 `.claude/settings.json` 은 신뢰 전엔 무시됨 — 무해. 사용자 레벨 allow 는 정상).
- `.gitignore` 추가: `.claude/`, `.gortex/` (+ 주석 1줄, 앞 빈 줄 1줄)
- 참고: `queue/state.json` 변경은 워커 몫이라 건드리지 않음. `kits/` 는 커밋 금지 대상이라 push 때 로컬 exclude 로 제외.

## 6. 스킬 3+1
| 이름 | 경로 | SKILL.md bytes | sha256(LF 기준) | 파일 수 | 라이선스 |
|---|---|---|---|---|---|
| deep-research | `~/.claude/skills/deep-research` | 2,200 | `8a6281487e06c65348a51eb0862b1f1782c8355cf1ceece096350f66acd86b8e` (일치) | 1 | Apache-2.0 |
| graph | `~/.claude/skills/graph` | 5,249 | `2c08305b…129a` (일치) | 5 | MIT |
| map-route | `~/.claude/skills/map-route` | 4,618 | `f0fa4a7f…8860` (일치) | 5 | MIT |
| minimal-graphics | `~/.claude/skills/minimal-graphics` | 6,065 | `47e585da…110e` (일치) | 8 | MIT |

- 클론 HEAD `69c71171ca152d95c4d45d2dba6fb2f0ac34e3c9` (기대와 일치), demolab 커밋 고정 URL 로 받음.
- **CRLF 주의**: Windows git(`core.autocrlf=true`)이 클론 중 줄바꿈을 CRLF 로 바꿔 디스크 bytes 가 5,347 / 4,705 / 6,167(render.py 10,850) 로 커졌다. `\r` 제거 후에는 bytes·sha256 이 기대값과 **완전 일치**(내용 동일). 스킬 동작에는 영향 없음으로 판단하나 render.py 실행은 검증 안 함.
- `render.py` 세 스킬 해시 **1가지**(동일).
- `--check`: `ready: true` — python 3.14.3 · playwright true · browser chrome · ffmpeg(WinGet Gyan 9.1). 설치한 것 없음.
- 기존 폴더가 없어 `.bak345` 는 생기지 않음. `.bak343`·`.bak344` 없음.

## 7. 토큰·주의
- gortex 스킬 21개 description 줄 합계 **약 1,463 bytes**(`description:` 접두 포함, 지시서 실측 1,165 와 다소 차이). 새 4스킬 description 합계는 지시서 실측 857 bytes.
- 지시문 프로필: core 4,316 / localization 3,589 / full 7,645 bytes. **이번엔 껐다.** 켜기: `gortex install --agents=claude-code --no-hooks` 또는 `gortex instructions switch localization`.
- 훅을 켤 땐 `--hook-mode enrich`(기본 `deny` 는 워커의 Read/Grep 을 막는다).
- 커뮤니티 라우팅·생성 스킬은 검토 후 `gortex init --yes --agents=claude-code`(인자 없이).
- **map-route**: OpenStreetMap/Nominatim/OSRM attribution(ODbL) 줄을 영상에서 지우지 않는다.
- `gortex query symbol find_queue --index 'D:\shorts-maker'` → ID `shorts-maker/studio/worker.py::find_queue`(worker.py:122) 조회 ok, `query deps` 도 결과 반환 → **query ok**. `gortex savings` = `No source-reading tool calls recorded yet.`(정상).

## 8. 안 건드린 것 · 미확인 · 다음 한 줄
- 안 건드린 것: 렌더·업로드·`blog_auto`·`queue`·`studio/`·`#343`/`#344` 스킬·`CLAUDE.md`/`AGENTS.md`·`.env`.
- 미확인: 새 클로드 세션에서 gortex MCP 도구가 실제로 연결·호출되는지, `.claude/settings.json` 신뢰 경고를 끌지(워커 무인 세션은 무시되므로 영향 없음), 스킬 렌더 실제 동작.
- 다음 턴: "새 세션에서 gortex MCP 도구 호출·`gortex savings` 를 확인하고, `/graph` 스킬로 샘플 1컷 렌더해 CRLF 영향이 없는지 본다."

`RESULT {"gortex":{"version":"v0.64.13+d98824b","path":"C:\\Users\\ohjoo\\AppData\\Local\\Programs\\gortex\\gortex.exe","install":"ok","skills":21,"commands":20,"agents":2,"allow":11,"user_claude_md":"absent","hooks":"none","daemon":"ok","track":"ok","init":"ok","query":"ok"},"repo":{"claude_md":"unchanged","agents_md":"unchanged","mcp_json":"absent","githooks":"none","pull_ff_only":"ok","worker_smoke":"ok","smoke_sec":4,"gitignore":"ok"},"deep_research":{"skill_md":"ok","bytes":2200,"sha256":"8a6281487e06c65348a51eb0862b1f1782c8355cf1ceece096350f66acd86b8e"},"animate":{"clone_head":"69c71171ca152d95c4d45d2dba6fb2f0ac34e3c9","graph":"ok","map_route":"ok","minimal_graphics":"ok","render_ready":"true","missing":"none"},"report":"ok","commit":"see git log"}`
