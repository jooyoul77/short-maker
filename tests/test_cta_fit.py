from PIL import Image, ImageDraw

from stats_longform.shorts_render import SW, cta_layer, cta_size_for

LONG = "구독하시면 다음 생활 돈 Q&A도 받아보실 수 있습니다"


def test_long_cta_fits_inside_frame():
    im = cta_layer(LONG, 0.5)
    bbox = im.getchannel("A").getbbox()
    assert bbox is not None
    assert bbox[0] >= 0 and bbox[2] <= SW


def test_cta_size_shrinks_for_long_text_and_keeps_max_for_short():
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    assert cta_size_for("구독 👇", d) == 58
    assert cta_size_for(LONG, d) < 58
