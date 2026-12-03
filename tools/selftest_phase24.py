"""Phase 24 셀프테스트 (네트워크·GPU 불필요).

  python tools/selftest_phase24.py
비포->애프터 빠른 컷(컷 계획·렌더 사본·snap 효과음·주문 키·I2V 건너뛰기·정지 컷 펀치인)
+ Gemini TTS (요청 1회 합성 -> 씬 분할, 하루 한도 기록·건너뛰기, 429 본문 해석, edge 폴백 신호).
"""
from __future__ import annotations

import json
import math
import shutil
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FAILS: list[str] = []
TMP_REL = "output/_selftest24"


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  OK   " if cond else "  FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def fake_project(ba_scene: str = "s03", with_files: bool = True) -> dict:
    lens = [2.0, 2.5, 3.2, 2.2, 3.0]
    beats = ["hook", "problem", "solution", "price", "cta"]
    clips, scenes = [], []
    for i, (ln, b) in enumerate(zip(lens, beats), start=1):
        sid = f"s{i:02d}"
        clips.append({"id": f"c{i:03d}", "scene_id": sid, "kind": "video", "src": f"output/x/{sid}.mp4",
                      "in": 0.0, "out": ln, "speed": 1.0, "freeze_tail": 0.0,
                      "transition": {"type": "cut", "duration": 0.0}})
        scenes.append({"id": sid, "beat": b, "narration": "x", "prompt_image": "A photo of a veggie chopper, x"})
    sc = next(s for s in scenes if s["id"] == ba_scene)
    sc.update({"mode": "before_after", "narration": "3초 만에 다져져요."})
    if with_files:
        sc["image_before"] = f"{TMP_REL}/{ba_scene}.png"
        sc["image_after"] = f"{TMP_REL}/{ba_scene}_after.png"
    return {"meta": {"title": "t", "width": 1080, "height": 1920, "fps": 30, "sample_rate": 48000,
                     "duration": round(sum(lens), 4)},
            "scenes": scenes, "clips": clips, "subtitles": [],
            "export": {"sfx": {"enabled": True, "vad": False}, "hook": {"enabled": True}}}


# --------------------------------------------------------------------- before_after
def t_plan_cuts() -> None:
    print("[1] 비포->애프터 컷 계획 (0.7~0.9초, before 시작, after 끝)")
    from studio.pipeline import before_after as ba
    fps = 30
    for d in (1.0, 1.4, 1.6, 2.0, 2.4, 3.2, 4.1, 5.0, 7.3):
        cuts = ba.plan_cuts(d, fps)
        tot = sum(f for _, f in cuts)
        secs = [f / fps for _, f in cuts]
        check(f"d={d}: 총 프레임 보존", tot == round(d * fps), f"{tot} vs {round(d * fps)}")
        check(f"d={d}: before 로 시작 / after 로 끝 / 최소 2컷",
              cuts[0][0] == "before" and cuts[-1][0] == "after" and len(cuts) >= 2, str(cuts))
        if d >= 1.4:
            # 균등 컷으로 0.7~0.9초가 불가능한 길이(예: 2.0s = 2x1.0 또는 3x0.667)는 가장 가까운 쪽(±0.04s)
            check(f"d={d}: 컷 길이 0.7~0.9초(불가능하면 가장 가까움)",
                  all(0.66 - 1e-6 <= s <= 0.9 + len(cuts) / fps + 1e-6 for s in secs), str([round(s, 3) for s in secs]))
    check("is_ba: mode / action_type",
          ba.is_ba({"mode": "before_after"}) and ba.is_ba({"action_type": "mechanical"}) and not ba.is_ba({"mode": "x"}))
    check("ba_cut clamp 0.7~0.9", ba.cut_sec({"ba_cut": 0.3}) == 0.7 and ba.cut_sec({"ba_cut": 2}) == 0.9)


def t_expand() -> None:
    print("[2] 렌더 사본 expand (정지 컷 교차·하드컷·전환 시각·폴백)")
    from studio.core import timeline
    from studio.pipeline import before_after as ba
    p = fake_project()
    p2, applied, sw = ba.expand(p)
    check("적용 씬 s03", applied == ["s03"], str(applied))
    check("원본 project 는 그대로", len(p["clips"]) == 5)
    cuts = [c for c in p2["clips"] if c["scene_id"] == "s03"]
    check("s03 이 정지 컷 4개(3.2s/0.8)로", len(cuts) == 4 and all(c["kind"] == "still" for c in cuts), str(len(cuts)))
    check("before/after 교차 + 소스", [c["ba"] for c in cuts] == ["before", "after", "before", "after"]
          and cuts[0]["src"].endswith("s03.png") and cuts[1]["src"].endswith("s03_after.png"))
    check("첫 컷 이후 _sub 하드컷", all(c.get("_sub") and c["transition"]["type"] == "cut" for c in cuts[1:])
          and not cuts[0].get("_sub"))
    fps = 30
    check("총 길이(프레임) 보존", round(timeline.total_duration(p2) * fps) == round(timeline.total_duration(p) * fps))
    s03_start = 2.0 + 2.5
    check("전환 시각 = after 컷 시작 2회", len(sw) == 2 and abs(sw[0] - (s03_start + 0.8)) < 0.04
          and abs(sw[1] - (s03_start + 2.4)) < 0.04, str(sw))
    check("switch_times == expand 전환", ba.switch_times(p) == sw)
    # 홀수 컷 -> 마지막 두 컷 after, 두 번째 펀치인
    p = fake_project()
    p["clips"][2]["out"] = 2.4
    p2, _, sw = ba.expand(p)
    cuts = [c for c in p2["clips"] if c["scene_id"] == "s03"]
    check("홀수(3컷): B A A + 마지막 펀치인", [c["ba"] for c in cuts] == ["before", "after", "after"]
          and cuts[-1].get("zoom") == ba.PUNCH and len(sw) == 1, str([(c["ba"], c.get("zoom")) for c in cuts]))
    # 이미지 없음 -> 그대로
    p = fake_project(with_files=False)
    p2, applied, sw = ba.expand(p)
    check("이미지가 없으면 기존 클립 그대로(폴백)", not applied and p2 is p and sw == [])


def t_sfx() -> None:
    print("[3] snap 효과음 (before->after 전환마다, 컷에 정확히)")
    from studio.pipeline import sfx
    p = fake_project()
    pl = sfx.plan(p, None, None)
    ev = (pl or {}).get("events", [])
    snaps = [e for e in ev if e["why"] == "before_after"]
    check("snap 2회", len(snaps) == 2 and all(e["kind"] == "snap" for e in snaps), str(ev))
    check("snap -14~-12dB", all(-14 <= e["gain_db"] <= -12 for e in snaps))
    check("snap 위치 = 컷 시각(±0.02s)", snaps and abs(snaps[0]["t"] - 5.3) <= 0.02, str([e["t"] for e in snaps]))
    check("효과음 최소 간격 1.2s 유지", all(abs(a["t"] - b["t"]) >= 1.2 - 1e-6 for a, b in zip(ev, ev[1:])),
          str([e["t"] for e in ev]))
    check("snap.wav 합성", (ROOT / "assets" / "sfx" / "snap.wav").exists())
    p["export"]["sfx"]["before_after"] = False
    ev = (sfx.plan(p, None, None) or {}).get("events", [])
    check("sfx.before_after=false 면 snap 없음", not any(e["why"] == "before_after" for e in ev))


def t_order_and_cli() -> None:
    print("[4] 주문 키 before_after / 가드 권장 / I2V 건너뛰기 / 정지 컷 펀치인")
    from studio.pipeline import before_after as ba
    p = fake_project(with_files=False)
    for s in p["scenes"]:
        s.pop("mode", None)
    p["scenes"][1]["narration"] = "이거 넣고 줄만 서너 번"
    p["scenes"][2]["narration"] = "3초 만에 다져져요."
    ids, w = ba.apply_order(p, [{"match": "3초 만에 다져져요"}, {"scene": "s02", "action_type": "mechanical",
                                                                 "before": "BEFORE", "after": "AFTER"},
                                {"match": "없는 문장"}], "veggie chopper")
    check("match/scene 으로 씬 지정", ids == ["s03", "s02"], str(ids))
    check("못 찾으면 경고", len(w) == 1)
    s3 = p["scenes"][2]
    check("초안 프롬프트(다지기 키워드)", "minced" in s3["prompt_after"] and "whole" in s3["prompt_before"]
          and "no text" in s3["prompt_after"], s3["prompt_after"])
    check("직접 준 프롬프트 우선", p["scenes"][1]["prompt_before"] == "BEFORE" and p["scenes"][1]["action_type"] == "mechanical")
    ids, _ = ba.apply_order(p, [{"scene": 3, "mode": "off"}])
    check("mode=off 해제", not ba.is_ba(p["scenes"][2]))

    from studio import guards
    o = guards.apply_order_guards({"kit": "k", "narration": "손잡이 당기면 3초 만에 다져져요."})
    check("물리 작동 문장 -> before_after 권장 경고", any("before_after" in x for x in o["_warnings"]))
    o = guards.apply_order_guards({"kit": "k", "narration": "3초 만에 다져져요.", "before_after": [{"match": "다져져요"}]})
    check("before_after 가 있으면 경고 없음", not any("before_after" in x for x in o["_warnings"]))

    from studio import cli
    p0 = fake_project()
    for c in p0["clips"]:
        c["kind"] = "still"
    ids = cli._clip_ids(SimpleNamespace(all_stills=True, scene=None), p0)
    check("clip --all-stills 가 비포애프터 씬 건너뜀", "s03" not in ids and len(ids) == 4, str(ids))

    from studio.pipeline import ffmpeg as ff
    args, _ = ff.segment_args({"id": "c003_ba3", "kind": "still", "src": "x.png", "in": 0.0, "out": 0.8,
                               "speed": 1.0, "freeze_tail": 0.0, "zoom": 1.12}, "o.mp4", 1080, 1920, 30)
    fc = args[args.index("-filter_complex") + 1]
    check("정지 컷 펀치인(zoompan z 에 1.12 곱)", "z='1.12*(" in fc, fc[:160])
    tpl = json.loads((ROOT / "studio" / "templates" / "product_short.json").read_text(encoding="utf-8"))
    check("템플릿 _rules.scene 에 비포애프터 원칙", any("before -> after" in r for r in tpl["_rules"].get("scene", [])))
    check("CLAUDE.md / BRAND 문서에 원칙", "before → after" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
          and "6-1. 물리 작동" in (ROOT / "BRAND_DESIGN_SYSTEM.md").read_text(encoding="utf-8"))


# --------------------------------------------------------------------- Gemini TTS
SR = 24000


def _tone(sec: float, f: float = 220.0, amp: int = 9000, gaps: int = 2) -> list[int]:
    """말소리 흉내: 톤 + 0.05초 짧은 어절 쉼 gaps 개."""
    n = int(sec * SR)
    out = [int(amp * math.sin(2 * math.pi * f * i / SR) * (0.6 + 0.4 * math.sin(2 * math.pi * 3 * i / SR))) for i in range(n)]
    for g in range(1, gaps + 1):
        a = int(n * g / (gaps + 1))
        for i in range(a, min(n, a + int(0.05 * SR))):
            out[i] = 0
    return out


def _silence(sec: float) -> list[int]:
    return [0] * int(sec * SR)


def fake_script_pcm(texts: list[str], gap: float = 0.32) -> tuple[bytes, list[float]]:
    samples, bounds = _silence(0.2), []
    for i, t in enumerate(texts):
        samples += _tone(len(t.replace(" ", "")) * 0.15)
        if i < len(texts) - 1:
            bounds.append((len(samples) + int(gap * SR / 2)) / SR)
            samples += _silence(gap)
    samples += _silence(0.3)
    return struct.pack(f"<{len(samples)}h", *samples), bounds


TEXTS = ["양파 다지다 눈물 쏙 빠지죠?", "이거 넣고 줄만 서너 번", "당기면 끝입니다.", "손잡이 잡고 당기기만 하면",
         "3초 만에 다져져요.", "뚜껑만 헹구면 돼서", "설거지도 진짜 편합니다.", "요리 시간 확 줄여주는",
         "주방 필수템이에요.", "제품 정보는 설명란과", "고정댓글에 있어요."]


def t_split() -> None:
    print("[5] Gemini 한 번 합성 -> 씬 경계(쉼)에서 자르기")
    from studio.pipeline import gemini_tts as g
    pcm, bounds = fake_script_pcm(TEXTS)
    parts = g.split_pcm(pcm, TEXTS)
    check("11씬 = 11조각", len(parts) == 11)
    check("조각 합 = 원본", sum(len(x) for x in parts) == len(pcm))
    cut_t, acc = [], 0
    for x in parts[:-1]:
        acc += len(x)
        cut_t.append(acc / 2 / SR)
    err = max(abs(a - b) for a, b in zip(cut_t, bounds))
    check("모든 경계가 실제 쉼 안(±0.16s)", err <= 0.16, f"최대 오차 {err:.3f}s")
    # 씬마다 말 빠르기가 ±30% 달라도(글자 수 비율과 실제 길이가 어긋나도) 진짜 쉼을 찾아간다
    speeds = [1.3, 0.7, 1.25, 0.75, 1.3, 0.7, 1.2, 0.8, 1.3, 0.7, 1.0]
    samples, b2 = _silence(0.2), []
    for i, (t, k) in enumerate(zip(TEXTS, speeds)):
        samples += _tone(len(t.replace(" ", "")) * 0.15 * k)
        if i < len(TEXTS) - 1:
            b2.append((len(samples) + int(0.15 * SR)) / SR)
            samples += _silence(0.3)
    samples += _silence(0.3)
    p2 = g.split_pcm(struct.pack(f"<{len(samples)}h", *samples), TEXTS)
    acc, c2 = 0, []
    for x in p2[:-1]:
        acc += len(x)
        c2.append(acc / 2 / SR)
    err2 = max(abs(a - b) for a, b in zip(c2, b2))
    check("말 빠르기 ±30% 에도 실제 쉼 선택(±0.16s)", err2 <= 0.16, f"최대 오차 {err2:.3f}s")
    # 문장 중간에서 씬이 나뉘어 쉼이 없을 때: 어절 사이 짧은 틈(가장 작은 소리)에서 자른다
    tone = _tone(1.2, gaps=3) + _tone(1.2, gaps=3)
    p3 = g.split_pcm(struct.pack(f"<{len(tone)}h", *tone), ["가나다라마바", "가나다라마바"])
    c3 = len(p3[0]) / 2 / SR
    check("쉼이 없으면 예상 위치 근처 어절 틈", abs(c3 - 1.2) <= 0.35 and len(p3) == 2, f"{c3:.2f}s")
    check("1씬이면 그대로", g.split_pcm(pcm, ["하나"]) == [pcm])


def t_quota_and_calls() -> None:
    print("[6] Gemini 요청 수(영상당 1회) / 하루 한도 기록·건너뛰기 / 429 해석 / 폴백 신호")
    from studio.pipeline import gemini_tts as g
    from studio.pipeline import tts
    body = json.dumps({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
         "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier", "quotaValue": "10"}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "8522s"}]}})
    per_day, retry, qid = g._quota_info(body)
    check("429 본문: 하루 한도 + retryDelay", per_day and retry == 8522 and "PerDay" in qid, f"{per_day} {retry} {qid}")
    pm = json.dumps({"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]},
                                           {"retryDelay": "20s"}]}})
    check("429 본문: 분당 한도", g._quota_info(pm)[:2] == (False, 20.0))

    td = Path(tempfile.mkdtemp())
    orig_call, orig_qf, orig_sleep = g._call, g._quota_file, g.time.sleep
    calls: list[str] = []
    pcm, _ = fake_script_pcm(TEXTS)

    def fake_call(model, prompt, voice, timeout=90):
        calls.append(model)
        if model == "m-dead":
            raise g.GeminiQuotaError(f"{model}: 한도 초과(429)", per_day=True, retry=3600)
        if model == "m-broken":
            raise g.GeminiTTSError(f"{model}: HTTP 404 not found")
        return pcm

    g._call = fake_call
    g._quota_file = lambda: td / "gemini_quota.json"
    g.time.sleep = lambda s: None
    try:
        kp = SimpleNamespace(tts=td / "tts", narration_scene_wav=lambda nid: td / "tts" / f"{nid}.wav")
        kp.tts.mkdir()
        targets = [{"id": f"n{i:02d}", "text": t} for i, t in enumerate(TEXTS, 1)]
        logs: list[str] = []
        used = tts._gemini_all(kp, targets, {"gemini_model": "m-dead,m-broken,m-ok"}, 48000, logs.append)
        check("하루 한도 모델 -> 다음 모델로 성공", used == "m-ok", used)
        check("모델당 요청 1회 (11씬인데 총 3회)", calls == ["m-dead", "m-broken", "m-ok"], str(calls))
        check("씬 wav 11개 생성", all((kp.tts / f"n{i:02d}.wav").exists() for i in range(1, 12)))
        check("한도 모델 기록", "m-dead" in g.quota_load())
        calls.clear()
        used = tts._gemini_all(kp, targets, {"gemini_model": "m-dead,m-ok"}, 48000, logs.append)
        check("기록된 모델은 다시 요청하지 않음", calls == ["m-ok"] and used == "m-ok", str(calls))
        calls.clear()
        try:
            tts._gemini_all(kp, targets, {"gemini_model": "m-dead,m-broken"}, 48000, logs.append)
            check("전부 실패 -> GeminiTTSError (edge 폴백 신호)", False)
        except g.GeminiTTSError as e:
            check("전부 실패 -> GeminiTTSError (edge 폴백 신호)", "하루 한도" in str(e) and "404" in str(e), str(e)[:120])
        check("키 문자열이 오류에 없음", "key=" not in " ".join(logs))
    finally:
        g._call, g._quota_file, g.time.sleep = orig_call, orig_qf, orig_sleep
        shutil.rmtree(td, ignore_errors=True)


def t_env() -> None:
    print("[7] .env 로드 (키 존재만, 원문 출력 없음)")
    from studio import env
    k = env.get("GEMINI_API_KEY")
    print(f"       GEMINI_API_KEY: {'있음 ' + env.mask(k) if k else '없음 (Gemini 는 건너뛰고 edge 로 폴백)'}")
    check("env.mask 는 원문을 숨김", env.mask("ABCDEFGHIJKL") == "ABCD****IJKL")


def main() -> int:
    tmp = ROOT / TMP_REL
    tmp.mkdir(parents=True, exist_ok=True)
    for n in ("s03.png", "s03_after.png"):
        (tmp / n).write_bytes(b"\x89PNG\r\n")
    try:
        for fn in (t_plan_cuts, t_expand, t_sfx, t_order_and_cli, t_split, t_quota_and_calls, t_env):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                check(f"{fn.__name__} 예외 없이 실행", False, f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n결과: {'전부 통과' if not FAILS else '실패 ' + str(len(FAILS)) + '개: ' + ', '.join(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(main())
