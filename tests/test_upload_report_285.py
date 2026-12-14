# -*- coding: utf-8 -*-
"""#285 업로드 리포트에 영상·상품 식별자와 고정댓글 실패 원인 기록 (브라우저 0회)."""
import json

import pytest

import youtube_uploader as yu


def _setup(monkeypatch, tmp_path):
    monkeypatch.setattr(yu, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(yu, "parse_meta", lambda _: {"title": "t", "description": "d", "pinned_comment": "c"})
    monkeypatch.setattr(yu, "validate_meta", lambda m: [])
    monkeypatch.setattr(yu, "probe_size", lambda v: (1080, 1920))
    seen = {}
    monkeypatch.setattr(yu, "launch", lambda *a, **k: (_ for _ in ()).throw(yu.UploadError("stop-before-browser")))
    monkeypatch.setattr(yu, "write_report", lambda ep, rep, **kw: seen.update(rep=rep, ep=ep))
    return seen


def _args(*extra):
    return yu.build_parser().parse_args(["--channel", "오늘의 리빙픽", "--no-drive", "--dry-run", *extra])


def _files(tmp_path):
    video = tmp_path / "ep285_final.mp4"
    video.write_bytes(b"x" * 123)
    meta = tmp_path / "m.txt"
    meta.write_text("t", encoding="utf-8")
    return video, meta


def test_report_has_video_and_product(monkeypatch, tmp_path):
    seen = _setup(monkeypatch, tmp_path)
    video, meta = _files(tmp_path)
    order = tmp_path / "o.json"
    order.write_text(json.dumps({"littly_no": "[42번]", "product_name": "가짜 상품 청소기", "name": "ep285_final_job"},
                                ensure_ascii=False), encoding="utf-8")
    yu.run(_args("--video", str(video), "--meta", str(meta), "--order", str(order)))
    rep = seen["rep"]
    print(json.dumps({"video": rep["video"], "product": rep["product"]}, ensure_ascii=False))
    assert rep["video"]["name"] == "ep285_final.mp4" and rep["video"]["bytes"] == 123 and rep["video"]["mtime"]
    assert rep["product"]["number"] == "42" and rep["product"]["name"] == "가짜 상품 청소기"
    assert rep["product"]["order"] == "o.json"


def test_no_order_no_product(monkeypatch, tmp_path):
    seen = _setup(monkeypatch, tmp_path)
    video, meta = _files(tmp_path)
    rc = yu.run(_args("--video", str(video), "--meta", str(meta)))
    assert rc == yu.EXIT_FAIL and "product" not in seen["rep"] and seen["rep"]["video"]["name"] == video.name


def test_broken_order_is_silent(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert yu.product_identity(str(bad), None, "ep") == {}
    assert yu.product_identity(str(tmp_path / "none.json"), None, "ep") == {}


def test_pin_outcome_has_cause():
    res = {"pinned": False, "pin_clicked": False, "posted": True, "errors": ["고정 표시가 확인되지 않음", "고정 메뉴"]}
    status, err = yu.pin_outcome(res)
    assert status == "published_pin_failed" and "원인:" in err and "고정 표시가 확인되지 않음" in err
    assert yu.pin_outcome({"pinned": True, "pin_clicked": True, "posted": True})[1] is None
    assert "원인:" in yu.pin_outcome({"pinned": False, "pin_clicked": True, "posted": True})[1]
    assert "원인:" in yu.pin_outcome({"pinned": False, "pin_clicked": False, "posted": False})[1]


def test_pin_fail_record():
    res = {"check": "none", "attempts": 2, "errors": ["고정 표시가 확인되지 않음", "b", "c", "d"]}
    rec = yu.pin_fail_record(res, "x.png")
    print(json.dumps(rec, ensure_ascii=False))
    assert rec["reason"].startswith("고정 표시가 확인되지 않음") and rec["shot"] == "x.png"
    assert rec["check"] == "none" and rec["attempts"] == 2 and "d" not in rec["reason"]
    assert len(yu.pin_fail_record({"errors": ["가" * 500]}, None)["reason"]) == 200


def test_video_identity(tmp_path):
    f = tmp_path / "a.mp4"
    f.write_bytes(b"abc")
    got = yu.video_identity(f)
    assert got["name"] == "a.mp4" and got["bytes"] == 3 and got["mtime"] and got["path"]
    assert yu.video_identity(tmp_path / "missing.mp4") == {"name": "missing.mp4"}


def test_note_alert_ignores_dry_run_295(tmp_path, monkeypatch):
    from studio.queue import model
    monkeypatch.setattr(model, "ROOT", tmp_path)
    yu.note_alert({"status": "qc_failed"}, "ep", _args())          # _args 는 --dry-run
    assert not (tmp_path / "queue" / "alerts" / "latest.json").exists()


def test_note_alert_records_qc_failed_295(tmp_path, monkeypatch):
    import argparse
    from studio.queue import model
    monkeypatch.setattr(model, "ROOT", tmp_path)
    monkeypatch.setattr(yu, "REPORT_DIR", tmp_path / "rendered")
    yu.note_alert({"status": "qc_failed", "error": "STT 컷 5개"}, "ep", argparse.Namespace(dry_run=False))
    d = json.loads((tmp_path / "queue/alerts/latest.json").read_text(encoding="utf-8"))
    assert d["kind"] == "qc_failed" and d["subject"] == "ep" and d["source"] == "uploader"
