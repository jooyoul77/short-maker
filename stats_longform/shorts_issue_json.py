"""issue_short — 주문 JSON 한 개로 만드는 1분 이슈 쇼츠(#149). shorts_02 렌더러(카드·자막·앵커 PIP·BGM)를 그대로 쓴다.

  python -m stats_longform.shorts_issue_json --order <json> --out-root <폴더> [--reuse] [--no-vtuber] [--dry-run]
      [--anchor none|opening|pip] [--anchor-loop <mp4>]
산출: <out-root>/shorts/{name}_final.mp4 · {name}.srt · {name}_meta.txt · {name}_final.script.txt/json
마지막 줄: @@OUTPUT {"files": [...]}   (--dry-run 은 렌더 없이 숫자 잠금·예상 길이·출력 목록만)
종료 코드: 0 성공 · 2 주문 오류 · 4 숫자 잠금 실패(렌더·TTS 0회) · 5 품질 KPI 불합격(strict_kpi 주문만)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
NL = chr(10)
CPS = 6.5                       # 한국어 내레이션 초당 글자 수(공백 제외) — 예상 길이용
MAX_TOTAL_SEC, OPENING_SEC = 59.0, 3.6
SUB_STYLE = {"size": 78, "outline": 8, "shadow": 3}      # shorts_02 자막 크기 (#198)
DISCLAIMER = "※ 투자 권유가 아닌 정보 제공입니다. 투자 판단과 책임은 본인에게 있습니다."


def load_order(path: Path) -> dict:
    from studio.direct_run import check_issue, NAME_RE
    d = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(d, dict):
        raise ValueError("주문 JSON 은 객체여야 합니다")
    if d.get("schema"):                  # direct_run_v1 파일을 그대로 줘도 된다(같은 검증기 통과)
        from studio.direct_run import parse_direct_obj
        r = parse_direct_obj(d, ROOT / "work")
        if r["job"] != "issue_short":
            raise ValueError("job 이 issue_short 가 아닙니다")
        d = {**r["payload"], "name": r["name"]}
    name = d.pop("name", None)
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ValueError("name 이 올바르지 않습니다")
    facts = d.pop("facts", None)          # 불완전한 근거는 스키마 오류(2)가 아니라 숫자 잠금 실패(4)로 다룬다
    d["facts"] = [{"text": "-", "source": "-", "as_of": "-"}]
    bg = d.pop("bg", None)               # 경로는 direct_run 이 큐 기준으로 이미 검사했다 — 여기서는 존재만 본다
    loop = d.pop("anchor_loop", None)     # bg 와 같은 이유: 큐 기준 경로 검사는 direct_run 이 이미 했다
    o = check_issue(d, ROOT / "work")
    if loop is not None:
        if not isinstance(loop, str) or not Path(loop).is_file():
            raise ValueError("anchor_loop: 파일이 없습니다")
        o["anchor_loop"] = loop
    if bg is not None:
        if not isinstance(bg, str) or not Path(bg).is_file():
            raise ValueError("bg: 파일이 없습니다")
        o["bg"] = bg
    o["facts"] = facts if isinstance(facts, list) else []
    o["name"] = name
    return o


def output_files(o: dict, out_root: Path) -> list[Path]:
    n, w = o["name"], Path(out_root) / "shorts"
    return [w / f"{n}_final.mp4", w / f"{n}.srt", w / f"{n}_meta.txt", w / f"{n}_final.script.txt", w / f"{n}_final.script.json", w / f"{n}_final.voice.json"]


class PreflightFailed(RuntimeError):
    """#296: 길이 사전검증 불합격(종료코드 6)."""

    def __init__(self, code: int):
        super().__init__(f"preflight exit {code}")
        self.code = code


def estimate_sec(o: dict) -> float:
    return round(sum(len(re.sub(r"\s", "", s)) for s, _ in o["beats"]) / CPS, 1)


TRAILER_FORBIDDEN = re.compile(r"감사합니다|고맙습니다|이상입니다|마치겠습니다|구독|좋아요|다음에 만나요|다음 영상에서")
TRAILER_TARGET = (28.0, 42.0)
_STAGE_KO = {"hook": "훅", "body": "전개", "climax": "클라이맥스", "cta": "유도"}


def stage_plan(o: dict) -> dict:
    """유입형(trailer) 4단계 배분(렌더·ffmpeg 없음). 1번=훅, 마지막=CTA, 남은 비트의 앞 절반=전개·뒤 절반=클라이맥스."""
    secs = [len(re.sub(r"\s", "", s)) / CPS for s, _ in o["beats"]]
    n = len(secs)
    mid = max(n - 2, 0)
    body = (mid + 1) // 2
    labels = ["hook"] + ["body"] * body + ["climax"] * (mid - body) + ["cta"] * (1 if n > 1 else 0)
    stages: list[dict] = []
    t = 0.0
    for i, (lab, sec) in enumerate(zip(labels, secs), 1):
        if stages and stages[-1]["stage"] == lab:
            st = stages[-1]
            st["beats"].append(i)
            st["to"] = round(t + sec, 1)
            st["sec"] = round(st["to"] - st["from"], 1)
        else:
            stages.append({"stage": lab, "from": round(t, 1), "to": round(t + sec, 1), "beats": [i], "sec": round(sec, 1)})
        t += sec
    total = round(t, 1)
    return {"total": total, "stages": stages, "in_target": TRAILER_TARGET[0] <= total <= TRAILER_TARGET[1]}


def trailer_dry_run_lines(o: dict) -> list[str]:
    """--dry-run 용 검수 출력(출력만, 실패 코드 없음)."""
    plan = stage_plan(o)
    out = [f"[dry-run] 유입형(trailer) 4단계 · 총 {plan['total']}초 ({'목표 28~42초 안' if plan['in_target'] else '목표 28~42초 밖'})"]
    for s in plan["stages"]:
        b = s["beats"]
        out.append(f"[dry-run]   {_STAGE_KO[s['stage']]:<5} {s['from']:>5.1f}~{s['to']:<5.1f}초 · 비트 {b[0]}" + (f"~{b[-1]}" if len(b) > 1 else "") + f" · {s['sec']}초")
    cta = str(o.get("cta") or "")
    out.append("[dry-run] CTA 문구: " + ("관련 동영상·본편 유도 OK" if ("관련 동영상" in cta or "본편" in cta) else "관련 동영상·본편 유도 없음(확인 필요)"))
    texts = [cta] + [s for s, _ in o["beats"]] + [str((o.get("meta") or {}).get("pinned") or "")]
    hits = sorted({m.group(0) for t in texts for m in [TRAILER_FORBIDDEN.search(t)] if m})
    out.append("[dry-run] 금지 표현: " + (", ".join(hits) + " 발견(확인 필요)" if hits else "없음"))
    return out


def check_facts(o: dict, out_root: Path) -> dict:
    """payload.facts → research_facts.json → ai_gateway.fact_check 화이트리스트(#111). 렌더·TTS 호출 전에 돈다."""
    from ai_gateway.fact_check import fact_whitelist_check, short_texts
    fp = Path(out_root) / "research_facts.json"
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps({"episode": o["name"], "facts": o["facts"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    texts = short_texts([(s, tuple(c)) for s, c in o["beats"]], o["hook"], o["title"])
    texts += [("화면 " + k, o[k]) for k in ("cta", "source_badge", "badge", "news_head", "next_teaser") if o.get(k)]
    return fact_whitelist_check(texts, fp)


def ensure_bg(long_bg: Path, bg: str | None = None) -> Path:
    """payload.bg → work/stats_02/bg/ch1_a.png 복사 → 남색 그라데이션(외부 파일 의존 없음). shorts_issue_fomc_pre.ensure_bg 와 같은 로직."""
    if bg:
        return Path(bg)
    import numpy as np
    from PIL import Image
    long_bg.mkdir(parents=True, exist_ok=True)
    dst = long_bg / "ch1_a.png"
    if dst.exists():
        return dst
    src = ROOT / "work" / "stats_02" / "bg" / "ch1_a.png"
    if src.exists():
        shutil.copy2(src, dst)
        return dst
    h, w = 192, 108
    y = np.linspace(0, 1, h)[:, None, None]
    x = np.linspace(0, 1, w)[None, :, None]
    arr = (np.array([10, 16, 34], np.float32)
           + np.array([34, 48, 88], np.float32) * ((1 - y) ** 1.7) * (0.45 + 0.55 * (1 - x)))
    Image.fromarray(arr.clip(0, 255).astype(np.uint8)).resize((1080, 1920), Image.LANCZOS).save(dst)
    return dst


def install_top_layer(s2, badge: str | None, news_head: str | None) -> None:
    """badge/news_head 가 있으면 상단 배지 + 하단 뉴스 바를 s2.top_layer 에 덮어쓴다(없으면 s2 기본)."""
    if not (badge or news_head):
        return
    from PIL import ImageDraw
    from stats_longform.common import PAL, font
    orig = s2.top_layer

    def top_layer(p: float, hook: bool = True):
        im = orig(p, hook)
        d = ImageDraw.Draw(im)
        a = int(255 * min(1, p * 2))
        if badge:
            d.rounded_rectangle((60, 40, 180, 84), 10, fill=(196, 28, 44, a))
            d.text((120, 62), badge, font=s2.fit(badge, 34, "black", 104), fill=(255, 255, 255, a), anchor="mm")
        if news_head:
            y0 = 1822
            d.rectangle((0, y0, 1080, y0 + 90), fill=(7, 14, 36, 238))
            d.rectangle((0, y0, 1080, y0 + 5), fill=(*PAL["gold"], 255))
            d.rectangle((0, y0 + 5, 12, y0 + 90), fill=(196, 28, 44, 255))
            d.text((40, y0 + 47), news_head, font=s2.fit(news_head, 36, "bold", 1000), fill=(255, 255, 255, 255), anchor="lm")
        return im

    s2.top_layer = top_layer


def _blog_line(o: dict) -> list[str]:
    """설명란 '블로그 정리글' 1줄(#359). 스위치 꺼짐·매칭 없음·어떤 예외든 [] — 설명란 생성은 막지 않는다."""
    try:
        from studio.tools import blog_seo_gate, blogger_indexing
        cfg = blog_seo_gate.load_cfg()["youtube_desc"]
        if not cfg.get("enabled"):
            return []
        m = blogger_indexing.best_match(str(o.get("title", "")))
        return [f"{cfg.get('label', '블로그 정리글')}: {m['url']}"] if m else []
    except Exception:
        return []


def build_meta(o: dict) -> str:
    facts = o["facts"]
    m = o.get("meta") or {}
    desc = m.get("description") or [f"{o['hook'][0]} {o['hook'][1]}"] + [f"· {f['text']}" for f in facts]
    srcs = list(dict.fromkeys(f["source"] for f in facts))
    dates = sorted({f["as_of"] for f in facts})
    pinned = m.get("pinned") or (f"출처·기준일: {', '.join(srcs)} ({', '.join(dates)}). "
                                 "투자 권유가 아니며 판단과 책임은 본인에게 있습니다.")
    tags = m.get("hashtags") or "#숫자로읽는세상 #shorts"
    blog = _blog_line(o)
    return NL.join(["[제목]", o["title"], "", "[설명]", *desc, "", DISCLAIMER, *blog,
                    "출처: " + " / ".join(srcs), "기준: " + ", ".join(dates), "",
                    "[고정댓글]", pinned, "", "[해시태그]", tags, ""])


def precheck_final(final, shots, srt, work, *, hook_texts=None, voice=None, strict: bool = False,
                   narration_end: float | None = None, **kw) -> dict:
    """렌더 뒤 영상 5대 룰 (#198) + 품질 KPI (#199). 어떤 예외도 밖으로 던지지 않는다. locked/dirty 는 직전 manifest 대비."""
    try:
        from studio.tools import video_precheck as vpc
        kw.setdefault("sub_style", SUB_STYLE)
        kw.setdefault("sound_kw", {"cuts": shots})
        narr = Path(work) / "narration.wav" if work else None      # BGM 믹스 전 내레이션 (#201)
        if narr is not None and narr.is_file():
            kw["sound_kw"] = dict(kw["sound_kw"] or {})
            kw["sound_kw"].setdefault("narration", str(narr))
            if narration_end is not None:
                kw["sound_kw"]["narration_end"] = float(narration_end)
        rep = vpc.precheck_video(final, shots=shots, words=None, srt=srt, work=work, expect="portrait",
                                 kpi_profile="issue", hook_texts=hook_texts, voice_report=voice,
                                 strict_kpi=strict, **kw)
        if rep.get("kpi"):                      # 전체는 저장용, 밖으로는 축약
            rep["kpi_full"] = rep["kpi"]
            rep["kpi"] = {k: rep["kpi_full"][k] for k in ("ok", "line", "counts")}
        prev = vpc.locked_cuts(work)
        rep["locked"], rep["dirty"] = [], []
        if prev:
            for k, s in enumerate(shots or []):
                n = vpc.cut_no(s, k)
                same = prev.get(str(n), {}).get("spec_hash") == vpc.cut_spec_hash(s)
                rep["locked" if same else "dirty"].append(n)
        return rep
    except Exception as e:  # noqa: BLE001 — 실패-오픈
        return {"status": "skipped", "reason": f"{type(e).__name__}: {str(e)[:200]}", "failed_cuts": [],
                "locked": [], "dirty": []}


def precheck_and_lock(final, shots_fn, srt, work, log=print, *, hook_texts=None, voice=None,
                      strict: bool = False, narration_end: float | None = None) -> dict:
    """검사 → video_manifest.json(mode: spec). 두 stats_longform 렌더러 공용, 렌더를 깨지 않는다."""
    try:
        from studio.tools import video_precheck as vpc
        shots = shots_fn(vpc)
        rep = precheck_final(final, shots, srt, work, hook_texts=hook_texts, voice=voice, strict=strict,
                             narration_end=narration_end)
        vpc.lock_and_save(work, rep, shots, spec_only=True)
        if rep.get("kpi_full"):
            vpc.kpi_save(work, rep["kpi_full"])
    except Exception as e:  # noqa: BLE001
        rep = {"status": "skipped", "reason": f"{type(e).__name__}: {str(e)[:200]}", "failed_cuts": [],
               "locked": [], "dirty": []}
    log(f"영상 선검증: {rep.get('status')} {rep.get('reason', '')}")
    if rep.get("kpi"):
        log(rep["kpi"]["line"])
    return {k: rep.get(k) for k in ("status", "failed_cuts", "locked", "dirty", "kpi", "kpi_failed_cuts")}


def anchor_plan(o: dict, total: float) -> dict:
    """앵커 루프(#185) 적용 계획. 순수 함수."""
    mode = o.get("anchor") or "none"
    from studio.pipeline import anchor_loop as al
    mood = o.get("anchor_mood") or "default"
    src, default_loop = al.loop_for(mood)
    loop = str(o.get("anchor_loop") or default_loop)
    reason = ""
    if mode == "opening" and total + OPENING_SEC > MAX_TOTAL_SEC:
        mode, reason = "none", "오프닝 3.6초를 더하면 59초 초과"
    return {"mode": mode, "loop": loop, "mood": mood, "src": str(src), "skip_vtuber": mode != "none", "reason": reason}


def render_all(o: dict, out_root: Path, reuse: bool, vtuber: bool, anchor: str = "none",
               anchor_loop=None, preflight: bool = True) -> list[Path]:
    from stats_longform import longform_render as lr
    from stats_longform import shorts_02 as s2
    out_root = Path(out_root)
    s2.WORK = out_root / "shorts"
    s2.LONG_BG = out_root / "bg"
    s2.EP_MODE = "02"                       # 발음 치환(FOMC→에프오엠씨 등) 재사용
    s2.HOOK = list(o["hook"])
    s2.TITLE = o["title"]
    s2.CTA = o["cta"]
    s2.TEASER = o.get("next_teaser")
    s2.SRC_BADGE = o["source_badge"]
    s2.BEATS = [(s, tuple(c)) for s, c in o["beats"]]
    s2.EMPHASIS = s2.set_emphasis(o.get("emphasis"), s2.BEATS)   # #236 B안: 컷별 핵심 단어 강조
    print(f"강조 지정 컷 {sum(1 for w in (s2.EMPHASIS or []) if w)}/{len(s2.BEATS)}")
    s2.CLOSE_BLOCK = bool(o.get("close_block", True))
    s2.ECON_ENGINE = o.get("tts_engine")                      # #267: None → 기본 edge_sunhi
    lr.log(f"TTS 엔진 지정: {s2.ECON_ENGINE or 'edge_sunhi(기본)'}")
    install_top_layer(s2, o.get("badge"), o.get("news_head"))
    name, W = o["name"], s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    s2.PAUSES = o.get("pauses") or dict(s2.DEFAULT_PAUSES)   # #222: 문장 끝 0.6·화제 전환 0.8 (주문서 pauses 로 덮어쓰기)
    v = s2.make_voice(reuse)                # 문장을 고쳤으면 --reuse 금지
    lr.log(f"음성 {v['total']:.1f}초")
    if preflight:      # #296: 실측 총길이 vs 목표(28~42초·절대 59초). 합성 0회. fail 이면 렌더 전에 멈춘다
        from studio import preflight_audio_timing as pft
        code, _pf = pft.enforce(o, profile="shorts_issue", mode="measured", total=v["total"], cues=v["cues"],
                                work=W, name=name)
        if code:
            raise PreflightFailed(code)
    try:      # #298: 대본 말맛 검수 + 제미나이 음성 감수. 경고·기록만(렌더·발행을 막지 않는다)
        from studio import audio_judge_gemini as ajg
        from studio import script_naturalness as sn
        sn.render_check([b[0] for b in s2.BEATS], W, profile="trailer" if o.get("script_mode") == "trailer" else "shorts", order=o)
        ajg.judge(Path(v["narration"]), script=" ".join(b[0] for b in s2.BEATS), profile="shorts", work=W, name=name, order=o)
    except Exception as e:
        lr.log(f"[natural] 검수 건너뜀: {type(e).__name__}")
    graph = None                         # #243: 그래프 컷(렌더 실패·미지정이면 None → 기존 카드)
    if o.get("graph_cut"):
        from stats_longform import graph_cut_insert as gci
        graph = gci.prepare(o["graph_cut"], v["cues"], W, log=lr.log, sub_lines=s2.sub_lines,
                            total=v["total"])
    sil = W / "silent.mp4"
    s2.GRAPH = graph
    try:
        s2.render(v, s2.vbg(ensure_bg(s2.LONG_BG, o.get("bg"))), sil)
    finally:
        s2.GRAPH = None
    o["_graph_cut"] = ({**{k: graph[k] for k in ("beat", "duration", "figures")}, "mp4": str(graph["mp4"])}
                       if graph else None)
    mixed = W / "audio.m4a"
    lr.ff(["-i", str(v["narration"]), "-stream_loop", "-1", "-i", str(lr.BGM), "-filter_complex",
           f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.09,afade=t=in:d=1,afade=t=out:st={v['total'] - 2:.2f}:d=2,atrim=0:{v['total']:.2f}[b];"
           f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "[a]", "-t", f"{v['total']:.2f}", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    final = W / f"{name}_final.mp4"
    lr.ff(["-i", str(sil), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
           "-movflags", "+faststart", "-shortest", str(final)])
    srt = W / f"{name}.srt"
    s2.srt(s2.chunk_subs(v["cues"], v["total"]), srt)
    if o.get("video_precheck", True) is not False:          # vtuber·anchor 합성 전 화면을 본다
        from studio.tools import video_precheck as vpc
        o["_video_precheck"] = precheck_and_lock(
            final, lambda vpc: vpc.shots_from_cues(v["cues"]), srt, W, lr.log,
            hook_texts=[*o["hook"], o["beats"][0][0]], voice=vpc.load_voice_report(W),
            strict=bool(o.get("strict_kpi")), narration_end=round(float(v["cues"][-1]["end"]), 3))
    ap = anchor_plan({**o, "anchor": anchor, "anchor_loop": anchor_loop}, v["total"])
    if ap["reason"]:
        lr.log("앵커 생략: " + ap["reason"])
    if vtuber and not ap["skip_vtuber"]:
        from vtuber_overlay import overlay_in_place
        lr.log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "shorts", pip=True)))
    if ap["mode"] != "none":
        lr.log(f"앵커: {ap['mode']} · 표정={ap['mood']} · {ap['loop']}")
        hide = None                       # #243: 앵커 PIP 가 그래프 컷 숫자를 가리지 않게 그 구간만 숨긴다
        if ap["mode"] == "pip" and graph:
            from stats_longform import graph_cut_insert as gci
            sp = gci.span(graph, v["cues"], v["total"], cta_sec=s2.CTA_SEC)
            hide = [sp] if sp else None
        s2.apply_anchor(final, ap["mode"], Path(ap["loop"]), Path(ap["src"]), hide=hide)
    from studio.pipeline import script_sidecar as sc          # 실제 발화 대본을 mp4 옆에 남긴다
    sc.write(final, " ".join(lr._speak(t) for t, _ in s2.BEATS), kind="shorts", name=name)
    s2.write_voice_meta(final, v)
    meta = W / f"{name}_meta.txt"
    meta.write_text(build_meta(o), encoding="utf-8")
    return [p for p in (final, srt, meta, sc.txt_path(final), sc.json_path(final)) if p.exists()]


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(prog="python -m stats_longform.shorts_issue_json")
    ap.add_argument("--order", required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--no-vtuber", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-preflight", action="store_true", help="렌더 전 TTS 길이 사전검증(#296) 건너뜀 (SHORTS_PREFLIGHT=0 도 같음)")
    ap.add_argument("--anchor", choices=("none", "opening", "pip"), default=None, help="실사 앵커 루프 (기본 pip)")
    ap.add_argument("--anchor-loop", default=None, help="기본 rendered/anchor_real_desk_loop_5s.mp4")
    a = ap.parse_args(argv)
    try:
        o = load_order(Path(a.order))
    except (ValueError, OSError) as e:
        print(f"[주문 오류] {e}")
        return 2
    out_root = Path(a.out_root)
    from ai_gateway.fact_check import format_report
    rep = check_facts(o, out_root)
    if not rep["ok"]:
        for line in format_report(rep):
            print(line)
        print("[숫자 잠금] 불합격 — 렌더·TTS 를 하지 않습니다")
        return 4
    print(f"[숫자 잠금] 통과 (검사한 핵심 숫자 {rep['checked']}개)")
    files = output_files(o, out_root)
    if a.dry_run:
        print(f"[dry-run] 예상 길이 약 {estimate_sec(o)}초 (공백 제외 글자수/{CPS}) · 컷 {len(o['beats'])}개")
        print("[dry-run] 출력 예정: " + ", ".join(str(f) for f in files))
        if o.get("script_mode") == "trailer":
            for line in trailer_dry_run_lines(o):
                print(line)
        print(f"[dry-run] 영상 선검증: 예정(컷 {len(o['beats'])}개)")
        print("[dry-run] 품질 KPI: " + ("끔(video_precheck: false)" if o.get("video_precheck") is False
                                       else "예정(① 음성 리포트·②③⑤ 렌더 뒤 · ⑤는 내레이션 wav 도 함께)"))
        t = o.get("next_teaser")
        print("[dry-run] 다음 편 예고: " + (f'"{t}" (마지막 3초)' if t else "없음"))
        if o.get("graph_cut"):
            from stats_longform import graph_cut_insert as gci
            print(gci.dry_run_line(o["graph_cut"], log=lambda m: None))
        return 0
    anchor = a.anchor or o.get("anchor", "pip")      # #222: 기본 실사 앵커 PIP (끄려면 "anchor": "none")
    print(f"앵커: {anchor}")
    try:
        done = render_all(o, out_root, a.reuse, vtuber=o.get("vtuber", True) and not a.no_vtuber,
                          anchor=anchor, anchor_loop=a.anchor_loop or o.get("anchor_loop"),
                          **({"preflight": False} if a.no_preflight else {}))
    except PreflightFailed as e:
        print(f"[길이 사전검증] 불합격 — 렌더하지 않습니다 (종료 {e.code})")
        return e.code
    t = o.get("next_teaser")
    print("@@OUTPUT " + json.dumps({"files": [str(f) for f in done], "video_precheck": o.get("_video_precheck"),
                                    "graph_cut": o.get("_graph_cut"),
                                    "next_teaser": {"text": t, "sec": 3.0} if t else None}, ensure_ascii=False))
    kpi = (o.get("_video_precheck") or {}).get("kpi")
    if kpi:
        print(kpi["line"])
        if o.get("strict_kpi") and not kpi["ok"]:
            print("[KPI] 불합격 — strict_kpi")
            return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
