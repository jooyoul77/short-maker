"""econ_cartoon 점검 (네트워크·GPU 불필요): 주문서 검사·슬롭 금지 규칙·타임라인·합성·차트."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import render as R  # noqa: E402

fails = 0


def check(name: str, cond: bool) -> None:
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


for p in sorted(R.EPISODES.glob("*.json")):
    ep = json.loads(p.read_text(encoding="utf-8"))
    check(f"{p.stem}: 주문서 검사 통과 {R.lint(ep)}", R.lint(ep) == [])

ep = json.loads((R.EPISODES / "econ_cartoon_01_20261204.json").read_text(encoding="utf-8"))
bad = copy.deepcopy(ep)
bad["scenes"][0]["narration"] += " 지금 바로 확인 →"
check("화살표 차단", any("화살표" in e for e in R.lint(bad)))
bad = copy.deepcopy(ep)
bad["scenes"][1]["title_lines"] = [[["MARKET BRIEF", "white"]]]
check("영어 대문자 라벨 차단", any("대문자" in e for e in R.lint(bad)))
bad = copy.deepcopy(ep)
bad["scenes"][1]["narration"] = "AI 칩 수요를 통해 올랐어요. 링크 확인하세요."
errs = R.lint(bad)
check("영어 혼입·번역투·링크 CTA 차단", all(any(k in e for e in errs) for k in ("영어", "번역투", "링크")))
bad = copy.deepcopy(ep)
bad["scenes"][0]["panels"][0]["prompt"] += ", a sign reading 3.9"
check("FLUX 프롬프트 글자·숫자 차단", any("FLUX" in e for e in R.lint(bad)))

check("문장 분리", R.sentences("가요. 왜요? 좋아!") == ["가요.", "왜요?", "좋아!"])
check("ASS 시각", R.ass_time(61.234) == "0:01:01.23")

voice = [[("a", Path("x"), 2.0)], [("b", Path("x"), 3.0), ("c", Path("x"), 2.0)]]
D, st = R.plan({"target_sec": [10, 12]}, voice)
total = sum(D) - R.XF * (len(D) - 1)
check(f"짧으면 목표 최소 길이까지 늘림 ({total:.2f}s)", 10 <= total <= 11)
check("둘째 씬 첫 문장 = 첫 씬 길이 - xfade + LEAD", abs(st[1][0] - (D[0] - R.XF + R.LEAD)) < 1e-3)

with tempfile.TemporaryDirectory() as td:
    wd = Path(td)
    ch = R.make_chart(ep["scenes"][2]["chart"], wd)
    check("차트 PNG", ch.exists() and ch.stat().st_size > 5000)
    bgp, fgp = R.compose(ep, ep["scenes"][2], {}, wd)
    from PIL import Image
    check("합성 레이어 1080x1920", Image.open(bgp).size == (1080, 1920) and Image.open(fgp).mode == "RGBA")
    sig = copy.deepcopy(ep["scenes"][4])
    sig.pop("prompt", None)
    R.compose(ep, {**sig, "id": "sig_noimg"}, {}, wd)
    check("시그니처 카드(이미지 없이도)", (wd / "comp" / "sig_noimg_flat.png").exists())
    bb = json.loads((R.EPISODES / "bollinger_rsi_01.json").read_text(encoding="utf-8"))
    sc = next(s for s in bb["scenes"] if s["type"] == "chart")
    R.compose(bb, sc, {}, wd)
    info = json.loads((wd / "comp" / "chart_bb_rsi.json").read_text(encoding="utf-8"))
    check(f"볼린저+RSI 차트: 가짜 신호 RSI>=36, 진짜 반등 RSI<30 {info}",
          info["fake_rsi"] >= 36 and info["real_rsi"] < 30 and info["fake_idx"] < info["real_idx"])
    bm = json.loads((R.EPISODES / "bollinger_macd_02.json").read_text(encoding="utf-8"))
    R.compose(bm, next(s for s in bm["scenes"] if s["type"] == "chart"), {}, wd)
    mi = json.loads((wd / "comp" / "chart_bb_macd.json").read_text(encoding="utf-8"))
    check(f"스퀴즈+MACD 차트: 스퀴즈 뒤 돌파, 돌파 직전 0선 아래 골든크로스, 곧 양전환 {mi}",
          mi["squeeze"][1] < mi["breakout_idx"] and mi["breakout_idx"] - 8 <= mi["golden_idx"] <= mi["breakout_idx"] + 1
          and mi["golden_macd"] < 0 and mi["golden_idx"] < mi["zero_cross_idx"] and mi["squeeze_width_ratio"] < 0.45)
    check("3탄 발음", R.say(bm, "다음 3탄은 MACD") == "다음 삼탄은 맥디")
    bv = json.loads((R.EPISODES / "bollinger_volume_03.json").read_text(encoding="utf-8"))
    R.compose(bv, next(s for s in bv["scenes"] if s["type"] == "chart"), {}, wd)
    vi = json.loads((wd / "comp" / "chart_bb_volume.json").read_text(encoding="utf-8"))
    check(f"볼린저+거래량 차트: 가짜 돌파(평균 이하) 뒤 중심선 아래로, 진짜 돌파 거래량 2.5배 {vi}",
          vi["fake_idx"] < vi["back_below_mid_idx"] < vi["real_idx"] and vi["fake_vol_ratio"] < 1
          and abs(vi["real_vol_ratio"] - 2.5) < 0.01 and 0.8 <= vi["fake_over_upper_pct"] <= 3)
    check("1·2탄 발음", R.say(bv, "1·2탄도 2배") == "일탄 이탄도 두 배")
    out = wd / "foot.png"
    R.compose(bb, {**bb["scenes"][-1], "id": "foot"}, {"foot": wd / "comp" / "sig_noimg_flat.png"}, wd)
    check("하단 안내(footer_note) 합성", (wd / "comp" / "foot_flat.png").exists())

    # Phase 37: 그려지는 차트 + 말풍선 팝인 + 효과음 계획 + 믹스
    check("차트 씬은 차트 레이어 분리(fg 에 안 굽힘)", (wd / "comp" / "chart_chart.json").exists())
    an = R.animate_chart({"kind": "bollinger_rsi", "seed": 7}, wd, "anim_t", fps=6)
    fr = sorted(Path(an["dir"]).glob("f_*.png"))
    import numpy as np
    alpha = [np.asarray(Image.open(f))[..., 3].astype(bool).sum() for f in (fr[2], fr[len(fr) // 2], fr[-1])]
    check(f"차트 애니메이션: 프레임 {len(fr)}장, 그릴수록 늘어남 {alpha}", len(fr) == an["frames"] and alpha[0] < alpha[1] < alpha[2])
    sg = an["signals"]
    check(f"신호 순서 X→O→추세, 효과음 alert_low·ding {an['events']}",
          sg["fake"] < sg["real"] < sg["trend"] <= R.ANIM["delay"] + R.ANIM["draw"]
          and [e["kind"] for e in an["events"]][:2] == ["alert_low", "ding"])
    R.compose(bb, bb["scenes"][0], {"hook": wd / "comp" / "sig_noimg_flat.png"}, wd)
    check("말풍선은 팝인 레이어로", (wd / "comp" / "hook_pop.png").exists())
    ev = R.sfx_plan(bb["scenes"], [6, 10, 10, 9, 10], [None, None, None, an, None], [True, True, True, False, True], 44)
    kinds = [e["kind"] for e in ev]
    check(f"효과음 계획: 전환 whoosh 4·신호 ding/alert {kinds}", kinds.count("whoosh") == 4 and "ding" in kinds and "alert_low" in kinds)
    check("효과음 간격 >= 0.3초", all(b["t"] - a["t"] >= R.SFX_MIN_GAP - 1e-6 for a, b in zip(ev, ev[1:])))
    from studio.pipeline import audio_kit as AK
    sr = AK.SR
    t = np.arange(int(8 * sr)) / sr          # 말소리 1.2~3.0초 · 3.8~5.6초 (BGM 페이드 구간 밖)
    voice = 0.5 * np.sin(2 * np.pi * 180 * t) * (((t > 1.2) & (t < 3.0)) | ((t > 3.8) & (t < 5.6)))
    nar = AK.write_wav(wd / "nar.wav", voice)
    mixp, ai = R.mix_audio(nar, 8.0, [{"t": 1.0, "kind": "ding", "gain_db": -12}], AK.bgm_path(), wd)
    mx = AK.read_wav(mixp)
    check(f"믹스: BGM 내레이션 대비 12~15%, 피크 -1 dBFS 이하 {ai}",
          12 <= ai["bgm_vs_voice_pct"] <= 15 and float(np.abs(mx).max()) <= 10 ** (-1 / 20) + 1e-3)

bb = json.loads((R.EPISODES / "bollinger_rsi_01.json").read_text(encoding="utf-8"))
check("용어 발음: 자막은 RSI, 음성은 한글", R.say(bb, "RSI와 MACD") == "알에스아이와 맥디")
bad = copy.deepcopy(bb)
bad["terms"] = {}
check("terms 없으면 대본 영어 차단", any("영어" in e for e in R.lint(bad)))

# Phase 38: 9:16 풀스크린 + 웹툰 2컷 분할 + 빠른 컷 + 세로 차트
fb = json.loads((R.EPISODES / "bollinger_rsi_01_fb.json").read_text(encoding="utf-8"))
check("기존 주문서는 classic 고정, 새 기본은 fullbleed",
      bb["layout"] == "classic" and R.layout({}) == "fullbleed" and R.layout(fb) == "fullbleed")
check(f"풀스크린 시험 주문서 컷 8개 {[len(R.cuts_of(fb, s)) for s in fb['scenes']]}",
      sum(len(R.cuts_of(fb, s)) for s in fb["scenes"]) == 8)
bad = copy.deepcopy(fb)
bad["layout"] = "classic"
check("classic 에서 cuts 차단", any("fullbleed" in e for e in R.lint(bad)))
bad = copy.deepcopy(fb)
bad["scenes"][1]["cuts"][0]["bubbles"] = [{"text": "가", "xy": [0.5, 0.5]}] * 2
check("한 컷 강조 2개 초과 차단", any("시선 분산" in e for e in R.lint(bad)))
bad = copy.deepcopy(fb)
bad["scenes"][1]["cuts"][1]["split"][0]["prompt"] += ", a sign"
check("분할 칸 프롬프트도 글자 차단", any("FLUX" in e for e in R.lint(bad)))
check("컷 시각: 문장 수와 같으면 문장 시작에", R.cut_times(10, 2, [0.2, 5.0]) == [0.0, 4.95])
check("컷 시각: 다르면 고르게, 너무 짧으면 고르게", R.cut_times(9, 3) == [0.0, 3.0, 6.0] and R.cut_times(10, 2, [0.2, 9.5]) == [0.0, 5.0])
sh = np.asarray(R.fb_shade())[..., 3]
check(f"그라데이션: 위·아래 진하고 가운데 투명 {sh[0, 0]},{sh[960, 0]},{sh[1919, 0]}",
      sh[0, 0] > 180 and sh[960, 0] == 0 and sh[1919, 0] > 190 and sh[1420, 0] > 60)
with tempfile.TemporaryDirectory() as td:
    wd = Path(td)
    dummy = wd / "d.png"
    Image.new("RGB", (768, 1344), (200, 150, 100)).save(dummy)
    imgs = {}
    for s in fb["scenes"]:
        for k, c in enumerate(R.cuts_of(fb, s)):
            for j in range(2):
                imgs[f"{s['id']}_c{k}_p{j}"] = dummy
            imgs[f"{s['id']}_c{k}_v"] = dummy
    for s in fb["scenes"]:
        R.compose(fb, s, imgs, wd)
    flat = np.asarray(Image.open(wd / "comp" / "band__c1_flat.png").convert("RGB"), float)
    check("풀스크린 컷 파일(band__c1) + 위아래 검은 띠 없음(그림이 1900px 까지)",
          (wd / "comp" / "band__c1_pop.png").exists() and flat[1900, 540].sum() > 60 and flat[700, 540].sum() > 300)
    cj = json.loads((wd / "comp" / "chart_chart.json").read_text(encoding="utf-8"))
    with Image.open(R.make_bb_chart(cj["spec"], wd)) as ch:
        size = ch.size
    check(f"세로 차트 y=260~1600 {cj['xy']} {size}", cj["xy"] == [0, 260] and size == (1080, 1340))
ev = R.sfx_plan(fb["scenes"][:2], [6, 10], [None, None], [[(0.0, True)], [(0.0, True), (4.0, False)]], 15.75)
check(f"씬 안 컷 전환 작은 whoosh {ev}", any(e["why"] == "cut" and e["gain_db"] == R.CUT_GAIN_DB for e in ev))

print("ALL PASS" if not fails else f"{fails} FAIL")
sys.exit(1 if fails else 0)
