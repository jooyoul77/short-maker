import youtube_uploader as yu


def test_private_skips_pin():
    assert yu.skip_pin_for_private("private") is True
    assert yu.skip_pin_for_private("private", pin_only=True) is False
    assert yu.skip_pin_for_private("public") is False
    assert yu.skip_pin_for_private("unlisted") is False
