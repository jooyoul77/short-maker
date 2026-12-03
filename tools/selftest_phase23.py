"""Phase 23 셀프테스트 (네트워크·GPU 불필요).

  python tools/selftest_phase23.py
앞 2초 컷 / 절제 효과음 / 모션 오버레이 계획 / 넷플릭스 자막 / 대본·제목 가드 / Gemini 프롬프트 / 주문 키 / 프리셋.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  OK   " if cond else "  FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def fake_project() -> dict:
    scenes = [("s01", "hook"), ("s02", "problem"), ("s03", "solution"), ("s04", "kit"), ("s05", "price"),
              ("s06", "trust"), ("s07", "cta")]
    clips, t = [], 0.0
    lens = [2.5, 4.5, 1.8, 2.2, 3.0, 2.0, 3.0]
    for (sid, _), ln in zip(scenes, lens):
        clips.append({"id": "c" + sid[1:].zfill(3), "scene_id": sid, "kind": "video", "src": f"output/x/{sid}.mp4",
                      "in": 0.0, "out": ln, "speed": 1.0, "freeze_tail": 0.0,
                      "transition": {"type": "cut", "duration": 0.0}})
        t += ln
    subs = [
        {"id": "t001", "start": 0.0, "end": 1.4, "text": "양파 다지다\n눈물 쏙 빠지죠?"},
        {"id": "t002", "start": 2.6, "end": 4.0, "text": "줄만 당기면"},
        {"id": "t003", "start": 7.1, "end": 8.6, "text": "3초 만에 다져져요"},
        {"id": "t004", "start": 12.0, "end": 13.5, "text": "단돈 5,500원"},
        {"id": "t005", "start": 13.6, "end": 14.8, "text": "리뷰 2,400개"},
        {"id": "t006", "start": 16.0, "end": 18.5, "text": "설명란과 고정댓글"},
    ]
    return {"meta": {"title": "마늘·양파 3초 컷! 원터치 채소 다지기 🧄 #주방꿀템", "width": 1080, "height": 1920, "fps": 30,
                     "duration": round(t, 4), "sample_rate": 48000},
            "scenes": [{"id": s, "beat": b, "narration": "x"} for s, b in scenes], "clips": clips,
            "subtitles": subs, "subtitle_styles": {"shorts": {"font": "Malgun Gothic", "size": 80, "outline": 6,
                                                              "margin_l": 60, "margin_r": 60}},
            "export": {"tempo": {"enabled": True, "max_cut": 3.5, "zoom": 1.12, "clip_max_sec": 2.4,
                                 "hook_clip_max_sec": 2.0},
                       "hook": {"enabled": True, "text": "양파 다지다 눈물 쏙 빠지죠?"},
                       "overlay": {"enabled": True},
                       "sfx": {"enabled": True, "vad": False}}}


def t_front_cuts() -> None:
    print("[1] 앞 2.4초 컷 (clip_max_sec)")
    from studio.core import timeline
    p = fake_project()
    p2, added = timeline.tempo_expand(p)
    fps = 30
    total_before = sum(round(timeline.clip_duration(c) * fps) for c in p["clips"])
    total_after = sum(round(timeline.clip_duration(c) * fps) for c in p2["clips"])
    check("총 프레임 보존", total_before == total_after, f"{total_before} vs {total_after}")
    check("모든 컷이 소스 앞부분만 사용(in=0, out<=2.4)",
          all(c["in"] == 0.0 and c["out"] <= 2.4 + 1e-6 for c in p2["clips"]))
    hook = [c for c in p2["clips"] if c["scene_id"] == "s01"]
    check("훅 씬은 2.0초 이하 컷", all(c["out"] <= 2.0 + 1e-6 for c in hook) and len(hook) == 2)
    s02 = [c for c in p2["clips"] if c["scene_id"] == "s02"]
    check("4.5초 씬 -> 2컷, 2번째 펀치인", len(s02) == 2 and s02[1].get("zoom") == 1.12 and s02[1].get("_sub"))
    p3, _ = timeline.tempo_expand(p, src_len=lambda rel: 2.0)
    check("소스 2.0초면 컷도 2.0초 이하(정지 프레임 없음)",
          all(c["out"] <= 2.0 for c in p3["clips"]) and all(c.get("freeze_tail", 0) == 0 for c in p3["clips"]))
    p4 = json.loads(json.dumps(p))
    p4["export"]["tempo"]["clip_max_sec"] = None
    p5, _ = timeline.tempo_expand(p4)
    check("clip_max_sec=None 이면 예전 동작(이어서 자름)", any(c["in"] > 0 for c in p5["clips"]))
    from studio.pipeline import ffmpeg as ff
    args, _ = ff.segment_args({**p2["clips"][0], "reverse": True}, "o.mp4", 1080, 1920, 30, 4.0)
    check("pingpong reverse 필터", ",reverse" in " ".join(args))


def t_overlay() -> dict:
    print("[2] 모션 오버레이 계획")
    from studio.pipeline import overlay
    p = fake_project()
    pl = overlay.plan(p)
    check("훅 0~2.0초", pl["hook"] and pl["hook"]["end"] == 2.0)
    check("훅에서 해시태그·이모지 없음", all("#" not in ln for ln in pl["hook"]["lines"]))
    texts = [b["text"] for b in pl["badges"]]
    check("배지 최대 2개 + 가격 우선", len(texts) <= 2 and "5,500원" in texts, str(texts))
    check("배지 간격 >= 3초", all(abs(a["start"] - b["start"]) >= 3.0 for a in pl["badges"] for b in pl["badges"] if a is not b))
    check("CTA 마지막 2.6초, '링크' 없음", pl["cta"]["end"] == p["meta"]["duration"] and "링크" not in pl["cta"]["text"])
    check("배지는 훅·CTA 와 안 겹침", all(b["start"] >= 2.0 and b["end"] <= pl["cta"]["start"] for b in pl["badges"]))
    html = overlay.build_html(pl)
    check("템플릿 자리표시자 모두 채움", "{{" not in html)
    check("무한 반복 애니메이션 없음", "repeat: -1" not in html and "infinite" not in html)
    for e in overlay.ass_events(pl, lambda t: f"{t:.2f}", lambda s: s):
        if "링크" in e:
            check("ASS 폴백에 '링크' 없음", False)
    check("ASS 폴백 이벤트 생성", len(overlay.ass_events(pl, lambda t: f"{t:.2f}", lambda s: s)) == 2 + len(pl["badges"]) - 1 + 1)
    pm = fake_project()
    pm["export"]["overlay"]["badges"] = [{"text": "9,900원", "at": 5.0}]
    check("수동 배지", [b["text"] for b in overlay.plan(pm)["badges"]] == ["9,900원"])
    return pl


def t_sfx(pl: dict) -> None:
    print("[3] 절제 효과음")
    from studio.pipeline import sfx
    p = fake_project()
    sp = sfx.plan(p, pl, None)
    ev = sp["events"]
    whys = [e["why"] for e in ev]
    check("최대 6회", len(ev) <= 6, str(whys))
    check("훅 pop 1회", whys.count("hook") == 1)
    check("가격·숫자 ding = 배지 수", whys.count("number") == len(pl["badges"]))
    check("CTA pop 1회", whys.count("cta") == 1)
    check("전환 whoosh 최대 2회", whys.count("transition") <= 2)
    tr = [e["t"] for e in ev if e["why"] == "transition"]
    check("whoosh 간격 >= 3초", all(abs(a - b) >= 3.0 for a in tr for b in tr if a != b))
    check("볼륨 -14~-12dB", all(-14.0 <= e["gain_db"] <= -12.0 for e in ev))
    ts = sorted(e["t"] for e in ev)
    check("효과음끼리 1.2초 이상", all(b - a >= 1.2 - 1e-6 for a, b in zip(ts, ts[1:])))
    check("컷마다 넣지 않음(효과음 < 컷 경계 수)", len(ev) < len(p["clips"]))
    check("clamp", sfx.clamp_gain(-6) == -12.0 and sfx.clamp_gain(-30) == -14.0)
    mask = [0.0] * 200 + [0.9] * 100 + [0.0] * 200            # 3.2~4.8초 말소리
    hop = 0.016
    t2 = sfx.nudge(mask, hop, 3.3, 0.27, -0.3, 0.15, 10)
    check("VAD: 말소리 구간 밖으로 이동", sfx._overlap(mask, hop, t2, 0.27) < sfx._overlap(mask, hop, 3.3, 0.27))
    from studio.pipeline import ffmpeg as ff
    proj_ = {**p, "audio": [{"role": "narration", "gain_db": 0.0}],
             "export": {**p["export"], "loudnorm": "I=-14", "encoder_preset": "fast", "crf": 20, "audio_bitrate": "192k"}}
    args = ff.final_args(proj_, "base.mp4", "a.ass", "f.mp4", "n.wav", None, sp, overlay_rel="ov.mov")
    fc = args[args.index("-filter_complex") + 1]
    check("final: overlay 합성 후 자막", "overlay=0:0" in fc and "[vo]ass=" in fc)
    check("final: 효과음 믹스 라벨 일관", "[mixa][sfxm]amix" in fc and fc.count("[mix]") == 2)
    srcs = [args[i + 1] for i, a in enumerate(args) if a == "-i"]
    check("final: 효과음 파일 종류별 1입력", len([s for s in srcs if "sfx" in s]) == len({e['src'] for e in ev}))


def t_subtitles() -> None:
    print("[4] 넷플릭스 자막 규칙")
    from studio.pipeline import align
    check("80px -> 한 줄 12자", align.netflix_line_chars({"size": 80, "outline": 6, "margin_l": 60, "margin_r": 60}) == 12)
    check("작은 폰트도 16자 상한", align.netflix_line_chars({"size": 40}) == 16)
    ch = align.chunk_text("손잡이 잡고 당기기만 하면 3초 만에 다져져요.", smart=True)
    check("'만에' 앞에서 안 끊음", all(not c.startswith("만에") for c in ch) and all(align._n(c) <= 16 for c in ch), str(ch))
    w = align.wrap_lines("하면 3초 만에 다져져요", 12, 2, smart=True)
    check("12자 이내면 한 줄", "\n" not in w, w)
    w2 = align.wrap_lines("손잡이 잡고 당기기만 하면", 9, 2, smart=True)
    check("두 줄이면 연결어미 뒤에서", w2.split("\n")[0].endswith(("고", "면", "만")), w2)
    check("줄 끝 마침표 제거", align.strip_line_periods("끝입니다.\n편해요.") == "끝입니다\n편해요")
    check("말줄임표·물음표 유지", align.strip_line_periods("글쎄요...\n진짜?") == "글쎄요...\n진짜?")
    from studio.pipeline import scenes
    sp = scenes.split_long("이거 넣고 줄만 서너 번 당기면 끝입니다.", 2.0)
    check("씬 분할도 '번' 앞에서 안 끊음", all(not x.startswith("번") for x in sp), str(sp))
    check("초당 글자수", abs(align.cps("가나다라마바사아자차카타", 0, 1) - 12) < 1e-6)


def t_guards() -> None:
    print("[5] 대본·제목 가드")
    from studio import guards
    w = guards.script_warnings("이 제품을 통해 편리함을 제공합니다. 링크 확인")
    check("링크 + 번역투 경고", len(w) == 2, str(w))
    check("구어체는 경고 없음", guards.script_warnings("이거 하나면 3초 만에 끝나요.") == [])
    best, _ = guards.pick_title(["편리한 채소 다지기", "마늘·양파 3초 컷! 원터치 채소 다지기", "Best chopper 링크"])
    check("제목: 숫자·혜택 후보 선택", best.startswith("마늘·양파 3초 컷"), best)
    o = guards.apply_order_guards({"kit": "x", "title_candidates": ["채소 다지기", "5,500원 다지기 3초 컷!", "다지기 추천"]})
    check("주문 title_candidates -> title", o["title"] == "5,500원 다지기 3초 컷!")


def t_gemini() -> None:
    print("[6] Gemini TTS 프롬프트")
    from studio.pipeline import gemini_tts as g
    check("2.5 = 자연어 스타일", g.build_prompt("안녕", None, "gemini-2.5-flash-preview-tts").endswith(":\n안녕"))
    check("3.x = 오디오 태그(지시문 낭독 방지)", g.build_prompt("안녕", None, "gemini-3.8-flash-tts") == "[bright and cheerful] 안녕")
    check("기본 모델 순서", g.MODELS[0] == "gemini-3.8-flash-tts")
    check("키 마스킹", "abc123" not in g._scrub("...key=abc123..."))


def t_order_presets() -> None:
    print("[7] 주문 키·프리셋·템플릿")
    from studio.worker import apply_order_export
    pj = {"export": {"tempo": {"enabled": False}}}
    ch = apply_order_export(pj, {"overlay": {"cta_text": "고정댓글 확인 👇"}, "badges": [{"text": "1,000원", "at": 3}],
                                 "clip_max_sec": 2.2, "tts_engine": "edge", "sfx": False})
    ex = pj["export"]
    check("주문 키 반영", ex["overlay"]["cta_text"].startswith("고정댓글") and ex["tempo"]["clip_max_sec"] == 2.2
          and ex["tempo"]["enabled"] and ex["narration"]["engine"] == "edge" and ex["sfx"]["enabled"] is False, str(ch))
    v = json.loads((ROOT / "presets" / "export_viral_30fps.json").read_text(encoding="utf-8"))["export"]
    check("viral: 앞 2.4초/훅 2.0초", v["tempo"]["clip_max_sec"] == 2.4 and v["tempo"]["hook_clip_max_sec"] == 2.0)
    check("viral: 오버레이·Gemini", v["overlay"]["enabled"] and v["narration"]["engine"] == "gemini")
    check("viral: 효과음 -14~-12dB", all(-14 <= g <= -12 for g in v["sfx"]["gains"].values()))
    sv = json.loads((ROOT / "presets" / "subtitle_viral.json").read_text(encoding="utf-8"))
    check("subtitle_viral: netflix", sv["subtitle_styles"]["shorts"].get("netflix") is True)
    tpl = (ROOT / "studio" / "templates" / "product_short.json").read_text(encoding="utf-8")
    beats = json.loads(tpl)["beats"]
    check("템플릿 대본에 '링크' 없음", all("링크" not in b["script"] for b in beats))
    check("오버레이 템플릿 존재", (ROOT / "studio" / "templates" / "overlay" / "product_short" / "index.html").exists())
    check("BRAND_DESIGN_SYSTEM.md 존재", (ROOT / "BRAND_DESIGN_SYSTEM.md").exists())
    from studio import presets
    pj2 = {"meta": {"fps": 30}, "export": {"tempo": {"clip_max_sec": 2.0, "enabled": True}}, "clips": [], "audio": []}
    out, _ = presets.apply(pj2, "export", "v4_smooth_30fps")
    check("프리셋 tempo 부분 덮어쓰기", out["export"]["tempo"]["clip_max_sec"] == 2.4 and "max_cut" in out["export"]["tempo"])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    t_front_cuts()
    pl = t_overlay()
    t_sfx(pl)
    t_subtitles()
    t_guards()
    t_gemini()
    t_order_presets()
    print(f"\n결과: {'전부 통과' if not FAILS else '실패 ' + str(len(FAILS)) + '개: ' + ', '.join(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
