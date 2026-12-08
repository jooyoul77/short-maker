"""youtube_uploader.py 셀프테스트 (네트워크·브라우저 불필요)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import youtube_uploader as yu  # noqa: E402

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1


SAMPLE = """﻿[제목]
터지기 직전 차트 찾는 법, 볼린저 스퀴즈 + MACD 2개만 보기

[제목 후보 3개 (* 선택)]
  * 터지기 직전 차트 찾는 법
  - 다른 후보

[설명]
첫 줄 설명이에요.
둘째 줄.

#숫자로읽는세상 #MACD #shorts

[해시태그]
#숫자로읽는세상 #MACD #shorts

[고정댓글]
📌 정리: 스퀴즈 = 에너지 모임
다음 3탄도 기대해 주세요.
"""

m = yu.parse_meta(SAMPLE)
check(m["title"] == "터지기 직전 차트 찾는 법, 볼린저 스퀴즈 + MACD 2개만 보기", "제목 파싱")
check(m["description"].startswith("첫 줄 설명이에요.") and m["description"].endswith("#shorts"), "설명 파싱(해시태그 포함)")
check(m["description"].count("#MACD") == 1, "해시태그 중복 없음")
check(m["pinned_comment"].split("\n") == ["📌 정리: 스퀴즈 = 에너지 모임", "다음 3탄도 기대해 주세요."], "고정댓글 파싱")
check(yu.validate_meta(m) == [], "정상 메타 검증 통과")

m2 = yu.parse_meta("[제목]\n제목\n[설명]\n태그 없는 설명\n[해시태그]\n#a #b\n")
check(m2["description"].endswith("#a #b"), "설명에 해시태그 없으면 [해시태그] 덧붙임")
check(m2["pinned_comment"] == "", "고정댓글 없으면 빈 문자열")

bad = yu.validate_meta({"title": "x" * 101, "description": "<b>", "pinned_comment": ""})
check(len(bad) == 2, "제목 길이·꺾쇠 문자 거부")
check(bool(yu.validate_meta({"title": "", "description": "", "pinned_comment": ""})), "빈 제목·설명 거부")

check(yu.episode_of(Path("rendered/bollinger_macd_02_final.mp4")) == "bollinger_macd_02", "에피소드 이름")
for u in ("https://youtube.com/shorts/AbCdEfGhIj_", "https://youtu.be/AbCdEfGhIj_",
          "https://www.youtube.com/watch?v=AbCdEfGhIj_&t=1", "https://studio.youtube.com/video/AbCdEfGhIj_/edit"):
    check(yu.video_id_of(u) == "AbCdEfGhIj_", f"영상 ID 추출: {u}")
check(yu.shorts_url("AbCdEfGhIj_") == "https://youtube.com/shorts/AbCdEfGhIj_", "쇼츠 URL")
check(yu.is_login_url("https://accounts.google.com/v3/signin/challenge/totp"), "2단계 인증 화면 감지")
check(not yu.is_login_url("https://studio.youtube.com/channel/UC123"), "스튜디오는 로그인 화면 아님")

# Phase 44: 다음·게시·아동용·공개 셀렉터가 다중 후보로 갖춰져 있는지
g = yu.selector_groups()
check(any("#next-button" in s for s in g["next"]) and any("다음" in s for s in g["next"])
      and any("Next" in s for s in g["next"]), "'다음' 버튼 다중 셀렉터")
check(any("#done-button" in s for s in g["done"]) and any("게시" in s for s in g["done"]), "'게시' 버튼 다중 셀렉터")
check(any("NOT_MFK" in s for s in g["not_for_kids"]) and any("NOT_MADE_FOR_KIDS" in s for s in g["not_for_kids"]),
      "'아동용 아님' 셀렉터")
check(any("PUBLIC" in s for s in g["public"]), "'공개' 셀렉터")
check([n for n, _ in yu.STEP_MARKERS][0] == "visibility", "단계 판정은 공개 상태부터")
check("#pinned-comment-badge" in yu.PIN_BADGE_SELECTORS and "ytw-pinned-comment-badge-renderer" in yu.PIN_BADGE_SELECTORS, "고정 배지 선택자(신·구)")
check("pin" in yu.selector_groups(), "고정 선택자 그룹")

# Phase 45: 저작권 검사 완료 즉시 통과 (모의 DOM)
class FakeLoc:
    def __init__(self, page, sel):
        self.page, self.sel = page, sel

    @property
    def first(self):
        return self

    def _is_next(self):
        return "next-button" in self.sel or "다음" in self.sel or "Next" in self.sel

    def count(self):
        return 1 if (self.sel == "ytcp-uploads-dialog" or (self._is_next() and self.page.next_visible)) else 0

    def is_visible(self):
        return bool(self.count())

    def inner_text(self, timeout=None):
        return self.page.text

    def evaluate(self, js):
        return self.page.next_enabled


class FakePage:
    def __init__(self, text, next_visible=False, next_enabled=False):
        self.text, self.next_visible, self.next_enabled, self.waits = text, next_visible, next_enabled, 0

    def locator(self, sel):
        return FakeLoc(self, sel)

    def wait_for_timeout(self, ms):
        self.waits += 1


import time as _t  # noqa: E402

for txt in ("검사 완료. 발견된 문제가 없습니다.", "저작권 문제가 발견되지 않았습니다", "검사가 완료되었습니다",
            "Checks complete. No issues found."):
    fp = FakePage(f"세부정보 동영상 요소 검사 공개 상태 {txt}")
    t0 = _t.time()
    r = yu.wait_checks(fp, 5)
    check(r == "passed" and fp.waits == 0 and _t.time() - t0 < 1, f"완료 문구 즉시 통과: {txt}")
fp = FakePage("검사 중...", next_visible=True, next_enabled=True)
check(yu.wait_checks(fp, 5, poll_ms=1, next_grace_s=0) == "next_enabled", "'다음' 켜져 있으면 문구 없이도 통과")
try:
    yu.wait_checks(FakePage("Copyright claim 발견된 문제가 없습니다"), 5)
    check(False, "저작권 문제 문구는 통과시키지 않음")
except yu.UploadError:
    check(True, "저작권 문제 문구는 통과시키지 않음")
try:
    yu.wait_checks(FakePage("검사 중...", next_visible=True, next_enabled=False), 1, poll_ms=1)
    check(False, "'다음' 꺼져 있고 문구 없으면 시간 초과")
except yu.UploadError:
    check(True, "'다음' 꺼져 있고 문구 없으면 시간 초과")
check(yu.build_parser().parse_args(["--video", "a", "--channel", "뜨하하"]).checks_timeout == 300,
      "--checks-timeout 기본 300초")

# 리포트 + 중복 업로드 방지 (드라이브 복사 없이)
with tempfile.TemporaryDirectory() as td:
    yu.REPORT_DIR = Path(td)
    meta_p = Path(td) / "ep_meta.txt"
    meta_p.write_text(SAMPLE, encoding="utf-8")
    p = yu.write_report("ep", {"ok": True, "channel": "뜨하하", "url": "https://youtube.com/shorts/AbCdEfGhIj_",
                               "pinned_comment": True, "error": None}, to_drive=False)
    d = json.loads(p.read_text(encoding="utf-8"))
    check(all(k in d for k in ("ok", "channel", "url", "pinned_comment", "error")), "리포트 필수 키")
    code = yu.main(["--video", str(Path(td) / "ep_final.mp4"), "--meta", str(meta_p),
                    "--channel", "뜨하하", "--no-drive"])
    check(code == yu.EXIT_DUP, "이미 올린 에피소드는 다시 올리지 않음")
    code = yu.main(["--video", str(Path(td) / "none_final.mp4"), "--meta", str(meta_p),
                    "--channel", "숫자로 읽는 세상", "--no-drive"])
    check(code == yu.EXIT_FAIL and json.loads((Path(td) / "none_upload_report.json").read_text(encoding="utf-8"))["error"],
          "영상 파일 없으면 실패 리포트")

print(f"\n{'ALL PASS' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
