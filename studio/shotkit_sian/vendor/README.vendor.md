# Vendored: whystrohm/shotkit 3.10.1 (#392)

이 폴더는 [whystrohm/shotkit](https://github.com/whystrohm/shotkit) **v3.10.1**(커밋 `13f5ac9`, "Shotkit 3.10.1 (#37)")의 파일을 **그대로 복사**한 것입니다.
수정하지 않았습니다. 고칠 것이 있으면 원본을 고쳐 다시 복사하거나, `studio/shotkit_sian/` 쪽에서 감싸세요.

## 복사한 파일

| 원본 경로 | 이 폴더 |
|---|---|
| `tools/_shotkit.py` | `tools/_shotkit.py` — 팔레트·타이포·경로 공용 함수 |
| `tools/_template.py` | `tools/_template.py` — preview 템플릿 엔진(`{{#each}}`/`{{#if}}`) |
| `tools/shots-to-html.py` | `tools/shots-to-html.py` — `shots.json`+`text-overlays.json` → `preview.html` |
| `tools/validate_shots.py` | `tools/validate_shots.py` — 스키마·enum·타이밍·참조·브랜드 검증 |
| `skills/storyboard-architect/templates/shots.schema.json` | `skills/.../shots.schema.json` |
| `skills/storyboard-architect/templates/text-overlays.schema.json` | `skills/.../text-overlays.schema.json` |
| `skills/storyboard-architect/templates/run.schema.json` | `skills/.../run.schema.json` |
| `skills/storyboard-html-preview/templates/preview.html.tpl` | `skills/.../preview.html.tpl` |
| `skills/storyboard-html-preview/templates/styles.css.tpl` | `skills/.../styles.css.tpl` |
| `skills/storyboard-html-preview/templates/print.css.tpl` | `skills/.../print.css.tpl` |
| `skills/storyboard-html-preview/templates/sketch.js.tpl` | `skills/.../sketch.js.tpl` |
| `skills/storyboard-html-preview/templates/card.html.tpl` | `skills/.../card.html.tpl` |
| `skills/visual-prompt-forge/adapters/_capabilities.json` | `skills/.../_capabilities.json` — `check_assets` 생성기 id 표 |

`board.html.tpl`(Canvas 보드, 113KB)은 이 저장소에서 쓰지 않아 복사하지 않았습니다. 필요해지면 같은 방법으로 추가하세요.

`tools/` 안의 모듈은 서로를 `from _shotkit import ...` 로 찾으므로 **`tools/` 가 `sys.path` 에 있어야** 합니다.
`studio/shotkit_sian/pipeline.py` 가 그렇게 넣고 불러옵니다. `REPO_ROOT` 는 이 `vendor/` 폴더라서
`skills/...` 경로가 그대로 맞습니다(원본과 같은 배치).

## 의존성

- 표준 라이브러리만: `_shotkit.py`, `_template.py`, `shots-to-html.py`
- `validate_shots.py`: `jsonschema` (없으면 `studio/shotkit_sian` 이 내장 검사로 대체하고 결과에 `validator: "builtin"` 이라고 적습니다)

## 라이선스

Apache License 2.0. 원문 `LICENSE`, 저작권 고지 `NOTICE` 를 함께 두었습니다.
Shotkit/WhyStrohm 이름에 대한 상표권은 부여되지 않습니다(NOTICE 참고).
