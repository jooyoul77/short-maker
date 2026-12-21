"""3호기 9:16 유입 쇼츠 (35초) — 비트코인 반토막 · 코스피 -5% · 엔화 816원. shorts_02 의 렌더러를 재사용한다.

  python -m stats_longform.shorts_03 [--reuse] [--no-vtuber]
산출: rendered/stats_short_02_crash_1206.mp4 (+ meta·srt, 드라이브 shorts-queue/rendered/)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from stats_longform import shorts_02 as s2  # noqa: E402
from stats_longform import longform_render as lr  # noqa: E402

s2.WORK = ROOT / "work" / "stats_03" / "shorts"
s2.LONG_BG = ROOT / "work" / "stats_03" / "bg"
s2.HOOK = ["비트코인 반토막", "코스피 -5%"]
s2.BEATS = [
    ("한 달 만에 비트코인이 8만 달러에서 4만 달러대로 내려왔어요.", ("비트코인", "8만 → 4만", "11/5 → 12/5 (미 동부)")),
    ("코스피는 하루에 5% 넘게 빠졌고요.", ("코스피 12/4", "-5.01%", "5,241.55 마감")),
    ("엔화는 100엔에 816원대, 19년 만의 가격이에요.", ("100엔당", "816.69원", "2007년 12월 이후 최저")),
    ("이유는 하나가 아니에요.", ("원인", "세 가지", "하나로 단정하지 않아요")),
    ("양자컴퓨터 공포가 비트코인을 흔들었다고 해요.", ("원인 1", "양자컴퓨터 공포", "당장 해킹은 아니에요")),
    ("에이아이 수익성 의문에 외국인이 9,578억 원을 팔았고요.", ("원인 2", "9,578억 원", "외국인 순매도 (12/4)")),
    ("금리와 연준 회의를 앞둔 경계감도 있어요.", ("원인 3", "기준금리 3.25%", "연준 회의 12/8~9 · 결과 미정")),
    ("겁먹기보다 내 현금흐름과 분산부터 점검해 보세요.", ("점검", "현금흐름 · 분산", "투자 권유 아닌 정보 제공")),
    ("자세한 건 풀영상에서 풀어 드릴게요.", ("출처", "기준 2026-12-06", "거래소·외환시장 보도 종합")),
]
s2.SRC_BADGE = "출처 · 거래소·외환시장"
s2.TITLE = "비트코인 반토막·코스피 -5%·엔화 816원, 지난 주말 무슨 일? (2026.12.06 기준)"


NL = chr(10)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--no-vtuber", action="store_true")
    a = ap.parse_args(argv)
    if not s2.check_short_facts("stats_longform_02_crash_1206"):
        return 4
    s2.EP_MODE = "03"
    lr.EPISODE = "03"
    W = s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    v = s2.make_voice(a.reuse)
    lr.log(f"음성 {v['total']:.1f}초")
    sil = W / "silent.mp4"
    s2.render(v, s2.vbg(s2.LONG_BG / "hook_l.png"), sil)
    mixed = W / "audio.m4a"
    lr.ff(["-i", str(v["narration"]), "-stream_loop", "-1", "-i", str(lr.BGM), "-filter_complex",
           f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.09,afade=t=in:d=1,afade=t=out:st={v['total'] - 2:.2f}:d=2,atrim=0:{v['total']:.2f}[b];"
           f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "[a]", "-t", f"{v['total']:.2f}", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    final = W / "stats_short_02_crash_1206.mp4"
    lr.ff(["-i", str(sil), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", "-shortest", str(final)])
    if not a.no_vtuber:
        from vtuber_overlay import overlay_in_place
        lr.log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "shorts", pip=True)))
    srt = W / "stats_short_02_crash_1206.srt"
    s2.srt(s2.chunk_subs(v["cues"]), srt)
    meta = W / "stats_short_02_crash_1206_meta.txt"
    meta.write_text(NL.join([
        "[제목]", s2.TITLE, "", "[설명]",
        "한 달 만에 비트코인 8만→4만 810달러, 코스피 하루 -5.01%, 100엔당 816.69원(19년 만). 지난 주말 무슨 일?",
        "· 비트코인: 11/5 8만 달러 → 12/5(미 동부) 4만 810달러, 12/6 오후 4시 코인베이스 4만 3,575달러",
        "· 코스피 5,241.55(-5.01%)·코스닥 711.39(-5.92%), 외국인 유가증권시장 9,578억 원 순매도 (12/4)",
        "· 원/달러 종가 1,322.7원(2년 2개월 만에 최저), 원/엔 한때 100엔당 816.69원(2007년 12월 이후 최저)",
        "· 한국은행 기준금리 3.25%, 미 연준 FOMC 12/8~9 예정(결과 미확정)", "",
        "풀영상은 관련 동영상에서 보세요.", "",
        "※ 투자 권유가 아닌 정보 제공이며 책임은 본인에게 있습니다. 원인은 시장 해석이며 하나로 단정할 수 없습니다.",
        "기준 시점: 2026-12-04~06", "", "[고정댓글]",
        "기준 시점 2026-12-04~06, 거래소·외환시장 보도 종합. 투자 권유가 아닌 정보 제공이며 책임은 본인에게 있습니다.", "",
        "[해시태그]", "#비트코인 #코스피 #엔화 #숫자로읽는세상 #shorts", ""]), encoding="utf-8")
    s2.write_voice_meta(final, v)
    rep = lr.publish([final, meta, srt, final.with_suffix(".voice.json")], upload=True)
    lr.log(f"완료 {final} {v['total']:.1f}초 {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
