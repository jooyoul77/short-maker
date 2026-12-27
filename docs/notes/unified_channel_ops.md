# 통합 ChannelOps (1페이지)

`tools/channel_ops.py` — `dispatch(channel, action, payload, confirm_title='', dry_run=True)`

| 채널 | 구현 | create/update/delete | 실행(dry_run=False) |
|---|---|---|---|
| naver_blog | `tools/naver_blog_ops.py` 재사용 | 3종 | 모듈 자체 가드 통과 시 |
| blogger | `tools/blogger_blog_ops.py` 재사용 | 3종 | 모듈 자체 가드 통과 시 |
| naver_clip | 얇은 어댑터(draft 경로) | 3종 dry_run 계획만 | `not_wired` 차단 |
| youtube | 얇은 어댑터(private 경로) | 3종 dry_run 계획만 | `not_wired` 차단 |

payload: create `{"spec"}` / update `{"post_id","spec"}` / delete `{"post_id"}`.
공통 안전장치: ① update/delete `confirm_title` 필수(공백 포함 불가) ② `verify_result` — 실행 성공인데 url 없으면 `url_null` 실패 ③ `elapsed_ms` 측정. 예외는 재시도 없이 `failed`.

## `POST /fast-button` 연계
`/fast-button {kind,item_id,meta,dry_run=true}` 은 승인 요청 등록(텔레그램)까지만. 외부 공개 발행은 1탭 컨펌 후에만
`dispatch(..., dry_run=False)` 호출. 권장 매핑: kind=`publish`→create, `edit`→update, `remove`→delete, meta 에 channel·payload·confirm_title 보관(실기 연결 시 구현).
