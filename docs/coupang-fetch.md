# coupang_fetch 사용법 (#164·#165·#166)

쿠팡 상품 URL → `product.json` + 이미지. 코드 `studio/tools/coupang_fetch.py`, 설계 `specs/coupang_fetch.md`.

## 실행
```
78_coupang_fetch.bat "https://www.coupang.com/vp/products/123?itemId=456" --out work\coupang\이름 --name 이름
```
옵션: `--no-images` · `--max-images N` · `--no-llm`(요약 생략, 빠름) · `--publish`
브라우저: `--browser`(창 없음) · `--headful`(창 뜨는 크롬, 데스크톱 로그인 상태 필요) · `--user-data-dir 경로`(=`--profile`) · `--save-html 파일`(받은 원문 저장)
```
78_coupang_fetch.bat "https://www.coupang.com/vp/products/123" --headful --user-data-dir work\coupang_profile --save-html work\page.html
78_coupang_fetch.bat --html work\page.html --url "https://www.coupang.com/vp/products/123" --no-llm
```
종료코드: 0 성공 / 1 수집 실패(차단 포함) / 2 주소·파일 오류

## 자동 접속이 차단될 때
1. 평소 쓰는 브라우저로 상품 페이지를 열고 아래까지 내려 본 뒤 `Ctrl+S` 로 저장한다.
2. `--html 저장파일.html` 로 돌린다. 상품 페이지는 다시 요청하지 않는다(이미지 CDN 만 받는다).
- "웹페이지, 전체"로 저장하면 본문 이미지 주소가 내 PC 경로로 바뀌어, 대표 이미지만 받힐 수 있다.

폴더명(`--out` 없을 때 `output/coupang/…`): `--name` → 상품 ID → `coupang_`+URL 해시 8자리 → `coupang_`+HTML 파일 해시.

## 결과
- `<out>/product.json` (`coupang_product_v1`): 상품명·가격·할인율·옵션·스펙·요약·`llm.provider`
- `<out>/images/01_main.jpg`, `02.jpg` …
- LLM 순서: Gemini → qwen3:14b → gemma4:12b. LLM 만 실패하면 `ok`는 유지된다.
- `list_price`·`discount_percent`·`brand`·`rating`·`review_count`·`seller` 도 채운다. 근거가 없으면 `null`. 이미지 실패 표기: `Images: ok=3 failed=2 [404 https://…][timeout https://…]` (`images.failed[].status`)

## 가격 해석
- ld+json/OG 가 우선, 빈 값만 화면 마크업(`price-container`)에서 채운다. 취소선(`line-through`·`<del>`)은 정가다.
- 숫자와 `원`이 태그로 갈라져도 태그를 지운 뒤 읽는다. ld 가 정가를 판매가로 주면 바로잡고(`raw.price_fixed`), 값이 서로 다르면 ld 를 두고 `raw.price_conflict` 에 남긴다. 구조가 없으면 본문 콤마 숫자의 최소/최대(`raw.price_source=body-fallback`), 20개를 넘으면 `null`.

## 채팅에서 쓰기
채팅에 URL → 워커 task 로 위 명령(`--publish`) 실행 → Drive `shorts-queue/rendered/<name>_coupang.json`·`<name>_coupang_01.jpg…` 회수.

## 알려진 한계
- 직접 요청은 403, `--browser`(headless)는 차단 페이지. `--headful` 과 저장 HTML 은 실물(9500067675) 확인(2026-12-10).
- 브랜드는 "OOO의 다른 상품들" 블록에서 읽는데, 이 블록이 늦게 로딩되면 `null` 이다.
- 제휴 링크를 자동으로 열면 본인 클릭으로 잡힐 수 있다. 일반 상품 URL 을 쓴다.
