"""마크다운 파이프 표 → PNG 변환 (샘플: 전기료 비교표)."""
from PIL import Image

import blog_table_image as t
import naver_blog_poster as p

TABLE = ["| 구분 | 전기장판 | 온풍기 |", "|---|:---:|---|",
         "| 시간당 전기료 | 약 25원 | 약 330원 |", "| 한 달(하루 8시간) | 약 6,000원 | 약 79,000원 |"]


def test_parse_skips_separator():
    rows = t.parse_table(TABLE)
    assert len(rows) == 3 and rows[0] == ["구분", "전기장판", "온풍기"]


def test_table_png_is_2x_and_tall_enough(tmp_path):
    out = t.table_to_png(TABLE, tmp_path)
    w, h = Image.open(out).size
    assert w == t.BASE_W * 2 and h > 200


def test_build_blocks_replaces_table_with_image(tmp_path):
    post = {"body": "앞 문단\n" + "\n".join(TABLE) + "\n뒤 문단", "images": [], "base_dir": str(tmp_path)}
    kinds = [k for k, _ in p.build_blocks(post)]
    assert kinds == ["text", "image", "text"]
    assert not any("|" in v for k, v in p.build_blocks(post) if k == "text")
