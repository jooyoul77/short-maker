# GitHub TOP10 알짜 3종 평가 (2026-12-24 작성, 읽기 전용 조사)

> 범위: README·GitHub API·공개 파일만 읽었다. **설치·실행·벤치 측정은 하지 않았다**(Ollama·ComfyUI·GPU 무변경 원칙).
> 따라서 토큰/초·한국어 품질은 **미측정**이다. 아래 수치는 각 README 주장이다.
> 우리 PC: RTX 4070 SUPER 12GB(사용 중 ~1.6GB) / RAM 약 31GB / Ollama 0.40.24.

## 1. 3종 비교표

| 항목 | Strata (Niko1221) | magnitude (magnitudedev) | awesome-design-md (VoltAgent) |
|---|---|---|---|
| 정체 | 로컬 LLM 추론 엔진 + 데스크톱 앱 | 로컬 LLM 추론 엔진 + 앱/CLI | 유명 사이트 DESIGN.md 모음(문서) |
| 언어·라이선스 | C++ · **MIT** | Rust · **Apache-2.0** | 문서 · **MIT** |
| 별/최근 푸시 | 약 6.8만 / 12-23 | 약 2.5만 / 12-23 | 약 14.5만 / 12-21 |
| Windows | 지원(`setup.exe`, PowerShell 설치 스크립트) | 지원(x64/ARM exe, `install.ps1`) | 해당 없음 |
| RTX 4070 12GB | NVIDIA RTX 20~50 공식 지원. 12GiB 카드용 팩(Qwen4-35B-A3B Compact 11.49GB 등) 명시 | NVIDIA 지원. 별도 VRAM 팩 표 없음, 설치 시 기기 프로파일링 후 추천 | - |
| 방식 | MoE 전문가를 VRAM/RAM/SSD에 배치, 자체 양자화 팩(SQ·GSQ-RCO)+드래프터 | 동일 계열(VRAM/RAM/SSD 3단 + 전문가 예측 프리패치, 칩별 커널 자동 튜닝) | - |
| 모델 | 전용 팩 + Unsloth GGUF. 대형 MoE 중심(DeepSeek·Qwen·Hy4 등) | HuggingFace GGUF 중 지원 패밀리 | - |
| API | OpenAI·Anthropic 호환(Claude Code·Codex 연결) | OpenAI 호환(에이전트 원클릭 연결) | - |
| 설치 안전성 | 서명 여부 미확인. 첫 실행 때 엔진을 **추가 다운로드**, `irm … \| iex` 방식 안내 | 설치 스크립트 `curl \| sh`/`irm \| iex` 방식. 서명 미확인 | 마크다운뿐, 실행물 없음 |
| 토큰/초·한국어 | **미측정**(README에 4070 수치 없음) | **미측정**(벤치는 3090·5090 등 타 기기) | - |

## 2. Ollama 대비 (README 주장 + 우리 환경 추론)

- 장점(두 엔진 공통): 12GB VRAM보다 큰 MoE 모델(수십~100GB급)을 RAM·SSD 오프로딩으로 돌릴 수 있다. Ollama(llama.cpp 계열)는 같은 크기에서 레이어 오프로딩이라 MoE에서는 훨씬 느리다는 것이 두 프로젝트의 공통 주장.
- 단점: 신생 프로젝트(버전 0.2.x), 전용 팩 포맷은 생태계 호환이 좁음, 안정성·장기 유지 검증 없음, 한국어 품질은 **모델이 결정**하므로 엔진 교체만으로 좋아지지 않는다(우리가 쓰는 qwen3:14b·gemma4:12b는 이미 12GB에 들어가 Ollama로 충분).
- 리스크: 엔진 설치 시 GPU 드라이버·CUDA 경로·포트(11434 등) 충돌 가능, 렌더(ComfyUI·Blender) VRAM과 경쟁. **GPU 렌더 중 동시 실행 금지**가 전제.
- 지금 Ollama가 맡는 역할(CLAUDE.md §운영원칙 2순위 로컬 LLM)은 1순위가 무료 외부 API라서, **큰 모델 로컬 필요성이 낮다.**

## 3. Strata vs magnitude 직접 비교

| 기준 | Strata | magnitude | 우세 |
|---|---|---|---|
| 12GB 카드 안내 구체성 | 모델별 12GiB 팩 명시 | 자동 프로파일링 의존 | Strata |
| 라이선스 | MIT | Apache-2.0(특허 조항 있음) | 동급 |
| 코드/성숙도 | C++, 별 많음 | Rust, 별 적음 | 불명(둘 다 신생) |
| 연결 | Claude Code·Codex 등 | Pi·OpenCode·Codex·Claude Code 등 | 동급 |
| 후원 유도·번들 | GitHub Sponsors·커피 링크, 모델 카탈로그 큼 | 광고성 요소 적음 | magnitude(소폭) |
| 4070 실측 데이터 | 없음 | 없음 | 무승부(둘 다 직접 측정 필요) |

결론: 기능은 거의 같은 계열. **12GB 팩이 명시된 Strata가 시험 1순위**, magnitude는 보류(대안 후보).

## 4. RTX 4070 12GB 실전 추천 1안

**현행 Ollama 유지 + Strata는 "격리 시험 1회"만 허용(조건부).**
- 즉시 교체·상시 설치는 하지 않는다(실측 없음, 렌더와 VRAM 경합).
- 시험 조건: ① GPU 렌더 유휴 확인 ② 공식 release 해시·서명 확인 후 설치(`iex` 파이프 금지, 파일로 받아 읽고 실행) ③ Ollama·ComfyUI 서비스 중지 없이 포트·경로 분리 ④ Qwen 계열 Compact(12GiB) 팩 1개로 한국어 대본 10문장·토큰/초 측정 ⑤ 결과가 현 qwen3:14b 대비 품질·속도 모두 우세하지 않으면 제거.
- 설치는 이 작업 범위 밖이라 하지 않았다. 승인 시 별도 지시서로.

## 5. 도입/보류 판정

| 대상 | 판정 | 이유 |
|---|---|---|
| Strata | **보류(조건부 시험)** | 4070 실측·한국어 미검증, 설치 안전 확인 필요 |
| magnitude | **보류** | Strata와 중복, 12GB 안내 약함 |
| awesome-design-md | **즉시 도입(참조용)** | MIT, 문서뿐이라 위험 없음. `docs/refs/design_md/` 에만 복사 완료 |

## 6. awesome-design-md 상위 5개 (복사 완료)

- 라이선스: MIT(`LICENSE_awesome-design-md.txt`). 단 저장소 고지대로 **사이트 브랜드 자체 권리는 각 회사 소유**이며 토큰은 "공개 CSS 값 추출"이다. 우리 결과물에 **브랜드 로고·고유 폰트·상표를 그대로 쓰지 말고 구조·규칙만 참고**한다.
- 원본: https://github.com/VoltAgent/awesome-design-md (커밋 990a5dcc99, 2026-12-24 수집). 저장소 전체 134개 중 5개만 복사. 기존 디자인 파일은 건드리지 않았다.

| # | 파일 | 용도 | 핵심 요약 | 우리 규격과의 거리 |
|---|---|---|---|---|
| 1 | `notion_DESIGN.md` | 블로거 도구 트리 | 따뜻한 미니멀, 세리프 제목, 부드러운 면. primary `#5645d4` | Astryx 베이지 `#F6F3EE` 톤과 가장 가까움. 보라 대신 `#2D6BB4` 유지 |
| 2 | `mintlify_DESIGN.md` | Astryx 매뉴얼 | 문서 가독성 우선, 검정+초록 `#00d4a4`, 주석·경고·태그 색 분리 | 콜아웃 색 규칙을 매뉴얼에 차용(초록→`#3F7C7E`로 치환) |
| 3 | `gitbook_DESIGN.md` | Astryx 매뉴얼·도구 | 흰 종이 페이지, 따뜻한 검정 알약 버튼, 주황 강조 `#fe551b` | 버튼·헤드라인 하이라이트 패턴 참고 |
| 4 | `airbnb_DESIGN.md` | 리빙픽 HTML 템플릿 | 사진 중심, 둥근 카드, 단일 강조색 `#ff385c`, 여백 넉넉 | 제품 사진 카드 구조 참고(코랄 색은 브랜드 팔레트 우선) |
| 5 | `mydealz_DESIGN.md` | 리빙픽 가격·혜택 카드 | 밀집 흰 카드 피드, 할인 면 `#defde4`, 핫/콜드 배지(`#ce1736`/`#034eb1`) | 가격·할인 배지 계층 참고 |

적용 원칙: 각 파일의 구조(타이포 단계·간격·카드·배지 규칙)만 가져오고 색은 `BRAND_DESIGN_SYSTEM.md`·Astryx 5색이 우선한다. 실제 적용은 별도 지시서에서 도구 1개씩 시안 후 컨펌.

## 7. 한계

- Strata·magnitude는 설치·실행하지 않아 속도·메모리·한국어 품질·바이너리 서명은 확인 못 했다.
- 별 수·모델 목록은 2026-12-24 README 기준이며 빠르게 바뀐다.
