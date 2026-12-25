import pytest

from slugify import slugify


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Hello World", "hello-world"),
        ("Hello, World!", "hello-world"),
        ("  leading and trailing  ", "leading-and-trailing"),
        ("multiple   spaces---and_symbols", "multiple-spaces-and-symbols"),
        ("Python 3.12 rocks", "python-3-12-rocks"),
        ("already-a-slug", "already-a-slug"),
        ("ABC123", "abc123"),
        ("!!!", ""),
        ("", ""),
        ("---", ""),
    ],
)
def test_slugify_examples(text, expected):
    assert slugify(text) == expected


def test_slugify_collapses_non_alnum_runs_into_single_dash():
    assert slugify("a \t\n b") == "a-b"
    assert slugify("a.,;:!?b") == "a-b"


def test_slugify_output_has_no_leading_or_trailing_dash():
    result = slugify("  -- x --  ")
    assert result == "x"
    assert not result.startswith("-")
    assert not result.endswith("-")
