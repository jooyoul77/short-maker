"""구글 공식 API 최소 래퍼 뼈대 (YouTube Data API v3 + Blogger API v3).

- OAuth 연결 전에는 `needs_oauth` 상태만 돌려준다(브라우저·네트워크 접촉 0). 기존 Playwright 경로는 그대로 둔다.
- 안전 원칙 유지: 영구 삭제·수정은 youtube_uploader 의 `delete_guard`/`update_guard`(제목 확인·비공개만),
  블로그 중복 발행은 publish_blogger 의 `feed_has` 로 막는다.
- 구글 라이브러리(google-api-python-client 등)는 실제 호출 시점에만 import 한다.
- 가이드: docs/guides/google_api_oauth_5steps.md
shortcut: 업로드 재시도·청크 이어받기 미구현(단일 resumable), OAuth 승인 후 실호출 검증 시점에 보강.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
CLIENT_SECRET = ROOT / "secrets" / "google" / "client_secret.json"
TOKEN = ROOT / "secrets" / "google" / "token.json"
SCOPES = {
    "youtube": ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube",
                "https://www.googleapis.com/auth/youtube.force-ssl"],
    "blogger": ["https://www.googleapis.com/auth/blogger"],
}
GUIDE = "docs/guides/google_api_oauth_5steps.md"


def oauth_status(client_secret: Path | None = None, token: Path | None = None) -> dict:
    """파일 유무만 본다. ok=True 일 때만 실호출 가능."""
    cs, tk = Path(client_secret or CLIENT_SECRET), Path(token or TOKEN)
    if not cs.is_file():
        return {"ok": False, "status": "needs_oauth", "missing": "client_secret.json", "path": str(cs),
                "hint": f"{GUIDE} 1~3단계를 먼저 진행하세요"}
    if not tk.is_file():
        return {"ok": False, "status": "needs_oauth", "missing": "token.json", "path": str(tk),
                "hint": f"{GUIDE} 4~5단계(최초 1회 로그인 승인)를 진행하세요"}
    return {"ok": True, "status": "ready", "client_secret": str(cs), "token": str(tk)}


def build_service(kind: str, client_secret: Path | None = None, token: Path | None = None):
    """kind: 'youtube' | 'blogger'. 실제 서비스 객체(지연 import)."""
    st = oauth_status(client_secret, token)
    if not st["ok"]:
        raise RuntimeError(st["status"])
    from google.oauth2.credentials import Credentials  # noqa: PLC0415
    from google.auth.transport.requests import Request  # noqa: PLC0415
    from googleapiclient.discovery import build  # noqa: PLC0415

    creds = Credentials.from_authorized_user_file(st["token"], SCOPES[kind])
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        Path(st["token"]).write_text(creds.to_json(), encoding="utf-8")
    return build("youtube" if kind == "youtube" else "blogger", "v3" if kind == "youtube" else "v3",
                 credentials=creds, cache_discovery=False)


def _blocked(reason: str) -> dict:
    return {"ok": False, "status": "blocked", "reason": reason}


def _svc(kind: str, service: Any, **paths) -> tuple[Any, dict | None]:
    """주입된 service 가 있으면 그대로(테스트), 없으면 OAuth 점검 후 생성."""
    if service is not None:
        return service, None
    st = oauth_status(**paths)
    if not st["ok"]:
        return None, st
    return build_service(kind, **paths), None


# ───────────── YouTube Data API v3 ─────────────
def youtube_upload(video: Path, title: str, description: str = "", tags: list[str] | None = None,
                   privacy: str = "private", category_id: str = "22", *, service: Any = None, **paths) -> dict:
    """기본 비공개(private). 공개 발행은 호출자가 1탭 컨펌 후 privacy 를 명시."""
    if not title.strip():
        return _blocked("제목 비어 있음")
    if privacy not in ("private", "unlisted", "public"):
        return _blocked(f"privacy 값 오류: {privacy}")
    if service is None and not Path(video).is_file():
        return _blocked(f"영상 파일 없음: {video}")
    svc, st = _svc("youtube", service, **paths)
    if st:
        return st
    body = {"snippet": {"title": title, "description": description, "tags": tags or [], "categoryId": category_id},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    media = None
    if service is None:
        from googleapiclient.http import MediaFileUpload  # noqa: PLC0415
        media = MediaFileUpload(str(video), chunksize=-1, resumable=True)
    resp = svc.videos().insert(part="snippet,status", body=body, media_body=media).execute()
    return {"ok": True, "status": "uploaded", "id": resp.get("id"), "privacy": privacy}


def youtube_update(video_id: str, current_title: str, confirm_title: str, new_title: str | None = None,
                   new_desc: str | None = None, *, service: Any = None,
                   guard: Callable | None = None, **paths) -> dict:
    """제목·설명만 수정. current_title(조회값)이 confirm_title 과 같을 때만."""
    if guard is None:
        from youtube_uploader import update_guard as guard  # noqa: PLC0415
    why = guard(current_title, confirm_title, new_title, new_desc)
    if why:
        return _blocked(why)
    svc, st = _svc("youtube", service, **paths)
    if st:
        return st
    cur = svc.videos().list(part="snippet", id=video_id).execute()["items"][0]["snippet"]
    cur["title"] = new_title if new_title is not None else cur["title"]
    cur["description"] = new_desc if new_desc is not None else cur.get("description", "")
    svc.videos().update(part="snippet", body={"id": video_id, "snippet": cur}).execute()
    return {"ok": True, "status": "updated", "id": video_id}


def youtube_delete(video_id: str, current_title: str, confirm_title: str, state: str | None, *,
                   service: Any = None, guard: Callable | None = None, **paths) -> dict:
    """영구 삭제. 비공개 + 제목 정확 일치일 때만(delete_guard). state 는 반드시 실조회값을 넘긴다."""
    if guard is None:
        from youtube_uploader import delete_guard as guard  # noqa: PLC0415
    if state is None:
        return _blocked("state 미확인 — 삭제 차단")
    state = {"private": "비공개", "unlisted": "일부 공개", "public": "공개"}.get(state, state)  # API 영문 privacyStatus → guard 한글
    why = guard(current_title, confirm_title, state)
    if why:
        return _blocked(why)
    svc, st = _svc("youtube", service, **paths)
    if st:
        return st
    svc.videos().delete(id=video_id).execute()
    return {"ok": True, "status": "deleted", "id": video_id}


# ───────────── Blogger API v3 ─────────────
def blogger_insert(blog_id: str, title: str, html: str, labels: list[str] | None = None, is_draft: bool = True, *,
                   service: Any = None, feed_checker: Callable[[str], bool] | None = None, **paths) -> dict:
    """기본 isDraft=True(초안). 공개 발행(is_draft=False)은 호출자가 1탭 컨펌 후. 같은 제목이 피드에 있으면 중복 차단."""
    if not title.strip() or not html.strip():
        return _blocked("제목/본문 비어 있음")
    if not is_draft:
        if feed_checker is None:
            from blog_auto.publish_blogger import feed_has as feed_checker  # noqa: PLC0415
        if feed_checker(title):
            return _blocked("같은 제목이 이미 공개 피드에 있음(중복 발행 차단)")
    svc, st = _svc("blogger", service, **paths)
    if st:
        return st
    body = {"kind": "blogger#post", "title": title, "content": html, "labels": labels or []}
    resp = svc.posts().insert(blogId=blog_id, body=body, isDraft=is_draft).execute()
    return {"ok": True, "status": "draft" if is_draft else "published", "id": resp.get("id"), "url": resp.get("url")}


def blogger_update(blog_id: str, post_id: str, current_title: str, confirm_title: str, title: str | None = None,
                   html: str | None = None, *, service: Any = None, **paths) -> dict:
    if not confirm_title.strip() or confirm_title != confirm_title.strip():
        return _blocked("confirm_title 필수(앞뒤 공백 금지)")
    if title is None and html is None:
        return _blocked("수정할 제목·본문이 없음")
    if " ".join(current_title.split()) != " ".join(confirm_title.split()):
        return _blocked("현재 제목 불일치 — 중단")
    svc, st = _svc("blogger", service, **paths)
    if st:
        return st
    body: dict = {}
    if title is not None:
        body["title"] = title
    if html is not None:
        body["content"] = html
    r = svc.posts().patch(blogId=blog_id, postId=post_id, body=body).execute() or {}
    return {"ok": True, "status": "updated", "id": post_id, "url": r.get("url", "") if isinstance(r, dict) else ""}


def blogger_delete(blog_id: str, post_id: str, current_title: str, confirm_title: str, *,
                   service: Any = None, **paths) -> dict:
    if not confirm_title.strip() or confirm_title != confirm_title.strip():
        return _blocked("confirm_title 필수(앞뒤 공백 금지)")
    if " ".join(current_title.split()) != " ".join(confirm_title.split()):
        return _blocked("현재 제목 불일치 — 중단")
    svc, st = _svc("blogger", service, **paths)
    if st:
        return st
    svc.posts().delete(blogId=blog_id, postId=post_id).execute()
    return {"ok": True, "status": "deleted", "id": post_id}
