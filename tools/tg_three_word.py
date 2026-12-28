"""텔레그램 3마디 — 올려 / 시안 다시 / 지워 줘 → tools/channel_current.py 직결.

안전선: 여기서는 **1탭 컨펌 버튼 생성·전송(또는 작업 등록)까지만** 한다. 공개·삭제 실행은 버튼 콜백(tpa.handle_callback)만.
채널은 말머리("블로거 올려")로 지정하고, 없으면 가장 최근 갱신된 current.json 슬롯을 쓴다.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / "tools", ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from tools import channel_current as cc  # noqa: E402

PHRASES = {"publish": ("올려", "올려줘", "올려주세요"),
           "redo": ("시안다시", "수정해줘", "시안다시해줘"),
           "delete": ("지워줘", "올린거삭제해줘", "올린거지워줘")}
ALIASES = (("네이버블로그", "naver_blog"), ("네이버클립", "naver_clip"), ("블로그", "naver_blog"),
           ("블로거", "blogger"), ("클립", "naver_clip"), ("유튜브", "youtube"))
DELETE_KIND = {"naver_blog": "naver_blog_delete", "blogger": "blogger_delete",
               "naver_clip": "naver_clip_delete", "youtube": "youtube_takedown"}


def parse(text: str):
    """→ (action, channel|None) 또는 None. 정확히 3마디 문구만(문장 속 '올려'는 무시)."""
    t = re.sub(r"[\s.!?~]+", "", text or "")
    ch = None
    for alias, name in ALIASES:
        if t.startswith(alias):
            ch, t = name, t[len(alias):]
            break
    for act, words in PHRASES.items():
        if t in words:
            return act, ch
    return None


def pick_channel(ch=None, base=None):
    if ch:
        return ch if cc.load(ch, base) else None
    slots = [(d.get("updated_at") or "", c) for c in cc.CHANNELS if (d := cc.load(c, base))]
    return max(slots)[1] if slots else None


def title_of(d: dict) -> str:
    if d.get("title"):
        return str(d["title"]).strip()
    try:
        s = Path(d["source_file"]).read_text(encoding="utf-8-sig")
    except (OSError, KeyError):
        return ""
    m = re.search(r"<title>(.*?)</title>", s, re.S | re.I) or re.search(r"^title:\s*(.+)$", s, re.M) \
        or re.search(r"^#\s+(.+)$", s, re.M)
    return m.group(1).strip() if m else ""


def _enqueue(*a, **k):
    import approved_publish as ap
    return ap.enqueue(*a, **k)


def _send_pending(only, entries):
    import tg_publish_approval as tpa
    return tpa.send_pending(only, entries=entries)


def handle(text: str, reply, save=None, *, base=None, enqueue=None, send_pending=None):
    """반환: None(3마디 아님) | 'blocked' | 'buttons' | 'dup' | 'redo'."""
    cmd = parse(text)
    if not cmd:
        return None
    act, want = cmd
    enqueue, send_pending = enqueue or _enqueue, send_pending or _send_pending
    ch = pick_channel(want, base)
    if not ch:
        reply("🚫 전송 차단: 현재 작업 없음")
        return "blocked"
    d = cc.load(ch, base)
    if act == "redo":
        if save is None:
            reply("🚫 전송 차단: 등록 경로 없음")
            return "blocked"
        save(f"{ch} 시안 다시: tools.channel_current.refresh_draft('{ch}', 새내용, send=미리보기발송)로 "
             f"{d.get('source_file')} 를 덮어쓴다(새 파일 금지, 미리보기 재발송). 공개·발행 금지.")
        reply(f"📥 시안 다시 접수 ({ch})")
        return "redo"
    if act == "publish":
        problems = cc.check_publishable(ch, base)
        if problems:
            reply(f"🚫 전송 차단: {problems[0]}")
            return "blocked"
        src = Path(d["source_file"])
        if ch == "naver_blog":
            entry, errs = enqueue("naver_blog", draft=str(src))
        elif ch == "blogger":
            entry, errs = enqueue("blogger", manuscript_dir=str(src.parent))
        elif ch == "youtube":
            meta = d.get("meta_file") or str(src.with_name(re.sub(r"_final$", "", src.stem) + "_meta.txt"))
            entry, errs = enqueue("econ_youtube", video=str(src), meta=meta)  # 큐 등록+QA만. 공개는 1탭 버튼 뒤
        else:  # naver_clip: 큐 등록+QA만(draft 임시저장 고정). 실행은 1탭 버튼 뒤
            entry, errs = enqueue("naver_clip_upload", video=str(src), title=title_of(d))
    else:
        try:
            tgt = cc.delete_target(ch, base)
        except LookupError as e:
            reply(f"🚫 전송 차단: {e}")
            return "blocked"
        et = title_of(d)
        if not et:
            reply("🚫 전송 차단: 삭제 확인용 제목 없음")
            return "blocked"
        entry, errs = enqueue(DELETE_KIND[ch], post_id=tgt["post_id"], expected_title=et,
                              target_mode=tgt.get("target_mode"), target_visibility=tgt.get("target_visibility"))
    if errs or not entry:
        reply(f"🚫 전송 차단: {(errs or ['큐 등록 실패'])[0]}")
        return "blocked"
    sent = send_pending(entry["id"], [entry])  # precheck 실패면 안에서 '🚫 전송 차단' 문구를 보낸다
    if sent:
        reply("📨 1탭 컨펌 버튼을 보냈습니다 — 눌러야만 실행됩니다")
        return "buttons"
    return "dup"
