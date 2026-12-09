"""#138 Gemini 교차 분석 — 네트워크·키 없이."""
import importlib.util
import io
import json
import os
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("collect_brief", ROOT / "scripts" / "collect_raw_and_brief.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

# 전부 가짜 값
FAKE_KEY = "AIza" + "x" * 30
EMAIL, PHONE, HOST = "someone@example.com", "010-1234-5678", "DESKTOP-FAKE01"


def sample() -> dict:
    return {
        "date": "2030-01-01", "collected_at": "2030-01-01T09:00:00", "model": "qwen3:14b",
        "host": HOST, "repo": {"branch": "main", "head": "abc"}, "notes": ["비밀 메모"],
        "rtk": {"ok": False, "error": f"C:\\Users\\Fake Name\\bin 실패 {EMAIL}", "raw": "x"},
        "renders": {"roots": ["G:\\내 드라이브\\q"], "days_scanned": 7, "duplicate_copies_skipped": 0,
                    "count_today": 1, "count_7d": 2,
                    "recent": [{"name": "C:\\v\\2030-01-01_test.mp4", "root": "D:\\r", "mtime": "2030-01-01 08:00:00",
                                "size_mb": 3.5}]},
        "queue": {"path": "G:\\내 드라이브\\q", "found": True, "tasks_ok_on_day": 1, "tasks_failed_on_day": 0,
                  "failed_dir_on_day": 0, "done_logs_total": 4,
                  "done_recent": [{"file": "a.log", "task": f"t {PHONE}", "ok": True, "code": 0, "sec": 1.0}]},
        "keywords": {"file": "D:\\shorts-maker\\output\\keywords_20300101.json", "is_target_day": True,
                     "seeds": {"계란찜기": {"own": {"total": 57300}, "related_top5": [{"keyword": "찜기", "total": 100}]}},
                     "top_by_volume": [{"keyword": "계란찜기", "total": 57300}]},
        "external_metrics": {"file": "D:\\x\\data\\raw\\2030-01-01.json", "data": {"clicks": 3, "api_key": FAKE_KEY}},
        "youtube": {"file": "D:\\y.json", "channels": [
            {"name": "채널", "subscribers": 2, "videos_listed": 1,
             "top_by_views": [{"title": f"제목 {FAKE_KEY}", "views": 10}]}], "errors": []},
    }


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def ok_body(text="## 오늘의 사실\n- a", **cand):
    return Resp(json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}, **cand}]}).encode())


def quota(delay):
    body = json.dumps({"error": {"details": [{"retryDelay": delay}]}}).encode()
    return urllib.error.HTTPError("u", 429, "quota", {}, io.BytesIO(body))


class GeminiBriefTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(m, "remember_model")
        p.start()
        self.addCleanup(p.stop)

    def call(self, *effects):
        with mock.patch.object(m, "_urlopen", side_effect=list(effects)) as u, \
                mock.patch.object(m.time, "sleep"), mock.patch.object(m, "log"):
            return m.gemini_generate("p", FAKE_KEY, ("gemini-2.5-flash",)), u

    def test_1_no_key(self):
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(m, "load_env_lite"), \
                mock.patch.object(m, "_urlopen") as u, mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertIsNone(m.gemini_key())
            res = m.run_gemini(sample(), "## 오늘의 사실\n- b")
        self.assertEqual(out.getvalue(), m.GEMINI_NO_KEY + "\n")
        u.assert_not_called()
        md = m.build_markdown(sample(), "## 오늘의 사실\n- b", None, res)
        for part in (m.GEMINI_NO_KEY, "## 1차 분석", "## 원본 수치 요약 (Python)", "Gemini 섹션 없음"):
            self.assertIn(part, md)

    def test_2_legacy(self):
        self.assertNotIn("Gemini", m.build_markdown(sample(), "본문", None))

    def test_3_filter(self):
        s = json.dumps(m.scrub(m.gemini_payload(sample())), ensure_ascii=False)
        for bad in ("C:\\", "G:\\", "D:\\", HOST, EMAIL, PHONE, "AIza", "notes", "비밀 메모", "Fake Name", "드라이브"):
            self.assertNotIn(bad, s)
        for good in ("2030-01-01_test.mp4", "keywords_20300101.json", "계란찜기", "57300", '"keyword": "찜기"'):
            self.assertIn(good, s)
        self.assertIsNone(m.secret_hit(s))

    def test_4_scrub_patterns(self):
        for value, mark in ((EMAIL, "<email>"), (PHONE, "<phone>"), (FAKE_KEY, "<key>"),
                            ("AQ." + "y" * 30, "<key>"), ("ghp_" + "a" * 24, "<token>"),
                            ("C:\\a\\b.txt", "<path>"), ("G:\\내 드라이브\\q", "<path>"), ("/home/fake/x", "<path>")):
            self.assertEqual(m.scrub(value), mark)
        self.assertEqual(m.scrub("https://example.com/a"), "https://example.com/a")
        self.assertEqual(m.scrub({"계좌번호": 1})["계좌번호"], "<secret>")

    def test_5_secret_hit(self):
        self.assertEqual(m.secret_hit(f"x {EMAIL}"), "email")
        self.assertIsNone(m.secret_hit("조회수 10"))

    def test_6_parse(self):
        (text, err, _), u = self.call(ok_body())
        self.assertEqual((text, err), ("## 오늘의 사실\n- a", None))
        req = u.call_args[0][0]
        self.assertNotIn(FAKE_KEY, req.full_url)
        self.assertEqual(req.get_header("X-goog-api-key"), FAKE_KEY)
        (text, err, _), _u = self.call(Resp(json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode()))
        self.assertIsNone(text)
        self.assertIn("SAFETY", err)
        (text, err, _), _u = self.call(ok_body("일부", finishReason="MAX_TOKENS"))
        self.assertEqual(text, "일부")
        self.assertIn("잘림", err)

    def test_7_quota_retry(self):
        (text, _, _), u = self.call(quota("1s"), ok_body())
        self.assertTrue(text)
        self.assertEqual(u.call_count, 2)
        (text, err, _), u = self.call(quota("70s"), ok_body())
        self.assertIsNone(text)
        self.assertIn("429", err)
        self.assertEqual(u.call_count, 1)
        _res, u = self.call(quota("1s"), quota("1s"), ok_body())
        self.assertEqual(u.call_count, 2)

    def test_8_unverified_numbers(self):
        self.assertEqual(m.unverified_numbers("조회 57,300 과 12,345 (2030년)", '{"total": 57300}'), ["12345"])
        self.assertEqual(m.unverified_numbers("1144초", '{"sec": 1144.0}'), [])

    def test_9_side_by_side(self):
        md = m.build_markdown(sample(), "## 오늘의 사실\n- b", None,
                              gemini={"model": "gemini-2.5-flash", "text": "## 오늘의 사실\n- a"})
        self.assertIn("## 1차 분석", md)
        self.assertIn("## Gemini 교차 분석 (gemini-2.5-flash)", md)
        self.assertLess(md.index("## 1차 분석"), md.index("## Gemini 교차"))
        self.assertLess(md.index("## 두 모델 시각 비교"), md.index("## 원본 수치 요약"))


if __name__ == "__main__":
    unittest.main()
