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


def test_narrow_columns_do_not_break_words(tmp_path):
    """'가성비'·'확인완료'·'1,500W' 같은 단어가 열 폭 부족으로 한 글자씩 줄바꿈되면 안 된다."""
    from PIL import ImageDraw
    long = "확인완료 후 바로 사용 가능한 아주 긴 설명 문장이 들어갑니다 길게 길게"
    rows = [["구분", "특징", "가성비", "소비전력"],
            ["전기장판", long, "가성비", "1,500W"],
            ["온풍기", long, "가성비", "1,500W"]]
    s = t.SCALE
    font = t._font(t.FONT_CANDIDATES, t.FONT_PT * s)
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    total_w = (t.BASE_W - 2 * t.MARGIN) * s
    assert t.render_table_png(rows, tmp_path / "o.png").exists()
    pad = 2 * t.PAD_X * s
    assert sum(tmp.textlength(w, font=font) + pad for w in ("전기장판", "확인완료", "가성비", "1,500W")) < total_w
