"""3호기(#108) 9:16 유입 쇼츠 (35초) — 뉴스 속보 훅. shorts_02 렌더러 재사용 + 속보 칩·하단 헤드라인 바.

  python -m stats_longform.shorts_auto_ev [--reuse] [--no-vtuber]
산출: work/stats_03_auto_ev/shorts/stats_short_03_auto_ev.mp4 (+ meta·srt) → rendered/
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

NAME = "stats_short_03_auto_ev"
s2.WORK = ROOT / "work" / "stats_03_auto_ev" / "shorts"
s2.LONG_BG = ROOT / "work" / "stats_03_auto_ev" / "bg"
s2.EP_MODE = "04"
s2.HOOK = ["[속보] 독일 100년 공장 폐쇄", "아반떼 풀옵션 4,234만 원"]
s2.SRC_BADGE = "출처 · 가디언·KAMA"
s2.TITLE = "[속보] 독일 100년 공장 폐쇄, 아반떼 풀옵션 4,234만 원의 비밀 | 원가 4.5배 (2026.12 기준)"
s2.BEATS = [
    ("속보입니다. 독일 100년 공장이 문을 닫습니다.", ("속보", "쾰른 공장 2028년 종료", "포드 · 가디언 12/6")),
    ("원가 때문입니다. 독일은 한 대에 4,850유로, 중국은 1,078유로.", ("제조원가 (폭스바겐 문건)", "4.5배", "엠덴 4,850유로 vs 톈진 1,078유로")),
    ("같은 시기 한국에서는 아반떼 시작가가 336만 원 올랐습니다.", ("아반떼 시작가", "+336만 원", "2,062만 → 2,398만 원")),
    ("하이브리드 풀옵션은 4,234만 원, 판매는 전월보다 21.6% 줄었습니다.", ("풀옵션 · 국내 판매", "4,234만 원", "전월 대비 -21.6%")),
    ("안방에서는 국산 전기차 비중이 50% 아래로 내려갔습니다.", ("KAMA 1~9월", "국산 50% 미만", "테슬라 국내 등록 +104.4%")),
    ("현대차는 22.3% 더 팔았지만 이익률은 5.6%로 내려갔습니다.", ("현대차 상반기", "이익률 5.6%", "7.8% → 5.6% · 판매 +22.3%")),
    ("투자·구매 권유가 아닙니다.", ("안내", "투자·구매 권유 아님", "2026년 12월 공식 보도·통계 기반")),
    ("자세한 내용은 풀영상에서 확인하세요.", ("출처", "SNE리서치 · KAMA · 가디언", "기준 2026-12")),
]
NEWS_HEAD = "특집 리포트 | 한국차 성장의 역설 vs 원가 격차 4.5배"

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
    if not s2.check_short_facts("stats_longform_03_auto_ev"):
        return 4
    lr.EPISODE = "04"
    W = s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    v = s2.make_voice(a.reuse)
    lr.log(f"음성 {v['total']:.1f}초")
    sil = W / "silent.mp4"
    s2.render(v, s2.vbg(s2.LONG_BG / "factory_a.png"), sil)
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
    meta = W / f"{NAME}_meta.txt"
    meta.write_text(NL.join([
        "[제목]", s2.TITLE, "", "[설명]",
        "독일 100년 공장 폐쇄와 아반떼 가격 인상, 숫자로 보는 자동차 원가 전쟁.",
        "· 포드 쾰른 공장 2028년 생산 종료(가디언 12/6), 폭스바겐 내부 문건: 독일 엠덴 4,850유로 vs 중국 톈진 1,078유로(4.5배)",
        "· 아반떼 시작가 2,062만 → 2,398만 원(+336만 원), 하이브리드 풀옵션 4,234만 원 돌파, 국내 판매 전월 대비 -21.6%",
        "· KAMA 1~9월 국산 전기차 비중 50% 미만, 현대차그룹 상반기 영업이익률 5.6%(현대차)", "",
        "풀영상은 관련 동영상에서 보세요.", "",
        "※ 투자·구매 권유가 아닌 2026년 12월 공식 보도·통계 기반 정보 정리입니다.",
        "기준 시점: 2026-12", "", "[고정댓글]",
        "출처: SNE리서치(12/3), 한국자동차산업협회(KAMA), 가디언(12/6), 폭스바겐 내부 문건 보도, 올리버 와이만. 투자·구매 권유가 아닙니다.", "",
        "[해시태그]", "#아반떼 #전기차 #원가 #숫자로읽는세상 #shorts", ""]), encoding="utf-8")
    rep = lr.publish([final, meta, srt, _sc.txt_path(final), _sc.json_path(final), final.with_suffix(".voice.json")], upload=False)
    lr.log(f"완료 {final} {v['total']:.1f}초 {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
