# coupang_fetch 사용법 (#164)

쿠팡 상품 URL → `product.json` + 이미지. 코드 `studio/tools/coupang_fetch.py`, 설계 `specs/coupang_fetch.md`.

## 실행
```
78_coupang_fetch.bat "https://www.coupang.com/vp/products/123?itemId=456" --out work\coupang\이름 --name 이름
```
옵션: `--no-images` · `--max-images N` · `--browser` · `--profile 경로` · `--publish`
종료코드: 0 성공 / 1 수집 실패(차단 포함) / 2 쿠팡 주소 아님

## 결과
- `<out>/product.json` (`coupang_product_v1`): 상품명·가격·할인율·옵션·스펙·요약·`llm.provider`
- `<out>/images/01_main.jpg`, `02.jpg` …
- LLM 순서: Gemini → qwen3:14b → gemma4:12b. LLM 만 실패하면 `ok`는 유지된다.

## 채팅에서 쓰기
채팅에 URL → 워커 task 로 위 명령(`--publish`) 실행 → Drive `shorts-queue/rendered/<name>_coupang.json`·`<name>_coupang_01.jpg…` 회수.

## 알려진 한계
- 2026-12-10 시험: 직접 요청은 403, `--browser`(headless)도 차단 페이지. **실제 쿠팡 페이지 파싱은 검증되지 않았다**(테스트 HTML 로만 확인).
- `link.coupang.com` 단축 링크는 `--name` 을 꼭 준다(없으면 폴더가 `prod` 로 겹친다).
- 제휴 링크를 자동으로 열면 본인 클릭으로 잡힐 수 있다. 일반 상품 URL 을 쓴다.
