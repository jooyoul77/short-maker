# Graphify 코드 지도 (#231)

tree-sitter AST 로 코드 지식 그래프를 만드는 로컬 도구(Apache-2.0). 코드 파싱은 LLM 을 쓰지 않는다. 단, 커뮤니티 이름 붙이기(`cluster-only`)는 로컬 `claude` CLI 가 있으면 그것을 자동으로 써서 **첫 실행에만** 토큰이 든다(아래 실측 참고).

## 설치 (격리)
- 위치 `<레포>\.venv-graphify` (커밋 안 함). **`studio\.venv` 에 설치하지 말 것**(렌더 환경이 깨질 수 있음).
- 버전 `graphify 0.9.129` (패키지명 `graphifyy`), Python 3.14.3.
```
python -m venv .venv-graphify
.venv-graphify\Scripts\python.exe -m pip install graphifyy
.venv-graphify\Scripts\graphify.exe --version
```

## 재생성·갱신
```
cd studio            # 또는 stats_longform
..\.venv-graphify\Scripts\graphify.exe extract . --code-only --exclude graphify-out
..\.venv-graphify\Scripts\graphify.exe cluster-only .            # 커뮤니티 이름까지 붙임(이름 붙이기에만 LLM 사용 가능)
..\.venv-graphify\Scripts\graphify.exe cluster-only . --no-label   # 이름 붙이기 생략 = 완전 0토큰
..\.venv-graphify\Scripts\graphify.exe update .     # 코드가 바뀐 뒤
```
지도가 낡았는지: 리포트의 `Built from commit`(`021699ec`)을 그대로 `git rev-parse HEAD` 와 비교하면 문서만 고쳐도 달라진다. **코드가 바뀌었는지**로 판단하라 — `git log --oneline 021699ec..HEAD -- studio stats_longform` 이 비어 있으면 지도는 최신이고, 뭔가 나오면 그 폴더에서 `update .` (모델 안 씀).

## 조회 (지도 폴더 안에서)
| 명령 | 용도 |
|---|---|
| `graphify query "질문" --budget 600` | 관련 노드 탐색(작게 잡고 잘리면 올린다) |
| `graphify explain "심볼"` | 심볼 설명 |
| `graphify path "A" "B"` | 두 심볼 사이 경로 |
| `graphify god-nodes --top 10` | 연결 많은 핵심 노드 |
| `graphify affected "심볼" --depth 3` | 변경 영향 범위 |

이름이 안 맞으면 종료코드 4(정상).

## 실측 (2026-12-12, 기준 커밋 `021699ec`)
| 폴더 | 코드 파일 | nodes | edges | communities | extract | cluster-only |
|---|---|---|---|---|---|---|
| studio | 85 | 2,260 | 5,417 | 95 | 5초 | 13초 |
| stats_longform | 40 | 456 | 1,049 | 13 | 2초 | 6초 |

- 최종 리포트 `Token cost: 0 input · 0 output`. 다만 **첫 `cluster-only` 때 커뮤니티 이름을 `claude` CLI 로 붙이면서 studio 41,311 / stats_longform 33,746 input 토큰이 들었다**(재실행 시 캐시로 0 표시). 다음에 완전 0토큰으로 하려면 `cluster-only . --no-label` 로 돌린다(커뮤니티 이름은 `Community N` 으로 남지만 AST·의존관계·조회는 그대로다). `claude` 를 PATH 에서 뺀 상태로 돌리는 것도 같은 결과다.
- 사본: `docs/graphify_map/*_GRAPH_REPORT.md`.

## 범위 밖
`ai_gateway/`·`econ_cartoon/` 등은 지도가 없다. 필요하면 `cd ai_gateway` → `extract . --code-only` → `cluster-only .`.

## 커밋 규칙
`graphify-out/`·`.venv-graphify/` 는 커밋하지 않는다(로컬 캐시).
