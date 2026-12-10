# coupang_fetch — 쿠팡 상세 크롤러 독립 모듈 (작업 지시서 #164)
module: studio/tools/coupang_fetch.py
allowed_imports: json, re, sys, argparse, pathlib, typing, urllib, datetime, time, html, hashlib
max_lines: 340
min_tests: 16
python: 3.11+

저장소 모듈(studio·ai_gateway)은 **함수 안에서만 지연 import** 한다(단독 실행·단위테스트용). top-level import 금지.

## 목적
쿠팡 상품 URL 하나를 받아 HTML 을 읽고, 상품 정보를 파싱하고, LLM 으로 요약·정리하고, 이미지를 내려받아 `product.json` 을 만든다.

## 공개 함수(시그니처 원문)
- `def normalize_url(url: str) -> str`
- `def is_coupang_url(url: str) -> bool`
- `def product_ids_from_url(url: str) -> dict`
- `def parse_price(text: str) -> int | None`
- `def parse_percent(text: str) -> int | None`
- `def parse_product_html(html: str, url: str) -> dict`
- `def collect_image_urls(html: str, *, limit: int = 30) -> list[str]`
- `def build_llm_prompt(product: dict) -> str`
- `def parse_llm_json(text: str) -> dict | None`
- `def call_gemini(prompt: str, *, timeout: int = 90) -> dict`
- `def call_ollama(prompt: str, *, model: str = "qwen3:14b", timeout: int = 300) -> dict`
- `def structure_with_fallback(product: dict, *, callers: list | None = None) -> dict`
- `def download_images(urls: list[str], out_dir: str | Path, *, limit: int = 12, timeout: int = 20, fetch_bytes=None) -> list[dict]`
- `def fetch_html(url: str, *, timeout: int = 20, fetcher=None) -> str`
- `def fetch_html_browser(url: str, *, profile: str | None = None, timeout_ms: int = 30000, scroll: int = 3) -> str`
- `def resolve_short_link(url: str, *, fetcher=None, timeout: int = 20) -> str`
- `def fetch_product(url: str, out_dir: str | Path, *, fetcher=None, callers=None, images: bool = True, max_images: int = 12, browser: bool = False) -> dict`
- `def main(argv: list | None = None) -> int`

## 동작 규칙
- `normalize_url`: 공백/개행 제거, `http`→`https`, `m.coupang.com` 유지, 추적 파라미터(`utm_*`, `sourceType`, `spec`, `addtag*`) 제거, `itemId`·`vendorItemId`·`productId` 쿼리는 보존. 쿠팡 주소가 아니면 그대로 돌려준다.
- `is_coupang_url`: 호스트 끝이 `coupang.com` 또는 `link.coupang.com`·`m.coupang.com`.
- `product_ids_from_url`: `{"product_id","item_id","vendor_item_id"}` (문자열/None). `/vp/products/(\d+)`, `products/(\d+)`, `itemId=(\d+)`, `vendorItemId=(\d+)`. `link.coupang.com/a/...` 단축은 셋 다 None.
- `parse_price`/`parse_percent`: `"12,900원"→12900`, `"12900"→12900`, `"1,290 원"→1290`, `"35%"→35`, `"3.5%"→None`(정수 %만), 숫자 없으면 None, 음수·0원은 None.
- `parse_product_html`: ① `application/ld+json` 블록의 `@type=="Product"`(배열·`@graph` 포함) 우선 ② 없으면 OpenGraph(`og:title`,`og:image`,`product:price:amount`) ③ 가격이 비면 본문 휴리스틱(서로 다른 `(\d{1,3}(,\d{3})+)` 값 중 큰 것=list_price, 작은 것=price / 첫 `(\d{1,2})\s*%`=discount_percent). 스펙·옵션은 본문 `<th>키</th><td>값</td>` 쌍(최대 12개)과 `<option>` 텍스트(최대 20개). 반환 키: `url,name,brand,price,list_price,discount_percent,currency,rating,review_count,seller,options,specs,image,images`. 못 찾은 값은 None/빈 리스트(예외 금지).
- `collect_image_urls`: `og:image`, ld+json `image`, 본문 `img`의 `src`·`data-src`·`data-original` 중 `coupangcdn.com` 것만. `?` 뒤 쿼리 제거, `//` 시작은 `https:` 붙임, 순서 유지 중복 제거, limit 컷.
- `build_llm_prompt`: 상품 dict → "아래 상품 정보로 JSON만 출력" 지시 + 출력 스키마 `{"summary":str,"selling_points":[str],"specs":{str:str},"options":[str],"category_guess":str}` + 쇼츠 대본용이라는 맥락 1줄. 다른 말 금지 지시 포함.
- `parse_llm_json`: 코드펜스/앞뒤 잡담 제거 후 첫 `{`~마지막 `}` 파싱, dict 아니면 None, `summary`가 비면 None.
- `call_gemini`: 함수 안에서 `from studio import gemini_text`, `generate(prompt, config={"temperature":0.1,"maxOutputTokens":2048})`. 반환 `{"ok","text","error","provider":"gemini","elapsed_sec"}`. 키 없음/429/오류는 ok False. **키 원문 로그 금지.**
- `call_ollama`: 함수 안에서 `from ai_gateway.adapters.base import TextRequest`, `from ai_gateway.adapters.ollama_text import OllamaTextAdapter`, `TextRequest(prompt=..., model=model, system="JSON만 출력한다.", temperature=0.1, max_tokens=1200, timeout_sec=timeout)`. provider는 `f"ollama:{model}"`. 예외도 ok False로.
- `structure_with_fallback`: 기본 체인 = `call_gemini` → `call_ollama(qwen3:14b)` → `call_ollama(gemma4:12b)` (callers 인자로 대체 가능, 각 항목은 인자 없는 콜러블 리스트). 각 호출 결과를 `attempts`에 남기고, `parse_llm_json`이 dict를 돌려주면 즉시 성공. 반환 `{"ok","data","provider","attempts":[{"provider","ok","error","elapsed_sec"}],"error"}`. 예외를 밖으로 던지지 않는다.
- `download_images`: `<out_dir>/01_main.jpg` 부터, 둘째부터 `02.jpg`·`03.png` 처럼 2자리 번호. 확장자는 URL 끝 또는 응답 시그니처(`\xff\xd8` jpg, `\x89PNG` png, `RIFF....WEBP`). `fetch_bytes(url, timeout)` 기본은 urllib(UA 헤더). 1건 실패는 `{"ok":False}`로 넘기고 계속, 총 limit건. 반환 `[{"url","path","bytes","ok","error"}]` (path 는 저장한 파일 경로 문자열, bytes 는 크기 int).
- `fetch_html`: `fetcher(url, timeout)`(기본은 urllib GET, UA는 최신 크롬, `Accept-Language: ko-KR`, 20초) 호출 → `{"url","html","status"}` dict 가정, `html` 문자열을 반환. 실패는 `RuntimeError(사유 200자)`.
- `fetch_html_browser`: Playwright를 **함수 안에서** import, `channel="chrome"`, `profile`이 있으면 `launch_persistent_context`, 로딩 후 `scroll`회 스크롤(지연 이미지) 뒤 `page.content()`. playwright 없거나 실패면 RuntimeError.
- `resolve_short_link`: fetcher로 1회 호출해 최종 `url` 반환, 실패하면 입력 그대로.
- `fetch_product`: 정규화 → (link.coupang.com이면) resolve → fetch(browser=True면 browser) → parse → structure_with_fallback → images면 `download_images(urls, Path(out_dir)/"images")` → `<out_dir>/product.json` 쓰기 → payload 반환. 예외도 `{"ok":False,"error":...}`로 끝내고 product.json은 항상 쓴다(중간 결과 보존). LLM 실패만으로는 ok 를 False 로 하지 않는다.
- `main`: `python -m studio.tools.coupang_fetch <url> [--out DIR] [--no-images] [--max-images N] [--browser] [--profile PATH] [--name NAME] [--publish]`. out 기본 `output/coupang/<product_id 또는 name>`. `--publish`면 함수 안에서 `from studio.worker import find_queue` 로 `shorts-queue/rendered/`에 `<name>_coupang.json`과 이미지 `<name>_coupang_01.jpg…` 복사. 결과 요약은 **`sys.stdout.write`**로(`print` 사용 금지 — 계약 검사가 막는다), 종료코드 0=성공 / 2=입력 오류 / 1=수집 실패. `main` 은 `fetch_product(url, out, images=..., max_images=..., browser=...)` 를 모듈 전역 이름으로 호출한다. `--profile` 은 모듈 전역 변수를 통해 `fetch_html_browser` 에 전달한다. 파일 끝에 `if __name__ == "__main__": sys.exit(main())`.

## product.json 스키마
```json
{"ok":true,"schema":"coupang_product_v1","fetched_at":"2026-12-10T12:30:00+09:00",
 "input_url":"https://link.coupang.com/a/xxxx","resolved_url":"https://www.coupang.com/vp/products/123?itemId=456",
 "product_id":"123","item_id":"456","vendor_item_id":null,
 "name":"...","brand":"...","price":12900,"list_price":19900,"discount_percent":35,"currency":"KRW",
 "rating":4.7,"review_count":1234,"seller":"...","options":["색상: 블랙"],"specs":{"용량":"1.8L"},
 "summary":"한 줄 요약","selling_points":["...","..."],"category_guess":"주방",
 "llm":{"ok":true,"provider":"gemini","attempts":[]},
 "images":{"main":{"url":"...","path":"images/01_main.jpg","bytes":12345},"detail":[{"url":"...","path":"images/02.jpg","bytes":1}],"failed":[]},
 "raw":{"jsonld":1,"html_bytes":512345,"image_candidates":42},"error":null}
```
(`images.main.path`·`detail[].path` 는 out_dir 기준 상대경로. 실패 건은 `images.failed` 에.)

## 참고 파일 시그니처
- `studio.gemini_text.generate(prompt: str, api_key=None, models=None, config: dict | None = None, transport=None, max_calls=None) -> {"text","error","model","calls"}` (text 가 있어도 error 가 있을 수 있다: 잘린 응답)
- `OllamaTextAdapter(base_url="http://127.0.0.1:11434").generate(model: dict, req: TextRequest)` → 객체 `.ok .text .error`. model 인자는 `{"id": model, "ollama_name": model}`.
- `studio.worker.find_queue(explicit=None) -> Path | None`

## 테스트 명세 (min_tests: 16)
- 네트워크·GPU·Ollama·Gemini 실호출 금지, `tmp_path`만 사용. 테스트 파일은 `import coupang_fetch as cf` 형태로 가져온다.
- 파싱: 가격 4종, 퍼센트 3종, URL 정규화(추적 파라미터 제거·itemId 보존), 쿠팡 URL 판별, product_ids 3종(단축링크 None 포함), ld+json 정상/깨진 블록/@graph, JSON-LD 없는 OG-only, `<th><td>` 스펙·`<option>` 옵션, 이미지 URL 중복 제거·쿼리 제거·도메인 필터.
- LLM: 코드펜스 JSON 파싱, 잡담 섞인 JSON, 비-dict → None.
- 폴백(연계): ① gemini 실패(429) → ollama 성공 시 provider=`ollama:qwen3:14b`, attempts 2건 ② gemini 성공 시 ollama 미호출 ③ 전부 실패 시 ok False·data None·error 포함 ④ gemini가 깨진 JSON 주면 다음 콜러블로 넘어감.
- 수집: 가짜 fetcher(`lambda url, timeout=20: {"url": url, "html": HTML, "status": 200}`)와 가짜 callers 로 `fetch_product` 실행 → product.json 생성·키 존재·images 2건 ① 정상 ② 이미지 1건 실패해도 ok ③ `images=False` ④ `main(["--no-images", ...])`가 0 반환(fetch_product를 monkeypatch). 이미지 다운로드는 `monkeypatch.setattr(cf, "download_images", ...)` 대신 `cf` 의 기본 바이트 가져오기를 대신할 방법이 필요하므로, download_images 의 `fetch_bytes=None` 일 때는 모듈 전역 함수 `_default_fetch_bytes(url, timeout)` 를 호출 시점에 찾아 쓰고 테스트는 이를 monkeypatch 한다.
- 브라우저 함수는 playwright 없으면 테스트에서 skip.

## 금지
- allowed_imports 밖 top-level import 금지, `print`·`eval`·`exec`·`__import__`·`os.system` 금지, 절대경로·API키 하드코딩 금지.
- 테스트에서 실제 네트워크/모델 호출 금지.
- 확인 안 된 쿠팡 내부 API·DOM 선택자를 지어내지 말고 위 동작 규칙만 따를 것.
- 테스트에 필요한 stdlib import 생략 금지.

## 출력 형식
`# === MODULE ===` 아래 ```python 블록 하나, `# === TEST ===` 아래 ```python 블록 하나. 다른 말 금지.
