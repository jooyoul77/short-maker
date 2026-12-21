"""4호기(#128) 9:16 유입 쇼츠 (35~40초) — 뉴스 리포트 훅. shorts_02 렌더러 재사용 + 속보 칩·하단 헤드라인 바.

  python -m stats_longform.shorts_auto_tax [--reuse] [--no-vtuber]
산출: work/stats_04_solo_tax/shorts/stats_short_04_solo_yearend_tax.mp4 (+ meta·srt) → rendered/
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

NAME = "stats_short_04_solo_yearend_tax"
s2.WORK = ROOT / "work" / "stats_04_solo_tax" / "shorts"
s2.LONG_BG = ROOT / "work" / "stats_04_solo_tax" / "bg"
s2.EP_MODE = "05"
s2.HOOK = ["12월 30일 전에", "솔로 연말정산"]
s2.SRC_BADGE = "출처 · 국세청 안내"
s2.TITLE = "12월 30일 전에 챙길 솔로 연말정산 | 부모님 공제 39만 원·연금 148만 원 (2026.12 기준)"
s2.BEATS = [
    ("12월 30일까지 안 챙기면 놓칠 수 있습니다.", ("연말정산", "12월 30일 전", "법정 마감 12월 31일")),
    ("첫째, 부모님 공제는 한 분당 150만 원입니다.", ("1순위 · 부모님", "150만 원", "만 60세 이상 · 소득 요건")),
    ("세금으로는 약 24만 원에서 39만 원입니다.", ("실제 절세 (1인)", "24만~39만 원", "세율 15~24% · 지방세 포함")),
    ("둘째, 연금 계좌는 IRP까지 합쳐 900만 원까지입니다.", ("2순위 · 연금", "900만 원", "연금저축 600만 + IRP 300만")),
    ("많게는 148만 5,000원이 줄어듭니다.", ("최대 절세", "148만 5,000원", "총급여 5,500만 원 이하")),
    ("셋째, 카드는 총급여의 25%를 넘어야 공제됩니다.", ("3순위 · 카드", "문턱 25%", "신용 15% · 체크·현금 30%")),
    ("세무 자문이 아닙니다.", ("안내", "세무 자문 아님", "2026년 12월 공개 자료")),
    ("자세한 계산은 풀영상에서 확인하세요.", ("출처", "소득세법 · 국세청", "기준 2026-12")),
]
NEWS_HEAD = "특집 리포트 | 12월 30일 전, 솔로 연말정산 3가지"

_orig_top = s2.top_layer


def top_layer(p: float) -> Image.Image:
    im = _orig_top(p)
    d = ImageDraw.Draw(im)
    a = int(255 * min(1, p * 2))
    f = font(34, "black")
    d.rounded_rectangle((60, 40, 60 + 150, 84), 10, fill=(196, 28, 44, a))
    d.text((135, 62), "특집", font=f, fill=(255, 255, 255, a), anchor="mm")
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
    if not s2.check_short_facts("stats_longform_04_solo_yearend_tax"):
        return 4
    lr.EPISODE = "05"
    W = s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    v = s2.make_voice(a.reuse)
    lr.log(f"음성 {v['total']:.1f}초")
    sil = W / "silent.mp4"
    s2.render(v, s2.vbg(s2.LONG_BG / "office_a.png"), sil)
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
        "12월 안에 챙길 솔로 직장인 연말정산, 숫자 3가지.",
        "· 부모님 인적공제 1인 150만 원 → 실제 세금 약 24만~39만 원(15~24% 구간)",
        "· 연금저축·IRP 합산 900만 원 → 최대 148만 5,000원(총급여 5,500만 원 이하)",
        "· 카드는 총급여 25% 초과분부터(신용 15%·체크/현금 30%)",
        "법정 마감은 12월 31일, 금융사 마감을 고려해 30일까지를 권합니다.", "",
        "※ 세무 자문이 아닌 공개 자료 정리입니다. 홈택스·회사에서 확인하세요.",
        "기준 시점: 2026-12", "", "[고정댓글]",
        "출처: 소득세법 제50조·제55조·제59조의3, 국세청 연말정산 안내. 세무 자문이 아닙니다.", "",
        "[해시태그]", "#연말정산 #부모님인적공제 #연금저축 #숫자로읽는세상 #shorts", ""]), encoding="utf-8")
    rep = lr.publish([final, meta, srt, _sc.txt_path(final), _sc.json_path(final), final.with_suffix(".voice.json")], upload=False)
    lr.log(f"완료 {final} {v['total']:.1f}초 {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
