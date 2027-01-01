r"""통합 ChannelOps — 4채널(naver_blog/blogger/naver_clip/youtube) 공통 create/update/delete.

dispatch(channel, action, payload, confirm_title='', dry_run=True, mode='draft')
- mode: draft(기본, 임시저장·비공개) / live(blogger·naver_blog 만 실제 공개). 기본값이 안전.
- payload: create {"spec":{...}} / update {"post_id":..,"spec":{...}} / delete {"post_id":..}
- 공통 안전장치: confirm_title 가드(update/delete), verify_result(url:null 차단), elapsed_ms.
- naver_blog·blogger 는 기존 *_ops 모듈 재사용. naver_clip·youtube 는 얇은 어댑터 —
  dry_run 만 구현, 실행(dry_run=False)은 not_wired 로 차단(주열님 1탭 컨펌 대상).
외부 변경은 dry_run=False 명시 + 각 채널 모듈의 자체 가드를 통과할 때만.
"""
from __future__ import annotations

import time

ACTIONS = ("create", "update", "delete")
VISIBILITIES = ("private", "unlisted", "public")  # youtube 전용 4번째 액션 "visibility" 허용값


def _blog_adapter(modname: str):
    def run(action, payload, confirm_title, dry_run, mode="draft"):
        import importlib
        m = importlib.import_module(f"tools.{modname}")
        spec, pid = payload.get("spec"), payload.get("post_id")
        if action == "create":
            return m.create(spec, dry_run=dry_run, mode=mode)
        if payload.get("draft") and hasattr(m, "draft_update"):  # logNo 없는 임시저장(제목 일치, [TEST] 전용)
            if action == "update":
                return m.draft_update(spec, confirm_title, dry_run=dry_run)
            return m.draft_delete(confirm_title, dry_run=dry_run)
        if action == "update":
            if mode == "live":  # live 는 update 가 mode 를 받는 모듈에만 전달(미전달 시 draft 로 떨어져 발행글 수정이 항상 실패)
                return m.update(pid, spec, confirm_title, dry_run=dry_run, mode=mode)
            return m.update(pid, spec, confirm_title, dry_run=dry_run)
        return m.delete(pid, confirm_title, dry_run=dry_run)
    return run


def _run_cli(cmd: list, timeout: int = 900) -> dict:
    import os
    import subprocess
    import sys
    root = __import__("pathlib").Path(__file__).resolve().parent.parent
    venv_py = root / "studio" / ".venv" / "Scripts" / "python.exe"  # 시스템 python 엔 numpy 없음(audio_defects)
    r = subprocess.run([str(venv_py) if venv_py.is_file() else sys.executable, *cmd], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, cwd=str(__import__("pathlib").Path(__file__).resolve().parent.parent), env={**os.environ, "PYTHONUTF8": "1"})
    return {"ok": r.returncode == 0, "state": "done" if r.returncode == 0 else "failed",
            "returncode": r.returncode, "tail": (r.stdout or "")[-400:], "stderr_tail": (r.stderr or "")[-200:]}


def _build_cmd(channel: str, action: str, payload: dict, mode: str = "draft") -> list | None:
    """안전 모드 고정: naver_clip=--spec 검토(draft, 공개 플래그 없음) / youtube=--visibility private.
    공개 전환 플래그는 절대 넣지 않는다. 미지원 조합은 None."""
    spec, pid = payload.get("spec") or {}, payload.get("post_id")
    if channel == "naver_clip" and action == "create":
        import json
        import tempfile
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(spec, f, ensure_ascii=False)
        f.close()
        # draft 모드 = 폼 채우고 `임시저장` 까지(등록 클릭 없음). 공개 플래그(--publish)는 draft 에서 절대 넣지 않는다.
        if mode == "live":   # [TEST] 더미 공개 게시(주열님 2026-12-29) — 호출 전 _clip_live_ok 가 [TEST] 제목·설명만 통과시킨다
            return ["-m", "studio.uploaders.naver_clip_uploader", "--spec", f.name, "--publish"]
        return ["-m", "studio.uploaders.naver_clip_uploader", "--spec", f.name, "--draft"]
    if channel == "youtube" and action == "create":
        cmd = ["-m", "youtube_uploader", "--video", str(spec["video"]), "--visibility", "private"]
        if spec.get("channel"):  # youtube_uploader 는 --channel 필수
            cmd += ["--channel", str(spec["channel"])]
        if spec.get("meta"):
            cmd += ["--meta", str(spec["meta"])]
        return cmd
    if channel == "youtube" and action == "update":
        cmd = ["-m", "youtube_uploader", "--update-meta", str(pid), "--confirm-title", str(payload.get("confirm_title", ""))]
        if spec.get("channel"):
            cmd += ["--channel", str(spec["channel"])]
        if spec.get("title") is not None:
            cmd += ["--new-title", str(spec["title"])]
        if spec.get("description") is not None:
            cmd += ["--new-desc", str(spec["description"])]
        return cmd  # 공개 상태 플래그 없음(제목·설명만)
    if channel == "youtube" and action == "visibility":
        cmd = ["-m", "youtube_uploader", "--set-visibility", str(pid), "--to", str(spec.get("visibility", "")),
               "--confirm-title", str(payload.get("confirm_title", ""))]
        if spec.get("channel"):
            cmd += ["--channel", str(spec["channel"])]
        return cmd
    if channel == "youtube" and action == "purge":  # 영구 삭제 — 비공개+제목일치는 uploader 가 화면에서 재확인
        cmd = ["-m", "youtube_uploader", "--delete-video", str(pid), "--confirm-title", str(payload.get("confirm_title", ""))]
        if spec.get("channel"):
            cmd += ["--channel", str(spec["channel"])]
        return cmd
    if channel == "youtube" and action == "delete":
        return ["-m", "youtube_uploader", "--take-down", str(pid)]  # 삭제 아님, 비공개 전환
    return None


SUPPORTED = {("create", "naver_clip"), ("update", "naver_clip"), ("delete", "naver_clip"),
             ("create", "youtube"), ("delete", "youtube"), ("update", "youtube"),
             ("visibility", "youtube"), ("purge", "youtube")}  # youtube purge=영구 삭제(--delete-video) / delete = take-down(비공개 전환), 삭제 아님


def _clip_edit(action: str, payload: dict, confirm_title: str, page_fn=None) -> dict:
    """네이버 클립 임시저장(draft) 수정·삭제. 제목 정확 일치 가드는 uploader 안에서 한 번 더 확인한다.
    page_fn(fn)->dict 는 테스트용 주입점(기본=실브라우저)."""
    from studio.uploaders import naver_clip_uploader as ncu
    pid, spec = payload.get("post_id"), payload.get("spec") or {}
    try:
        ncu.draft_id_of(pid)
    except ncu.ClipError as e:
        return {"ok": False, "state": "failed", "error": str(e)}
    fn = (lambda page: ncu.update_draft(page, pid, spec, confirm_title)) if action == "update" \
        else (lambda page: ncu.delete_draft(page, pid, confirm_title))
    res = (page_fn or ncu.run_with_page)(fn)
    state = "needs_login" if res.get("status") == "needs_login" else ("done" if res.get("ok") else "failed")
    return {**res, "state": state}


def _first_line(t) -> str:
    return str(t or "").strip().split("\n")[0].strip()


def _clip_live_ok(action: str, spec: dict, confirm_title: str) -> str | None:
    """네이버 클립 공개(live) 작업은 `[TEST]` 더미만. 허용이면 None, 아니면 거부 사유.
    공개 클립은 목록 제목(=설명 첫 줄)으로 식별한다 — create 는 설명 첫 줄, update/delete 는 confirm_title 이 [TEST] 여야 한다."""
    if action == "create":
        if spec.get("real_live") is True:   # 주열님 지시 2027-01-01: 실제 클립 공개는 승인 큐 1탭 + 스펙에 real_live 명시일 때만
            if not str(spec.get("description") or "").strip() or not str(spec.get("title") or "").strip():
                return "실제 공개 게시는 title·description 필요"
            return None
        if not _first_line(spec.get("description")).startswith("[TEST]") or not str(spec.get("title") or "").startswith("[TEST]"):
            return "공개 게시는 [TEST] 제목·설명(첫 줄) 더미만 허용"
    elif action in ("update", "delete"):
        if not str(confirm_title or "").startswith("[TEST]"):
            return "공개 클립 수정·삭제는 [TEST] 제목만 허용"
        if action == "update" and not _first_line(spec.get("description")).startswith("[TEST]"):
            return "공개 클립 수정 설명(첫 줄)도 [TEST] 로 시작해야 함"
    else:
        return f"naver_clip {action} 은 공개 모드 미지원"
    return None


def _clip_public_edit(action: str, spec: dict, confirm_title: str, page_fn=None) -> dict:
    """공개 [TEST] 클립 수정·삭제. 제목 정확 일치·같은 제목 '공개' 행 1개 가드는 uploader 안에서 한 번 더 확인한다."""
    from studio.uploaders import naver_clip_uploader as ncu
    fn = (lambda page: ncu.update_public_test_clip(page, confirm_title, str(spec.get("description") or ""))) if action == "update" \
        else (lambda page: ncu.delete_public_test_clip(page, confirm_title))
    res = (page_fn or ncu.run_with_page)(fn)
    state = "needs_login" if res.get("status") == "needs_login" else ("done" if res.get("ok") else "failed")
    return {**res, "state": state}


def _thin_adapter(channel: str, required: tuple):
    """naver_clip/youtube — dry_run 은 계획만, 실행은 안전 모드 CLI 위임."""
    def run(action, payload, confirm_title, dry_run, mode="draft"):
        if mode == "live":
            why = _clip_live_ok(action, payload.get("spec") or {}, confirm_title) if channel == "naver_clip" \
                else f"{channel} 은 live 불가(검토/비공개 고정)"
            if why:
                return {"ok": False, "state": "blocked", "error": why}
        if (action, channel) not in SUPPORTED:  # dry_run 도 실제와 동일하게 정직하게
            return {"ok": False, "state": "unsupported", "error": f"{channel} {action} 미지원(안전 모드)"}
        spec = payload.get("spec") or {}
        if action == "create":
            miss = [k for k in required if not spec.get(k)]
            if miss:
                return {"ok": False, "state": "failed", "error": f"필수 항목 누락: {miss}"}
        elif not payload.get("post_id"):
            return {"ok": False, "state": "failed", "error": "post_id 필요"}
        if action == "visibility" and spec.get("visibility") not in VISIBILITIES:
            return {"ok": False, "state": "failed", "error": f"visibility 는 {'/'.join(VISIBILITIES)} 중 하나"}
        plan = {"channel": channel, "action": action, "post_id": payload.get("post_id"),
                "title": spec.get("title"),
                "mode": ("live" if mode == "live" else "draft") if channel == "naver_clip" else "private"}
        if dry_run:
            return {"ok": True, "state": "dry_run", **plan}
        if channel == "youtube" and action in ("visibility", "purge"):
            payload = {**payload, "confirm_title": confirm_title}
        if channel == "youtube" and action == "update":
            if not any(spec.get(k) is not None for k in ("title", "description")):
                return {"ok": False, "state": "failed", "error": "수정할 title/description 필요"}
            payload = {**payload, "confirm_title": confirm_title}
        if channel == "naver_clip" and action in ("update", "delete"):
            if mode == "live":   # 공개 [TEST] 클립 — 제목 일치 '공개' 행 1개일 때만(uploader 가드)
                return {**_clip_public_edit(action, spec, confirm_title), **plan, "no_url_ok": True}
            return {**_clip_edit(action, payload, confirm_title), **plan, "no_url_ok": True}
        cmd = _build_cmd(channel, action, payload, mode)
        # 검토/비공개 결과는 공개 url 이 없을 수 있다 → url_null 검사 면제
        return {**_run_cli(cmd), **plan, "no_url_ok": True}
    return run


REGISTRY = {
    "naver_blog": _blog_adapter("naver_blog_ops"),
    "blogger": _blog_adapter("blogger_blog_ops"),
    "naver_clip": _thin_adapter("naver_clip", ("title", "video")),
    "youtube": _thin_adapter("youtube", ("title", "video")),
}


def guard_confirm(action: str, confirm_title: str) -> str | None:
    if action in ("update", "delete", "visibility", "purge"):
        t = str(confirm_title or "")
        if not t.strip():
            return "confirm_title 필수(update/delete/visibility/purge)"
        if t != t.strip():
            return "confirm_title 앞뒤 공백 — 차단"
    return None


def verify_result(res: dict, action: str, dry_run: bool) -> dict:
    """실제 create/update 성공인데 url 이 비면 실패로 돌린다(url:null 차단)."""
    ok = res.get("ok", res.get("state") not in ("failed", "needs_login", "not_wired"))
    if not dry_run and action in ("create", "update") and ok and not res.get("url") \
            and not res.get("no_url_ok"):
        return {**res, "ok": False, "state": "url_null", "error": "발행 결과에 url 없음 — 실패 처리"}
    return {**res, "ok": bool(ok)}


def dispatch(channel: str, action: str, payload: dict | None = None, confirm_title: str = "",
             dry_run: bool = True, mode: str = "draft") -> dict:
    t0 = time.perf_counter()
    base = {"channel": channel, "action": action, "dry_run": dry_run, "mode": mode}

    def done(res):
        return {**res, **base, "elapsed_ms": int((time.perf_counter() - t0) * 1000)}

    if channel not in REGISTRY:
        return done({"ok": False, "state": "failed", "error": f"알 수 없는 채널: {channel}"})
    if action not in ACTIONS + ("visibility", "purge"):
        return done({"ok": False, "state": "failed", "error": f"알 수 없는 액션: {action}"})
    if action in ("visibility", "purge") and channel != "youtube":
        return done({"ok": False, "state": "unsupported", "error": f"{channel} {action} 미지원"})
    if mode not in ("draft", "live"):
        return done({"ok": False, "state": "failed", "error": f"알 수 없는 mode: {mode}"})
    err = guard_confirm(action, confirm_title)
    if err:
        return done({"ok": False, "state": "blocked", "error": err})
    try:
        res = REGISTRY[channel](action, payload or {}, confirm_title, dry_run, mode)
    except Exception as e:  # 재시도 0회
        return done({"ok": False, "state": "failed", "error": f"{type(e).__name__}: {e}"})
    return done(verify_result(res, action, dry_run))
