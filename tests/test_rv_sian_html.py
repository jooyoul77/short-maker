"""rv_sian_html (#383): reverse-video 측정 JSON → 쇼츠 HTML 시안 변환 계약 테스트.

영상·이미지 없이도 HTML 이 나와야 하고(집 PC 밖에서도 테스트 가능), OCR 잡음은 걸러져야 한다.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import rv_sian_html as rv  # noqa: E402

MEASURES = {
    "source": {"source": "https://youtube.com/shorts/TEST0001", "id": "TEST0001",
               "title": "테스트 쇼츠", "channel": "테스트 채널", "view_count": 1234, "like_count": 7},
    "format": {"width": 1080, "height": 1920, "fps": 30.0, "duration": 12.0, "vcodec": "av1"},
    "shots": {"count": 3, "cuts": 2, "cuts_per_min": 10.0, "mean": 4.0, "median": 4.0,
              "p10": 1.0, "p90": 6.0, "min": 2.0, "max": 6.0, "over_4s_pct": 33.3,
              "first_cut_at": 6.0, "cuts_in_first_5s": 0},
    "shot_list": [
        {"n": 1, "start": 0.0, "end": 6.0, "dur": 6.0, "cut_in": "start", "camera": "locked",
         "face_pct": 12, "ground": "#101010", "text": ["text"]},
        {"n": 2, "start": 6.0, "end": 8.0, "dur": 2.0, "cut_in": "new", "camera": "locked",
         "face_pct": 0, "ground": "#FEFEFE", "text": ["caption"]},
        {"n": 3, "start": 8.0, "end": 12.0, "dur": 4.0, "cut_in": "new", "camera": "snap zoom",
         "face_pct": 90, "ground": "#000000", "text": []},
    ],
    "text_events": [
        {"start": 0.5, "end": 2.0, "text": "현관문 가림막 3만원", "caption": True, "kind": "caption"},
        {"start": 2.0, "end": 3.0, "text": "OE|三", "caption": False, "kind": "text"},           # 한자 오인식
        {"start": 2.0, "end": 3.0, "text": "support@example.com", "caption": False, "kind": "text"},
        {"start": 6.0, "end": 7.0, "text": "너무 작음", "caption": False, "kind": "text"},
    ],
    "sfx": {"count": 2, "per_min": 10.0, "events": [
        {"t": 0.5, "kind": "hit/pop"}, {"t": 6.1, "kind": "click/tick"}]},
    "listen": {"music": {"present_pct": 80.0, "genres": [{"label": "Pop music", "score": 0.4}]},
               "sfx": [{"t": 0.5, "measured_kind": "hit/pop", "call": "a punch impact", "sure": True,
                        "clap": [{"label": "a punch impact", "p": 0.9}]},
                       {"t": 6.1, "measured_kind": "click/tick", "call": "part of the music", "sure": True,
                        "clap": [{"label": "a bass note", "p": 0.5}]}]},
    "text": {"frames_with_text_pct": 50.0, "events": 4, "kinds": {"text": 3, "caption": 1},
             "captions": {"count": 1, "per_min": 5.0, "on_screen_pct": 10.0, "words_per_caption_median": 3.0,
                          "words_per_caption_max": 3, "hold_median_s": 1.5, "y_centre_pct": 44.0,
                          "text_height_pct_of_frame": 3.0, "letter_height_px_at_1080w": 32,
                          "colours": [{"hex": "#FFFFFF", "share": 1.0}]}},
    "colour": {"palette": [{"hex": "#FFFFFF", "share": 0.5, "role": "neutral"},
                           {"hex": "#000000", "share": 0.5, "role": "neutral"}],
               "luma_mean": 0.5, "saturation": 0.4, "warmth": 0.1, "dark_frames_pct": 50.0},
    "faces": {"on_screen_pct": 30.0},
    "camera": {"time_share_pct": {"locked": 80.0, "snap zoom": 20.0}},
    "loudness": {"lufs": -14.0, "lra": 2.0, "true_peak": -1.0},
    "audio": {"tempo": {"bpm": 120.0, "confidence": 0.5, "cuts_on_beat_pct": 50.0},
              "bed": {"coverage_pct": 70.0, "verdict": "music bed"}},
    "errors": ["many frames repeat the one before"],
}


def _workdir(tmp_path: Path, with_measures=True, with_listen=False) -> Path:
    wd = tmp_path / "rv_TEST0001"
    wd.mkdir()
    if with_measures:
        (wd / "measures.json").write_text(json.dumps(MEASURES, ensure_ascii=False), encoding="utf-8")
    if with_listen:
        (wd / "listen.json").write_text(json.dumps(MEASURES["listen"], ensure_ascii=False), encoding="utf-8")
    return wd


def test_build_html_without_media(tmp_path):
    doc = rv.build_html(MEASURES, _workdir(tmp_path))
    assert "테스트 쇼츠" in doc and "TEST0001" in doc
    # 샷 카드 3장 + 컷 표기
    assert doc.count('class="card"') == 3
    assert "샷 3개" in doc and "컷 2개" in doc
    # 기준 인용(STANDARDS §1·§4·§7)
    assert "§1" in doc and "§7" in doc
    # ack 다운로드 버튼
    assert "ack_sian_TEST0001.json" in doc
    # 외부 참조 없음
    assert "http://" not in doc.replace(MEASURES["source"]["source"], "")


def test_ocr_noise_filtered(tmp_path):
    doc = rv.build_html(MEASURES, _workdir(tmp_path))
    assert "현관문 가림막 3만원" in doc and "너무 작음" in doc
    assert "OE|三" not in doc          # 한자(한글 오인식) 제거
    assert "support@example.com" not in doc


def test_usable_text_rules():
    assert rv.usable_text("쓸만한 발견")
    assert not rv.usable_text("OE|三")
    assert not rv.usable_text("홈", kind="ui/small")
    assert not rv.usable_text("support@example.com")
    assert rv.usable_text("500 Howard Street")          # 라틴 2단어 이상 + 띄어쓰기 = 영문 표기
    assert rv.usable_text("Swosh swoosh whoosh air sound")


def test_advise_flags_pacing():
    rows = {r["item"]: r for r in rv.advise(MEASURES, rv.shots_of(MEASURES))}
    assert "컷 리듬(평균 컷)" in rows
    assert "자동 차단" in rows["컷 리듬(평균 컷)"]["act"]      # 평균 4.0초 > 1.8초
    assert "기준 밖" in rows["첫 컷(훅 길이)"]["act"]          # 첫 컷 6.0초 > 1.2초
    assert "쪼갠다" in rows["최장 정지"]["act"]                # 최장 6.0초 > 4.0초


def test_sure_sfx_excludes_music():
    assert len(rv.sure_sfx(MEASURES)) == 1                     # "part of the music" 제외


def test_main_missing_measures(tmp_path):
    wd = tmp_path / "rv_none"
    wd.mkdir()
    rc = rv.main(["--workdir", str(wd), "--out", str(tmp_path / "x.html")])
    assert rc == 1


def test_main_and_index(tmp_path):
    wd = _workdir(tmp_path)
    out = tmp_path / "batch" / "sian_TEST0001.html"
    assert rv.main(["--workdir", str(wd), "--out", str(out)]) == 0
    assert out.is_file() and out.stat().st_size > 2000
    idx = out.parent / "sian_index.html"
    assert rv.main(["--index", "--scan", str(out.parent), "--out", str(idx)]) == 0
    assert "테스트 쇼츠" in idx.read_text(encoding="utf-8")


def test_listen_json_fallback(tmp_path):
    wd = _workdir(tmp_path, with_listen=True)
    m = rv.load(wd)
    assert m["listen"]["music"]["present_pct"] == 80.0


def test_parse_transcript_real_format(tmp_path):
    """reverse-video transcript.txt 실측 형식: `[0:00.0] 말` 한 줄에 시작 시각 1개."""
    p = tmp_path / "transcript.txt"
    p.write_text("[0:00.0] 편집하느라 또 밤새고 있어?\n[0:02.9] 상위 1 %는 벌써\n[0:06.6] [#2] 컷 편집 알아서\n[0:09.6] 마지막 줄",
                 encoding="utf-8")
    segs = rv.parse_transcript(p)
    assert len(segs) == 4
    assert segs[0][0] == 0.0 and segs[0][1] == 2.9
    assert segs[2][2] == "컷 편집 알아서"          # [#N] 컷 표시 제거
    assert rv.speech_in_shot(segs, 0.0, 3.5) == "편집하느라 또 밤새고 있어? 상위 1 %는 벌써"
    assert rv.speech_in_shot(segs, 0.0, 3.5, starts_only=False) == "편집하느라 또 밤새고 있어? 상위 1 %는 벌써"
    seen = set()                                              # 카드 연속 중복 방지(같은 구간 재사용 금지)
    assert rv.speech_in_shot(segs, 0.0, 3.5, seen=seen) == "편집하느라 또 밤새고 있어? 상위 1 %는 벌써"
    assert rv.speech_in_shot(segs, 3.0, 6.5, seen=seen) == ""
    assert rv.parse_transcript(tmp_path / "none.txt") == []


def test_html_includes_speech(tmp_path):
    wd = _workdir(tmp_path)
    (wd / "transcript.txt").write_text("[0:00.5] 현관문 가림막 후기\n[0:07.0] 두번째 컷 대사", encoding="utf-8")
    assert rv.main(["--workdir", str(wd), "--out", str(tmp_path / "s.html")]) == 0
    doc = (tmp_path / "s.html").read_text(encoding="utf-8")
    assert "현관문 가림막 후기" in doc and 'class="say"' in doc
