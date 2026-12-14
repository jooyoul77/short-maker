"""stats_longform 자체 점검 (네트워크·GPU 불필요).

  studio\\.venv\\Scripts\\python.exe stats_longform\\selftest.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import chart_animator as ca  # noqa: E402
import longform_render as lr  # noqa: E402
import script_builder as sb  # noqa: E402
from common import bad_numbers, has_english, load_episode, nchars, tts_text  # noqa: E402

EP = "stats_01_wealth_gap"
fails = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global fails
    print(f"[{'OK' if cond else 'FAIL'}] {name}" + (f" — {detail}" if detail and not cond else ""))
    if not cond:
        fails += 1


ep = load_episode(EP)

# 1) TTS 읽기 정규화
check("tts 소수점", tts_text("지니계수 0.633") == "지니계수 영쩜육삼삼", tts_text("지니계수 0.633"))
check("tts 5.8배", tts_text("5.8배") == "오쩜팔 배", tts_text("5.8배"))
check("tts 금액 한글", tts_text("4억 9,700만 원") == "사억 구천칠백만 원", tts_text("4억 9,700만 원"))
check("tts 퍼센트", tts_text("+3.5% 증가") == "삼쩜오 퍼센트 증가", tts_text("+3.5% 증가"))
check("tts 연도·만", tts_text("2026년 15만") == "이천이십육년 십오만", tts_text("2026년 15만"))

# 2) 숫자 검증 (사실 조작 방지)
al = ep["allowed_numbers"]
check("허용 숫자 통과", bad_numbers("순자산 4억 9,700만 원, 5.6% 늘었고 지니 0.633, 상위 10%가 47%", al) == [])
check("지어낸 숫자 차단", bad_numbers("상위 1%가 25%를 가졌다", al) == ["25"])
check("지어낸 금액 차단", bad_numbers("평균 3억 2,000만 원", al) == ["3억", "2,000만"])
check("영어 감지", has_english("이건 CTA 예요") and not has_english("이건 설명란이에요"))

# 3) 대본 검증
outl = next(o for o in ep["outline"] if o["id"] == "c3")
good = {"id": "c3", "beats": [{"text": "가" * 80, "visual": v} for v in
                              ["chart:quintile", "bg:b06", "chart:gini", "stat:gini", "bg:b07", "bg:b06", "chart:quintile",
                               "bg:b07", "chart:gini", "bg:b06"]]}
check("대본 검증 통과", sb.validate_chapter(good, outl, ep) == [], str(sb.validate_chapter(good, outl, ep)))
bad = {"id": "c3", "beats": [{"text": "상위 1%가 링크 CTA 25%를 통해 가졌습니다", "visual": "chart:waffle"}] * 4}
errs = sb.validate_chapter(bad, outl, ep)
for kw in ("허용 목록", "숫자", "영어", "링크", "번역투", "chart:quintile", "분량"):
    check(f"대본 검증 차단: {kw}", any(kw in e for e in errs), str(errs[:3]))
def _errs(text, prev=""):
    return sb.validate_chapter({"id": "c3", "beats": [{"text": text, "visual": "bg:b06"}] * 4}, outl, ep, prev)


check("한글 숫자 차단", any("한글로" in e for e in _errs("평균 자산은 오억 구천사백만 원입니다")))
check("한글 퍼센트 차단", any("한글로" in e for e in _errs("오 점 육 퍼센트 늘었죠")))
check("한글 숫자 오탐 없음", not any("한글로" in e for e in _errs("이 점이 중요합니다. 이만하면 됐죠")))
check("사실 방향 반전 차단", any("줄지 않았" in e for e in _errs("월급은 오히려 줄어든 셈이에요")))
check("앞 챕터 반복 차단", any("반복" in e for e in _errs("지갑의 온기가 다르게 도는 이유가 여기에 있습니다.",
                                                  "그래서 지갑의 온기가 다르게 도는 이유가 여기에 있습니다.")))
outro = next(o for o in ep["outline"] if o["id"] == "outro")
check("마무리 필수 문구", any("설명란" in e for e in sb.validate_chapter(
    {"id": "outro", "beats": [{"text": "구독 부탁드려요", "visual": "bg:b09"}] * 4}, outro, ep)))
check("단위 띄어쓰기 정리", sb.clean_beats([{"text": "5 억 9,400 만 원", "visual": "x"}])[0]["text"] == "5억 9,400만 원")
check("JSON 파싱(코드펜스)", sb.parse_json('```json\n{"beats": []}\n```') == {"beats": []})

# 4) 차트 숫자 카운트업
check("fmt_manwon", ca.fmt_manwon(49700) == "4억 9,700만 원" and ca.fmt_manwon(9700) == "9,700만 원")
check("count_text 끝값 = 원문", ca.count_text("0.633", 1.0) == "0.633" and ca.count_text("4억 9,700만 원", 1) == "4억 9,700만 원")
check("count_text 중간값", ca.count_text("0.633", 0.5) == "0.317" and ca.count_text("47%", 0.5) == "24%",
      ca.count_text("0.633", 0.5) + " " + ca.count_text("47%", 0.5))

# 5) 차트 레이어: 모든 종류 렌더, 자막 띠(y ≥ 880) 비움, 애니메이션이 끝나면 멈춤
specs = list(ep["charts"].values()) + [{**v, "type": "stat"} for v in ep["stats"].values()]
for sp in specs:
    L = ca.layer(sp, ca.ANIM_END)
    band = L.crop((0, 880, 1920, 1080)).getextrema()[3][1]
    check(f"차트 {sp.get('title', sp.get('label'))}: 크기·자막띠 비움", L.size == (1920, 1080) and band == 0, f"alpha max {band}")
lc = ca.LayerCache(ep["charts"]["gini"])
check("애니메이션 정지(무한 반복 금지)", lc.at(5.0) is lc.at(9.0))
check("0초 프레임은 비어 있음에 가까움", ca.layer(ep["charts"]["donut" if "donut" in ep["charts"] else "top10_donut"], 0).getextrema()[3][1] < 40)

# 6) 자막: 넷플릭스 지침 (한 줄 16자 이내·줄 끝 마침표 없음)
txt = "가구당 평균 순자산은 4억 9,700만 원입니다. 1년 새 약 2,600만 원이 늘어난 셈이죠. 그런데 이게 정말 우리 이야기일까요?"
ch = lr.time_chunks(txt, [(0.1, 3.0), (3.2, 5.6), (5.8, 7.9)], 8.0)
lines = [l for c, _, _ in ch for l in c.split("\n")]
check("자막 줄 16자 이내", all(nchars(l) <= 16 for l in lines), str(lines))
check("자막 줄 끝 마침표 없음", all(not l.endswith(".") for l in lines), str(lines))
check("자막 시간 순서·겹침 없음", all(a[2] <= b[1] for a, b in zip(ch, ch[1:])) and all(s < e for _, s, e in ch))
check("문장 경계 반영", abs(ch[0][1] - 0.1) < 1e-6 and any(abs(s - 3.2) < 1e-6 for _, s, _ in ch))
for t in ("평균 자산 5억 9,400만 원에서 부채를 빼면 평균 순자산은 4억 9,700만 원이 됩니다.",
          "가구당 평균 자산은 5억 9,400만 원에 달합니다.", "약 8억 5,600만 원이라는 거대한 자산이 됩니다."):
    flat = [c.replace("\n", " ") for c in lr.sub_chunks(t)]
    amounts = [a for a in ("5억 9,400만 원", "4억 9,700만 원", "8억 5,600만 원") if a in t]
    check(f"금액이 자막에서 안 갈라짐: {amounts}", all(any(a in c for c in flat) for a in amounts), str(flat))
ch2 = lr.time_chunks(txt, [], 8.0)           # 경계 정보 없으면 비례 배분
check("경계 없을 때 비례 배분", ch2[0][1] > 0 and ch2[-1][2] <= 8.0 + 0.31)

# 7) 타임라인
sc = {"chapters": [{"id": "intro", "title": "프롤로그", "card": False, "bg": "b01",
                    "beats": [{"text": "열 집 중 한 집이 절반 가까이를 가졌습니다.", "visual": "stat:top10"}]},
                   {"id": "c1", "title": "순자산 5억 시대의 진짜 얼굴", "card": True, "bg": "b02",
                    "beats": [{"text": "평균 자산은 5억 9,400만 원입니다.", "visual": "chart:assets_breakdown"},
                              {"text": "그런데 평균의 함정이 있죠.", "visual": "bg:b08"}]}]}
beats = lr.beats_of(sc, None)
for b in beats:
    b.update(wav="x.wav", audio_sec=2.0, sentences=[(0.05, 1.9)])
segs = lr.stage_plan(ep, sc, beats, None)
kinds = [s["kind"] for s in segs]
check("타임라인 순서", kinds == ["stat", "card", "chart", "bg", "end"], str(kinds))
check("차트 장면 최소 길이", segs[2]["nf"] == round(lr.MIN_DUR["chart"] * 30))
check("프레임 연속", all(a["f0"] + a["nf"] == b["f0"] for a, b in zip(segs, segs[1:])))
check("챕터 태그", segs[2]["label"] == "1장 · 순자산 5억 시대의 진짜 얼굴" and segs[0]["label"] == "")

# 8) 프레임 합성 (FFmpeg 없이 한 프레임씩) + 썸네일
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    bgp = td / "b.png"
    lr.fallback_bg(1).save(bgp)
    fr = lr._card_frame({**segs[1], "idx": 1}, str(bgp), 1.5)
    check("챕터 카드 프레임", fr.size == (1920, 1080))
    fr = lr._end_frame({**segs[-1], "idx": 9}, str(bgp), 3.0, "t")
    check("엔딩 카드 프레임", fr.size == (1920, 1080))
    kb = [lr._kenburns(lr._bg_img(str(bgp), "bg"), p, 3) for p in (0, 0.5, 1)]
    check("켄번스 크기", all(k.size == (1920, 1080) for k in kb))
    bgs = {b["id"]: bgp for b in ep["backgrounds"]}
    th = lr.stage_thumb(ep, bgs, td)
    from PIL import Image
    check("썸네일 1280×720", Image.open(th).size == (1280, 720))
    check("SRT 시간 형식", lr.fmt_srt(3725.5) == "01:02:05,500" and lr.fmt_ts(754) == "12:34")

# 9) 9:16 유입 쇼츠 (shorts_render) — 주문서 검사·세로 차트·타임라인·글자 레이어
import shorts_render as sr  # noqa: E402

spec = sr.get_spec(ep, None)
check("쇼츠 주문서 규칙 통과", sr.validate(spec, ep) == [], str(sr.validate(spec, ep)))
bad_spec = {**spec, "beats": [{"text": "상위 1%가 링크 25%를 가졌다", "visual": "v:nope"}],
            "charts": {**spec["charts"], "x": {"type": "stat", "label": "A vs B", "value": "1"}}}
bad_spec["beats"].append({"text": "가", "visual": "v:x"})
errs = sr.validate(bad_spec, ep)
for kw in ("허용 목록", "링크", "알 수 없는 장면", "영어"):
    check(f"쇼츠 검사 차단: {kw}", any(kw in e for e in errs), str(errs))
check("쇼츠 CTA 문구에 '링크'·영어 없음", "링크" not in spec["cta_text"] and not has_english(spec["cta_text"]))
for cid, cs in spec["charts"].items():
    L = sr.vlayer(cs, 99.0, [0.0, 2.0, 5.0])
    box = L.getbbox()
    check(f"세로 차트 {cid}: 1080×1920·중앙 50% 안", L.size == (1080, 1920) and box and box[1] >= sr.MID[0] and box[3] <= sr.MID[1],
          str(box))
L = sr.reframe_layer(ep["charts"]["growth_rates"], 99.0)
check("16:9 차트 리프레임 중앙 50% 안", L.getbbox()[1] >= sr.MID[0] and L.getbbox()[3] <= sr.MID[1], str(L.getbbox()))
sb_beats = [dict(b, audio_sec=6.0, sentences=[(0.05, 2.8), (3.0, 5.9)]) for b in spec["beats"]]
pl = sr.plan(spec, ep, sb_beats)
check("쇼츠 길이 계산", abs(pl["total"] - sum(b["dur"] for b in sb_beats)) < 0.04, str(pl["total"]))
check("쇼츠 CTA = 마지막 3초", abs(pl["total"] - pl["cta_start"] - 3.0) < 1e-6)
check("같은 차트 장면은 한 번만 (큐 이어짐)", pl["segs"][0]["visual"] == "v:versus" and len(pl["segs"][0]["cues"]) == 4,
      str([s["visual"] for s in pl["segs"]]))
check("쇼츠 자막 한 줄 12자 이내", all(sr.nchars(l) <= sr.SUB_LINE for t, _, _ in pl["subs"] for l in t.split("\n")))
check("쇼츠 자막 겹침 없음", all(a[2] <= b[1] for a, b in zip(pl["subs"], pl["subs"][1:])))
top = sr.top_layer(spec, 1.0)
check("훅·출처 배지 상단 25% 안", top.getbbox()[3] <= sr.TOP[1], str(top.getbbox()))
cta = sr.cta_layer(spec["cta_text"], 2.0)
check("CTA 하단 25% 안", cta.getbbox()[1] >= sr.BOT[0], str(cta.getbbox()))
check("CTA 👇 두 번만 (멈춤)", sr.cta_layer(spec["cta_text"], 2.0).tobytes() == sr.cta_layer(spec["cta_text"], 2.9).tobytes())
check("숫자 강조 분할", sr.rich_segments("월급 0.7% 오를 때", {"0.7%": "coral"}) == [("월급 ", "white"), ("0.7%", "coral"), (" 오를 때", "white")])
auto = sr.auto_spec({**ep, "shorts": None}, json.loads((Path(__file__).resolve().parent / "episodes" / EP / "script.json")
                                                         .read_text(encoding="utf-8")))
check("shorts 블록 없을 때 자동 파생", 2 <= len(auto["beats"]) <= 4 and auto["beats"][-1].get("cta"), str(len(auto["beats"])))
check("쇼츠 파일 이름", sr.prefix_of(EP) == "stats_01")

# 10) 저장된 대본이 있으면 규칙 재검사
p = Path(__file__).resolve().parent / "episodes" / EP / "script.json"
if p.exists():
    import json
    s = json.loads(p.read_text(encoding="utf-8"))
    errs = sb.validate_script(s, ep)
    hard = [e for e in errs if "분량" not in e]
    check("저장된 script.json 규칙(숫자·영어·차트·장면)", not hard, str(hard[:3]))

print(f"\n{'모두 통과' if not fails else f'실패 {fails}건'}")
sys.exit(1 if fails else 0)
