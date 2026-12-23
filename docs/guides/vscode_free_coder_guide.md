# VS Code 무료 코딩 비서 (Cline + 로컬 Ollama) 1장 가이드

**설치됨**: Cline (`saoudrizwan.claude-dev` v4.1.30). 선택 이유: 파일 수정 diff 승인·터미널 명령 승인 흐름이 Claude Code와 가장 비슷하고, Ollama·OpenAI 호환 API를 기본 지원하며 구독이 필요 없습니다.
**접근 제외**: 저장소 루트 `.clineignore` 가 환경변수 파일·`queue/`·`hard_rule_guard*`·토큰/secret 파일을 막습니다.

## 켜기·단축키
- 왼쪽 막대 Cline 아이콘 클릭 (또는 `Ctrl+Shift+P` → `Cline: Open In New Tab`)
- 에디터에서 코드 선택 → 우클릭 → `Add to Cline` / `Fix with Cline`
- 대화창 `@` 로 파일·폴더 첨부, 하단 `Plan`(계획만) / `Act`(실행) 토글
- **Auto-approve 는 전부 OFF 로 두세요.** 수정·명령마다 승인 버튼이 뜹니다.

## 최초 1회 설정 (톱니바퀴 → API Provider)
1. Provider `Ollama`, Base URL `http://localhost:11434`
2. 모델 `my-coder:latest` (기본, 도구 호출 지원, 0원). 대안 `qwen3:14b`, `qwen2.5-coder:14b`, `gemma4:12b`
3. Context window 를 `32768` 로 지정
- 설치 확인된 모델: qwen3-vl:8b, my-coder, qwen2.5-coder:14b, qwen3:14b, qwen3.5:9b, gemma4:12b

## 모델 전환
- 톱니바퀴 → Provider 변경. 무료 API는 `OpenAI Compatible` 로 Base URL 만 바꿔 쓰고, 키는 **설정창에 직접 입력**합니다(VS Code 비밀 저장소에 보관, 파일·git 에 남지 않음).
  - Gemini: `https://generativelanguage.googleapis.com/v1beta/openai/`
  - Groq: `https://api.groq.com/openai/v1`
  - OpenRouter: `https://openrouter.ai/api/v1`
  - NVIDIA NIM: `https://integrate.api.nvidia.com/v1`

## 첫 대화 예시
1. `@Test/vscode_coder_smoke/slug.py 에 슬러그 길이 제한(최대 40자) 옵션을 추가하고 테스트도 고쳐줘`
2. `이 폴더에서 pytest 돌려보고 실패 원인만 설명해줘 (수정은 하지 마)` (Plan 모드)
3. `@docs/guides/vscode_free_coder_guide.md 오타만 고쳐줘`

## 안 될 때
- 응답 없음: `ollama list` 로 서버 확인 → 안 되면 `ollama serve`
- 도구 호출 실패·엉뚱한 출력: 새 작업 시작, 모델을 `my-coder` 로 변경, Context 값 확인
- 너무 느림: GPU 렌더 중인지 확인(렌더와 동시 사용 금지), 또는 무료 API 로 전환
- 확장 꼬임: `code --uninstall-extension saoudrizwan.claude-dev` 후 재설치
- 본진 코드 수정은 반드시 diff 를 읽고 승인. 의심되면 `git restore` 로 되돌립니다.

## (선택) DeskDive 수동 연결 — 기본 OFF
화면을 보고 마우스·키보드를 대신 움직이는 도구입니다. **자동 연결은 하지 않습니다.** 필요할 때만 아래 스니펫을 직접 복사해 켭니다. (평가: `docs/reports/deskdive_eval_20261224.md`, 보안 게이트 조건부 통과)

### 안전 수칙 (3줄)
1. 금융·계정·결제 창은 모두 닫고 실행한다.
2. 위험 클릭 확인(Confirm) 버튼을 켜 둔다. `DESKDIVE_SKIP_PERMISSIONS` 는 절대 설정하지 않는다.
3. 이상하면 마우스·키보드를 바로 움직여 정지시킨다.

### 준비
- 바이너리: `D:\shorts-maker\Test\deskdive\bin\deskdive.exe` (v0.4.2, PATH 등록 없음)
- 처음엔 `deskdive.exe --version`, `--help` 만. `deskdive connect ...` 는 설정 파일을 자동 수정하므로 **쓰지 않는다**(아래처럼 손으로 등록).
- MCP 모드에선 화면 캡처가 연결한 호스트(모델)로 넘어간다. 로컬 Ollama 모델이 아니면 외부 전송으로 본다. GPU 렌더 중엔 금지.

### Cline / Roo Code (`cline_mcp_settings.json` / `mcp_settings.json`) — 기본 `disabled: true`
```jsonc
{
  "mcpServers": {
    "deskdive": {
      "command": "D:\\shorts-maker\\Test\\deskdive\\bin\\deskdive.exe",
      "args": ["mcp"],
      "disabled": true   // 쓸 때만 false 로 바꾸고, 끝나면 다시 true
    }
  }
}
```

### OpenCode (`opencode.json`) — 기본 `enabled: false`
```jsonc
{
  "mcp": {
    "deskdive": {
      "type": "local",
      "command": ["D:\\shorts-maker\\Test\\deskdive\\bin\\deskdive.exe", "mcp"],
      "enabled": false   // 쓸 때만 true
    }
  }
}
```
Aider 는 MCP 를 지원하지 않아 연결 대상이 아닙니다.

### 해제
스니펫의 `disabled`/`enabled` 를 원복하고 코딩기를 재시작합니다.
