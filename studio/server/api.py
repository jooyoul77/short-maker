"""HTTP API (스펙 §9). host 는 127.0.0.1 고정 (studio/app.py)."""
from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from studio.env import load_env
from studio.core import project as proj
from studio.core import timeline
from studio.core.paths import ROOT, KitPaths, check_kit_name
from studio.pipeline import ffmpeg as ff
from studio.server.jobs import ACTIVE, BusyError, JobManager

load_env()

WEB = Path(__file__).resolve().parents[1] / "web"
# 스펙 §9 는 assets|output|input 만 허용한다. 이 프로젝트의 BGM 은 루트의 bgm/ 에 있어 하나만 더한다.
MEDIA_TOP = ("assets", "output", "input", "bgm")
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
VID_EXT = {".mp4", ".mov", ".webm", ".mkv"}
_save_lock = threading.Lock()
# Windows 는 레지스트리 설정에 따라 .js 를 text/plain 으로 내려 ES module 이 막힌다 -> 명시 등록
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("video/mp4", ".mp4")
mimetypes.add_type("audio/wav", ".wav")
mimetypes.add_type("audio/mpeg", ".mp3")


def safe_media(path: str) -> Path:
    """경로 탈출 차단: 화이트리스트 최상위 폴더 + resolve() 후 그 폴더 하위인지 검사."""
    rel = path.replace("\\", "/").lstrip("/")
    top = rel.split("/", 1)[0]
    if top not in MEDIA_TOP or "\x00" in rel:
        raise HTTPException(404, "허용되지 않은 경로")
    base = (ROOT / top).resolve()
    p = (ROOT / rel).resolve()
    if p != base and base not in p.parents:
        raise HTTPException(404, "허용되지 않은 경로")
    if not p.is_file():
        raise HTTPException(404, "파일이 없습니다")
    return p


def _kit(kit: str) -> str:
    try:
        return check_kit_name(kit)
    except ValueError as e:
        raise HTTPException(400, str(e))


def _load(kit: str) -> dict:
    try:
        return proj.load(_kit(kit))
    except proj.ProjectError as e:
        raise HTTPException(404, str(e))


def create_app() -> FastAPI:
    app = FastAPI(title="short-maker studio", docs_url="/api/docs", openapi_url="/api/openapi.json")
    jm = JobManager()
    stale = jm.recover()
    jm.start()
    app.state.jobs = jm
    app.state.recovered = stale

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        resp = await call_next(request)
        if not request.url.path.startswith("/media/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    # ------------------------------------------------------------ 화면
    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html", media_type="text/html")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        from fastapi.responses import Response
        return Response(status_code=204)

    app.mount("/static", StaticFiles(directory=str(WEB)), name="static")

    @app.get("/api/config")
    def config():
        """미리보기가 렌더와 같은 상수를 쓰도록 서버 값을 내려 준다."""
        return {"zoom_per_sec": ff.ZOOM_PER_SEC, "gap": timeline.GAP, "max_freeze": timeline.MAX_FREEZE,
                "recovered_jobs": app.state.recovered}

    # ------------------------------------------------------------ 킷/프로젝트
    @app.get("/api/kits")
    def kits():
        out = []
        for d in sorted((ROOT / "kits").glob("*/project.json")):
            try:
                p = json.loads(d.read_text(encoding="utf-8"))
                out.append({"kit": d.parent.name, "title": p["meta"].get("title", ""),
                            "duration": p["meta"].get("duration", 0), "updated_at": p.get("updated_at"),
                            "revision": p.get("revision", 0)})
            except (json.JSONDecodeError, KeyError, OSError):
                out.append({"kit": d.parent.name, "title": "(project.json 읽기 실패)", "duration": 0,
                            "updated_at": None, "revision": 0})
        return out

    @app.post("/api/kits")
    async def new_kit(request: Request):
        body = await request.json()
        kit = _kit(str(body.get("kit", "")))
        if KitPaths(kit).project.exists():
            raise HTTPException(409, f"이미 있는 킷입니다: {kit}")
        cmd = [sys.executable, "-m", "studio.cli", "init", "--kit", kit]
        from studio import guards
        warnings: list[str] = []
        if body.get("genre"):   # Phase 17: 장르 프리셋 -> 템플릿·내보내기·자막 프리셋 기본값 (직접 고른 값 우선)
            try:
                g = guards.load_genre(str(body["genre"]))
            except guards.GenreError as e:
                raise HTTPException(400, str(e))
            body.setdefault("template", g.get("template"))
            for k in ("preset_export", "preset_subtitle"):
                if not body.get(k) and g.get("order", {}).get(k):
                    body[k] = g["order"][k]
        beats_in = body.get("beats") or {}
        warnings += guards.script_warnings(body.get("title"), *beats_in.values())
        if body.get("template"):  # 새 상품 마법사: 상품명 + 7단계 대본으로 시작
            tpl = str(body["template"])
            if not re.fullmatch(r"[a-z0-9_-]+", tpl):
                raise HTTPException(400, "잘못된 템플릿 이름")
            title = str(body.get("title") or "").strip()
            if not title:
                raise HTTPException(400, "상품명을 입력하세요")
            cmd += ["--template", tpl, "--title", title, "--from", "kits/_none_.json"]
            if body.get("product_en"):
                cmd += ["--product-en", str(body["product_en"])]
            for k, v in (body.get("beats") or {}).items():
                if re.fullmatch(r"[a-z]+", str(k)) and str(v).strip():
                    cmd += ["--beat", f"{k}={str(v).strip()}"]
        else:
            script = body.get("script") or "script.json"
            sp = (ROOT / script).resolve()
            if ROOT not in sp.parents or not sp.exists():
                raise HTTPException(400, f"대본 파일이 없습니다: {script}")
            cmd += ["--from", str(sp)]
        for k, flag in (("preset_subtitle", "--preset-subtitle"), ("preset_export", "--preset-export"),
                        ("preset_bgm", "--preset-bgm")):
            if body.get(k):
                if not re.fullmatch(r"[a-z0-9_]+", str(body[k])):
                    raise HTTPException(400, "잘못된 프리셋 이름")
                cmd += [flag, str(body[k])]
        r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, PYTHONUTF8="1"))
        if r.returncode != 0:
            raise HTTPException(500, (r.stdout + r.stderr)[-800:])
        return {"kit": kit, "warnings": warnings}

    @app.get("/api/genres")
    def genres_list():
        from studio import guards
        return guards.list_genres()

    @app.post("/api/guards/check")
    async def guards_check(request: Request):
        """UI 실시간 가드: 주문/마법사 입력(template·genre·chain_last_frame·force_chain·texts)을 검사해 정규화 결과와 경고를 돌려준다."""
        from studio import guards
        body = await request.json()
        order = {k: body[k] for k in ("template", "genre", "chain_last_frame", "force_chain") if k in body}
        try:
            r = guards.apply_order_guards({**order, "narration": " ".join(str(t) for t in (body.get("texts") or []))})
        except guards.GenreError as e:
            raise HTTPException(400, str(e))
        return {"chain_last_frame": bool(r.get("chain_last_frame")), "warnings": r["_warnings"]}

    @app.get("/api/templates")
    def templates():
        from studio.pipeline import scenes
        t = scenes.load_template("product_short")
        return {"id": "product_short", "beats": [{k: b[k] for k in ("id", "label", "seconds", "script")}
                                                  for b in t["beats"]]}

    @app.get("/api/presets")
    def presets_list():
        from studio import presets
        return presets.list_presets()

    @app.post("/api/presets/apply")
    async def presets_apply(request: Request):
        """프리셋(자막/내보내기/BGM)을 현재 project.json 에 적용해 저장한다. 결과 project 를 돌려준다."""
        from studio import presets
        body = await request.json()
        kit = _kit(str(body.get("kit", "")))
        with _save_lock:
            cur = _load(kit)
            if int(body.get("revision", 0)) < int(cur.get("revision", 0)) and not body.get("force"):
                return JSONResponse({"detail": "conflict", "project": cur}, status_code=409)
            try:
                new, warns = presets.apply_many(cur, body.get("subtitle"), body.get("export"), body.get("bgm"))
            except presets.PresetError as e:
                raise HTTPException(400, str(e))
            timeline.normalize(new)
            errs, _ = proj.validate(new, None)
            if errs:
                return JSONResponse({"detail": "invalid", "errors": errs}, status_code=422)
            saved = proj.save(kit, new)
        return {"project": saved, "warnings": warns}

    @app.get("/api/project")
    def get_project(kit: str):
        p = _load(kit)
        errs, warns = proj.validate(p, kit)
        return JSONResponse(p, headers={"X-Validation-Errors": str(len(errs)), "X-Validation-Warnings": str(len(warns))})

    @app.put("/api/project")
    async def put_project(request: Request):
        body = await request.json()
        kit = _kit(str(body.get("kit", "")))
        new = body.get("project")
        if not isinstance(new, dict):
            raise HTTPException(400, "project 가 없습니다")
        with _save_lock:
            cur = _load(kit)
            if int(body.get("revision", 0)) < int(cur.get("revision", 0)) and not body.get("force"):
                return JSONResponse({"detail": "conflict", "project": cur}, status_code=409)
            new["revision"] = cur.get("revision", 0)
            timeline.normalize(new)
            errs, warns = proj.validate(new, None)
            if errs:
                return JSONResponse({"detail": "invalid", "errors": errs, "warnings": warns}, status_code=422)
            saved = proj.save(kit, new)
        return {"revision": saved["revision"], "saved_at": saved["updated_at"],
                "duration": saved["meta"]["duration"], "warnings": warns}

    @app.get("/api/thumbs")
    def thumbs(kit: str):
        """씬 카드용 썸네일: 씬 이미지 > 정지컷 원본 > 프록시 jpg."""
        p = _load(kit)
        kp = KitPaths(kit)
        out = {}
        for s in p["scenes"]:
            sid = s["id"]
            cands = [s.get("image"), KitPaths.rel(kp.scene_image(sid))]
            cands += [c["src"] for c in p["clips"] if c["scene_id"] == sid and c["kind"] == "still"]
            cands.append(KitPaths.rel(kp.proxy / f"{sid}.jpg"))
            out[sid] = next((c for c in cands if c and (ROOT / c).is_file()), None)
        return out

    # ------------------------------------------------------------ 업로드 (원본 바이트 그대로: 추가 의존성 없음)
    @app.post("/api/upload")
    async def upload(request: Request, kit: str, scene_id: str = "", name: str = "upload.png"):
        _kit(kit)
        ext = Path(name).suffix.lower()
        if ext not in IMG_EXT | VID_EXT:
            raise HTTPException(400, f"지원하지 않는 형식: {ext}")
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name).stem)[:40] or "upload"
        dest_dir = ROOT / "input"
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / f"{kit}_{scene_id or 'x'}_{safe}{ext}"
        data = await request.body()
        if not data:
            raise HTTPException(400, "빈 파일")
        dest.write_bytes(data)
        return {"path": KitPaths.rel(dest), "kind": "video" if ext in VID_EXT else "still", "bytes": len(data)}

    # ------------------------------------------------------------ 미디어 (Range 지원: FileResponse)
    @app.get("/media/{path:path}")
    def media(path: str):
        return FileResponse(safe_media(path), headers={"Cache-Control": "no-cache"})

    @app.post("/api/frame")
    async def frame(request: Request):
        """영상의 한 프레임을 PNG 로 뽑는다 (우클릭 [정지컷으로])."""
        body = await request.json()
        kit = _kit(str(body.get("kit", "")))
        src = safe_media(str(body.get("src", "")))
        t = max(0.0, float(body.get("t", 0)))
        cid = re.sub(r"[^A-Za-z0-9_]", "", str(body.get("clip_id", "x")))[:12] or "x"
        out = KitPaths(kit).img / f"{cid}_still.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            ff.run_ffmpeg(["-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", str(out)], cwd=ROOT)
        except Exception as e:
            raise HTTPException(500, str(e)[-400:])
        return {"path": KitPaths.rel(out)}

    @app.post("/api/open-folder")
    async def open_folder(request: Request):
        body = await request.json()
        kp = KitPaths(_kit(str(body.get("kit", ""))))
        target = kp.out if kp.out.exists() else ROOT
        try:
            if sys.platform == "win32":
                if kp.final.exists():
                    subprocess.Popen(["explorer", f"/select,{kp.final}"])
                else:
                    os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                return {"ok": False, "path": str(target), "note": "Windows 가 아니라 폴더를 열지 않았습니다."}
        except Exception as e:
            raise HTTPException(500, str(e))
        return {"ok": True, "path": str(target)}

    # ------------------------------------------------------------ 작업
    def _scene(p: dict, sid: str) -> dict:
        s = next((x for x in p["scenes"] if x["id"] == sid), None)
        if not s:
            raise HTTPException(400, f"없는 씬: {sid}")
        return s

    def _apply_prompt(kit: str, sid: str, field: str, body: dict) -> None:
        """요청에 prompt/seed 가 있으면 project.json 에 먼저 반영한다 (revision 증가)."""
        with _save_lock:
            p = proj.load(kit)
            s = _scene(p, sid)
            changed = False
            if isinstance(body.get("prompt"), str) and body["prompt"].strip() and body["prompt"] != s[field]:
                s[field] = body["prompt"].strip()
                s["prompt_source"] = "human"
                changed = True
            if body.get("seed") not in (None, "") and int(body["seed"]) != s["seed"]:
                s["seed"] = int(body["seed"])
                changed = True
            if changed:
                proj.save(kit, p)

    @app.post("/api/jobs/{kind}")
    async def submit(kind: str, request: Request):
        body = await request.json()
        kit = _kit(str(body.get("kit", "")))
        p = _load(kit)
        label = ""
        args: list[str]
        if kind == "scene-image":
            sid = str(body.get("scene_id", ""))
            _scene(p, sid)
            _apply_prompt(kit, sid, "prompt_image", body)
            args, label = ["image", "--kit", kit, "--scene", sid], sid
        elif kind == "scene-clip":
            sid = str(body.get("scene_id", ""))
            _scene(p, sid)
            _apply_prompt(kit, sid, "prompt_i2v", body)
            args = ["clip", "--kit", kit, "--scene", sid, "--width", str(int(body.get("width") or 704)),
                    "--height", str(int(body.get("height") or 1248))]
            if body.get("length"):
                args += ["--length", str(int(body["length"]))]
            label = sid
        elif kind == "clip-all":  # 모든 정지컷 씬 I2V 일괄 (GPU, 순차)
            if not any(c["kind"] == "still" for c in p["clips"]):
                raise HTTPException(400, "정지컷이 없습니다. 모든 씬이 이미 영상입니다.")
            args = ["clip", "--kit", kit, "--all-stills", "--width", str(int(body.get("width") or 704)),
                    "--height", str(int(body.get("height") or 1248))]
            label = "정지컷 전체"
        elif kind == "tts":
            args = ["tts", "--kit", kit]
            if body.get("voice"):
                args += ["--voice", str(body["voice"])]
            if body.get("rate"):
                args += ["--rate", str(body["rate"])]
            ids = body.get("scene_ids")
            if ids:
                args += ["--scenes", ",".join(str(i) for i in ids)]
                label = ",".join(ids)
        elif kind == "align":
            args = ["align", "--kit", kit, "--model", str(body.get("model") or "large-v3")]
        elif kind == "proxy":
            args = ["proxy", "--kit", kit]
        elif kind == "export":
            # 저장된 project.json 을 다시 읽어 검증한 뒤 시작한다 (스펙 §9). 실패면 400 + 위반 목록.
            errs, _ = proj.validate(p, kit)
            if errs:
                return JSONResponse({"detail": "invalid", "errors": errs}, status_code=400)
            args = ["export", "--kit", kit]
            if body.get("crf") not in (None, ""):
                args += ["--crf", str(int(body["crf"]))]
            if body.get("preset"):
                if not re.fullmatch(r"[a-z]+", str(body["preset"])):
                    raise HTTPException(400, "잘못된 preset")
                args += ["--preset", str(body["preset"])]
        else:
            raise HTTPException(404, f"알 수 없는 작업: {kind}")
        try:
            job = jm.submit(kind, kit, args, label)
        except BusyError as e:
            return JSONResponse({"detail": str(e)}, status_code=409)
        return {"job_id": job["id"], "revision": proj.load(kit).get("revision", 0)}

    @app.get("/api/jobs")
    def jobs(kit: str | None = None):
        return [{k: j[k] for k in ("id", "kind", "kit", "label", "status", "progress", "started_at", "message")}
                for j in jm.list(kit)]

    @app.get("/api/jobs/{jid}")
    def job(jid: str):
        j = jm.get(jid)
        if not j:
            raise HTTPException(404, "없는 작업")
        return j

    @app.post("/api/jobs/{jid}/cancel")
    def cancel(jid: str):
        return {"ok": jm.cancel(jid)}

    @app.get("/api/jobs/{jid}/events")
    async def events(jid: str):
        if not jm.get(jid):
            raise HTTPException(404, "없는 작업")

        async def gen():
            last = None
            while True:
                j = jm.get(jid)
                if not j:
                    return
                snap = {"id": jid, "status": j["status"], "progress": round(j["progress"], 3),
                        "message": j["message"]}
                if snap != last:
                    yield f"event: progress\ndata: {json.dumps(snap, ensure_ascii=False)}\n\n"
                    last = snap
                if j["status"] not in ACTIVE:
                    yield f"event: done\ndata: {json.dumps(j, ensure_ascii=False)}\n\n"
                    return
                await asyncio.sleep(0.5)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------ 떡상 레이더 (Phase 9)
    from starlette.concurrency import run_in_threadpool
    from studio import radar

    @app.get("/api/radar/status")
    def radar_status():
        return radar.status()          # 키 값은 내보내지 않는다 (bool 만)

    @app.post("/api/radar/search")
    async def radar_search(request: Request):
        body = await request.json()
        kw = str(body.get("keyword", "")).strip()
        if not kw:
            raise HTTPException(400, "keyword 가 필요합니다")
        try:
            return await run_in_threadpool(radar.search_viral, kw, 50, 30, bool(body.get("refresh", False)))
        except radar.RadarError as e:
            if e.quota:   # 쿼터 초과: 저장된 결과로 200 응답
                h = radar.history(kw, 50)
                return {"keyword": kw, "cached": True, "results": h["results"], "summary": h["summary"],
                        "searched_at": radar.radar_db.now(), "warning": "유튜브 쿼터 초과 - 저장된 결과 표시 (" + str(e)[:120] + ")"}
            raise HTTPException(502, str(e))

    @app.get("/api/radar/history")
    def radar_history(keyword: str = "", limit: int = 50):
        return radar.history(keyword or None, max(1, min(limit, 200)))

    @app.get("/api/radar/video/{video_id}")
    def radar_video(video_id: str):
        r = radar.radar_db.get_video(video_id)
        if not r:
            raise HTTPException(404, "저장된 영상이 없습니다")
        return radar._item_from_row(r) | {"transcript": r.get("transcript"), "cut_tempo_json": r.get("cut_tempo_json")}

    @app.post("/api/radar/channel")
    async def radar_channel(request: Request):
        body = await request.json()
        url = str(body.get("url", "")).strip()
        if not url:
            raise HTTPException(400, "url 이 필요합니다")
        try:
            return await run_in_threadpool(radar.analyze_channel, url)
        except radar.RadarError as e:
            raise HTTPException(502, str(e))

    @app.get("/api/radar/channel/{channel_id}")
    def radar_channel_saved(channel_id: str):
        r = radar.channel_saved(channel_id)
        if not r:
            raise HTTPException(404, "저장된 채널이 없습니다")
        return r

    # ------------------------------------------------------------ 원클릭 리메이크 (Phase 10)
    from studio import remake

    @app.post("/api/radar/remake")
    async def radar_remake(request: Request):
        body = await request.json()
        prod = body.get("product") or {}
        name, price = str(prod.get("name", "")).strip(), str(prod.get("price", "")).strip()
        if not str(body.get("video_id", "")).strip():
            raise HTTPException(400, "video_id 가 필요합니다")
        if not name or not price:
            raise HTTPException(400, "상품명(name)과 가격(price)은 필수입니다")
        product = {"name": name, "price": price, "features": str(prod.get("features", "")).strip(),
                   "product_en": str(prod.get("product_en", "")).strip(),
                   "formula_channel_id": str(prod.get("formula_channel_id", "")).strip()}
        kit = str(body.get("kit") or "").strip() or None
        if kit:
            _kit(kit)
        return await run_in_threadpool(remake.start_remake, str(body["video_id"]).strip(), product, kit, jm)

    @app.get("/api/radar/formulas")
    def radar_formulas():
        """공식(formula_summary)이 저장된 경쟁 채널 목록 - 리메이크 모달 드롭다운용."""
        con = radar.radar_db.connect()
        try:
            rows = con.execute("SELECT channel_id,title,handle,analyzed_at FROM channels WHERE COALESCE(formula_summary,'')<>'' ORDER BY analyzed_at DESC").fetchall()
        finally:
            con.close()
        return [dict(r) for r in rows]

    @app.get("/api/radar/remake/{kit}")
    def radar_remake_state(kit: str):
        kit = _kit(kit)
        if not KitPaths(kit).project.exists():
            raise HTTPException(404, f"없는 킷입니다: {kit}")
        return remake.kit_state(kit, jm)

    @app.post("/api/radar/remake/{kit}/images")
    def radar_remake_images(kit: str):
        kit = _kit(kit)
        _load(kit)
        try:
            job = jm.submit("kit-images", kit, ["image", "--kit", kit], "리메이크 이미지")
        except BusyError as e:
            return JSONResponse({"detail": "GPU 사용 중(렌더) - 끝난 뒤 다시 눌러 주세요. " + str(e)}, status_code=409)
        return {"job_id": job["id"]}

    @app.post("/api/radar/remake/{kit}/i2v")
    def radar_remake_i2v(kit: str):
        """검수 후 2단계: 정지컷 전체 I2V (기존 clip-all 잡과 동일). GPU."""
        kit = _kit(kit)
        p = _load(kit)
        if not any(c["kind"] == "still" for c in p["clips"]):
            raise HTTPException(400, "정지컷이 없습니다. 모든 씬이 이미 영상입니다.")
        try:
            job = jm.submit("clip-all", kit, ["clip", "--kit", kit, "--all-stills", "--width", "704", "--height", "1248"], "정지컷 전체")
        except BusyError as e:
            return JSONResponse({"detail": "GPU 사용 중 - 끝난 뒤 다시 눌러 주세요. " + str(e)}, status_code=409)
        return {"job_id": job["id"]}

    return app
