"""5호기(#159) 9:16 유입 쇼츠 (55~65초) — 뉴스 리포트 훅. shorts_02 렌더러 재사용 + 속보 칩·하단 헤드라인 바.

  python -m stats_longform.shorts_auto_fomc [--reuse] [--no-vtuber]
산출: work/stats_05_fomc/shorts/stats_short_05_fomc.mp4 (+ srt·대본) → rendered/. 메타는 finalize_auto_fomc 가 롱폼 URL 을 넣어 쓴다
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from stats_longform import shorts_02 as s2  # noqa: E402
from stats_longform import longform_render as lr  # noqa: E402
from stats_longform.common import PAL, font  # noqa: E402

NAME = "stats_short_05_fomc"
s2.WORK = ROOT / "work" / "stats_05_fomc" / "shorts"
s2.LONG_BG = ROOT / "work" / "stats_05_fomc" / "bg"
s2.EP_MODE = "06"
s2.HOOK = ["금리 또 인상", "2027년 4.6%"]
s2.SRC_BADGE = "출처 · 연준 SEP·FOMC"
s2.TITLE = "FOMC 결과 요약 | 금리 4.00~4.25%·2027년 4.6% 점도표 (2026.12.10)"
s2.BEATS = [
    ("새벽 네 시, 미국이 금리를 또 올렸습니다.", ("속보", "금리 인상", "12월 FOMC · 2026.12.10")),
    ("기준금리는 연 4.00에서 4.25퍼센트, 0.25퍼센트포인트 인상입니다.", ("결정", "4.00~4.25%", "0.25%p 인상 · 만장일치")),
    ("표결은 열두 명 전원 찬성이었습니다.", ("표결", "12 대 0", "올해 두 번째 인상")),
    ("한미 금리차는 상단 기준 1.00퍼센트포인트로 벌어졌습니다.", ("한미 금리차", "1.00%p", "한국 3.25% · 미국 상단 4.25%")),
    ("진짜 변수는 내년 금리 경로였습니다.", ("핵심", "2027년 점도표", "9월 4.1% → 12월 4.6%")),
    ("2027년 말 전망 중간값은 4.6퍼센트로, 0.5퍼센트포인트 올랐습니다.", ("2027년 전망", "4.6%", "0.25%p씩 두 차례 더")),
    ("위원 열여덟 명 중 열일곱 명이 내년 인상을 봤습니다.", ("점도표", "17 / 18명", "9명 두 차례 · 8명 세 차례")),
    ("세 차례 인상까지는 한 명 차이였습니다.", ("매파적", "한 명 차이", "2028년 말 4.1%")),
    ("미국 증시는 장중 1.5퍼센트까지 밀렸다가 보합으로 마감했습니다.", ("시장 반응", "장중 -1.5% → 보합", "S&P +0.01% · 나스닥 +0.16%")),
    ("10년물 국채금리는 4.939퍼센트로 내렸습니다.", ("국채", "4.939%", "-6.88bp")),
    ("오늘 밤 10시 30분, 미국 11월 물가가 나옵니다.", ("다음 일정", "오늘 22:30", "미 11월 CPI")),
    ("물가가 강하면 인상 전망에 힘이 실리고, 둔화되면 해석이 달라집니다.", ("관전 포인트", "근원 물가 방향", "발표 전 확인")),
    ("차트 대응은 첫 음봉이 아니라, 확인한 뒤에 나눠서 합니다.", ("대응", "확인 후 분할", "RSI·볼린저밴드 하단 재진입")),
    ("자세한 숫자는 풀영상에서 정리했습니다.", ("풀영상", "숫자로 읽는 세상", "관련 동영상에서 확인")),
]
NEWS_HEAD = "속보 | 12월 FOMC, 숫자로 정리"

_orig_top = s2.top_layer


def top_layer(p: float) -> Image.Image:
    im = _orig_top(p)
    d = ImageDraw.Draw(im)
    a = int(255 * min(1, p * 2))
    f = font(34, "black")
    d.rounded_rectangle((60, 40, 60 + 150, 84), 10, fill=(196, 28, 44, a))
    d.text((135, 62), "속보", font=f, fill=(255, 255, 255, a), anchor="mm")
    y0 = 1822                                               # 하단 뉴스 헤드라인 바
    d.rectangle((0, y0, 1080, y0 + 90), fill=(7, 14, 36, 238))
    d.rectangle((0, y0, 1080, y0 + 5), fill=(*PAL["gold"], 255))
    d.rectangle((0, y0 + 5, 12, y0 + 90), fill=(196, 28, 44, 255))
    d.text((40, y0 + 47), NEWS_HEAD, font=s2.fit(NEWS_HEAD, 36, "bold", 1000), fill=(255, 255, 255, 255), anchor="lm")
    return im


s2.top_layer = top_layer
NL = chr(10)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--no-vtuber", action="store_true")
    a = ap.parse_args(argv)
    if not s2.check_short_facts("stats_longform_05_fomc"):
        return 4
    lr.EPISODE = "06"
    W = s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    v = s2.make_voice(a.reuse)
    lr.log(f"음성 {v['total']:.1f}초")
    sil = W / "silent.mp4"
    s2.render(v, s2.vbg(s2.LONG_BG / "fed.png"), sil)
    mixed = W / "audio.m4a"
    lr.ff(["-i", str(v["narration"]), "-stream_loop", "-1", "-i", str(lr.BGM), "-filter_complex",
           f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.09,afade=t=in:d=1,afade=t=out:st={v['total'] - 2:.2f}:d=2,atrim=0:{v['total']:.2f}[b];"
           f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "[a]", "-t", f"{v['total']:.2f}", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    final = W / f"{NAME}.mp4"
    lr.ff(["-i", str(sil), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", "-shortest", str(final)])
    if not a.no_vtuber:
        from vtuber_overlay import overlay_in_place
        lr.log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "shorts", pip=True)))
    srt = W / f"{NAME}.srt"
    s2.srt(s2.chunk_subs(v["cues"]), srt)
    from studio.pipeline import script_sidecar as _sc        # #123: 이 mp4 가 실제로 읽은 대본을 옆에 남긴다
    _sc.write(final, " ".join(lr._speak(t) for t, _ in s2.BEATS), kind="shorts", name=NAME)
    s2.write_voice_meta(final, v)
    rep = lr.publish([final, srt, _sc.txt_path(final), _sc.json_path(final), final.with_suffix(".voice.json")], upload=False)
    lr.log(f"완료 {final} {v['total']:.1f}초 {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
