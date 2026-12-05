"""3패스 렌더 (스펙 §8): 세그먼트 정규화 -> 무손실 concat -> 자막 번인 + 오디오 믹스.

모든 값은 저장된 project.json에서 다시 읽어 계산한다.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from studio.core import project as proj
from studio.core import timeline
from studio.core.paths import ROOT, STATE, KitPaths
from studio.pipeline import ffmpeg as ff
from studio.pipeline import highlight

EXPECT_FPS = "30/1"


# --------------------------------------------------------------------- 캐시
def _cache_path() -> Path:
    return STATE / "cache.json"


def load_cache() -> dict:
    p = _cache_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_cache(c: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = _cache_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(_cache_path())


def clip_key(clip: dict, meta: dict) -> str:
    src = ROOT / clip["src"]
    mtime = src.stat().st_mtime_ns if src.exists() else 0
    raw = json.dumps([clip["src"], mtime, clip["kind"], clip["in"], clip["out"], clip.get("speed", 1.0),
                      clip.get("freeze_tail", 0.0), meta["width"], meta["height"], meta["fps"], clip.get("zoom", 1.0)]
                     + ([True] if clip.get("reverse") else [])
                     + ([clip["kb"]] if clip.get("kb") else []))
    return hashlib.sha1(raw.encode()).hexdigest()


# --------------------------------------------------------------------- ASS
def ass_time(t: float) -> str:
    cs = round(t * 100)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def ass_text(text: str) -> str:
    t = text.replace("{", "(").replace("}", ")")
    return t.replace("\r", "").replace("\n", r"\N")


HOOK_DEFAULT = {"enabled": False, "text": None, "seconds": 1.5, "position": "top", "size": 118}


def hook_settings(project: dict) -> dict:
    return {**HOOK_DEFAULT, **((project.get("export") or {}).get("hook") or {})}


def hook_text(project: dict, hk: dict) -> str:
    """훅 문구: 지정값 > 제목에서 가격/핵심 구간. 10자 기준 최대 2줄."""
    import textwrap
    t = (hk.get("text") or project["meta"]["title"]).strip()
    return r"\N".join(textwrap.wrap(t, 10)[:2])


def write_ass(project: dict, path: Path, ov_plan: dict | None = None, ov_in_ass: bool = False) -> int:
    """ov_plan: 모션 오버레이 계획. 오버레이가 훅을 맡으면 ASS 훅은 끈다(이중 훅 방지).
    ov_in_ass=True 면 Hyperframes 폴백으로 오버레이를 ASS 애니메이션 이벤트로 번인한다."""
    meta = project["meta"]
    head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {meta['width']}", f"PlayResY: {meta['height']}",
            "WrapStyle: 0", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding"]
    for name, s in project["subtitle_styles"].items():
        head.append(f"Style: {name},{s['font']},{s['size']},{s['primary']},&H000000FF,{s['outline_color']},"
                    f"{s['back_color']},{-1 if s['bold'] else 0},0,0,0,100,100,0,0,{s['border_style']},"
                    f"{s['outline']},{s['shadow']},{s['alignment']},{s['margin_l']},{s['margin_r']},"
                    f"{s['margin_v']},1")
    hk = dict(hook_settings(project))
    if ov_plan and ov_plan.get("hook"):
        hk["enabled"] = False
    font0 = next(iter(project["subtitle_styles"].values()))["font"]
    if ov_plan and ov_in_ass:
        from studio.pipeline import overlay as ovm
        head += ovm.ass_styles(ov_plan, font0)
    if hk["enabled"]:   # v4: 첫 1.5초 팝업 훅 타이틀 (색 강조 없음 - 훅 PrimaryColour 가 이미 노랑) (굵은 노랑 글자 + 두꺼운 검정 외곽선)
        al, mv = (8, int(meta["height"] * 0.17)) if hk["position"] == "top" else (5, 0)
        head.append(f"Style: Hook,{next(iter(project['subtitle_styles'].values()))['font']},{hk['size']},&H0000E5FF,"
                    f"&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,9,3,{al},50,50,{mv},1")
    head += ["", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for sub in project["subtitles"]:
        # 순서 중요: ass_text(escape) -> highlight(태그 삽입). 반대로 하면 { } 가 ( ) 로 바뀌어 태그가 깨진다.
        body = highlight.markup(ass_text(sub["text"]), project["subtitle_styles"][sub["style"]])
        head.append(f"Dialogue: 0,{ass_time(sub['start'])},{ass_time(sub['end'])},{sub['style']},,0,0,0,,{body}")
    if hk["enabled"]:
        end = ass_time(min(float(hk["seconds"]), meta["duration"]))
        head.append(f"Dialogue: 1,{ass_time(0)},{end},Hook,,0,0,0,,"
                    f"{{\\fad(60,180)\\fscx86\\fscy86\\t(0,130,\\fscx108\\fscy108)\\t(130,260,\\fscx100\\fscy100)}}{ass_text(hook_text(project, hk))}")
    if ov_plan and ov_in_ass:
        head += ovm.ass_events(ov_plan, ass_time, ass_text)
    path.parent.mkdir(parents=True, exist_ok=True)
    # UTF-8 (BOM 없이): BOM이 있으면 첫 자막 줄이 깨진다 (스펙 §8-4)
    path.write_text("\n".join(head) + "\n", encoding="utf-8", newline="\n")
    return len(project["subtitles"])


def _src_len_cached():
    memo: dict[str, float | None] = {}

    def f(rel: str) -> float | None:
        if rel not in memo:
            p = ROOT / rel
            try:
                memo[rel] = ff.probe_duration(p) if p.exists() else None
            except ff.FFmpegError:
                memo[rel] = None
        return memo[rel]
    return f


# --------------------------------------------------------------------- 패스 1·2
def build(kit: str, log=print, progress=None) -> dict:
    t0 = time.time()
    ff.ensure_tools()
    kp = KitPaths(kit)
    kp.ensure_dirs()
    project = proj.load(kit)
    errs, warns = proj.validate(project, kit)
    for w in warns:
        log("  " + w)
    if errs:
        raise RuntimeError("검증 실패:\n" + "\n".join(errs))

    # Phase 24: 물리 작동 씬(before_after)은 I2V 대신 before/after 정지 컷 0.7~0.9초 교차 (렌더용 사본만)
    from studio.pipeline import before_after as ba
    project, ba_scenes, ba_switch = ba.expand(project)
    if ba_scenes:
        log(f"  [before_after] {', '.join(ba_scenes)}: 비포->애프터 빠른 컷 (전환 {len(ba_switch)}회)")
    missing = [s["id"] for s in project.get("scenes", []) if ba.is_ba(s) and s["id"] not in ba_scenes]
    if missing:
        log(f"  [before_after][경고] {', '.join(missing)}: before/after 이미지가 없어 기존 클립을 그대로 씁니다 "
            f"(image --kit {kit} --scene <id> 로 만드세요)")
    # Phase 66: 실제 상품 사진 모드 — 쿠팡 리듬(훅 1.5~2.0s·본문 1.2~2.2s) 사진 컷 + Ken Burns 줌/패닝 (렌더용 사본만)
    from studio.pipeline import real_photo as rp
    project, rp_scenes, rp_switch = rp.expand(project)
    if rp_scenes:
        log(f"  [real_photo] {', '.join(rp_scenes)}: 실사진 컷 {len(rp_switch) + 1}개 (전환 {len(rp_switch)}회)")
    project, n_extra = timeline.tempo_expand(project, _src_len_cached())     # v4: 긴 클립을 컷으로 쪼갠 렌더용 사본
    if n_extra:
        _ts = timeline.tempo_settings(project)
        log(f"  [tempo] 컷 {n_extra}개 추가 (최대 {_ts['max_cut']}s" + (f", I2V 앞 {_ts['clip_max_sec']}s만 사용·훅 {_ts.get('hook_clip_max_sec') or _ts['clip_max_sec']}s" if _ts.get('clip_max_sec') else '') + ")")
    meta = project["meta"]
    w, h, fps = meta["width"], meta["height"], meta["fps"]
    cache = load_cache()
    kc = cache.setdefault(kit, {}).setdefault("segments", {})
    rebuilt = reused = 0
    names: list[str] = []
    clips = project["clips"]
    n = len(clips)
    frame = 1.0 / fps
    # 경계 k(= clips[k]와 clips[k+1] 사이)의 전환 길이. crossfade 가 하나라도 있으면 xfade 경로를 쓴다.
    tdur = []
    internal = []   # 경계 k 가 같은 클립에서 쪼갠 컷(_sub)이면 하드컷 -> xfade 대신 무손실 concat 으로 먼저 묶는다
    for k in range(1, n):
        t = clips[k]["transition"]
        internal.append(bool(clips[k].get("_sub")))
        tdur.append(round(t["duration"], 4) if t["type"] == "crossfade" and t["duration"] > 0 and not clips[k].get("_sub") else 0.0)
    use_xfade = any(d > 0 for d in tdur)
    if use_xfade:
        tdur = [0.0 if internal[j] else (d if d > 0 else frame) for j, d in enumerate(tdur)]
    for i, clip in enumerate(clips, start=1):
        seg = kp.segment(i)
        src = ROOT / clip["src"]
        if not src.exists():
            raise FileNotFoundError(f"{clip['id']}: 소스가 없습니다: {clip['src']}")
        length = ff.probe_duration(src) if clip["kind"] == "video" else None
        rc = dict(clip)
        extra = tdur[i - 1] if (use_xfade and i < n) else 0.0
        if extra > 0:  # 다음 씬과 겹칠 만큼 꼬리를 늘린다 (실제 영상이 남아 있으면 이어 붙이고, 아니면 마지막 프레임)
            if clip["kind"] == "video" and clip.get("freeze_tail", 0.0) == 0 and length is not None \
                    and clip["in"] + (clip["out"] + extra - clip["in"]) * (clip.get("speed", 1.0) or 1.0) <= length + 1e-6:
                rc["out"] = round(clip["out"] + extra * (clip.get("speed", 1.0) or 1.0), 4)
            elif clip["kind"] == "video":
                rc["freeze_tail"] = round(clip.get("freeze_tail", 0.0) + extra, 4)
            else:
                rc["out"] = round(clip["out"] + extra, 4)
        key = clip_key(rc, meta)
        names.append(seg.name)
        if kc.get(seg.name) == key and seg.exists():
            reused += 1
            continue
        args, cw = ff.segment_args(rc, KitPaths.rel(seg), w, h, fps, length)
        for m in cw:
            log("  [경고] " + m)
        ff.run_ffmpeg(args, cwd=ROOT, total=timeline.clip_duration(rc))
        kc[seg.name] = key
        rebuilt += 1
        log(f"  [build] {seg.name} <- {clip['src']} ({timeline.clip_duration(rc):.2f}s)")
        if progress:
            progress(i / n)
    # 남은 옛 세그먼트 정리 (클립 수가 줄었을 때)
    for old in kp.segments.glob("seg_*.mp4"):
        if old.name not in names:
            old.unlink()
            kc.pop(old.name, None)
    save_cache(cache)

    if use_xfade:
        starts = timeline.clip_starts(project)
        groups: list[list[int]] = []          # 같은 클립에서 쪼갠 컷끼리 묶음 (인덱스 목록)
        for i in range(n):
            if i > 0 and internal[i - 1]:
                groups[-1].append(i)
            else:
                groups.append([i])
        gnames = []
        for gi, g in enumerate(groups):
            if len(g) == 1:
                gnames.append(names[g[0]])
                continue
            gname = f"grp_{gi + 1:03d}.mp4"
            (kp.segments / "grp.txt").write_text("".join(f"file '{names[i]}'\n" for i in g), encoding="utf-8", newline="\n")
            ff.run_ffmpeg(["-f", "concat", "-safe", "0", "-i", "grp.txt", "-c", "copy", "-fflags", "+genpts", gname],
                          cwd=kp.segments)
            gnames.append(gname)
        gstarts = [starts[g[0]] for g in groups]
        gdur = [tdur[g[0] - 1] for g in groups[1:]]
        log(f"  [build] 디졸브 합본: {len(groups) - 1}개 경계, " + ", ".join(f"{d:.3f}s" for d in gdur))
        ff.run_ffmpeg(ff.xfade_args(gnames, gstarts[1:], gdur, fps, total_frames := timeline.n_frames(meta["duration"], fps)),
                      cwd=kp.segments, total=meta["duration"])
    else:
        kp.concat_txt.write_text("".join(f"file '{nm}'\n" for nm in names), encoding="utf-8", newline="\n")
        ff.run_ffmpeg(ff.concat_args(), cwd=kp.segments)

    base_len = ff.probe_duration(kp.base)
    diff = abs(base_len - meta["duration"])
    secs = time.time() - t0
    ok = diff <= 0.05
    proj.record_report(kit, "build", secs, segments=len(names), rebuilt=rebuilt, reused=reused,
                       base_duration=round(base_len, 3), meta_duration=meta["duration"], ok=ok,
                       before_after={"scenes": ba_scenes, "switches": ba_switch} if ba_scenes else None,
                       real_photo={"scenes": rp_scenes, "switches": rp_switch} if rp_scenes else None)
    if not ok:
        raise RuntimeError(f"base.mp4 길이 {base_len:.3f}s 가 meta.duration {meta['duration']}s 와 "
                           f"{diff:.3f}s 다릅니다 (허용 0.05s).")
    return {"segments": len(names), "rebuilt": rebuilt, "reused": reused, "base_duration": base_len, "seconds": secs}


# --------------------------------------------------------------------- 패스 3 + 검증
def verify(kit: str, project: dict) -> dict:
    kp = KitPaths(kit)
    v = ff.probe_video(kp.final)
    meta = project["meta"]
    checks = {
        "width": (v["width"], meta["width"]),
        "height": (v["height"], meta["height"]),
        "r_frame_rate": (v["r_frame_rate"], f"{meta['fps']}/1"),
        "pix_fmt": (v["pix_fmt"], "yuv420p"),
    }
    result = {k: {"actual": a, "expected": e, "ok": a == e} for k, (a, e) in checks.items()}
    result["duration"] = {"actual": round(v["duration"], 3), "expected": meta["duration"],
                          "ok": abs(v["duration"] - meta["duration"]) <= 0.1}
    result["audio_stream"] = {"actual": ff.probe_has_audio(kp.final), "expected": True,
                              "ok": ff.probe_has_audio(kp.final)}
    result["all_ok"] = all(x["ok"] for x in result.values())
    return result


def render(kit: str, log=print, progress=None, export_override: dict | None = None) -> dict:
    ff.ensure_tools()
    kp = KitPaths(kit)
    project = proj.load(kit)
    if export_override:  # 웹 스튜디오의 내보내기 옵션(crf/preset): 저장된 project.json 은 건드리지 않는다
        project["export"] = {**project["export"], **export_override}
    errs, warns = proj.validate(project, kit)
    for w in warns:
        log("  " + w)
    if errs:
        raise RuntimeError("검증 실패:\n" + "\n".join(errs))
    if not kp.base.exists():
        log("  base.mp4 가 없어 build를 먼저 실행합니다.")
        build(kit, log)
        project = proj.load(kit)

    t0 = time.time()
    # Phase 23: 모션 오버레이 (Hyperframes 1순위 -> 실패 시 ASS 폴백)
    from studio.pipeline import overlay as ovm
    ov_plan = ovm.plan(project)
    ov_file, ov_engine = None, None
    if ov_plan:
        if ovm.settings(project)["engine"] == "hyperframes":
            try:
                ov_file = ovm.render_hyperframes(ov_plan, kp.out / "overlay", log)
                ov_engine = "hyperframes"
            except Exception as e:
                log(f"  [overlay] Hyperframes 실패 -> ASS 애니메이션으로 폴백: {str(e).splitlines()[0][:200]}")
        if ov_file is None:
            ov_engine = "ass"
    n_sub = write_ass(project, kp.ass, ov_plan, ov_in_ass=(ov_engine == "ass"))
    if n_sub == 0:
        log("  [경고] 자막이 0개입니다. align 단계를 먼저 실행했는지 확인하세요.")

    narration_rel = KitPaths.rel(kp.narration_wav) if kp.narration_wav.exists() else None
    if narration_rel is None:
        log("  [경고] narration.wav 가 없어 나레이션 없이 렌더합니다 (tts 단계 필요).")
    bgm = next((a for a in project["audio"] if a["role"] == "bgm"), None)
    if bgm and not (ROOT / bgm["src"]).exists():
        log(f"  [경고] BGM 파일이 없어 BGM 없이 렌더합니다: {bgm['src']}")
        bgm = None

    from studio.pipeline import sfx as sfxmod
    sfx_plan = sfxmod.plan(project, ov_plan, ROOT / narration_rel if narration_rel else None, log)
    if sfx_plan:
        log("  [sfx] " + ", ".join(f"{e['kind']}@{e['t']:.2f}s({e['gain_db']:+.0f}dB,{e['why']})" for e in sfx_plan["events"]))
    args = ff.final_args(project, KitPaths.rel(kp.base), KitPaths.rel(kp.ass), KitPaths.rel(kp.final),
                         narration_rel, bgm, sfx_plan,
                         overlay_rel=KitPaths.rel(ov_file) if ov_file else None)
    ff.run_ffmpeg(args, cwd=ROOT, total=project["meta"]["duration"], on_progress=progress)
    secs = time.time() - t0

    res = verify(kit, project)
    proj.record_report(kit, "render", secs, verify=res, subtitles=n_sub, bgm=bool(bgm),
                       narration=bool(narration_rel), sfx=bool(sfx_plan), hook=hook_settings(project)["enabled"],
                       overlay=ov_engine, overlay_plan=ov_plan, sfx_events=(sfx_plan or {}).get("events"),
                       tempo=timeline.tempo_settings(project)["enabled"])
    return {"final": str(kp.final), "verify": res, "seconds": secs}
