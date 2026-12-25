from wordcount import count_words


def test_empty_string_returns_empty_dict():
    assert count_words("") == {}


def test_only_separators_returns_empty_dict():
    assert count_words("  123 !!! ___ ...\n\t") == {}


def test_basic_counting():
    assert count_words("the cat and the hat") == {"the": 2, "cat": 1, "and": 1, "hat": 1}


def test_lowercases_words():
    assert count_words("Hello HELLO hello") == {"hello": 3}


def test_splits_on_punctuation_and_whitespace():
    assert count_words("well-known, fact! it's   fine.") == {
        "well": 1,
        "known": 1,
        "fact": 1,
        "it": 1,
        "s": 1,
        "fine": 1,
    }


def test_digits_and_underscores_are_separators():
    assert count_words("abc123def snake_case") == {"abc": 1, "def": 1, "snake": 1, "case": 1}


def test_unicode_letters_are_kept():
    assert count_words("Café café ÉCOLE 한국어 테스트") == {
        "café": 2,
        "école": 1,
        "한국어": 1,
        "테스트": 1,
    }


def test_returns_plain_dict():
    result = count_words("a b a")
    assert type(result) is dict
