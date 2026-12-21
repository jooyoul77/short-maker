"""FOMC 사전 1분 이슈 쇼츠(#137) — 9:16·약 60초. shorts_02 렌더러(카드·자막·앵커 PIP·BGM)를 그대로 쓴다.

  python -m stats_longform.shorts_issue_fomc_pre [--reuse] [--no-vtuber]
산출: work/stats_issue_fomc_pre/shorts/stats_short_issue_fomc_pre.mp4 (+.srt·_meta.txt·.script.txt)
      → rendered/ 와 G:/내 드라이브/shorts-queue/rendered/
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from stats_longform import longform_render as lr  # noqa: E402
from stats_longform import shorts_02 as s2  # noqa: E402
from stats_longform.common import PAL, font  # noqa: E402

NAME = "stats_short_issue_fomc_pre"
EPISODE = "stats_issue_fomc_pre"
NL = chr(10)

s2.WORK = ROOT / "work" / "stats_issue_fomc_pre" / "shorts"
s2.LONG_BG = ROOT / "work" / "stats_issue_fomc_pre" / "bg"
s2.EP_MODE = "02"            # 2호기 발음 치환(FOMC→에프오엠씨, 25bp→이십오 비피)만 빌려 쓴다
s2.HOOK = ["오늘 밤 새벽 4시", "미국 금리 결정"]
s2.SRC_BADGE = "출처 · CME·연준"
s2.CTA = "결과 정리는 구독해서 받아보세요"
s2.TITLE = ("오늘 밤 새벽 4시 FOMC, 95% 반영된 25bp보다 무서운 건 "
            "2027년 점도표 (2026.12.09 기준)")
s2.BEATS = [
    ("오늘 밤 새벽 네 시, 미국 기준금리가 결정됩니다.", ("발표 시각", "새벽 4:00", "한국 시간 12월 10일(목) · 결정과 점도표")),
    ("시장은 이미 답을 정해 두고 기다리고 있습니다.", ("시장 예상", "이미 정해진 답", "CME 페드워치 · 12월 9일 오전")),
    ("한 번에 0.25퍼센트포인트 인상, 확률이 95퍼센트를 넘습니다.", ("금리 인상", "95%", "25bp 인상 · 4.00~4.25%")),
    ("지금 금리 상단은 4.00퍼센트, 결과가 나오면 4.25퍼센트가 됩니다.",("금리 경로", "4.25%", "현재 3.75~4.00% → 인상 후 4.00~4.25%")),
    ("그런데 이미 반영된 숫자는 시장을 흔들지 못합니다.", ("핵심", "이미 반영된 숫자", "금리 인상 자체는 재료가 아님")),
    ("진짜 변수는 2027년 점도표입니다.", ("변수 1", "2027년 점도표", "위원들이 보는 내년 이후 금리 경로")),
    ("9월 점도표는 2027년 말 4.1퍼센트였습니다. 이번에 이 숫자가 올라가면 긴축이 길어집니다.", ("9월 점도표", "2027년 말 4.1%", "12월에 이 숫자가 바뀌는지")),
    ("워시 의장은 이번에도 점도표에 참여하지 않을 전망이고, 새벽 네 시 삼십 분에 직접 말합니다.", ("기자회견", "새벽 4:30", "케빈 워시 의장 · 점도표 불참 전망")),
    ("두 번째 변수는 빅스텝입니다. 확률은 5퍼센트 정도로 낮습니다.", ("변수 2", "50bp 쇼크", "확률 5% 안팎 · 나오면 크게 흔들림")),
    ("물가가 아직 3.3퍼센트, 목표 2퍼센트를 웃도는 것도 이유입니다.", ("배경", "근원 PCE 3.3%", "연준 목표 2% · 10월 기준")),
    ("차트는 이렇게 보면 됩니다.",("차트 대응", "사지 말고 기다리기", "첫 음봉 반등은 신호가 아님")),
    ("급락해도 첫 음봉에 바로 사지 마세요.", ("1단계", "첫 음봉 금지", "떨어지는 칼날 잡지 않기")),
    ("RSI가 과매도 구간까지 내려오고, 볼린저밴드 하단에 다시 들어온 뒤에 나눠서 대응합니다.", ("2단계", "RSI 30 이하", "볼린저밴드 하단 재진입 후 분할")),
    ("투자 권유가 아닙니다. 결과는 내일 아침에 숫자로 정리합니다.", ("안내", "투자 권유 아님", "결정은 본인 · 결과는 내일 정리")),
]
NEWS_HEAD = "FOMC 사전 점검 | 25bp는 이미 반영, 변수는 2027년 점도표"

_orig_top = s2.top_layer


def top_layer(p: float) -> Image.Image:
    im = _orig_top(p)
    d = ImageDraw.Draw(im)
    a = int(255 * min(1, p * 2))
    d.rounded_rectangle((60, 40, 180, 84), 10, fill=(196, 28, 44, a))
    d.text((120, 62), "사전", font=font(34, "black"), fill=(255, 255, 255, a), anchor="mm")
    y0 = 1822                                               # 하단 뉴스 헤드라인 바
    d.rectangle((0, y0, 1080, y0 + 90), fill=(7, 14, 36, 238))
    d.rectangle((0, y0, 1080, y0 + 5), fill=(*PAL["gold"], 255))
    d.rectangle((0, y0 + 5, 12, y0 + 90), fill=(196, 28, 44, 255))
    d.text((40, y0 + 47), NEWS_HEAD, font=s2.fit(NEWS_HEAD, 36, "bold", 1000), fill=(255, 255, 255, 255), anchor="lm")
    return im


s2.top_layer = top_layer


def ensure_bg() -> Path:
    """배경 1장. 2호기 배경이 있으면 복사하고, 없으면 남색 그라데이션을 직접 그린다(외부 파일 의존 없음)."""
    s2.LONG_BG.mkdir(parents=True, exist_ok=True)
    dst = s2.LONG_BG / "ch1_a.png"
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--no-vtuber", action="store_true")
    a = ap.parse_args(argv)
    if not s2.check_short_facts(EPISODE):
        return 4
    W = s2.WORK
    W.mkdir(parents=True, exist_ok=True)
    v = s2.make_voice(a.reuse)                  # 문장을 고쳤으면 --reuse 금지
    lr.log(f"음성 {v['total']:.1f}초")
    sil = W / "silent.mp4"
    s2.render(v, s2.vbg(ensure_bg()), sil)
    mixed = W / "audio.m4a"
    lr.ff(["-i", str(v["narration"]), "-stream_loop", "-1", "-i", str(lr.BGM), "-filter_complex",
           f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.09,afade=t=in:d=1,afade=t=out:st={v['total'] - 2:.2f}:d=2,atrim=0:{v['total']:.2f}[b];"
           f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]",
           "-map", "[a]", "-t", f"{v['total']:.2f}", "-c:a", "aac", "-b:a", "192k", str(mixed)])
    final = W / f"{NAME}.mp4"
    lr.ff(["-i", str(sil), "-i", str(mixed), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
           "-movflags", "+faststart", "-shortest", str(final)])
    if not a.no_vtuber:
        from vtuber_overlay import overlay_in_place
        lr.log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "shorts", pip=True)))
    srt = W / f"{NAME}.srt"
    s2.srt(s2.chunk_subs(v["cues"]), srt)
    from studio.pipeline import script_sidecar as _sc        # 실제 발화 대본을 mp4 옆에 남긴다
    _sc.write(final, " ".join(lr._speak(t) for t, _ in s2.BEATS), kind="shorts", name=NAME)
    s2.write_voice_meta(final, v)
    meta = W / f"{NAME}_meta.txt"
    meta.write_text(NL.join([
        "[제목]", s2.TITLE, "", "[설명]",
        "한국 시간 12월 10일(목) 새벽 4시, 미국 연준이 기준금리와 새 점도표를 함께 발표합니다.",
        "· 시장 예상: 25bp 인상(4.00~4.25%) 확률 95%대, 50bp 인상 5% 안팎 (CME 페드워치, 12월 9일 07:30 기준)",
        "· 핵심: 금리 인상 자체는 이미 반영. 진짜 변수는 2027년 점도표(9월 중간값 4.1%)와 50bp 쇼크",
        "· 차트 대응: 급락 첫 음봉에 바로 사지 말고, RSI 30 이하 + 볼린저밴드 하단 재진입을 확인한 뒤 분할",
        "", "※ 투자 권유가 아닌 정보 제공입니다. 투자 판단과 책임은 본인에게 있습니다.",
        "출처: CME 페드워치(연합뉴스·매일경제 2026-12-09 보도), 연준 FOMC 캘린더·9월 점도표, 미국 경제분석국(BEA) 근원 PCE 10월",
        "기준: 2026-12-09", "", "[고정댓글]",
        "출처·기준일: CME 페드워치 2026-12-09 07:30 KST, 연준 FOMC 캘린더·9월 점도표(2026-09-16), 근원 PCE 10월 3.3%. 투자 권유가 아니며 판단과 책임은 본인에게 있습니다.",
        "", "[해시태그]",
        "#FOMC #기준금리 #점도표 #금리인상 #차트대응 #숫자로읽는세상 #shorts", ""]), encoding="utf-8")
    rep = lr.publish([final, meta, srt, _sc.txt_path(final), _sc.json_path(final), final.with_suffix(".voice.json")], upload=True)
    lr.log(f"완료 {final} {v['total']:.1f}초 {rep}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
