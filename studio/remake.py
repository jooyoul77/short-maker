"""원클릭 리메이크: 벤치마크 쇼츠 분석 -> 대본(Gemini) -> 킷 초기화 -> 이미지 프롬프트 반영 -> FLUX 이미지 큐잉.
I2V 는 여기서 하지 않는다 (이미지를 눈으로 검수한 뒤 별도 버튼). GPU 를 직접 돌리지 않고 JobManager 큐에만 넣는다.

  python -m studio.remake --selftest
  python -m studio.remake analyze "<쇼츠 URL>"
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from studio import radar, radar_db
from studio.core.paths import ROOT, KitPaths, check_kit_name
from studio.radar import RadarError, gemini_json

BEATS = ["hook", "problem", "solution", "kit", "price", "trust", "cta"]
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ------------------------------------------------------------------ 킷 이름 / 인자
def make_kit_name(product: dict, existing=None) -> str:
    """product_en(없으면 name 의 ASCII 부분) -> 소문자·숫자·-·_ 킷 이름. 비면 'remake'. 중복이면 _2, _3 …"""
    existing = existing if existing is not None else (lambda k: KitPaths(k).project.exists())
    base = (product.get("product_en") or "").strip() or (product.get("name") or "")
    s = re.sub(r"[^a-z0-9]+", "_", base.lower().encode("ascii", "ignore").decode()).strip("_")[:24].strip("_") or "remake"
    if not re.match(r"[a-z0-9]", s):
        s = "remake"
    name, n = s, 1
    while existing(name):
        n += 1
        name = f"{s}_{n}"
    return check_kit_name(name)


def beat_args(beats: dict) -> list[str]:
    out = []
    for b in BEATS:
        v = (beats.get(b) or "").strip().replace("\n", " ")
        if v:
            out += ["--beat", f"{b}={v}"]
    return out


# ------------------------------------------------------------------ 1) 벤치마크 분석
def analyze_benchmark(video: dict) -> dict:
    vid = video.get("video_id") or "unknown"
    url = video.get("url") or f"https://youtu.be/{vid}"
    out = ROOT / "output" / "radar" / vid
    try:
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "analyze_short.py"), url, "--out", str(out)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                           cwd=str(ROOT), creationflags=NOWIN)
        sp = out / "summary.json"
        if r.returncode != 0 or not sp.exists():
            return {"error": ((r.stderr or r.stdout or "analyze_short 실패").strip()[-300:])}
        s = json.loads(sp.read_text(encoding="utf-8"))
    except Exception as e:   # 예외 대신 error 로 담아 계속 진행
        return {"error": f"{type(e).__name__}: {e}"}
    t, b = s.get("tempo") or {}, s.get("burned_subtitle") or {}
    tempo = {"avg_cut_sec": t.get("avg_shot_len"), "cuts_per_min": t.get("cuts_per_minute"),
             "first_cut_sec": t.get("first_cut_at") if t.get("first_cut_at") is not None else (s.get("first_2s") or {}).get("first_cut_at"),
             "duration": (s.get("video") or {}).get("duration"),
             "sub_pos": b.get("band_center_pct") or b.get("center_pct") or b.get("position") or None,
             "summary_path": str(sp)}
    if vid != "unknown" and radar_db.get_video(vid):
        radar_db.upsert_video({"video_id": vid, "views": video.get("views"), "subscribers": video.get("subscribers"),
                               "viral_score": video.get("viral_score"), "cut_tempo_json": json.dumps(tempo, ensure_ascii=False)})
    return tempo


# ------------------------------------------------------------------ 2) 대본
SCRIPT_SCHEMA = {"type": "OBJECT", "properties": {
    "product": {"type": "STRING"}, "narration": {"type": "STRING"},
    "beats": {"type": "OBJECT", "properties": {b: {"type": "STRING"} for b in BEATS}, "required": BEATS},
    "image_prompts": {"type": "OBJECT", "properties": {b: {"type": "STRING"} for b in BEATS}, "required": BEATS},
    "hook_text": {"type": "STRING"}, "cover_title": {"type": "STRING"}, "duration_sec": {"type": "NUMBER"}},
    "required": ["product", "narration", "beats", "image_prompts", "hook_text", "cover_title", "duration_sec"]}


def validate_script(d: dict) -> dict:
    if not isinstance(d, dict):
        raise RadarError("대본 JSON 이 객체가 아닙니다")
    for k in ("narration", "beats", "image_prompts"):
        if not d.get(k):
            raise RadarError(f"대본 JSON 에 {k} 가 없습니다")
    for grp in ("beats", "image_prompts"):
        miss = [b for b in BEATS if not str((d[grp] or {}).get(b, "")).strip()]
        if miss:
            raise RadarError(f"대본 JSON {grp} 에 단계가 빠졌습니다: {miss}")
    d.setdefault("product", "")
    d["hook_text"] = str(d.get("hook_text") or d["beats"]["hook"])[:30]
    d["cover_title"] = str(d.get("cover_title") or d["hook_text"])[:30]
    try:
        d["duration_sec"] = float(d.get("duration_sec") or 0)
    except (TypeError, ValueError):
        d["duration_sec"] = 0.0
    return d


def formula_text(channel_id: str | None) -> str:
    """viral_radar.db 에 저장된 경쟁 채널 공식(formula_summary)을 프롬프트용 문장으로."""
    if not channel_id:
        return ""
    d = radar_db.channel_detail(channel_id)
    if not d or not d.get("formula_summary"):
        return ""
    try:
        f = json.loads(d["formula_summary"])
    except json.JSONDecodeError:
        return ""
    if not isinstance(f, dict):
        return ""
    lines = [f"[경쟁 채널 '{d.get('title')}' 성공 공식 - 대본에 반영하라]",
             f"- 제목 공식: {f.get('formula_title', '')}", f"- 첫 3초 훅 공식: {f.get('formula_hook', '')}",
             f"- 대본 전개 공식: {f.get('formula_script', '')}"]
    if f.get("do"):
        lines.append("- 따라할 것: " + " / ".join(map(str, f["do"])))
    if f.get("dont"):
        lines.append("- 피할 것: " + " / ".join(map(str, f["dont"])))
    if f.get("sample_hook_lines"):
        lines.append("- 훅 예시: " + " / ".join(map(str, f["sample_hook_lines"][:3])))
    return "\n".join(lines)


def build_prompt(video: dict, tempo: dict, product: dict, formula: str = "") -> str:
    tpl = json.loads((ROOT / "studio" / "templates" / "product_short.json").read_text(encoding="utf-8"))
    steps = "\n".join(f"- {b['id']}({b['label']}, 권장 {b['seconds']}초): 예시 '{b['script']}'" for b in tpl["beats"])
    tp = ("컷 템포: " + json.dumps({k: v for k, v in tempo.items() if k != "summary_path"}, ensure_ascii=False)
          if tempo and not tempo.get("error") else "컷 템포: 알 수 없음(평균 2.5~3.5초 컷으로 가정)")
    return (f"기준(벤치마크) 쇼츠: 제목 '{video.get('title')}', 훅 '{video.get('hook_text')}'.\n"
            f"자막 앞부분: {(video.get('transcript') or '없음')[:1500]}\n{tp}\n\n"
            f"내 상품: 이름 {product.get('name')}, 가격 {product.get('price')}, 특징·구성 {product.get('features') or '-'}, "
            f"영어명 {product.get('product_en') or '-'}\n\n" + (formula + "\n\n" if formula else "") + "7단계 구조:\n{steps}\n\n"
            "같은 구조·템포로 이 상품용 22~28초 쇼츠 대본을 써라. 컷 평균 길이는 벤치마크와 비슷하게, 첫 3초에 훅, "
            "가격은 대본에 한 번 명시, 과장·최상급·효과 보장 표현 금지, 타사 브랜드명 금지. 한국어 존댓말 구어체. "
            "image_prompts 는 각 단계 영어 이미지 프롬프트로 'vertical 9:16, photorealistic, no text' 를 포함하고, "
            "상품은 영어명을 그대로 써라. narration 은 7단계 beats 를 이어 붙인 전체 대본. JSON 만 답하라.")


def write_script(video: dict, tempo: dict, product: dict) -> dict:
    prompt = build_prompt(video, tempo, product, formula_text(product.get("formula_channel_id")))
    last = None
    for i in range(2):    # 파싱 실패 시 1회만 재요청
        try:
            return validate_script(gemini_json(prompt if i == 0 else prompt + "\n\nJSON 만 답하라.", SCRIPT_SCHEMA))
        except RadarError as e:
            last = e
            if "HTTP" in str(e) and "해석" not in str(e):
                break   # 503/쿼터 같은 서버 오류는 같은 프롬프트로 재시도해도 소용없다
    raise RadarError(f"대본 생성 실패: {last}")


# ------------------------------------------------------------------ 3) 전체 실행
def _step(steps, sid, label, status="pending", detail=""):
    s = {"id": sid, "label": label, "status": status, "detail": detail}
    steps.append(s)
    return s


def start_remake(video_id: str, product: dict, kit: str | None = None, jm=None, script_fn=None, bench_fn=None) -> dict:
    steps, warnings = [], []
    res = {"steps": steps, "kit": kit, "job_id": None, "warnings": warnings, "script": None}
    s1 = _step(steps, "bench", "벤치마크 분석", "running")
    video = radar_db.get_video(video_id)
    if not video:
        s1.update(status="error", detail="저장된 영상이 없습니다 (먼저 검색해서 DB 에 저장하세요)")
        return res
    video = dict(video)
    video["url"] = f"https://youtu.be/{video_id}"
    tempo = (bench_fn or analyze_benchmark)(video)
    if tempo.get("error"):
        s1.update(status="warning", detail="템포 분석 실패(계속 진행): " + str(tempo["error"])[:160])
        warnings.append("컷 템포 없이 대본을 만들었습니다")
    else:
        s1.update(status="done", detail=f"평균 컷 {tempo.get('avg_cut_sec')}s · 길이 {tempo.get('duration')}s")
    s2 = _step(steps, "script", "대본 생성" + (" (채널 공식 반영)" if product.get("formula_channel_id") else ""), "running")
    try:
        script = (script_fn or write_script)(video, tempo, product)
    except RadarError as e:
        s2.update(status="error", detail=str(e)[:300])
        return res
    s2.update(status="done", detail=f"{len(script['narration'])}자 · 약 {script.get('duration_sec')}s")
    res["script"] = script
    kit = check_kit_name(kit) if kit else make_kit_name(product)
    res["kit"] = kit
    s3 = _step(steps, "init", "킷 초기화", "running")
    kp = KitPaths(kit)
    if kp.project.exists():
        s3.update(status="error", detail=f"이미 있는 킷입니다: {kit} (다른 킷 이름을 쓰세요)")
        return res
    kp.ensure_dirs()
    title = f"{product['name']} ({product['price']})"
    sj = kp.kit_dir / "script.json"
    sj.write_text(json.dumps({"product": product["name"], "product_en": product.get("product_en") or "", "voice": "ko-KR-SunHiNeural",
                              "narration": script["narration"], "beats": script["beats"], "hook_text": script["hook_text"],
                              "cover_title": script["cover_title"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    cmd = [sys.executable, "-m", "studio.cli", "init", "--kit", kit, "--from", KitPaths.rel(sj), "--template", "product_short",
           "--title", title, *(["--product-en", product["product_en"]] if product.get("product_en") else []), *beat_args(script["beats"])]
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
    if r.returncode != 0:
        s3.update(status="error", detail=(r.stdout + r.stderr).strip()[-300:])
        return res
    s3.update(status="done", detail=f"kits/{kit}")
    s4 = _step(steps, "prompts", "대본·이미지 프롬프트 반영", "running")
    try:
        from studio.core import project as proj
        p = proj.load(kit)
        for sc, b in zip(p["scenes"], BEATS):
            sc["prompt_image"] = script["image_prompts"][b]
            sc["prompt_source"] = "human"
        p["meta"]["title"] = title
        p["meta"]["cover_title"] = script["cover_title"]
        p.setdefault("export", {}).setdefault("hook", {})["text"] = script["hook_text"]
        proj.save(kit, p)   # revision 증가
        s4.update(status="done", detail=f"씬 {len(p['scenes'])}개 프롬프트 반영 · 훅 '{script['hook_text']}'")
    except Exception as e:
        s4.update(status="error", detail=f"{type(e).__name__}: {e}")
        return res
    s5 = _step(steps, "images", "FLUX 이미지 큐잉", "running")
    queue_images(kit, jm, s5, res)
    return res


def queue_images(kit: str, jm, step: dict, res: dict | None = None) -> None:
    from studio.server.jobs import BusyError
    if jm is None:
        step.update(status="waiting", detail="작업 큐가 없어 큐잉하지 않았습니다 - '이미지 생성' 버튼으로 실행")
        return
    try:
        job = jm.submit("kit-images", kit, ["image", "--kit", kit], "리메이크 이미지")
        step.update(status="done", detail=f"큐 등록 {job['id']}")
        if res is not None:
            res["job_id"] = job["id"]
    except BusyError:
        step.update(status="waiting", detail="GPU 사용 중(렌더) - 끝난 뒤 '이미지 생성' 버튼으로 다시")


def kit_state(kit: str, jm=None) -> dict:
    kp = KitPaths(kit)
    jobs = [j for j in (jm.list(kit) if jm else [])]
    return {"kit": kit, "project": kp.project.exists(),
            "images": len(list(kp.img.glob("s*.png"))) if kp.img.exists() else 0,
            "i2v": len(list(kp.i2v.glob("s*.mp4"))) if kp.i2v.exists() else 0,
            "jobs": [{k: j.get(k) for k in ("id", "kind", "status", "progress", "message")} for j in jobs[:5]]}


# ------------------------------------------------------------------ selftest / CLI
def selftest() -> int:
    ok = True

    def chk(n, c, x=""):
        nonlocal ok
        print(f"[{'PASS' if c else 'FAIL'}] {n} {x}".rstrip())
        ok = ok and bool(c)

    none = lambda k: False
    chk("① kit 이름: product_en", make_kit_name({"product_en": "RF Air Fryer 5L"}, none) == "rf_air_fryer_5l", make_kit_name({"product_en": "RF Air Fryer 5L"}, none))
    chk("① kit 이름: 한글만 -> remake", make_kit_name({"name": "에어프라이어"}, none) == "remake")
    taken = {"foam_dispenser", "foam_dispenser_2"}
    chk("① kit 이름: 중복 -> _3", make_kit_name({"product_en": "Foam Dispenser"}, lambda k: k in taken) == "foam_dispenser_3")
    chk("① kit 이름: 공백/기호", make_kit_name({"product_en": "  Mop!! & Bucket  "}, none) == "mop_bucket")
    a = beat_args({"hook": "안녕 하세요", "problem": "", "cta": "저장\n하세요"})
    chk("② beat -> --beat 인자", a == ["--beat", "hook=안녕 하세요", "--beat", "cta=저장 하세요"], str(a))
    good = {"product": "p", "narration": "n", "beats": {b: "x" for b in BEATS}, "image_prompts": {b: "y" for b in BEATS},
            "hook_text": "훅", "cover_title": "", "duration_sec": "25"}
    d = validate_script(json.loads(json.dumps(good)))
    chk("③ 대본 JSON 검증 통과(기본값 채움)", d["duration_sec"] == 25.0 and d["cover_title"] == "훅")
    bad = json.loads(json.dumps(good)); del bad["beats"]["price"]
    try:
        validate_script(bad); chk("③ 단계 누락 -> 오류", False)
    except RadarError:
        chk("③ 단계 누락 -> 오류", True)
    # ④ tempo 오류여도 진행 (DB·GPU·kit 생성 없이 진행 로직만: 모킹)
    import os, tempfile
    with tempfile.TemporaryDirectory() as td:
        os.environ["RADAR_DB"] = str(Path(td) / "t.db")
        radar_db.init_db()
        radar_db.upsert_video({"video_id": "vv", "title": "벤치", "views": 1, "subscribers": 1, "viral_score": 1.0})
        r = start_remake("vv", {"name": "상품", "price": "9,900원"}, "zz_selftest_kit",
                         script_fn=lambda *a: (_ for _ in ()).throw(RadarError("모킹 중단")), bench_fn=lambda v: {"error": "yt-dlp 없음"})
        chk("④ tempo error 에도 대본 단계까지 진행", r["steps"][0]["status"] == "warning" and r["steps"][1]["status"] == "error" and r["warnings"])
        r2 = start_remake("없는영상", {"name": "a", "price": "b"})
        chk("④ 없는 영상 -> bench error", r2["steps"][0]["status"] == "error")
        os.environ.pop("RADAR_DB", None)
    # ⑤ BusyError -> waiting
    from studio.server.jobs import BusyError

    class JM:
        def submit(self, *a, **k): raise BusyError("busy")
    st = {"status": "running", "detail": ""}
    queue_images("k", JM(), st)
    chk("⑤ BusyError -> waiting", st["status"] == "waiting" and "GPU 사용 중" in st["detail"])
    class JM2:
        def submit(self, kind, kit, args, label): return {"id": "J1"}
    st = {}; res = {}
    queue_images("k", JM2(), st, res)
    chk("⑤ 정상 큐잉 -> job_id", st["status"] == "done" and res["job_id"] == "J1")
    print("ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    a = argv if argv is not None else sys.argv[1:]
    if a and a[0] == "--selftest":
        return selftest()
    if len(a) >= 2 and a[0] == "analyze":
        t = analyze_benchmark({"video_id": re.sub(r"[^\w-]", "_", a[1].rstrip("/").split("/")[-1].split("=")[-1])[:20], "url": a[1]})
        print(json.dumps(t, ensure_ascii=False, indent=2))
        return 1 if t.get("error") else 0
    print("사용법: python -m studio.remake --selftest | analyze <쇼츠 URL>")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
