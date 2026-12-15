# #357 블로그 SEO 게이트 + 블로거 색인 큐 보고

- 발행 직전 `blog_seo_gate` 가 block 을 내면 발행이 중단된다(오류코드 `seo_gate_failed`). 블로거 1,300~2,000자·`##` 소제목·FAQ·JSON-LD·내부링크를 강제.
- 블로거 글자수 700~1,000 → 1,300~2,000(slots.py·feedback json 두 곳), 프롬프트 4종 수정. `build_html` 은 `##`→h2, FAQ 2문항, JSON-LD 1개, 지난 브리핑 링크를 넣는다.
- 색인 큐: 글 45편 전부 `pending`(신규 45). 서비스 계정 키 없음 → 제출 0, rc 3 안내만. 제출은 "색인 보장 아님".

## 6필드
1. HEAD: 시작 `c58a4d0` / 끝은 커밋 후 기록
2. 파일: 신규 `studio/tools/blog_seo_gate.py`(게이트) · `studio/tools/blogger_indexing.py`(색인 큐) · 테스트 2 · `run_blogger_indexing.bat` · `blog_auto/state/blogger_indexed.json`. 수정 `publish_blogger.py`(h2·FAQ·JSON-LD·prev_links) · `run.py`(게이트 3곳, deps `seo_gate` 주입 훅) · `slots.py`·`config.py`·`blog_feedback_rules.json`·프롬프트 5·`LICENSES.md`·`docs/blog-auto.md`·`test_blog_auto_publish_html.py`.
   - 목록 밖 수정(불가피): `tests/test_blog_auto_run.py`·`tests/test_blog_auto_muse_rules_270.py` 의 deps 에 `seo_gate` 통과 스텁 1줄씩. 가짜 초안이 새 게이트(SEO-N03)에 걸려 기존 테스트 3건이 깨져서다.
3. 게이트 G1~G9 아래 표.
4. 12-15 글 채점 아래.
5. RSS: 총 45 · 신규 45 · 대기 45 · 제출 0.
6. RESULT 맨 아래.

## 게이트 G1~G9
| 게이트 | 결과 |
|---|---|
| G1 pytest | 통과 (신규·수정 3파일 32건, 관련 회귀 포함 53건) |
| G2 `--url` 채점 | rc 0, 점수 35, block 4 |
| G3 selftest 2개 | rc 0 / rc 0 |
| G4 diff | rc 0, 45편, `data/` 사본 생성 |
| G5 report / submit --dry | rc 0 / 대상 45건 출력(네트워크 0) |
| G6 submit(키 없음) | rc 3 + 4단계 문구 |
| G7 `blog_auto.run --dry-run` | 게이트까지 **못 감**: 초안 814자 < 1300 으로 기존 `CHK-LEN`(review_failed)에서 멈춤. 제미나이 대신 groq 로 생성됨. 게이트는 단위 테스트와 `deps` 주입 테스트로만 확인 |
| G8 git status | `data/` 없음, 새 파일 `blogger_indexed.json` 확인 |
| G9 LICENSES | 3줄 추가 |

## 12-15 글 채점 (`irp-900-12.html`)
| 항목 | 코드 | 현재 | 기준 | 판정 |
|---|---|---|---|---|
| 본문 길이 | SEO-B01 | 190자(문단 기준) | 1300~2000 | block |
| 소제목 | SEO-B02 | h2 0, h3 3 | h2 1개+, 합 3+ | block + 레벨 미구분 warn |
| JSON-LD | SEO-B04 | 없음 | Article+FAQ | block |
| 내부링크 | SEO-B05 | 0 | 1~2 | block |
| 이미지 alt | SEO-B06 | 통과 | 5자+ | ok |

중요한 발견: 실제 글은 `## 소제목` 뒤 줄바꿈 1번으로 이어진 본문이 **전부 `<h3>` 안에** 들어가 있다(옛 `build_html` 결함). 그래서 본문 190자로 잡힌다(실제 텍스트는 약 800자). `build_html` 은 이번에 소제목 줄과 본문을 분리하도록 고쳤다.

## 남은 일
- 키 등록 4단계(`submit` 실행 시 출력). `pip install google-auth` 는 이번에 하지 않았다(키가 없어 불필요).
- 다음 후보: `naver_1500` 5단 실측, `magazine_sat` 게이트 적용, Search Console sitemap 확인.
- G7 재시도: LLM 이 1,300자 이상을 쓰는지 실제 한 번 돌려 봐야 한다(글자수 상향으로 초안 실패가 늘 수 있음).
- 스케줄러 등록은 하지 않았다.

RESULT {"ok":true,"tests":53,"score_12_15":35,"feed_total":45,"pending":45,"seo_gate_failed_added":true}
