"""naver_blog_poster.py 셀프테스트 (네트워크·브라우저 불필요)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as nb  # noqa: E402

fails = 0


def check(cond: bool, msg: str) -> None:
    global fails
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails += 1


with tempfile.TemporaryDirectory() as td:
    t = Path(td)
    (t / "c.jpg").write_bytes(b"x")
    dup = {"body": chr(10).join(["글", "![](c.jpg)"]), "images": ["c.jpg"], "base_dir": str(t)}
    check([k for k, _ in nb.build_blocks(dup)] == ["text", "image"], "본문에 넣은 이미지는 끝에 다시 안 붙음")
    (t / "a.png").write_bytes(b"x")
    d2 = {"body": chr(10).join(["글", "![](a.png)", "끝"]), "images": ["a.png", "c.jpg"], "base_dir": str(t)}
    imgs = [v for k, v in nb.build_blocks(d2) if k == "image"]
    check(sum(Path(v).name == "a.png" for v in imgs) == 1, "머리말 images 와 본문 ![]() 가 같은 a.png → 정확히 1번")
    check(sum(Path(v).name == "c.jpg" for v in imgs) == 1, "안 쓴 이미지(c.jpg)는 끝에 1번만 붙음")

with tempfile.TemporaryDirectory() as td:
    t = Path(td)
    (t / "a.png").write_bytes(b"\x89PNG\r\n")
    (t / "b.gif").write_bytes(b"GIF89a")
    (t / "c.jpg").write_bytes(b"\xff\xd8")

    md = t / "post.md"
    md.write_text("""﻿---
title: 전기요금 3만원 줄인 방법
category: 생활 꿀팁
tags: [전기요금, 절약, "#꿀팁"]
images:
  - b.gif
  - c.jpg
---
첫 문단이에요.
둘째 줄.

![에어컨](a.png)

{{img:0}}
마지막 문단.
""", encoding="utf-8")
    p = nb.load_post(md)
    check(p["title"] == "전기요금 3만원 줄인 방법", "마크다운 머리말 제목")
    check(p["category"] == "생활 꿀팁", "카테고리")
    check(p["tags"] == ["전기요금", "절약", "꿀팁"], f"태그 # 제거: {p['tags']}")
    check(p["images"] == ["b.gif", "c.jpg"], "images 목록(- 항목)")
    blocks = nb.build_blocks(p)
    kinds = [k for k, _ in blocks]
    check(kinds == ["text", "image", "image", "text", "image"], f"블록 순서: {kinds}")
    check(Path(blocks[1][1]).name == "a.png" and Path(blocks[2][1]).name == "b.gif", "인라인 이미지·자리표시")
    check(Path(blocks[4][1]).name == "c.jpg", "안 쓴 이미지는 끝에")
    check(nb.validate_post(p) == [], f"정상 원고 검증 통과: {nb.validate_post(p)}")

    js = t / "post.json"
    js.write_text(json.dumps({"제목": "JSON 글", "body": ["한 줄", "두 줄"], "images": ["없는.png"],
                              "tags": "가,나", "mode": "publish"}, ensure_ascii=False), encoding="utf-8")
    q = nb.load_post(js)
    check(q["title"] == "JSON 글" and q["body"] == "한 줄\n두 줄", "JSON 한글 키·본문 리스트")
    check(q["tags"] == ["가", "나"] and q["mode"] == "publish", "JSON 태그 문자열·mode")
    check(any("이미지 없음" in e for e in nb.validate_post(q)), "없는 이미지 잡아냄")

    h = t / "h.md"
    h.write_text("# 머리말 없는 제목\n\n본문", encoding="utf-8")
    r = nb.load_post(h)
    check(r["title"] == "머리말 없는 제목" and r["body"].strip() == "본문", "# 제목 줄 → 제목")
    check(any("제목" in e for e in nb.validate_post({**r, "title": ""})), "빈 제목 잡아냄")

    # Phase 65: 링크 카드 자리표시 + 카테고리 번호
    lk = t / "lk.md"
    lk.write_text("---\ntitle: 링크 글\ncategory_no: 11\n---\n소개\n{{link:https://link.coupang.com/a/abc}}\n끝",
                  encoding="utf-8")
    s = nb.load_post(lk)
    check(s["category_no"] == "11", "category_no 머리말")
    kinds = nb.build_blocks(s)
    check(kinds == [("text", "소개"), ("link", "https://link.coupang.com/a/abc"), ("text", "끝")],
          f"링크 카드 블록: {kinds}")
    check(nb.validate_post(s) == [], "링크 원고 검증 통과")

    prof = t / "pb" / "chrome_profile"
    (prof / "Default" / "Network").mkdir(parents=True)
    (prof / "Local State").write_text("{}", encoding="utf-8")
    nb.POINT_BOT = t / "pb"
    check(nb.find_profile() == prof, "point-bot 프로필 자동 탐색")
    check(nb.find_profile(str(t / "nope")) is None, "없는 --profile → None")

check(nb.is_login_url("https://nid.naver.com/nidlogin.login?mode=form"), "로그인 주소 판별")
check(not nb.is_login_url("https://blog.naver.com/abc/postwrite"), "글쓰기 주소는 로그인 아님")
check(nb.blog_id_of("https://blog.naver.com/PostWriteForm.naver?blogId=my_blog") == "my_blog", "blogId 추출")
check(nb.blog_id_of("https://blog.naver.com/my_blog/postwrite") == "my_blog", "postwrite 주소 blogId")
check(nb.exit_code({"ok": False, "status": "needs_login"}) == nb.EXIT_LOGIN, "needs_login 종료 코드 2")
a = nb.build_parser().parse_args(["--dry-run"])
check(a.dry_run and not a.publish, "--dry-run 인자")

print(f"\n{'ALL OK' if not fails else f'{fails} FAIL'}")
sys.exit(1 if fails else 0)
