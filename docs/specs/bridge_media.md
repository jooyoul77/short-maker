# bridge_media — 미니 브리지 읽기 전용 시안 파일 조회 (우체통 209)

목적: 시안 이미지를 사람이 옮기지 않고 인증 헤더로 내려받기. 기존 `tools/mini_bridge_api.py` 에 `GET /media/<상대경로>` 하나만 추가.

## 규칙 (전부 계약 테스트로 고정: tests/test_bridge_media.py)
1. 인증: 기존 `_handle` 의 Bearer 검사를 그대로 통과해야 한다(없으면 401). 새 우회 경로 금지.
2. 루트: `Handler.media_root`(기본 `D:\shorts_preview`) 하위만. `make_server(..., media_root=)` 로 테스트에서 덮어쓴다.
3. 함수 `get_media(media_root: Path, rel: str) -> tuple[int, bytes, str]` (code, body, content_type).
   - rel 은 URL 디코딩된 상대경로, `/` 구분자, 하위 폴더 허용.
   - 빈 값·절대경로·드라이브 문자·`..` 조각·역슬래시·NUL → 400.
   - 확장자 화이트리스트: .jpg .jpeg .png .gif .mp4 (소문자 비교) 아니면 400.
   - `resolve()` 후 루트 하위가 아니면(심볼릭 링크 탈출 포함) 404. 파일 아니거나 없으면 404.
   - 크기 `MAX_MEDIA`(25MB) 초과 → 413. 정상 200.
   - content_type: jpg/jpeg→image/jpeg, png→image/png, gif→image/gif, mp4→video/mp4.
   - 오류 시 body 는 JSON 바이트 `{"error": "..."}`(경로·내부 정보 미포함), content_type application/json.
4. HTTP: 응답 헤더 `Content-Type`, `Content-Length`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`. GET 전용(POST 는 404).
5. 목록 조회·디렉터리 인덱스는 만들지 않는다(파일명은 우체통 글에 적힌 것만 안다).
6. 로그에 경로를 남기지 않는다(기존 log_message 무동작 유지).
