"""issue_short — 주문 JSON 한 개로 만드는 1분 이슈 쇼츠(#149). shorts_02 렌더러(카드·자막·앵커 PIP·BGM)를 그대로 쓴다.

  python -m stats_longform.shorts_issue_json --order <json> --out-root <폴더> [--reuse] [--no-vtuber] [--dry-run]
산출: <out-root>/shorts/{name}_final.mp4 · {name}.srt · {name}_meta.txt · {name}_final.script.txt/json
마지막 줄: @@OUTPUT {"files": [...]}   (--dry-run 은 렌더 없이 숫자 잠금·예상 길이·출력 목록만)
종료 코드: 0 성공 · 2 주문 오류 · 4 숫자 잠금 실패(렌더·TTS 0회)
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
    o = check_issue(d, ROOT / "work")
    if bg is not None:
        if not isinstance(bg, str) or not Path(bg).is_file():
            raise ValueError("bg: 파일이 없습니다")
        o["bg"] = bg
    o["facts"] = facts if isinstance(facts, list) else []
    o["name"] = name
    return o


def output_files(o: dict, out_root: Path) -> list[Path]:
    n, w = o["name"], Path(out_root) / "shorts"
    return [w / f"{n}_final.mp4", w / f"{n}.srt", w / f"{n}_meta.txt", w / f"{n}_final.script.txt", w / f"{n}_final.script.json"]


def estimate_sec(o: dict) -> float:
    return round(sum(len(re.sub(r"\s", "", s)) for s, _ in o["beats"]) / CPS, 1)


def check_facts(o: dict, out_root: Path) -> dict:
    """payload.facts → research_facts.json → ai_gateway.fact_check 화이트리스트(#111). 렌더·TTS 호출 전에 돈다."""
    from ai_gateway.fact_check import fact_whitelist_check, short_texts
    fp = Path(out_root) / "research_facts.json"
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps({"episode": o["name"], "facts": o["facts"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    texts = short_texts([(s, tuple(c)) for s, c in o["beats"]], o["hook"], o["title"])
    texts += [("화면 " + k, o[k]) for k in ("cta", "source_badge", "badge", "news_head") if o.get(k)]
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

    def top_layer(p: float):
        im = orig(p)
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


def build_meta(o: dict) -> str:
    facts = o["facts"]
    m = o.get("meta") or {}
    desc = m.get("description") or [f"{o['hook'][0]} {o['hook'][1]}"] + [f"· {f['text']}" for f in facts]
    srcs = list(dict.fromkeys(f["source"] for f in facts))
    dates = sorted({f["as_of"] for f in facts})
    pinned = m.get("pinned") or (f"출처·기준일: {', '.join(srcs)} ({', '.join(dates)}). "
                                 "투자 권유가 아니며 판단과 책임은 본인에게 있습니다.")
    tags = m.get("hashtags") or "#숫자로읽는세상 #shorts"
    return NL.join(["[제목]", o["title"], "", "[설명]", *desc, "", DISCLAIMER,
                    "출처: " + " / ".join(srcs), "기준: " + ", ".join(dates), "",
                    "[고정댓글]", pinned, "", "[해시태그]", tags, ""])


def render_all(o: dict, out_root: Path, reuse: bool, vtuber: bool) -> list[Path]:
    from stats_longform import longform_render as lr
    from stats_longform import shorts_02 as s2
    out_root = Path(out_root)
    s2.WORK = out_root / "shorts"
    s2.LONG_BG = out_root / "bg"
    s2.EP_MODE = "02"                       # 발음 치환(FOMC→에프오엠씨 등) 재사용
    s2.HOOK = list(o["hook"])
    s2.TITLE = o["title"]
    s2.CTA = o["cta"]
    s2.SRC_BADGE = o["source_badge"]
    s2.BEATS = [(s, tuple(c)) for s, c in o["beats"]]
    install_top_layer(s2, o.get("badge"), o.get("news_head"))
    name, W = o["name"], s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    v = s2.make_voice(reuse)                # 문장을 고쳤으면 --reuse 금지
    lr.log(f"음성 {v['total']:.1f}초")
    sil = W / "silent.mp4"
    s2.render(v, s2.vbg(ensure_bg(s2.LONG_BG, o.get("bg"))), sil)
    mixed = W / "audio.m4a"
    lr.ff(["-i", str(v["narration"]), "-stream_loop", "-1", "-i", str(lr.BGM), "-filter_complex",
           f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.09,afade=t=in:d=1,afade=t=out:st={v['total'] - 2:.2f}:d=2,atrim=0:{v['total']:.2f}[b];"
           f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "[a]", "-t", f"{v['total']:.2f}", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    final = W / f"{name}_final.mp4"
    lr.ff(["-i", str(sil), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
           "-movflags", "+faststart", "-shortest", str(final)])
    if vtuber:
        from vtuber_overlay import overlay_in_place
        lr.log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "shorts", pip=True)))
    srt = W / f"{name}.srt"
    s2.srt(s2.chunk_subs(v["cues"]), srt)
    from studio.pipeline import script_sidecar as sc          # 실제 발화 대본을 mp4 옆에 남긴다
    sc.write(final, " ".join(lr._speak(t) for t, _ in s2.BEATS), kind="shorts", name=name)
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
        return 0
    done = render_all(o, out_root, a.reuse, vtuber=o.get("vtuber", True) and not a.no_vtuber)
    print("@@OUTPUT " + json.dumps({"files": [str(f) for f in done]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
