# livingpick_health LLM 프롬프트 (#264 §6)

공통 규칙: 모델 체인 gemini → qwen3:14b → gemma4:12b · temperature 0.1 · **JSON 만 출력** · 수치(가격·재고·퍼센트)를 새로 만들지 말 것 · 후보는 이름과 검색어만(URL 금지).
코드는 `## task:<이름>` 아래 본문을 읽어 `{payload}` 자리에 JSON 을 넣는다. 숫자·상태 판정은 코드가 한다. LLM 은 아래 3개만 맡는다.

## task:same_product
리틀리 블록 제목과 쿠팡 페이지 상품명이 같은 상품인지 판정한다. 입력에 없는 정보를 추측하지 않는다.
입력: {payload}
출력(JSON 한 개만): {"same_product":"yes|no|uncertain","reason":"한 줄"}

## task:candidates
품절·판매종료된 상품의 대체 후보를 텍스트로만 3개 제안한다. URL·가격·재고를 만들지 않는다. 이름과 검색어만 쓴다.
입력: {payload}
출력(JSON 한 개만): {"candidates":[{"name":"","search_keyword":"","why":""},{"name":"","search_keyword":"","why":""},{"name":"","search_keyword":"","why":""}]}

## task:summary
하루 점검 결과를 5줄로 요약한다. 입력의 숫자·번호만 그대로 쓰고 새 수치를 만들지 않는다. 짧은 구어체 한국어.
줄 순서: ①검사 건수·정상 수 ②가격이 바뀐 상품 번호와 Δ ③손봐야 할 상품 번호 ④자동 반영한 것 ⑤사람이 결정할 것 1~3개
입력: {payload}
출력(JSON 한 개만): {"summary":["","","","",""]}
