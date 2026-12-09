# issue_short 대본 생성기 (Gemini 무료 API, #150)

주제 + 팩트 → `direct_run_v1` issue_short 주문서 JSON. 렌더·업로드는 하지 않는다(렌더는 사람이 `orders\` 에 넣거나 `python -m studio.worker --once` 로 직행).

## 입력 (`research_facts.json` 형식, `ai_gateway.fact_check.load_facts` 와 같음)
```json
{"facts": [{"text": "지난달 카드 승인액은 전년 같은 달보다 3.2% 늘었다", "source": "…", "as_of": "2026-11-30"}]}
```
1개 이상, `text·source·as_of` 모두 비어 있지 않아야 한다. 예시 `docs/issue-script-gen/example_facts.json`(시험용 생활 통계).

## 실행
```
python scripts\generate_issue_script.py --topic "12월 연말정산 카드 공제 점검" --facts docs\issue-script-gen\example_facts.json
  [--brief 메모.md] [--out 경로] [--name issue_20261211_tax] [--beats 8] [--cta ..] [--badge 사전] [--vtuber true|false] [--model m1,m2] [--max-tokens N]
  --dry-run   프롬프트만 출력(API 0회, 파일 0개)
  --selftest  mock 응답 3종으로 검증 체인만(네트워크 0회)
  --probe     키 존재 + 모델 목록(GET)만
```
- 기본 출력 `work\gemini150\out\direct_run_issue_<날짜>_<name>.json`. `orders\`·드라이브·`rendered\` 에는 쓰지 않는다. 파일은 원자적으로 쓰고 실패하면 남기지 않는다.
- `--brief` 는 앞 40줄·4000자만, scrub 후 참고 문맥으로 넣는다(숫자는 facts 만). 경로 문자열은 프롬프트에 넣지 않는다.
- 키는 `studio\.env`(별칭 5종), 모델은 `GEMINI_TEXT_MODEL` > `studio\state\gemini_text_model.json` > 기본 3개(#138 과 동일).
- 모델이 낸 `facts`·`options`·`vtuber`·`cta` 는 코드가 입력/CLI 값으로 덮어쓴다(facts 는 글자 그대로 복사).

## 출력 (짧게)
```json
{"schema":"direct_run_v1","name":"issue_20261211_tax","job":"issue_short",
 "payload":{"title":"…","hook":["…","…"],"beats":[["문장",["칩","큰 글자","부제"]]],"cta":"…","source_badge":"…",
            "facts":[…],"meta":{"description":["…"],"pinned":"…","hashtags":"#…"},"vtuber":true},
 "options":{"dry_run":false,"no_upload":false,"reuse":false}}
```

## 프롬프트 규칙 ①~⑧
숫자는 facts 에 있는 것만 / 개인 보유·계좌·수익률·매매 권유 금지 / 단정 금지+기준일·출처·자문 아님 1회 / 존댓말 25~45자·비트 6~10·50~70초 / 카드 8·12·16자 / 영어·이모지 금지 / 클릭베이트 금지·사실→이유→행동 / JSON 객체 하나만.

## 검증 5단계 (순서대로)
1. 응답 정리(펜스 제거) → `json.loads`
2. 149 계약 `studio.direct_run.parse_direct` (import 불가면 건너뜀+경고)
3. 자체 스키마: 최상위 5키만, 금지 키(`cmd·command·shell·exec·args·module·script·python·env·cwd·steps`, 중첩 포함), name 정규식, beats 6~10, 문장 300·카드 60·제목 200자, 개행·제어문자, options bool
4. 숫자 잠금 `fact_whitelist_check(short_texts(...))` — 근거 밖 숫자는 실패
5. 금지어 `보유|계좌|증권계좌|수익률 보장|원금 보장|매수하|매도하|무조건|대박|추천종목`
(+ 길이 추정 = 공백 제외 글자수/6.5초, 45~80초 밖이면 경고만)

## 종료 코드·재요청
- `0` 성공 / `2` 입력 오류(facts·topic·beats·키 없음·비밀 패턴 감지) / `3` 검증 실패 / `4` API 실패.
- 검증 실패 시 사유+직전 출력(앞 4000자)을 붙여 **1회만** 재요청. 총 HTTP 호출은 모델 폴백 포함 최대 3회.
- 429: retryDelay ≤30초이고 `PerDay` 가 아니면 1회 대기 후 재시도, 아니면 다음 모델. 400+thinking 은 thinkingConfig 빼고 1회. 404/모델명 오류는 다음 모델.
- 개인정보: 보낼 것만 새로 만든 프롬프트 → `scrub` → 전송 직전 `secret_hit`. topic·facts 에 키·이메일·경로·전화번호 모양이 있으면 전송하지 않고 exit 2.
