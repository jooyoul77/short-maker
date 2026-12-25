"""Word frequency counting."""

import re
from collections import Counter

# A word is a run of Unicode letters; digits, underscores, punctuation and
# whitespace all act as separators.
_WORD_RE = re.compile(r"[^\W\d_]+")


def count_words(text: str) -> dict[str, int]:
    """Return a mapping of lowercase word -> occurrence count.

    Words are maximal runs of letters, so anything that is not a letter
    (spaces, digits, punctuation, underscores) splits words.
    """
    return dict(Counter(_WORD_RE.findall(text.lower())))
