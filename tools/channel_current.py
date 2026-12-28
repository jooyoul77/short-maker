"""채널별 단일 슬롯 current.json — 올려 / 시안 다시 / 올린 거 삭제해 줘 의 단일 소스."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = ("naver_blog", "blogger", "naver_clip", "youtube")


def _p(channel: str, base) -> Path:
    if channel not in CHANNELS:
        raise ValueError(f"알 수 없는 채널: {channel}")
    return Path(base or ROOT / "state" / "current") / f"{channel}.json"


def _sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def load(channel: str, base=None) -> dict | None:
    try:
        return json.loads(_p(channel, base).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _save(channel: str, d: dict, base) -> dict:
    d["updated_at"] = _now()
    p = _p(channel, base)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return d


def _need(channel: str, base) -> dict:
    d = load(channel, base)
    if not d:
        raise LookupError(f"{channel} 현재 작업 없음")
    return d


def set_draft(channel, *, source_file, product=False, partners_link=None, product_id=None,
              link_check=None, base=None) -> dict:
    link_ok = bool(partners_link or product_id)
    if partners_link and link_check is not None:
        link_ok = bool(link_check(partners_link))
    if product and not link_ok:
        raise ValueError("파트너스 링크 먼저")
    src = Path(source_file)
    if not src.is_file():
        raise FileNotFoundError(str(src))
    return _save(channel, {"channel": channel, "link_ok": link_ok, "partners_link": partners_link,
                           "product_id": product_id, "product": bool(product), "source_file": str(src),
                           "source_sha256": _sha(src), "preview_sha256": None, "state": "draft",
                           "post_id": None, "url": None}, base)


def mark_previewed(channel, base=None) -> dict:
    d = _need(channel, base)
    d["preview_sha256"] = d["source_sha256"] = _sha(d["source_file"])
    return _save(channel, d, base)


def refresh_draft(channel, content: str, *, send=None, base=None) -> dict:
    d = _need(channel, base)
    Path(d["source_file"]).write_text(content, encoding="utf-8")
    d.update(state="draft", post_id=None, url=None, preview_sha256=None, source_sha256=_sha(d["source_file"]))
    _save(channel, d, base)
    if send is not None and send(Path(d["source_file"])):
        return mark_previewed(channel, base)
    return load(channel, base)


def check_publishable(channel, base=None) -> list[str]:
    d = load(channel, base)
    if not d:
        return ["현재 작업 없음"]
    out = []
    if d.get("state") != "draft":
        out.append(f"state={d.get('state')} (draft 아님)")
    if not Path(d.get("source_file") or "").is_file():
        return out + ["원본 파일 없음"]
    if d.get("product") and not d.get("link_ok"):
        out.append("파트너스 링크 미검증")
    if not d.get("preview_sha256"):
        out.append("미리보기 발송 기록 없음")
    elif d["preview_sha256"] != _sha(d["source_file"]):
        out.append("미리보기와 올릴 파일 불일치")
    return out


def record_live(channel, post_id, url, base=None, *, target_mode=None, target_visibility=None) -> dict:
    """target_mode("draft")·target_visibility("private")는 임시저장·비공개 테스트 건일 때만 호출자가 명시한다(삭제 자동판정용)."""
    if not post_id or not url:
        raise ValueError("post_id·url 필요")
    d = _need(channel, base)
    d.update(state="live", post_id=str(post_id), url=url, target_mode=target_mode, target_visibility=target_visibility)
    return _save(channel, d, base)


def delete_target(channel, base=None) -> dict:
    d = _need(channel, base)
    if d.get("state") != "live" or not d.get("post_id"):
        raise LookupError("올린 글 없음")
    return {"post_id": d["post_id"], "url": d.get("url"), "source_file": d.get("source_file"),
            "target_mode": d.get("target_mode"), "target_visibility": d.get("target_visibility")}


def clear_after_delete(channel, post_id, base=None) -> bool:
    d = load(channel, base)
    if not d or str(d.get("post_id")) != str(post_id):
        return False
    d.update(state="draft", post_id=None, url=None, target_mode=None, target_visibility=None)
    _save(channel, d, base)
    return True
